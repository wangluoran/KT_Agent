import json
from pathlib import Path

root = Path(__file__).resolve().parents[1]
old = root / 'data/external/memory_agent_bench/qwen3_8b_nothink_all'
base = root / 'data/external/memory_agent_bench/qwen3_8b_nothink_fair'
gm = root / 'data/external/memory_agent_bench/qwen3_8b_nothink_grepmem_agent_full'
rm = root / 'data/external/memory_agent_bench/qwen3_8b_nothink_reme_agent_full50_emb'
rm_noemb = root / 'data/external/memory_agent_bench/qwen3_8b_nothink_reme_agent_full50'
subs = ['factconsolidation_sh_6k', 'factconsolidation_mh_6k', 'factconsolidation_sh_32k', 'factconsolidation_mh_32k']
o = json.loads((old / 'summary.json').read_text(encoding='utf-8'))
f = json.loads((base / 'summary.json').read_text(encoding='utf-8'))
g = json.loads((gm / 'summary.json').read_text(encoding='utf-8'))
r = json.loads((rm / 'summary.json').read_text(encoding='utf-8'))
r0 = json.loads((rm_noemb / 'summary.json').read_text(encoding='utf-8'))
comb = {s: {**o[s], **f[s], 'reme': r[s], 'reme_bm25_only': r0[s], 'grepmem_agent': g[s]} for s in subs}
(base / 'summary_combined.json').write_text(json.dumps(comb, ensure_ascii=False, indent=2), encoding='utf-8')
order = ['elm', 'bm25', 'reme', 'grepmem_agent']
labels = {'elm': 'ELM', 'bm25': 'BM25', 'reme': 'ReMe（auto_memory+多轮代理）', 'grepmem_agent': 'GrepMem（多轮代理）'}
lines = ['# MemoryAgentBench Conflict Resolution — 四系统（GrepMem 为多轮代理适配）', '',
         '| 子集 | ' + ' | '.join(labels[k] for k in order) + ' |', '|---|' + '---:|' * len(order)]
for s in subs:
    vals = [f'{comb[s][k]["qa_accuracy"]*100:.1f}%' for k in order]
    lines.append('| ' + s + ' | ' + ' | '.join(vals) + ' |')
avgs = [sum(comb[s][k]['qa_accuracy'] for s in subs) / 4 * 100 for k in order]
lines.append('| **四子集平均** | ' + ' | '.join(f'**{v:.2f}%**' for v in avgs) + ' |')
lines += ['', 'ReMe 列：ReMe 0.4.3 auto_memory（Qwen3-8B抽取daily notes，50条/块）+ 多轮search/read代理，bge-m3稠密+BM25混合检索；400/400无错误；平均search次数：' +
          ', '.join(f'{s}={r[s]["avg_search_calls"]}' for s in subs),
          '', 'GrepMem 列：`Qwen/Qwen3-8B` 基座模型上的 GrepMem 式多轮 grep 代理（非官方 RL 权重）；每查询平均 grep 次数：' +
          ', '.join(f'{s}={g[s]["avg_grep_calls"]}' for s in subs)]
text = '\n'.join(lines) + '\n'
(base / 'summary_combined.md').write_text(text, encoding='utf-8')
print(text)