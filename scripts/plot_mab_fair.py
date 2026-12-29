# -*- coding: utf-8 -*-
"""Regenerate Figure 4-5 with the revised fair baselines (ReMe / GrepMem)."""
import json
from pathlib import Path
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import numpy as np

root = Path(__file__).resolve().parents[1]
summary = root / 'data/external/memory_agent_bench/qwen3_8b_nothink_fair/summary_combined.json'
out = root / 'paper/毕业论文/六章修订稿/插图/学术图/图4-5_冲突消解评测.png'
data = json.loads(summary.read_text(encoding='utf-8'))
subsets = ['factconsolidation_sh_6k', 'factconsolidation_mh_6k', 'factconsolidation_sh_32k', 'factconsolidation_mh_32k']
labels = ['单跳6k', '多跳6k', '单跳32k', '多跳32k']
systems = [('elm', 'ELM', '#2f5a8a'), ('bm25', 'BM25', '#d4a95c'), ('reme', 'ReMe', '#8fb3cf'), ('grepmem_agent', 'GrepMem', '#c88568')]

plt.rcParams['font.sans-serif'] = ['Microsoft YaHei', 'SimHei', 'DejaVu Sans']
plt.rcParams['axes.unicode_minus'] = False
fig, ax = plt.subplots(figsize=(8.4, 4.5), dpi=220)
x = np.arange(len(labels))
w = 0.2
for i, (key, name, color) in enumerate(systems):
    vals = [data[s][key]['qa_accuracy'] * 100 for s in subsets]
    bars = ax.bar(x + (i - 1.5) * w, vals, width=w, color=color, label=name)
    for b, v in zip(bars, vals):
        ax.text(b.get_x() + b.get_width() / 2, v + 1.0, f'{v:.0f}', ha='center', va='bottom', fontsize=8.5)
ax.set_title('MemoryAgentBench 冲突消解：四系统同模型准确率', fontsize=12)
ax.set_ylabel('准确率 (%)', fontsize=10)
ax.set_xlabel('Conflict Resolution 子集', fontsize=10)
ax.set_xticks(x)
ax.set_xticklabels(labels, fontsize=9.5)
ax.set_ylim(0, 100)
ax.set_yticks(range(0, 101, 20))
ax.tick_params(axis='y', labelsize=8.5)
ax.grid(axis='y', linestyle='--', alpha=0.35)
ax.set_axisbelow(True)
ax.spines['top'].set_visible(False)
ax.spines['right'].set_visible(False)
ax.legend(loc='upper right', ncol=4, frameon=False, fontsize=8.5, bbox_to_anchor=(1.0, 1.02))
fig.tight_layout()
fig.savefig(out, dpi=220, facecolor='white')
print('saved', out, out.stat().st_size)