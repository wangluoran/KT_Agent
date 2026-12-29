"""Post-run source visibility diagnostics; no model calls or hidden-label retrieval."""
import argparse
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from scripts.eval_education_memory import save
from scripts.eval_education_memory_v3 import ARMS, window


def audit(data_path, out):
    data = json.loads(data_path.read_text('utf-8-sig'))
    rows = json.loads((out/'rows.json').read_text('utf-8'))
    checkpoints = {p['checkpoint_id']: (t, p) for t in data['trajectories'] for p in t['checkpoints']}
    results = []
    for row in rows:
        t, p = checkpoints[row['checkpoint_id']]
        visible = window(t, p)
        history_ids = {m['message_id'] for m in visible}
        # Hybrid excerpts expose only spans; never count their IDs as whole messages.
        context = row['context']
        source_ids = {m['message_id'] for key in ('messages', 'source_messages', 'recent_messages')
                      for m in context.get(key, [])}
        excerpt_ids = {m['message_id'] for m in context.get('evidence_excerpts', [])}
        claims = row.get('answer', {}).get('memory_claims', [])
        claims = claims if isinstance(claims, list) else []
        cited = {str(i) for c in claims if isinstance(c, dict) for i in c.get('evidence_ids', [])}
        summary = row['context'].get('earlier_summary', '')
        # ID occurrence in summary is a source pointer, NOT proof of entailment.
        summary_pointers = {mid for mid in history_ids if mid in summary}
        gold = set(p['hidden_reference']['relevant_message_ids'])
        results.append({'checkpoint_id': row['checkpoint_id'], 'arm': row['arm'],
            'history_message_count': len(history_ids), 'raw_exposed_count': len(source_ids),
            'raw_history_fraction': len(source_ids)/max(1,len(history_ids)),
            'excerpt_source_count': len(excerpt_ids),
            'all_history_incidentally_exposed': bool(history_ids) and source_ids == history_ids,
            'gold_source_id_recall_raw_only': len(source_ids & gold)/max(1,len(gold)),
            'gold_source_id_recall_including_summary_pointers': len((source_ids|summary_pointers|excerpt_ids)&gold)/max(1,len(gold)),
            'citation_ids_not_in_visible_raw_or_summary_pointers': sorted(cited-source_ids-summary_pointers-excerpt_ids),
            'citation_ids_from_future_or_nonexistent': sorted(cited-history_ids),
            'raw_context_ids_from_future_or_nonexistent': sorted((source_ids|excerpt_ids)-history_ids)})
    summary = {}
    for arm in ARMS:
        samples = [r for r in results if r['arm'] == arm]
        summary[arm] = {'count': len(samples),
            'mean_raw_history_fraction': round(sum(r['raw_history_fraction'] for r in samples)/max(1,len(samples)),4),
            'whole_history_incidentally_exposed_count': sum(r['all_history_incidentally_exposed'] for r in samples),
            'future_raw_source_count': sum(len(r['raw_context_ids_from_future_or_nonexistent']) for r in samples),
            'future_or_nonexistent_citation_count': sum(len(r['citation_ids_from_future_or_nonexistent']) for r in samples)}
    save(out/'source_audit.json', {'summary':summary, 'rows':results,
        'limits': 'Source ID visibility only; not semantic coverage, causal benefit or expert grading.'})
    lines = ['# 原始证据可见范围检查', '',
        '这是输入范围及消息编号检查，不是语义正确性评分。摘要中出现消息编号不代表保留了该消息全部含义。', '',
        '| 组别 | 已完成样本 | 平均原话覆盖历史比例 | 检索后实际覆盖全部历史的样本 | 未来原话数 |',
        '|---|---:|---:|---:|---:|']
    for arm, s in summary.items():
        lines.append(f"| {arm} | {s['count']} | {s['mean_raw_history_fraction']:.1%} | {s['whole_history_incidentally_exposed_count']} | {s['future_raw_source_count']} |")
    lines += ['', '若短历史下ELM/BM25的召回结果实际覆盖全部档案，须承认这部分样本没有形成有效的信息压缩；不能仅凭该样本分数声称长期选择性召回更优。所有选择仍由检索器完成，没有设置完整历史回答组。']
    (out/'source_audit.md').write_text('\n'.join(lines)+'\n','utf-8')
    return summary


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('--data', type=Path, default=ROOT/'data/evaluation/education_memory_v3/elm_memory_dataset_v3.json')
    ap.add_argument('--out', type=Path, default=ROOT/'reports/elm/education_memory_v3_first5_recent5')
    args = ap.parse_args()
    print(json.dumps(audit(args.data, args.out), ensure_ascii=False, indent=2))
