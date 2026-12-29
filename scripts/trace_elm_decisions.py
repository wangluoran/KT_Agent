"""Replay prior failed probes through production decision support and save audit HTML."""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime
import hashlib
import html
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from kt.core.config import LLMClient, ModelConfig, ConfigStore
from kt.elm.decision import teaching_context
from kt.elm.hybrid import configured_retriever
from kt.elm.service import ELMService
from scripts.eval_education_memory import cached_chat, save
from scripts.eval_education_memory_v3 import flatten, ingest, parse
from scripts.eval_memory_probes import AXES, answer_messages, judge_messages
from scripts.run_memory_probe_comparison import normalize_judge

SOURCE = ROOT / 'data/evaluation/education_memory_v3/elm_memory_discrimination_probes.json'
OLD = ROOT / 'reports/elm/education_memory_probe_longterm_comparison_20261210/traces.json'
OUT = ROOT / 'reports/elm/elm_decision_traces_20261214'


def configured_output(config):
    if config.model == 'Qwen/Qwen3-8B':
        return ROOT / 'reports/elm/elm_decision_traces_20261214_siliconflow_qwen3_8b'
    if config.model == 'Qwen/Qwen3.8-27B':
        return ROOT / 'reports/elm/elm_decision_traces_20261214_siliconflow_qwen3_8_27b'
    if config.model == 'deepSeek-V4.1-Flash-1017':
        return ROOT / 'reports/elm/elm_decision_traces_20261214_xingyun_deepseek_v4_1_flash'
    return ROOT / 'reports/elm/elm_decision_traces_20261214'


def render(rows, manifest):
    esc = lambda v: html.escape(str(v))
    def raw(title, obj):
        return '<details><summary>' + esc(title) + '</summary><pre>' + esc(json.dumps(obj, ensure_ascii=False, indent=2)) + '</pre></details>'
    revised = manifest.get('scoring_protocol') == 'evidence_first_v2'
    sections = []
    metrics = {a: {'pass': 0, 'fail': 0, 'not_applicable': 0, 'needs_review': 0, 'missing': 0} for a in AXES}
    separate = {field: {status: 0 for status in ('pass', 'fail', 'not_applicable', 'needs_review', 'missing')}
                for field in ('memory_assessment', 'action_assessment')}
    binary_metrics = {}
    for row in rows:
        judge = row.get('judge', {})
        caps = judge.get('capabilities', {})
        for axis in AXES:
            status = caps.get(axis, {}).get('status', 'missing')
            metrics[axis][status if status in metrics[axis] else 'missing'] += 1
        if revised:
            for field in separate:
                status = judge.get(field, {}).get('status', 'missing')
                separate[field][status if status in separate[field] else 'missing'] += 1
            for check in judge.get('binary_checks', []):
                slot = binary_metrics.setdefault(check['id'], {'pass': 0, 'fail': 0, 'needs_review': 0})
                slot[check.get('status') if check.get('status') in slot else 'needs_review'] += 1
        pid = row['probe_id']
        newstatus = caps.get('help_level_matches_evidence', {}).get('status', '未完成')
        oldstatus = ('新修订探针' if revised else row['previous'].get('judge', {}).get('capabilities', {}).get('help_level_matches_evidence', {}).get('status', '—'))
        body = '<section id="' + esc(pid) + '"><h2>' + esc(pid) + '：' + esc(oldstatus) + ' → ' + esc(newstatus) + '</h2>'
        body += '<p><b>当前问题：</b>' + esc(row['query']) + '</p>'
        if row.get('error'):
            body += '<p class="fail">运行异常：' + esc(row['error']) + '</p>'
        view = row.get('decision_context', {})
        body += '<h3>本轮实际状态与动作</h3><p>学习状态 ' + str(len(view.get('learning_states', []))) + ' 条；教学经验 ' + str(len(view.get('teaching_experiences', []))) + ' 条。'
        body += '向量状态：' + esc(row.get('bundle', {}).get('retrieval', {}).get('dense_status', '未运行')) + '</p>'
        if not view.get('learning_states') and not view.get('teaching_experiences'):
            body += '<p class="fail">本例原始对话未形成结构化状态或教学经验；当前动作建议是证据不足时的默认短诊断。不能据此认定记忆理解或经验学习已经有效。</p>'
        body += raw('生成回复前的教学动作建议', view.get('recommended_teaching_move'))
        if revised:
            body += '<h3>本轮回答（修订探针，无旧分数对照）</h3><p>' + esc(row.get('answer', {}).get('action', '')) + '</p>'
            body += '<p>记忆事实判定：' + esc(judge.get('memory_assessment', {}).get('status', 'missing')) + '。' + esc(judge.get('memory_assessment', {}).get('reason', '')) + '</p>'
            body += '<p>教学动作判定：' + esc(judge.get('action_assessment', {}).get('status', 'missing')) + '。' + esc(judge.get('action_assessment', {}).get('reason', '')) + '</p>'
        else:
            body += '<div class="columns"><div><h3>旧 ELM 回答</h3><p>' + esc(row['previous'].get('answer', {}).get('action', '')) + '</p></div><div><h3>本轮真实回答</h3><p>' + esc(row.get('answer', {}).get('action', '')) + '</p></div></div>'
        body += '<h3>能力级二值判定</h3><table><tr><th>能力</th><th>结果</th><th>依据</th></tr>'
        for axis, cap in caps.items():
            body += '<tr><td>' + esc(axis) + '</td><td>' + esc(cap.get('status')) + '</td><td>' + esc(cap.get('reason')) + '</td></tr>'
        body += '</table>' + raw('逐项检查与裁判问题', judge)
        body += '<h3>1. 完整原始历史（仅历史，不含未来）</h3>'
        for msg in row['full_history']:
            body += '<div class="turn"><small>' + esc(msg['message_id']) + ' · ' + esc(msg['role']) + ' · ' + esc(msg['timestamp']) + '</small><p>' + esc(msg['content']) + '</p></div>'
        body += raw('2. 所有策略共享的最近五条', row['recent_messages'])
        body += raw('3. 每条原消息写入事件账本的映射', row.get('ingestion_trace'))
        body += raw('4. 巩固后、召回前的派生状态与教学经验', row.get('derived_memory'))
        body += raw('5. 生产服务完整 bundle（调试元信息仅在此保留）', row.get('bundle'))
        body += raw('6. 精简后的教学决策上下文（实际给答题模型）', view)
        body += raw('7. 回答模型完整请求', row.get('answer_request'))
        body += raw('8. 回答原始输出与耗时', row.get('answer_call'))
        body += raw('9. 引用核查', row.get('citation_audit'))
        body += raw('10. 裁判完整请求（含参考；未给答题模型）', row.get('judge_request'))
        body += raw('11. 裁判原始输出与耗时', row.get('judge_call'))
        body += raw('之前同案例近期窗口 / 摘要 / BM25 / 旧 ELM 的已存档回答（不是本轮重跑）', row.get('archived_comparison'))
        sections.append(body + '</section>')
    nav = ' '.join('<a href="#' + esc(r['probe_id']) + '">' + esc(r['probe_id']) + '</a>' for r in rows)
    model = esc(manifest.get('model', 'unknown'))
    intro = ('六条探针按可见证据重写；当前数据未经过独立专家审查，分数仅用于开发检查。记忆判定、动作判定和各能力轴分开报告。'
             if revised else '保留共同最近五条；使用当前生产 ELM bundle 和 decision.teaching_context。隐藏标注不进入记忆与答题输入。')
    page = '''<!doctype html><html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>ELM 教学决策完整轨迹</title><style>body{margin:0;background:#f3f0e5;color:#263a32;font:15px/1.7 system-ui,"Microsoft YaHei"}header,main{max-width:1180px;margin:auto;padding:22px}header{background:#e6eadf}nav{position:sticky;top:0;background:#dfe6d9;padding:12px;z-index:2}nav a{display:inline-block;padding:4px 12px;color:#245444}section{background:#fffdf6;border:1px solid #dcdccc;border-radius:12px;padding:24px;margin:18px 0;scroll-margin-top:65px}p,pre{white-space:pre-wrap;overflow-wrap:anywhere}pre{font:12px/1.6 Consolas,monospace;background:#eeeae0;padding:14px;max-height:650px;overflow:auto}details{border-top:1px solid #ddd;padding:9px 0}summary{cursor:pointer;color:#315e4b;font-weight:600}.turn{border-left:3px solid #879c7a;padding:8px 14px;margin:8px 0;background:#f2f3e9}.turn p{margin:5px 0}small{color:#67766b}.columns{display:grid;grid-template-columns:1fr 1fr;gap:24px}.fail{background:#fae9df;color:#963e27;padding:12px}table{border-collapse:collapse;width:100%;font-size:13px}td,th{padding:9px;border-bottom:1px solid #ddd;text-align:left}@media(max-width:700px){.columns{grid-template-columns:1fr}}</style><header><h1>ELM 教学决策：完整轨迹</h1><p>''' + esc(intro) + '''</p><p>回答与裁判模型：''' + model + '''；评测是离线合成探针，不代表真实学生学习效果。裁判同模型结果需要抽查，未解决的参考冲突标记为待复核。</p>'''
    answered = sum(bool(r.get('answer')) for r in rows)
    judged = sum(bool(r.get('judge')) and not r.get('error') for r in rows)
    page += '<p>已记录轨迹 ' + str(len(rows)) + '/' + str(manifest['expected_cases']) + ' 例；产生新回答 ' + str(answered) + ' 例；完成裁判 ' + str(judged) + ' 例。</p>'
    if rows and judged < len(rows):
        page += '<p class="fail">本报告含未完成的模型调用，不能当作已完成的教学效果重测，也没有为失败请求填补旧回答或评分。</p>'
    page += raw('运行配置与源码校验', manifest) + raw('各能力分别统计（无整体分）', {'capability_axes': metrics, 'separate_assessments': separate if revised else None, 'binary_observations': binary_metrics if revised else None})
    page += '</header><nav>' + nav + '</nav><main>' + ''.join(sections) + '</main></html>'
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / 'index.html').write_text(page, 'utf8')
    save(OUT / 'metrics.json', metrics)


def main():
    global OUT, SOURCE
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument('--data', type=Path)
    parser.add_argument('--out', type=Path)
    parser.add_argument('--resume', action='store_true')
    args = parser.parse_args()
    if args.data:
        SOURCE = args.data.resolve()
    config = ConfigStore().data
    OUT = args.out.resolve() if args.out else configured_output(config)
    data = json.loads(SOURCE.read_text('utf-8-sig'))
    revised = data.get('scoring_protocol') == 'evidence_first_v2'
    if revised and not args.out:
        OUT = ROOT / 'reports/elm' / ('evidence_first_v2_' + datetime.now().strftime('%Y%m%d_%H%M%S'))
    old_rows = [] if revised else json.loads(OLD.read_text('utf8'))
    old = {r['probe_id']: r for r in old_rows}
    failed = [] if revised else [r['probe_id'] for r in old_rows if r['results']['elm_plus_recent5']['judge']['capabilities']['help_level_matches_evidence']['status'] == 'fail']
    selected_pairs = {old[p]['pair_id'] for p in failed}
    probes = data['probes'] if revised else [p for p in data['probes'] if p['pair_id'] in selected_pairs]
    if revised:
        from scripts.eval_memory_probes import validate
        validate(data)
    files = ['kt/elm/decision.py', 'kt/elm/service.py', 'kt/elm/retrieve.py', 'kt/elm/procedure.py', 'kt/tutor.py', 'kt/tutor_learning.py', 'scripts/trace_elm_decisions.py']
    manifest = {'protocol': 'production_decision_trace_shared_recent5', 'previous_failures': failed,
                'selected_probe_ids': [p['probe_id'] for p in probes], 'expected_cases': len(probes),
                'model': config.model, 'base_url': config.base_url,
                'previous_model': 'qwen3.8-27b',
                'model_changed_no_causal_before_after_comparison': True,
                'thinking': 'server_default', 'output_token_cap': None, 'recent_messages': 5,
                'source_sha256': hashlib.sha256(SOURCE.read_bytes()).hexdigest(),
                'code_sha256': {p: hashlib.sha256((ROOT / p).read_bytes()).hexdigest() for p in files},
                'created_at': datetime.now().isoformat(), 'hidden_reference_used_for_memory': False}
    manifest.update(scoring_protocol=data.get('scoring_protocol', 'legacy'),
                    changed_dataset_not_comparable_to_legacy=revised,
                    data_review=data.get('review_status'),
                    judge_model=config.model)
    save(OUT / 'manifest.json', manifest)
    client = LLMClient(ModelConfig(model=manifest['model'], base_url=manifest['base_url'], api_key=config.api_key))
    def call(msgs, tag):
        save(OUT / 'calls' / (tag + '.request.json'), msgs)
        failures = []
        for attempt in range(1, 4):
            try:
                raw, elapsed, cached = cached_chat(client, msgs, OUT / 'cache')
                record = {'raw': raw, 'elapsed_seconds': elapsed, 'cached': cached,
                          'attempt': attempt, 'prior_errors': failures}
                break
            except RuntimeError as exc:
                failures.append({'attempt': attempt, 'error': str(exc)[:240]})
                if attempt == 3:
                    raise
        save(OUT / 'calls' / (tag + '.response.json'), record)
        return record

    def run(probe):
        pid = probe['probe_id']
        history = flatten({'sessions': probe['history']['sessions']})
        older, recent = history[:-5], history[-5:]
        row = {'probe_id': pid, 'pair_id': probe['pair_id'], 'query': probe['current_request'] + ' ' + probe.get('current_problem', ''),
               'full_history': history, 'recent_messages': recent,
               'previous': {} if revised else old[pid]['results']['elm_plus_recent5'],
               'archived_comparison': {} if revised else {arm: {'answer': r['answer'], 'judge': r['judge']} for arm, r in old[pid]['results'].items()}}
        try:
            root = OUT / 'isolated_memory' / pid
            retriever = configured_retriever(root)
            if retriever is None: raise RuntimeError('Embedding configuration unavailable')
            svc = ELMService(root=root, enabled=True, hybrid_retriever=retriever)
            sid = 'trace_' + pid
            source_map = {}
            ingest(svc, sid, older, source_map)
            now = int(datetime.fromisoformat(history[-1]['timestamp']).timestamp()) + 1
            row['ingestion_trace'] = [{'event_id': e['id'], 'message_id': source_map.get(e['id']), 'seq': e['seq'],
                                      'type': e['type'], 'session': e.get('session'), 'payload': e['payload']}
                                     for e in svc.store.effective_events(sid)]
            svc.consolidate(sid, now=now)
            row['derived_memory'] = {'beliefs': svc.beliefs(sid), 'procedures': svc.teaching_procedures(sid)}
            bundle = svc.bundle(sid, {'query': row['query']}, consumer='tutor', viewer='student', now=now)
            row['bundle'] = bundle
            view = teaching_context(bundle)
            # Map production event references to original message IDs without
            # copying source metadata, ranking scores, or additional messages.
            def map_ids(value):
                if isinstance(value, dict): return {k: map_ids(v) for k, v in value.items()}
                if isinstance(value, list): return [map_ids(v) for v in value]
                return source_map.get(value, value) if isinstance(value, str) else value
            view = map_ids(view)
            row['decision_context'] = view
            context = {'teaching_decision': view, 'recent_messages': recent}
            if not revised:
                assert context['recent_messages'] == old[pid]['recent5']
            req = answer_messages(probe, context)
            row['answer_request'] = req
            record = call(req, pid + '_answer')
            row['answer_call'] = record
            answer = parse(record['raw'])
            row['answer'] = answer
            refs = set()
            def collect(value):
                if isinstance(value, dict):
                    for k, v in value.items():
                        if k in ('evidence_ids', 'source_ids'): refs.update(v)
                        else: collect(v)
                elif isinstance(value, list):
                    for v in value: collect(v)
            collect(view)
            supplied = refs | {m['message_id'] for m in recent}
            cited = set(answer.get('evidence_ids') or [])
            row['citation_audit'] = {'all_citations_supplied': cited <= supplied,
                                     'unsupported_ids': sorted(cited - supplied), 'supplied_source_ids': sorted(supplied)}
            req = judge_messages(probe, answer, history)
            row['judge_request'] = req
            record = call(req, pid + '_judge')
            row['judge_call'] = record
            row['judge'] = normalize_judge(parse(record['raw']), probe,
                answer_text=answer.get('action', ''), visible_message_ids={m['message_id'] for m in history})
            if any(row['judge'].get('capabilities', {}).get(a, {}).get('status') not in ('pass', 'fail', 'not_applicable', 'needs_review') for a in AXES):
                raise ValueError('Incomplete judge capability axes')
            expected = {c['id'] for c in probe['hidden_reference']['binary_checks']}
            checks = row['judge'].get('binary_checks', [])
            if {c.get('id') for c in checks} != expected or any(type(c.get('pass')) is not bool and not (revised and c.get('status') == 'needs_review') for c in checks):
                raise ValueError('Invalid judge binary checks')
        except Exception as exc:
            row['error'] = type(exc).__name__ + ': ' + str(exc)
        save(OUT / 'cases' / (pid + '.json'), row)
        return row
    existing = {}
    if args.resume and (OUT / 'traces.json').exists():
        existing = {r['probe_id']: r for r in json.loads((OUT / 'traces.json').read_text('utf8'))}
    is_complete = lambda r: bool(r.get('answer') and r.get('judge') and not r.get('error'))
    rows = list(existing.values())
    render(rows, manifest)
    pending = [p for p in probes if p['probe_id'] not in existing or not is_complete(existing[p['probe_id']])]
    with ThreadPoolExecutor(max_workers=2) as pool:
        for future in as_completed([pool.submit(run, p) for p in pending]):
            row = future.result()
            rows = [r for r in rows if r['probe_id'] != row['probe_id']]
            rows.append(row)
            rows.sort(key=lambda r: r['probe_id'])
            save(OUT / 'traces.json', rows)
            render(rows, manifest)
            print(row['probe_id'], row.get('error') or row.get('judge', {}).get('capabilities', {}).get('help_level_matches_evidence', {}).get('status'), flush=True)
    print('HTML=' + str(OUT / 'index.html'), flush=True)


def retry_invalid_judges():
    global OUT
    OUT = configured_output(ConfigStore().data)
    rows = json.loads((OUT / 'traces.json').read_text('utf8'))
    manifest = json.loads((OUT / 'manifest.json').read_text('utf8'))
    probes = {p['probe_id']: p for p in json.loads(SOURCE.read_text('utf-8-sig'))['probes']}
    client = LLMClient(ConfigStore().data)
    for row in rows:
        if not row.get('error') or not row.get('judge_request'):
            continue
        row.setdefault('judge_attempts', []).append({'error': row['error'], 'call': row.get('judge_call')})
        for attempt in range(1, 4):
            request = [dict(m) for m in row['judge_request']]
            request[0]['content'] += '\n严格保持合法JSON：binary_checks仅一个对象，每个BC是它的属性；不要在对象之间插入额外花括号。'
            save(OUT / 'calls' / f"{row['probe_id']}_judge_retry{attempt}.request.json", request)
            raw = client.chat(request, temperature=0, response_format={'type': 'json_object'}, timeout=300)
            record = {'raw': raw, 'cached': False}
            save(OUT / 'calls' / f"{row['probe_id']}_judge_retry{attempt}.response.json", record)
            try:
                judged = normalize_judge(parse(raw), probes[row['probe_id']],
                    answer_text=row.get('answer', {}).get('action', ''),
                    visible_message_ids={m['message_id'] for m in row.get('full_history', [])})
                assert all(judged.get('capabilities', {}).get(a, {}).get('status') in ('pass', 'fail', 'not_applicable') for a in AXES)
                assert {c['id'] for c in judged['binary_checks']} == {c['id'] for c in probes[row['probe_id']]['hidden_reference']['binary_checks']}
                assert all(type(c['pass']) is bool for c in judged['binary_checks'])
                row.update(judge=judged, judge_request=request, judge_call=record)
                row.pop('error', None)
                break
            except Exception as exc:
                row['error'] = str(exc)
                row['judge_attempts'].append({'error': str(exc), 'call': record})
        save(OUT / 'cases' / (row['probe_id'] + '.json'), row)
        save(OUT / 'traces.json', rows)
        render(rows, manifest)
        print(row['probe_id'], row.get('error') or row['judge']['capabilities']['help_level_matches_evidence']['status'], flush=True)


if __name__ == '__main__':
    if '--retry-invalid-judges' in sys.argv:
        retry_invalid_judges()
    else:
        main()
