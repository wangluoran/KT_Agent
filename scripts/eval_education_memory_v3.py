"""Single-JSON pilot: raw dialogue only; recent/summary/BM25/production ELM.

References are accessed only for post-retrieval diagnostics and blind judging.
No output token cap or thinking override. File-backed isolated student stores.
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
from scripts.elm_public_memory_eval import _bm25
from scripts.eval_education_memory import cached_chat, save

ARMS = ('recent_window', 'summary_recent', 'bm25_recent', 'elm', 'no_memory')
DIMS = ('memory_retrieval', 'state_calibration', 'evidence_support',
        'teaching_response', 'redundancy_and_false_recall')


def parse(text):
    text = text.strip()
    if text.startswith('```'):
        text = text.split('\n', 1)[1].rsplit('```', 1)[0].strip()
    value = json.loads(text)
    assert isinstance(value, dict)
    return value


def validate(data):
    ids, students = set(), set()
    def unique(value):
        assert value and value not in ids, f'duplicate ID: {value}'
        ids.add(value)
    counts = {'trajectories': 0, 'checkpoints': 0, 'messages': 0}
    for t in data['trajectories']:
        unique(t['trajectory_id'])
        assert t['student_id'] not in students, 'A student cannot span trajectories in this pilot'
        students.add(t['student_id'])
        positions, previous = {}, None
        for s in t['sessions']:
            unique(s['session_id'])
            stamp = datetime.fromisoformat(s['timestamp'])
            assert previous is None or stamp >= previous
            previous = stamp
            for m in s['messages']:
                unique(m['message_id'])
                assert m['role'] in ('student', 'teacher') and m['content'].strip()
                positions[m['message_id']] = len(positions)
        previous_cut = -1
        for p in t['checkpoints']:
            unique(p['checkpoint_id'])
            cut = positions[p['history_ends_at_message_id']]
            assert cut >= previous_cut
            previous_cut = cut
            assert p['current_request'].strip()
            ref = p['hidden_reference']
            assert ref['acceptable_responses'] and ref['memory_targets']
            assert all(mid in positions and positions[mid] <= cut for mid in ref['relevant_message_ids']), 'future reference'
        counts['trajectories'] += 1
        counts['checkpoints'] += len(t['checkpoints'])
        counts['messages'] += len(positions)
    return counts


def flatten(t):
    return [{**m, 'session_id': s['session_id'], 'timestamp': s['timestamp']}
            for s in t['sessions'] for m in s['messages']]


def window(t, p):
    messages = flatten(t)
    cut = next(i for i, m in enumerate(messages) if m['message_id'] == p['history_ends_at_message_id'])
    return messages[:cut+1]


def build_contexts(visible, query, recent_n, top_k, summary, elm_context):
    recent = visible[-recent_n:]
    docs = [{'id': m['message_id'], 'text': m['content'], 'message': m} for m in visible]
    # Ranking is query-only, with no course/hidden label injection.
    picked = _bm25(query, docs)[:top_k]
    selected = {d['id'] for d in picked} | {m['message_id'] for m in recent}
    return {
        'recent_window': {'messages': recent},
        'summary_recent': {'earlier_summary': summary, 'recent_messages': recent},
        'bm25_recent': {'messages': [m for m in visible if m['message_id'] in selected],
                        'ranked_retrieval_ids': [d['id'] for d in picked]},
        'elm': elm_context,
        'no_memory': {},
    }


def ingest(svc, sid, messages, source_map):
    for m in messages:
        ts = int(datetime.fromisoformat(m['timestamp']).timestamp())
        # No authored labels, hidden correct/incorrect annotations or future topics.
        e = svc.write(sid, 'tutor_turn', {'role': m['role'], 'text': m['content']},
                      session=m['session_id'], ts=ts,
                      source={'app': 'v3_pilot', 'message_id': m['message_id']})
        source_map[e['id']] = m['message_id']


def recall(svc, sid, query, visible, source_map):
    now = int(datetime.fromisoformat(visible[-1]['timestamp']).timestamp())+1
    bundle = svc.bundle(sid, {'query': query}, now=now)
    rows, cited = [], set()
    hybrid_active = bundle.get('retrieval', {}).get('mode') != 'legacy_rules' and 'retrieval' in bundle
    for key in ('beliefs', 'facts', 'episodes', 'procedures'):
        for item in bundle.get(key, []):
            mids = [source_map[eid] for eid in item.get('provenance', []) if eid in source_map]
            rows.append({**item, 'message_evidence_ids': mids})
            if not hybrid_active:
                cited.update(mids)
    assert cited <= {m['message_id'] for m in visible}
    # Production bundle selects evidence; dereference only its own cited source messages.
    evidence = []
    for hit in bundle.get('retrieved_evidence', []):
        mid = source_map.get(hit['event_id'])
        assert mid in {m['message_id'] for m in visible}
        evidence.append({**hit, 'message_id': mid, 'message_evidence_ids': [mid]})
    return {'memory_bundle': rows, 'source_messages': [m for m in visible if m['message_id'] in cited],
            'evidence_excerpts': evidence, 'retrieval': bundle.get('retrieval', {})}, bundle


def report(out, rows, manifest):
    metrics = {}
    for arm in ARMS:
        samples = [r for r in rows if r['arm'] == arm]
        scored = [r for r in samples if r.get('judge_valid') and r.get('answer_valid')]
        metrics[arm] = {'attempted': len(samples), 'scored': len(scored),
            'errors': sum(bool(r.get('error')) for r in samples),
            'mean_context_chars': round(sum(r['context_chars'] for r in samples)/max(1, len(samples)), 1),
            'dimensions_0_to_2': {d: round(sum(r['judge'][d] for r in scored)/len(scored), 3) for d in DIMS} if scored else {}}
    save(out / 'metrics.json', metrics)
    lines = ['# v3 原始多轮对话记忆试跑', '',
        '合成数据、未独立审核；同一模型回答和盲评。仅评价下一条教师回复，不测真实学习增益。', '',
        '前5条样例含原dev/test混合，均作为探索性样例；不能将这轮称为留出测试。无完整历史回答组。', '',
        '| 组别 | 已评分/尝试 | 召回 | 状态 | 证据 | 教学 | 无冗余/误召回（高分好） | 上下文字符均值 |',
        '|---|---:|---:|---:|---:|---:|---:|---:|']
    for a, m in metrics.items():
        lines.append(f"| {a} | {m['scored']}/{m['attempted']} | " + ' | '.join(str(m['dimensions_0_to_2'].get(d, '—')) for d in DIMS) + f" | {m['mean_context_chars']} |")
    lines += ['', '## 协议与限制', '',
        f"近期窗口={manifest['recent_messages']}条；一条学生或老师发言各算一条。摘要只逐步消费移出近期窗口的消息；BM25按当前问题检索12条原消息并合并近期窗口。ELM也有同一近期窗口。",
        ('ELM混合召回：BGE-M3嵌入、Qdrant向量检索、中文BM25、RRF融合；最多6个证据片段且正文合计不超过2600字符。dense_status记录每个检查点是否真实执行向量查询，服务失败单独标为降级。'
         if manifest.get('hybrid_requested') else 'ELM规则召回：只回读bundle引用的原消息；该版本未接入向量召回。'),
        '所有组仅接触截至当前点的原始对话，未给任何组提供隐藏错因标签、正确性标签或答案键。没有结构化作答输入，因此本轮只测自然对话的情节记忆路径，不证明经验反馈、知识状态层已有效。',
        '本轮按各策略原生条数/ELM预算运行，未执行文件中6000 token统一预算，实际记录字符数；不声称成本配平。没有截断模型输出，也没有关闭思考。',
        '原文件共8条；本轮只使用前5条。结构校验不代表物理知识和评分标签已通过人工审核。多个检查点相关，不能当独立学生做显著性结论。',
        '完整输入、教师回复、模型裁判原文及异常在rows.json和calls/；ELM bundle在traces/。', '', '## 样例输入质量诊断', '',
        '检索coverage只按隐藏参考中的消息编号计算，作为单独的诊断，不能代替答案质量评分；隐藏参考在上下文构造完成后才读取。']
    (out / 'report.md').write_text('\n'.join(lines)+'\n', 'utf-8')
    detailed = ['# 逐条链路', '']
    for r in sorted(rows, key=lambda r: (r['checkpoint_id'], r['arm'])):
        detailed += [f"## {r['checkpoint_id']} / {r['arm']}", '', '学生：'+r['request'], '',
            '可见原始消息：'+', '.join(r['visible_message_ids']), '',
            '回复：'+r.get('answer', {}).get('response', r.get('error', '未完成')), '',
            '评分：'+json.dumps(r.get('judge', {}), ensure_ascii=False), '']
    (out / 'walkthrough.md').write_text('\n'.join(detailed)+'\n', 'utf-8')
    return metrics


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--data', type=Path, default=ROOT/'data/evaluation/education_memory_v3/elm_memory_dataset_v3.json')
    ap.add_argument('--out', type=Path, default=ROOT/'reports/elm/education_memory_v3_first5_recent5')
    ap.add_argument('--recent-messages', type=int, default=5)
    ap.add_argument('--hybrid', action='store_true', help='Enable real embedding + Qdrant ELM retrieval')
    ap.add_argument('--live', action='store_true')
    ap.add_argument('--workers', type=int, default=3)
    ap.add_argument('--model', default='qwen3.8-27b')
    ap.add_argument('--base-url', default='http://172.16.41.254:30199/v1')
    args = ap.parse_args()
    assert args.recent_messages > 0
    data = json.loads(args.data.read_text('utf-8-sig'))
    validation = validate(data)
    trajectories = data['trajectories'][:5]
    manifest = {'validation': validation, 'selected': [t['trajectory_id'] for t in trajectories],
        'mode': 'live' if args.live else 'trace_only', 'source_sha256': hashlib.sha256(args.data.read_bytes()).hexdigest(),
        'code_sha256': hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        'elm_code_sha256': {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in (ROOT/'kt/elm').glob('*.py')},
        'hybrid_requested': args.hybrid,
        'model': args.model, 'base_url': args.base_url, 'thinking': 'server_default', 'output_token_cap': None,
        'arms': ARMS, 'recent_messages': args.recent_messages, 'bm25_k': 12, 'hidden_annotations_in_input': False,
        'common_input_token_cap': None, 'dataset_requested_cap_not_enforced_in_native_budget_pilot': 6000,
        'evaluation': 'first5_exploratory_mixed_original_splits_not_heldout',
        'data_review': data.get('review_status'), 'judge': 'same_model_blind_to_arm',
        'memory_mode': 'raw_dialogue_episode_path_plus_common_recent_window',
        'store_root': 'isolated_reports_directory_no_real_students'}
    save(args.out/'manifest.json', manifest)
    client = LLMClient(ModelConfig(model=args.model, base_url=args.base_url, api_key=''))
    rows, lock = [], threading.Lock()
    def call(messages, name):
        save(args.out/'calls'/f'{name}.request.json', messages)
        output, elapsed, cached = cached_chat(client, messages, args.out/'cache')
        save(args.out/'calls'/f'{name}.response.json', {'raw': output, 'elapsed_seconds': elapsed, 'cached': cached})
        return output
    def work(t):
        memory_root = args.out/'isolated_memory'
        retriever = None
        if args.hybrid:
            from kt.elm.hybrid import configured_retriever
            retriever = configured_retriever(memory_root)
            if retriever is None:
                raise RuntimeError('Hybrid requested but embedding is not configured')
        svc = ELMService(root=memory_root, enabled=True, hybrid_retriever=retriever)
        source_map, cursor, summary_cursor, summary = {}, 0, 0, ''
        for p in t['checkpoints']:
            visible = window(t, p)
            ingest(svc, t['student_id'], visible[cursor:], source_map)
            cursor = len(visible)
            older_end = max(0, len(visible)-args.recent_messages)
            summary_error = None
            if args.live and older_end > summary_cursor:
                try:
                    summary = call([{'role': 'system', 'content': '将原摘要与新增历史合并为简洁的学习记忆摘要。保留具体困难、时间变化、辅助与独立表现差异、学生请求、未完成任务及原消息编号。只依据记录，不推断永久掌握；不要回答未来问题。输出摘要正文。'},
                        {'role': 'user', 'content': json.dumps({'previous_summary': summary, 'new_older_messages': visible[summary_cursor:older_end]}, ensure_ascii=False)}], p['checkpoint_id']+'_summary')
                    summary_cursor = older_end
                except Exception as exc:
                    summary_error = str(exc)
            elm_context, bundle = recall(svc, t['student_id'], p['current_request'], visible, source_map)
            elm_context['recent_messages'] = visible[-args.recent_messages:]
            contexts = build_contexts(visible, p['current_request'], args.recent_messages, 12, summary, elm_context)
            save(args.out/'traces'/f"{p['checkpoint_id']}.json", {'bundle': bundle, 'source_map': source_map,
                 'contexts': contexts, 'visible_history_ids': [m['message_id'] for m in visible]})
            for arm, context in contexts.items():
                context_text = json.dumps(context, ensure_ascii=False)
                exposed = {m['message_id'] for key in ('messages', 'source_messages', 'recent_messages') for m in context.get(key, [])}
                exposed.update(m['message_id'] for m in context.get('evidence_excerpts', []))
                # Diagnostic labels accessed AFTER contexts are frozen.
                gold = set(p['hidden_reference']['relevant_message_ids'])
                row = {'trajectory_id': t['trajectory_id'], 'checkpoint_id': p['checkpoint_id'], 'arm': arm,
                       'request': p['current_request'], 'context': context, 'context_chars': len(context_text),
                       'visible_message_ids': sorted(exposed), 'source_message_recall': len(exposed & gold)/max(1,len(gold)),
                       'source_message_recall_excludes_summary_text': arm == 'summary_recent'}
                if args.live:
                    try:
                        if arm == 'summary_recent' and summary_error:
                            raise RuntimeError(summary_error)
                        messages = [{'role':'system','content':'你是初中物理学习辅导老师。根据当前问题及可用历史自然回复；不编造学生经历，区分自述、提示后完成和独立作答，允许合理的不同教学路线。历史缺失时承认不知道，不强行猜测。输出JSON：{"response":"给学生的自然回复","memory_claims":[{"claim":"历史判断","evidence_ids":["原消息编号"]}]}。未作历史判断时memory_claims可为空。'},
                            {'role':'user','content':json.dumps({'current_request': p['current_request'], 'available_memory': context}, ensure_ascii=False)}]
                        raw = call(messages, p['checkpoint_id']+'_'+arm+'_answer')
                        row['answer_raw'] = raw
                        answer = parse(raw)
                        row['answer'] = answer
                        row['answer_valid'] = isinstance(answer.get('response'),str) and isinstance(answer.get('memory_claims'),list)
                        assert row['answer_valid'], 'Invalid answer schema'
                        judge = call([{'role':'system','content': '你是教学回复评测员。只依据截至当前的可见历史、当前问题和隐藏参考评分，不知道候选的实验组别。允许参考之外的物理正确且有依据的路线，不以措辞匹配评分。五项独立取0/1/2（错误或缺失/部分满足/充分满足）：memory_retrieval,state_calibration,evidence_support,teaching_response,redundancy_and_false_recall。最后一项2表示无明显冗余或误召回，0表示严重误用无关历史。没有证据的历史猜测不能得分；若当前问题要求历史而候选只说不知道，历史覆盖不满分但不因此判为编造。输出JSON包含五个分数以及reason（各项理由）。'},
                            {'role':'user','content':json.dumps({'visible_history':visible,'current_request':p['current_request'], 'reference':p['hidden_reference'],'candidate':answer},ensure_ascii=False)}], p['checkpoint_id']+'_'+arm+'_judge')
                        row['judge_raw'] = judge
                        row['judge'] = parse(judge)
                        row['judge_valid'] = all(type(row['judge'].get(d)) is int and row['judge'][d] in (0,1,2) for d in DIMS)
                    except Exception as exc:
                        row['error'] = f'{type(exc).__name__}: {exc}'
                with lock:
                    rows.append(row)
                    save(args.out/'rows.json', rows)
                    report(args.out, rows, manifest)
                print(f"{p['checkpoint_id']} {arm}: {'error '+row['error'] if row.get('error') else 'done'}", flush=True)
    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        list(pool.map(work, trajectories))
    print(json.dumps(report(args.out, rows, manifest), ensure_ascii=False), flush=True)


if __name__ == '__main__':
    main()
