# -*- coding: utf-8 -*-
"""Figure 4-4: v4 five-system scores. The GrepMem-grep entry is explicitly the
deterministic single-turn grep approximation, not the full multi-turn GrepMem agent."""
import json
from pathlib import Path
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import numpy as np

root = Path(__file__).resolve().parents[1]
src = root / 'reports/v4_memory_protocol/qwen3_8b_nothink_all/full_20cases_scores.json'
out = root / 'paper/毕业论文/六章修订稿/插图/学术图/图4-4_长教学记录五系统总分.png'
data = json.loads(src.read_text(encoding='utf-8'))['systems']
systems = [('elm_offline', 'ELM', '#2f5a8a'), ('reme_native', 'ReMe单轮', '#8fb3cf'),
           ('recent', 'Recent', '#b7c0c8'), ('bm25', 'BM25', '#d4a95c'),
           ('grepmem_grep', 'GrepMem-grep', '#c88568')]

plt.rcParams['font.sans-serif'] = ['Microsoft YaHei', 'SimHei', 'DejaVu Sans']
plt.rcParams['axes.unicode_minus'] = False
fig, ax = plt.subplots(figsize=(8.4, 4.5), dpi=220)
x = np.arange(len(systems))
means = [data[k]['overall_score'] for k, _, _ in systems]
ci = np.array([data[k]['ci95'] for k, _, _ in systems], dtype=float)
err = np.vstack([means - ci[:, 0], ci[:, 1] - means])
bars = ax.bar(x, means, yerr=err, capsize=5, width=0.58,
              color=[c for _, _, c in systems], error_kw={'elinewidth': 1.0, 'ecolor': '#333333'})
for b, v in zip(bars, means):
    ax.text(b.get_x() + b.get_width() / 2, v + 1.2, f'{v:.2f}', ha='center', va='bottom', fontsize=8.5)
ax.set_title('长教学记录 v4：五系统同模型总分与95%置信区间', fontsize=11.5)
ax.set_ylabel('连续评分 (0–100)', fontsize=10)
ax.set_xlabel('记忆系统（ReMe单轮、GrepMem-grep 为单轮/无LLM配置）', fontsize=9.5)
ax.set_xticks(x)
ax.set_xticklabels([n for _, n, _ in systems], fontsize=8.8)
ax.set_ylim(0, 50)
ax.set_yticks(range(0, 51, 10))
ax.tick_params(axis='y', labelsize=9)
ax.grid(axis='y', linestyle='--', alpha=0.35)
ax.set_axisbelow(True)
ax.spines['top'].set_visible(False)
ax.spines['right'].set_visible(False)
fig.tight_layout()
fig.savefig(out, dpi=220, facecolor='white')
print('saved', out, out.stat().st_size)