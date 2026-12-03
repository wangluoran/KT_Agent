"""答案位置均衡：生成题入库前打散选项，避免 A/B 偏置。"""
from __future__ import annotations

import random
from collections import Counter

from kt.questions.model import LETTERS, resolve_answer


def shuffle_options(item: dict, seed: str | int | None = None) -> dict:
    """按 id 确定性打散选项，答案字母随选项移动。"""
    out = dict(item)
    opts = list(item.get("options") or [])
    idx = resolve_answer(item)
    if idx is None or len(opts) < 2:
        return out
    rng = random.Random(str(seed if seed is not None else item.get("id") or item.get("text")))
    order = list(range(len(opts)))
    rng.shuffle(order)
    out["options"] = [opts[i] for i in order]
    out["answer"] = LETTERS[order.index(idx)]
    out["answer_text"] = out["options"][LETTERS.index(out["answer"])]
    return out


def balance_batch(items: list[dict]) -> list[dict]:
    """整批均衡：按 id 排序后轮转 A/B/C/D，保证位置分布接近均匀。"""
    ordered = sorted(items, key=lambda x: str(x.get("id") or x.get("text") or ""))
    out: list[dict] = []
    for pos, item in enumerate(ordered):
        opts = list(item.get("options") or [])
        idx = resolve_answer(item)
        if idx is None or len(opts) < 2:
            out.append(dict(item))
            continue
        target = pos % min(4, len(opts))
        others = [i for i in range(len(opts)) if i != idx]
        rng = random.Random(str(item.get("id") or item.get("text")))
        rng.shuffle(others)
        order = others[:target] + [idx] + others[target:]
        new = dict(item)
        new["options"] = [opts[i] for i in order]
        new["answer"] = LETTERS[target]
        new["answer_text"] = new["options"][target]
        out.append(new)
    return out


def answer_distribution(items: list[dict]) -> dict[str, int]:
    counter: Counter[str] = Counter()
    for item in items:
        idx = resolve_answer(item)
        counter[LETTERS[idx] if idx is not None else "?"] += 1
    return dict(sorted(counter.items()))
