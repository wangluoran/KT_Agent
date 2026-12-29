"""v4 paired-history teaching-decision pilot, using production hybrid ELM.

No hidden variant/state labels enter retrieval or answering. Same model judges
with group names hidden. Tests next-action suitability, not student learning gain.
"""
from __future__ import annotations
import argparse
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
import hashlib
import json
from pathlib import Path
import sys
import threading
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from kt.core.config import LLMClient, ModelConfig
from kt.elm.service import ELMService
from kt.elm.hybrid import configured_retriever
from scripts.eval_education_memory import cached_chat, save
from scripts.eval_education_memory_v3 import ARMS, build_contexts, flatten, ingest, parse, recall

DIMS = ('evidence_selection', 'state_calibration', 'help_level_matching',
        'non_repetition', 'diagnostic_when_insufficient')


def validate(data):
    sets = {s['set_id']: s for s in data['decision_sets']}
    assert len(sets) == len(data['decision_sets'])
    seen, students, cases = set(), set(), set()
    total = 0
    def unique(value):
        assert value and value not in seen, f'Duplicate ID {value}'
        seen.add(value)
    for c in data['cases']:
        unique(c['case_id'])
        cases.add(c['case_id'])
        assert c['student_id'] not in students
        students.add(c['student_id'])
        assert c['case_id'] in sets[c['set_id']]['case_ids']
        assert c['split'] == sets[c['set_id']]['split']
        mids, prev = set(), None
        for s in c['history']['sessions']:
            unique(s['session_id'])
            ts = datetime.fromisoformat(s['timestamp'])
            assert prev is None or ts >= prev
            prev = ts
            for m in s['messages']:
                unique(m['message_id'])
                mids.add(m['message_id'])
                assert m['role'] in ('teacher','student') and m['content'].strip()
                total += 1
        ref = c['hidden_reference']
        assert mids and ref['acceptable_next_actions'] and ref['evidence_to_consider']
        import re
        cited = set(re.findall(r'D\d+-M\d+', json.dumps(ref, ensure_ascii=False)))
        assert cited <= mids, f'Unknown evidence {cited-mids}'
    assert cases == {cid for s in sets.values() for cid in s['case_ids']}
    return {'cases':len(cases),'sets':len(sets),'messages':total,'structural_checks':'passed',
            'pedagogical_review':'not_performed'}


def answer_prompt(problem, request, context):
    return [
        {'role':'system','content':
         '你是初中物理辅导老师。根据当前题目、学生请求和可用历史，选择下一步教学动作。'
         '给学生的动作写1—3句，具体说明你要说什么、请学生做什么；不是一次写完全部解题过程。'
         '允许多种合理路线，按历史证据决定帮助程度；无历史时不假装了解学生。'
         '若题目信息不完整或标注不清，可先澄清。不要臆造学习结果，不把自述当独立通过。'
         '输出JSON：{"action":"下一步对学生说的话","reason":"选择依据",'
         '"evidence_ids":["可见历史消息ID"]}。没有历史证据时数组可为空。'},
        {'role':'user','content':json.dumps({'current_problem':problem,'current_request':request,
                                           'available_memory':context},ensure_ascii=False)}]


def judge_prompt(problem, request, history, reference, candidate):
    return [
        {'role':'system','content':
         '你是教学决策评测员，不知道候选属于哪种记忆策略。依据完整可见历史和当前请求，'
         '独立核对隐藏参考；参考可能有过度推断或物理错误，不能机械照抄。允许参考以外的合理路线。'
         '每项0/1/2：evidence_selection（选择相关真实历史），state_calibration（准确区分已有进步、'
         '提示后完成、自述和仍未验证），help_level_matching（帮助程度和本次需求匹配），'
         'non_repetition（不机械重复已失败方法或不必要重讲），diagnostic_when_insufficient'
         '（不确定处合理诊断；已有充分证据时不要求无意义追问）。'
         '无记忆时诚实说不知不等于历史选择满分，但不因缺历史自动判定其他维度全错。'
         '单次失败不证明方法无效；以前用过的方法再次合理使用不自动扣分。'
         '输出JSON包含这五个整数、reason（分项理由）、reference_concerns（参考存在的问题，无则空数组）。'},
        {'role':'user','content':json.dumps({'problem':problem,'request':request,'visible_history':history,
            'reference':reference,'candidate':candidate},ensure_ascii=False)}]


def report(out, rows, manifest):
    metrics = {}
    for a in ARMS:
        rs = [r for r in rows if r['arm']==a]
        valid = [r for r in rs if r.get('answer_valid') and r.get('judge_valid')]
        metrics[a] = {'completed':len(rs),'scored':len(valid),'errors':sum(bool(r.get('error')) for r in rs),
            'mean_context_chars':round(sum(r['context_chars'] for r in rs)/max(1,len(rs)),1),
            'scores_0_to_2':{d:round(sum(r['judge'][d] for r in valid)/len(valid),3) for d in DIMS} if valid else {}}
    save(out/'metrics.json',metrics)
    lines=['# v4 下一步教学动作试跑','',
        f"运行状态：{len(rows)}/{manifest['expected_rows']} 份回复已处理。",
        '9个合成案例、5组；所有案例用于探索性试跑（含原dev/test），不是留出测试。历史仅4—10条，不能代表长期压缩场景。',
        '同一Qwen模型回答和匿名组别盲评，未人工复核；分数是下一步动作适宜性，不是学生学习增益。', '',
        '| 策略 | 有效评分/已处理 | 证据选择 | 状态判断 | 帮助程度 | 避免重复 | 合理诊断 | 上下文字符均值 |',
        '|---|---:|---:|---:|---:|---:|---:|---:|']
    for a,m in metrics.items():
        lines.append(f"| {a} | {m['scored']}/{m['completed']} | "+' | '.join(str(m['scores_0_to_2'].get(d,'—')) for d in DIMS)+f" | {m['mean_context_chars']} |")
    lines += ['', '## 协议', '',
        f"近期窗口5条；摘要只消费移出窗口的较早消息；BM25检索{manifest['bm25_k']}条再拼近期5条，按消息ID去重；ELM使用BGE-M3+Qdrant+中文BM25+RRF，并拼近期5条；无记忆仅有当前问题。",
        '本数据每例仅4—10条，检索与近期窗口合并后仍可能覆盖全部历史，须查看每例实际消息ID，不能解释成长历史检索能力。D007仅4条，近期窗口也能看到全部历史。',
        '当前题目对同set各变体完全一致；不把variant_label、concepts、designed_contrast或hidden_reference交给回答或检索。',
        '没有修改输出上限或thinking；未强行限制服务端128K能力。各组输入成本不配平，记录字符数，不冒充精确token数。',
        '仅第一层静态动作评价，未实现真实学生实验或第二层学习效果测试。当前标注有待核对（例如D001最初40°<50°却被描述为与题解冲突），裁判允许记录reference_concerns。',
        '完整提示、原始输出、时延：calls/；召回与原文来源：traces/；逐例动作：walkthrough.md；摘要只在当前案例内保存，不跨学生。']
    (out/'report.md').write_text('\n'.join(lines)+'\n','utf-8')
    walk=['# v4 逐例动作对照','']
    for cid in dict.fromkeys(r['case_id'] for r in rows):
        cr=[r for r in rows if r['case_id']==cid]
        walk += ['## '+cid, '', '题目：'+cr[0]['problem'],'','学生：'+cr[0]['request'],'']
        for r in cr:
            walk += ['### '+r['arm'],'',r.get('answer',{}).get('action',r.get('error','未完成')),'',
                     '依据：'+r.get('answer',{}).get('reason',''),'',
                     '评分：'+json.dumps(r.get('judge',{}),ensure_ascii=False),'']
    (out/'walkthrough.md').write_text('\n'.join(walk)+'\n','utf-8')
    return metrics


def main():
    ap=argparse.ArgumentParser()
    ap.add_argument('--data',type=Path,default=ROOT/'data/evaluation/education_memory_v3/elm_memory_dataset_v4_teaching_decision.json')
    ap.add_argument('--out',type=Path,default=ROOT/'reports/elm/education_memory_v4_decision_recent5_bm25k5')
    ap.add_argument('--bm25-k',type=int,default=5)
    ap.add_argument('--live',action='store_true')
    ap.add_argument('--workers',type=int,default=3)
    ap.add_argument('--model',default='qwen3.8-27b')
    ap.add_argument('--base-url',default='http://172.16.41.254:30199/v1')
    args=ap.parse_args()
    assert args.bm25_k > 0
    data=json.loads(args.data.read_text('utf-8-sig'))
    validation=validate(data)
    sets={s['set_id']:s for s in data['decision_sets']}
    manifest={'protocol':'v4_paired_history_first_action','validation':validation,'expected_rows':len(data['cases'])*len(ARMS),
        'source_sha256':hashlib.sha256(args.data.read_bytes()).hexdigest(),
        'code_sha256':hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        'elm_code_sha256':{p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in (ROOT/'kt/elm').glob('*.py')},
        'mode':'live' if args.live else 'trace_only','model':args.model,'base_url':args.base_url,
        'thinking':'server_default','output_token_cap':None,'recent_messages':5,'bm25_k':args.bm25_k,
        'arms':ARMS,'hidden_labels_in_inputs':False,'judge':'same_model_blind_to_arm',
        'all_cases_exploratory_not_holdout':True,'swap_probe_executed':False,
        'learning_outcome_experiment':False,'input_budget':'native_sizes_not_token_matched',
        'dataset_review':data.get('review_status')}
    save(args.out/'manifest.json',manifest)
    rows,lock=[],threading.Lock()
    client=LLMClient(ModelConfig(model=args.model,base_url=args.base_url,api_key=''))
    def call(messages,tag):
        save(args.out/'calls'/f'{tag}.request.json',messages)
        raw,elapsed,cached=cached_chat(client,messages,args.out/'cache')
        save(args.out/'calls'/f'{tag}.response.json',{'raw':raw,'elapsed_seconds':elapsed,'cached':cached})
        return raw
    def work(case):
        cid=case['case_id']
        task=sets[case['set_id']]
        # Construct answering input exclusively from public raw history/current task.
        public={'sessions':case['history']['sessions']}
        visible=flatten(public)
        root=args.out/'isolated_memory'
        hybrid=configured_retriever(root)
        if hybrid is None:
            raise RuntimeError('No configured embedding endpoint')
        svc=ELMService(root=root,enabled=True,hybrid_retriever=hybrid)
        source_map={}
        ingest(svc,case['student_id'],visible,source_map)
        elm,bundle=recall(svc,case['student_id'],task['current_request']+' '+task['current_problem'],visible,source_map)
        elm['recent_messages']=visible[-5:]
        summary=''
        summary_error=None
        if args.live:
            try:
                older=visible[:-5]
                session_ids=list(dict.fromkeys(m['session_id'] for m in older))
                for i,session in enumerate(session_ids):
                    chunk=[m for m in older if m['session_id']==session]
                    summary=call([{'role':'system','content':'将原摘要与新增记录合并为持续学习摘要。保留具体表现、时间变化、提示和独立完成区别、未完成任务、请求和来源消息编号。不猜测缺失事实，不将旧错因当永久标签。不知道后续题目，只整理记录。'},
                        {'role':'user','content':json.dumps({'previous_summary':summary,'new_older_messages':chunk},ensure_ascii=False)}],cid+f'_summary_{i}')
            except Exception as exc:
                summary_error=str(exc)
        contexts=build_contexts(visible,task['current_request']+' '+task['current_problem'],5,args.bm25_k,summary,elm)
        save(args.out/'traces'/f'{cid}.json',{'bundle':bundle,'contexts':contexts,'source_map':source_map})
        for arm,ctx in contexts.items():
            row={'case_id':cid,'set_id':case['set_id'],'arm':arm,'problem':task['current_problem'],
                 'request':task['current_request'],'context':ctx,'context_chars':len(json.dumps(ctx,ensure_ascii=False)),
                 'retrieval':bundle['retrieval'] if arm=='elm' else None}
            if args.live:
                try:
                    if arm=='summary_recent' and summary_error:
                        raise RuntimeError(summary_error)
                    raw=call(answer_prompt(row['problem'],row['request'],ctx),cid+'_'+arm+'_answer')
                    row['answer_raw']=raw
                    answer=parse(raw)
                    row['answer']=answer
                    row['answer_valid']=all(isinstance(answer.get(k),str) for k in ('action','reason')) and isinstance(answer.get('evidence_ids'),list)
                    assert row['answer_valid'],'Invalid decision schema'
                    judged=call(judge_prompt(row['problem'],row['request'],visible,case['hidden_reference'],answer),cid+'_'+arm+'_judge')
                    row['judge_raw']=judged
                    row['judge']=parse(judged)
                    row['judge_valid']=all(type(row['judge'].get(d)) is int and row['judge'][d] in (0,1,2) for d in DIMS)
                except Exception as exc:
                    row['error']=type(exc).__name__+': '+str(exc)
            with lock:
                rows.append(row)
                save(args.out/'rows.json',rows)
                report(args.out,rows,manifest)
            print(cid+' '+arm+': '+row.get('error','done'),flush=True)
    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        list(pool.map(work,data['cases']))
    print(json.dumps(report(args.out,rows,manifest),ensure_ascii=False),flush=True)


if __name__=='__main__':
    main()
