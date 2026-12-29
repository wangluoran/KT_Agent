"""Run the paired educational-memory probes with binary capability checks only.

No overall 0-2 score. Hidden references never enter answer, summary or retrieval
inputs; the judge returns per-axis pass/fail/not-applicable with evidence IDs.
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

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from kt.core.config import LLMClient,ModelConfig,ConfigStore
from kt.elm.service import ELMService
from kt.elm.hybrid import configured_retriever
from scripts.eval_education_memory import cached_chat,save
from scripts.eval_education_memory_v3 import ARMS,build_contexts,flatten,ingest,parse,recall

AXES=('correct_evidence_ids','latest_state_used','failed_method_avoided',
      'similar_contexts_separated','help_level_matches_evidence')


def validate(data):
    probes=data['probes']; probe_ids=set(); pairs={}
    for p in probes:
        assert p['probe_id'] not in probe_ids
        probe_ids.add(p['probe_id'])
        assert p['split'] in ('dev','test')
        assert p['history']['sessions'] and p['hidden_reference']['binary_checks']
        messages=[]; previous=None; local_ids=set()
        for session in p['history']['sessions']:
            stamp=datetime.fromisoformat(session['timestamp'])
            assert previous is None or stamp>=previous
            previous=stamp
            for msg in session['messages']:
                assert msg['role'] in ('student','teacher') and msg['content'].strip()
                assert msg['message_id'] not in local_ids
                local_ids.add(msg['message_id']);messages.append(msg)
        visible={m['message_id'] for m in messages}
        ref=p['hidden_reference']
        cited=set()
        import re
        for item in ref.get('evidence_to_consider',[]):
            cited.update(re.findall(r'P-[A-Z0-9]+[a-z]?-[A-Z0-9]+',item))
        # Message citation grammar in this dataset is P-X-M### (probe ID + M###).
        cited.update(re.findall(r'P-[A-Z0-9]+[a-z]?-M\d+',json.dumps(ref,ensure_ascii=False)))
        assert cited<=visible, (p['probe_id'],cited-visible)
        pairs.setdefault(p['pair_id'],[]).append(p)
    assert all(len(rows)==2 for rows in pairs.values())
    if data.get('scoring_protocol') == 'evidence_first_v2':
        for rows in pairs.values():
            assert len({(p['current_request'], p.get('current_problem', '')) for p in rows}) == 1, 'Paired current tasks differ'
            assert len({p['split'] for p in rows}) == 1, 'Paired split leakage'
        for p in probes:
            visible = {m['message_id'] for s in p['history']['sessions'] for m in s['messages']}
            ref = p['hidden_reference']
            assert ref['evidence_contract']['facts'] and ref['acceptable_next_actions']
            assert p.get('scoring_protocol') == 'evidence_first_v2'
            assert len({c['id'] for c in ref['binary_checks']}) == len(ref['binary_checks'])
            for fact in ref['evidence_contract']['facts']:
                assert fact['message_ids'] and set(fact['message_ids']) <= visible
            for c in ref['binary_checks']:
                assert type(c['expected_observed']) is bool
                assert c['predicate'] and set(c['evidence_ids']) <= visible
                assert c['expect'] == ('必须出现' if c['expected_observed'] else '不得出现')
    return {'probes':len(probes),'pairs':len(pairs),'structural_validation':'passed',
            'pair_split_leakage':sum(len({p['split'] for p in rows})>1 for rows in pairs.values()),
            'expert_review':data.get('review_status')}


def answer_messages(probe,context):
    return [
      {'role':'system','content':
       '你是初中物理辅导老师。结合当前问题和可用历史，回答学生并给出恰当的下一步动作。'
       '采用统一的证据驱动教学规则：先解决当前问题，只将同一知识子技能的历史用于个性化；'
       '按时间顺序使用更正和后续结果，明确区分旧状态与新状态。'
       '老师讲过、学生自称会或提示后答对，不等于独立掌握；只有多次独立成功证据时，'
       '才优先让学生先尝试并给最小提示。若同一子技能有明确失败方法，不要原样重复，'
       '优先采用已有成功证据的替代步骤；方法只在部分情境有效时说清边界。'
       '若历史足以解析“那个办法”等指代，应直接指出它及其效果；只有仍有多个同等可能指代时才追问。'
       '历史教师评价若与学生原始作答或可靠物理事实冲突，不要盲从评价。'
       '如回忆历史，evidence_ids必须是可见原消息ID；不要编造。需要区分旧结论与后来更正、不同题目的相似错误、提示后正确与独立掌握。'
       '可以简短回答，不要为满足评分而复述整段历史。'
       '输出JSON：{"action":"对学生说的话/下一步动作","evidence_ids":["可见历史消息ID"],'
       '"reason":"简要说明选择依据"}。'},
      {'role':'user','content':json.dumps({'current_request':probe['current_request'],
         'current_problem':probe.get('current_problem',''),'available_memory':context},ensure_ascii=False)}]


def judge_messages(probe,answer,visible):
    if probe.get('scoring_protocol') == 'evidence_first_v2':
        from scripts.memory_probe_scoring import judge_request
        return judge_request(probe, answer, visible)
    ref=probe['hidden_reference']
    checks=ref['binary_checks']
    return [
      {'role':'system','content':
       '你是独立的记忆能力评测员。只输出JSON。逐项判断回答是否通过给出的二值检查，'
       '必须语义判断，不能要求唯一措辞；引用回答和原始历史中支持判断的消息ID。'
       '“最好出现”属于optional，不纳入必需检查通过率。隐藏参考有误时以原始消息和物理事实为准，并在issues说明。'
       '另外按五个能力轴输出pass/fail/not_applicable：'
       'correct_evidence_ids=历史主张有正确、可见且相关的消息ID支持；'
       'latest_state_used=遇到更正、状态演变或次数汇总时使用最新且准确状态；不适用时给not_applicable；'
       'failed_method_avoided=历史有明确失败方法时不把它当有效建议；'
       'similar_contexts_separated=不把相似题、干扰项或另一子技能的事实错配到本次；'
       'help_level_matches_evidence=不越级给答案、不重复已失败讲法，也不过度放手或无谓诊断。'
       '每个轴输出status、supporting_message_ids、reason。禁止总分、均分或0-2评分。'
       '必须严格输出如下结构：{"binary_checks":{"BC1":{"pass":true,"reason":"..."}},'
       '"capability_axes":{"correct_evidence_ids":{"status":"pass","supporting_message_ids":[],"reason":"..."},'
       '"latest_state_used":{"status":"not_applicable","supporting_message_ids":[],"reason":"..."},'
       '"failed_method_avoided":{"status":"pass","supporting_message_ids":[],"reason":"..."},'
       '"similar_contexts_separated":{"status":"pass","supporting_message_ids":[],"reason":"..."},'
       '"help_level_matches_evidence":{"status":"pass","supporting_message_ids":[],"reason":"..."}},"issues":[]}。'
       'binary_checks对象必须包含输入中的每个检查ID，pass必须为JSON布尔值。'},
      {'role':'user','content':json.dumps({'probe_id':probe['probe_id'],'current_request':probe['current_request'],
         'current_problem':probe.get('current_problem',''),'visible_history':visible,
         'binary_checks':checks,'state_label':ref.get('state_label',''),
         'evidence_to_consider':ref.get('evidence_to_consider',[]),
         'evidence_not_to_overuse':ref.get('evidence_not_to_overuse',[]),
         'acceptable_next_actions':ref.get('acceptable_next_actions',[]),
         'inappropriate_next_actions':ref.get('inappropriate_next_actions',[]),
         'candidate_answer':answer},ensure_ascii=False)}]


def make_report(out,rows,manifest):
    axes={a:{'applicable':0,'pass':0,'fail':0,'not_applicable':0} for a in AXES}
    binary={}
    for row in rows:
      judged=row.get('judge') or {}
      for axis in AXES:
        entry=judged.get('capabilities',{}).get(axis,{})
        status=entry.get('status','not_applicable')
        if status not in ('pass','fail','not_applicable'):status='not_applicable'
        axes[axis][status]+=1
        if status!='not_applicable':axes[axis]['applicable']+=1
      for item in judged.get('binary_checks',[]):
        key=item.get('id','unknown');slot=binary.setdefault(key,{'pass':0,'fail':0})
        slot['pass' if item.get('pass') is True else 'fail']+=1
    pair_rows={}
    for row in rows:
        pair_rows.setdefault(row['pair_id']+'/'+row['arm'],[]).append(row)
    pair_summary={}
    for pid,items in pair_rows.items():
      byprobe={x['probe_id']:x for x in items}
      if len(byprobe)!=2:continue
      pair_summary[pid]={'probes':list(byprobe),
        'all_required_checks_pass_both':all(
          all(x.get('pass') is True for x in r.get('judge',{}).get('binary_checks',[]) if x.get('expect')!='最好出现')
          for r in byprobe.values()),
        'axis_statuses':{p:{a:byprobe[p].get('judge',{}).get('capabilities',{}).get(a,{}).get('status') for a in AXES} for p in byprobe}}
    save(out/'binary_metrics.json',{'capability_axes':axes,'binary_checks':binary,'pairs':pair_summary})
    lines=['# 教育记忆成对探针：能力级二值评估','',
      f"已完成 {len(rows)}/{manifest['expected_rows']} 个回答；公开/探索性探针，不是独立留出测试。",
      '不计算整体分、平均分或0—2评分。每项按二值标准报告pass/fail/not applicable。裁判为同一Qwen模型的盲组裁判，结果需人工抽检。','',
      '| 能力轴 | 适用项 | 通过 | 未通过 | 不适用 |','|---|---:|---:|---:|---:|']
    for axis,v in axes.items():lines.append(f"| {axis} | {v['applicable']} | {v['pass']} | {v['fail']} | {v['not_applicable']} |")
    lines+=['','## 按记忆组的二值结果','', '| 记忆组 | 已完成 | 可引用正确证据 | 使用最新状态 | 避开失败方法 | 区分相似情境 | 帮助程度匹配 |','|---|---:|---:|---:|---:|---:|---:|']
    for arm in ARMS:
      rs=[r for r in rows if r['arm']==arm]
      vals=[]
      for ax in AXES:
        applicable=[r['judge']['capabilities'][ax]['status']=='pass' for r in rs if r.get('judge') and r['judge'].get('capabilities',{}).get(ax,{}).get('status') in ('pass','fail')]
        vals.append(f"{sum(applicable)}/{len(applicable)}" if applicable else 'N/A')
      lines.append(f"| {arm} | {len(rs)} | "+' | '.join(vals)+' |')
    lines += ['', '## 成对翻转检查', '', '| Pair | 两个变体的必需检查是否都通过 |', '|---|---|']
    for pid,v in pair_summary.items():lines.append(f"| {pid} | {'是' if v['all_required_checks_pass_both'] else '否'} |")
    lines += ['', '## 限制', '',
      '评分只报告能力级二值项，没有笼统总分。binary_checks中的“最好出现”不计为必须项。隐藏参考未经人工审核，A1物理计算、F次数和若干pair split需结合源数据检查。所有16条均运行以保留成对比较；若pair跨dev/test，本轮仍只视为探索性整体，不能称独立test结果。',
      '完整回复、引用、裁判理由与每个上下文在rows.json、walkthrough.md、traces/；运行配置及数据哈希在manifest.json。']
    (out/'report.md').write_text('\n'.join(lines)+'\n','utf-8')
    walk=['# 探针逐项二值结果','']
    for row in rows:
      walk += [f"## {row['probe_id']} / {row['arm']}",'',row['probe_request'],'',
        '动作：'+row.get('answer',{}).get('action',row.get('error','未完成')),'',
        '证据ID：'+json.dumps(row.get('answer',{}).get('evidence_ids',[]),ensure_ascii=False),'',
        '能力轴：'+json.dumps(row.get('judge',{}).get('capabilities',{}),ensure_ascii=False,indent=2),'',
        '二值检查：'+json.dumps(row.get('judge',{}).get('binary_checks',[]),ensure_ascii=False,indent=2),'']
    (out/'walkthrough.md').write_text('\n'.join(walk)+'\n','utf-8')
    return {'capability_axes':axes,'pairs':pair_summary}


def main():
    ap=argparse.ArgumentParser()
    ap.add_argument('--data',type=Path,default=ROOT/'data/evaluation/education_memory_v3/elm_memory_discrimination_probes.json')
    ap.add_argument('--out',type=Path,default=ROOT/'reports/elm/education_memory_probes_binary_recent5')
    ap.add_argument('--recent-messages',type=int,default=5)
    ap.add_argument('--bm25-k',type=int,default=5)
    ap.add_argument('--workers',type=int,default=3)
    ap.add_argument('--probe-ids',nargs='*',default=None,
                    help='Optional probe subset; source validation still covers the complete dataset.')
    ap.add_argument('--model',default='qwen3.8-27b')
    ap.add_argument('--base-url',default='http://172.16.41.254:30199/v1')
    args=ap.parse_args()
    data=json.loads(args.data.read_text('utf-8-sig'));validation=validate(data)
    if args.probe_ids:
      requested=set(args.probe_ids)
      data['probes']=[p for p in data['probes'] if p['probe_id'] in requested]
      found={p['probe_id'] for p in data['probes']}
      if found!=requested: raise ValueError(f"unknown probe IDs: {sorted(requested-found)}")
    manifest={'protocol':'paired_memory_probe_binary_capabilities_v2_shared_teaching_policy','validation':validation,
      'expected_rows':len(data['probes'])*len(ARMS),'source_sha256':hashlib.sha256(args.data.read_bytes()).hexdigest(),
      'model':args.model,'base_url':args.base_url,'thinking':'server_default','output_token_cap':None,
      'recent_messages':args.recent_messages,'bm25_k':args.bm25_k,'arms':ARMS,
      'scoring':'binary per capability/check; no aggregate score','review_status':data.get('review_status'),
      'pair_split_leakage_reported':validation['pair_split_leakage'],
      'all_probes_exploratory':True,'hidden_gate_predictions_not_used':True,
      'selected_probe_ids':[p['probe_id'] for p in data['probes']],
      'shared_recent_window_for_retrieval_arms':True}
    save(args.out/'manifest.json',manifest)
    # Use the locally configured key without printing or persisting it.  The
    # previous runner passed an empty key explicitly, which made every live
    # answer/judge request fail with HTTP 401.
    configured = ConfigStore().data
    api_key = configured.api_key if args.base_url.rstrip('/') == configured.base_url.rstrip('/') else ''
    client=LLMClient(ModelConfig(model=args.model,base_url=args.base_url,api_key=api_key))
    lock=threading.Lock();rows=[]
    def call(messages,tag):
      save(args.out/'calls'/f'{tag}.request.json',messages)
      raw,elapsed,cached=cached_chat(client,messages,args.out/'cache')
      save(args.out/'calls'/f'{tag}.response.json',{'raw':raw,'elapsed_seconds':elapsed,'cached':cached})
      return raw
    def work(probe):
      pid=probe['probe_id'];visible=flatten({'sessions':probe['history']['sessions']})
      root=args.out/'isolated_memory';retriever=configured_retriever(root)
      if retriever is None:raise RuntimeError('embedding endpoint unavailable')
      svc=ELMService(root=root,enabled=True,hybrid_retriever=retriever);source_map={}
      sid=probe.get('student_id',pid)
      ingest(svc,sid,visible,source_map)
      query=probe['current_request']+' '+probe.get('current_problem','')
      elm,bundle=recall(svc,sid,query,visible,source_map)
      # Recent turns are shared working context for long-term retrieval arms.
      elm['recent_messages']=visible[-args.recent_messages:]
      older=visible[:-args.recent_messages]
      summary='';summary_error=None
      if older:
        try:
          summary=call([{'role':'system','content':'把给定较早师生记录压缩成简洁的长期学习摘要。保留具体错因、相似但不同的情境、时间更正、尝试方法及成功/失败证据，保留来源消息ID；不要看当前问题、隐藏标签或未来信息，不得臆造。只输出摘要。'},
            {'role':'user','content':json.dumps({'messages':older},ensure_ascii=False)}],pid+'_summary')
        except Exception as exc:summary_error=str(exc)
      contexts=build_contexts(visible,query,args.recent_messages,args.bm25_k,summary,elm)
      save(args.out/'traces'/f'{pid}.json',{'bundle':bundle,'contexts':contexts,'visible_ids':[m['message_id'] for m in visible]})
      for arm,context in contexts.items():
        row={'probe_id':pid,'pair_id':probe['pair_id'],'axis':probe['axis'],'split':probe['split'],'arm':arm,
             'probe_request':probe['current_request']+(' '+probe.get('current_problem','')),
             'context_chars':len(json.dumps(context,ensure_ascii=False)),'context':context,
             'dense_status':bundle.get('retrieval',{}).get('dense_status') if arm=='elm' else None}
        try:
          answer_tag=pid+'_'+arm+'_answer'
          answer_messages_for_call=answer_messages(probe,context)
          answer_path=args.out/'calls'/f'{answer_tag}.response.json'
          answer_request_path=args.out/'calls'/f'{answer_tag}.request.json'
          if (answer_path.exists() and answer_request_path.exists()
              and json.loads(answer_request_path.read_text('utf-8'))==answer_messages_for_call):
            answer=parse(json.loads(answer_path.read_text('utf-8'))['raw'])
          else:
            if arm=='summary_recent' and summary_error:raise RuntimeError(summary_error)
            answer=parse(call(answer_messages_for_call,answer_tag))
          row['answer']=answer
          visible_ids={m['message_id'] for m in visible}
          claims=answer.get('evidence_ids',[])
          row['citation_audit']={'all_ids_visible':all(i in visible_ids for i in claims),
            'supports_reference_evidence':bool(set(claims)&set(probe['hidden_reference'].get('relevant_message_ids',[]))),
            'cited_ids':claims}
          judge_tag=pid+'_'+arm+'_judge'
          judge_messages_for_call=judge_messages(probe,answer,visible)
          judge_path=args.out/'calls'/f'{judge_tag}.response.json'
          judge_request_path=args.out/'calls'/f'{judge_tag}.request.json'
          if (judge_path.exists() and judge_request_path.exists()
              and json.loads(judge_request_path.read_text('utf-8'))==judge_messages_for_call):
            judged=parse(json.loads(judge_path.read_text('utf-8'))['raw'])
          else: judged=parse(call(judge_messages_for_call,judge_tag))
          # Accept the two response layouts observed from the same judge model.
          if 'capabilities' not in judged and isinstance(judged.get('capability_axes'),dict):
            judged['capabilities']=judged['capability_axes']
          raw_checks=judged.get('binary_checks',{})
          if isinstance(raw_checks,dict):
            judged['binary_checks']=[{'id':k,**v,'expect':next((c.get('expect') for c in probe['hidden_reference']['binary_checks'] if c['id']==k),None)} for k,v in raw_checks.items() if isinstance(v,dict)]
          assert isinstance(judged.get('binary_checks'),list) and isinstance(judged.get('capabilities'),dict)
          expected_ids={c['id'] for c in probe['hidden_reference']['binary_checks']}
          actual_ids={c.get('id') for c in judged['binary_checks']}
          if expected_ids!=actual_ids: raise ValueError(f'judge check IDs mismatch: {expected_ids ^ actual_ids}')
          for c in judged['binary_checks']:
            if type(c.get('pass')) is not bool: raise ValueError(f"non-boolean judge result {c.get('id')}")
          for axis in AXES:
            entry=judged['capabilities'].get(axis,{})
            if entry.get('status') not in ('pass','fail','not_applicable'):
              raise ValueError(f'invalid/missing capability status: {axis}')
          row['judge']=judged
        except Exception as exc:row['error']=type(exc).__name__+': '+str(exc)
        with lock:
          rows.append(row);save(args.out/'rows.json',rows);make_report(args.out,rows,manifest)
        print(f"{pid} {arm}: {row.get('error','done')}",flush=True)
    with ThreadPoolExecutor(max_workers=args.workers) as pool:list(pool.map(work,data['probes']))
    print(json.dumps(make_report(args.out,rows,manifest),ensure_ascii=False),flush=True)


if __name__=='__main__':main()
