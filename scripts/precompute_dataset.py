"""一次性迁移脚本：从训练交互日志 events.npz 抽取「题目侧」预计算产物。

背景：应用运行时不应再依赖学生的训练交互日志（events.npz）。模型推理真正需要的
题目侧信息只有两样，可离线预计算成小文件：

  - global_stats.npy    (num_items, 3) 每题的 [平均正确率, log尝试/10, avg_log_time/16]
                        训练/推理都用它做题目塔的全局统计特征。
  - dataset_meta.json   {num_items, num_users, max_timestamp, min_timestamp,
                         interactions_file, source, positive_rate}

产出后，data/events.npz 与 data/mappings.json 的学生部分都不再是运行必需；
学生历史完全由 Memory 增量累积，冷启动为空。

用法：
    python scripts/precompute_dataset.py            # 写 data/global_stats.npy + data/dataset_meta.json
    python scripts/precompute_dataset.py --force    # 覆盖已存在产物
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import numpy as np

PROJECT = Path(__file__).resolve().parent.parent
DATA = PROJECT / "data"
EVENTS = DATA / "events.npz"
OUT_STATS = DATA / "global_stats.npy"
OUT_META = DATA / "dataset_meta.json"


def _global_stats(item: np.ndarray, label: np.ndarray, timestamp: np.ndarray, n_items: int) -> np.ndarray:
    """按题目聚合全局统计（与 src/dysemkt/dataset.compute_global_stats 口径一致）。

    返回 (n_items, 3) float32：[avg_correct, log(1+count)/10, log(1+span)/16]。
    时间跨度用该题首次/末次作答时间之差作为"耗时"代理。
    """
    correct = np.zeros(n_items, dtype=np.float64)
    counts = np.zeros(n_items, dtype=np.float64)
    time_sum = np.zeros(n_items, dtype=np.float64)
    np.add.at(correct, item, label.astype(np.float64))
    np.add.at(counts, item, 1.0)

    order = np.argsort(timestamp, kind="stable")
    ts_sorted = timestamp[order]
    it_sorted = item[order]
    first = {}
    last = {}
    for j in range(len(it_sorted)):
        k = int(it_sorted[j])
        first.setdefault(k, int(ts_sorted[j]))
        last[k] = int(ts_sorted[j])
    for k in range(n_items):
        if counts[k] > 1:
            time_sum[k] = last.get(k, 0) - first.get(k, 0)

    avg_correct = np.divide(correct, counts, where=counts > 0, out=np.full(n_items, 0.5))
    log_attempts = np.log1p(counts) / 10.0
    avg_log_time = np.log1p(np.divide(time_sum, counts, where=counts > 0, out=np.zeros(n_items))) / 16.0
    return np.stack([avg_correct, log_attempts, avg_log_time], axis=-1).astype(np.float32)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--force", action="store_true", help="覆盖已存在产物")
    args = ap.parse_args()

    if not EVENTS.exists():
        print(f"[precompute] 未找到 {EVENTS}，无需预计算（运行时会直接使用现有产物）。")
        return 0
    if OUT_STATS.exists() and OUT_META.exists() and not args.force:
        print(f"[precompute] 产物已存在（{OUT_STATS.name} / {OUT_META.name}），跳过；如需重建加 --force。")
        return 0

    with np.load(EVENTS) as v:
        user = v["user"]
        item = v["item"]
        timestamp = v["timestamp"].astype(np.int64)
        label = v["label"].astype(np.float64)

    stats = _global_stats(item, label, timestamp, int(item.max()) + 1)
    np.save(OUT_STATS, stats)

    meta = {
        "format_version": 1,
        "source": "precomputed-from-events",
        "num_items": int(stats.shape[0]),
        "num_users": int(len(np.unique(user))),
        "min_timestamp": int(timestamp.min()),
        "max_timestamp": int(timestamp.max()),
        "num_events": int(len(item)),
        "positive_rate": round(float(label.mean()), 6),
        "note": "运行时只需 global_stats.npy；学生历史由 Memory 增量累积，冷启动为空。",
    }
    OUT_META.write_text(json.dumps(meta, ensure_ascii=False, indent=2), "utf-8")

    print(f"[precompute] 已写出 {OUT_STATS.name} {stats.shape} + {OUT_META.name}")
    print(f"[precompute] 题目数={meta['num_items']} 原事件数={meta['num_events']} 用户数={meta['num_users']}")
    print("[precompute] 之后运行时可安全移除 data/events.npz（仅 benchmark 外部评测才需要）。")
    return 0


if __name__ == "__main__":
    sys.exit(main())
