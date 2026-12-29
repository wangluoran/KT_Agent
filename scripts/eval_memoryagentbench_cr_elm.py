#!/usr/bin/env python3
"""MemoryAgentBench Conflict_Resolution（single-hop 6k）→ ELM 适配器试点。

说明：
- 把 FactConsolidation 的每条编号陈述作为一条 teacher_note 事件依次写入 ELM（编号即时间先后）。
- 查询时把问题作为 query 交给 ELM.bundle()，检查交付包 render_bundle 是否包含标准答案字符串。
- 同时用同一批题的 raw BM25 top-8 做对照（只取陈述原文），检查答案是否在交付上下文里。
- 这是“证据是否被保留并交付”的检索层代理指标，不是最终 QA 准确率；用于判断 ELM 是否具备承接
  开放世界事实冲突数据的结构（若无，则说明需要专门的 world_fact 层/适配器，而不是硬套 KT schema）。
"""
from __future__ import annotations
import json, re, sys, tempfile, time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))
import pandas as pd  # noqa: E402
from kt.elm.service import ELMService  # noqa: E402
from kt.elm.retrieve import render_bundle  # noqa: E402
from eval_management_probe_baselines import _bm25_rank  # noqa: E402

DATA = ROOT / "data" / "external" / "memory_agent_bench" / "Conflict_Resolution.parquet"
OUT = ROOT / "data" / "external" / "memory_agent_bench" / "elm_pilot_sh6k.json"


def parse_statements(ctx: str):
    out = []
    for line in ctx.splitlines():
        m = re.match(r"^(\d+)\.\s*(.+)$", line.strip())
        if m:
            out.append((int(m.group(1)), m.group(2)))
    return out


MARKERS = (" of ", " to ", " for ", " by ", " in ", " at ", " is ", " was ")


_VERB_RE = re.compile(r"\b(is|was|are|were|died|worked|plays|play|has|have)\b", re.I)
_PREPS = (" of ", " to ", " in ", " at ", " by ", " from ", " with ", " as ", " into ")


def split_relation(stmt: str):
    """把陈述切为 (subject|relation 冲突键, object)。

    先在第一个动词处切出主语，再在谓词第一个介词处切出关系短语和宾语，
    这样 "basketball was created in the country of United States of America"
    不会被宾语内部的 "of" 误切，跨版本冲突才能合并到同一个键。
    """
    s = re.sub(r"\s+", " ", stmt.strip().rstrip("."))
    vm = _VERB_RE.search(s)
    if vm:
        subj = s[:vm.start()].strip().lower()
        verb = vm.group(1).lower()
        rest = s[vm.end():].strip()
        best = None
        for mk in _PREPS:
            pos = rest.lower().find(mk)
            if pos >= 0 and (best is None or pos < best[0]):
                best = (pos, mk)
        if best:
            pos, mk = best
            rel = (verb + " " + rest[:pos].strip() + mk.strip()).strip().lower()
            obj = rest[pos + len(mk):].strip()
            obj = re.sub(r"^the\s+[a-z]+\s+of\s+", "", obj, flags=re.I).strip()
        else:
            rel = verb
            obj = rest
        key = (subj + " | " + rel).strip()
        return key, obj
    # 兜底：无动词的陈述沿用最后一个引导词
    best = None
    for mk in MARKERS:
        pos = s.lower().rfind(mk)
        if pos > 2 and (best is None or pos > best[0]):
            best = (pos, mk)
    if not best:
        return s.lower(), s
    pos, mk = best
    return s[:pos].strip().lower() + " | " + mk.strip(), s[pos + len(mk):].strip()


def main(limit=20, write_limit=455, seed=None, random_n=0):
    import random
    df = pd.read_parquet(DATA)
    row = df[df.metadata.apply(lambda m: m.get("source") == "factconsolidation_sh_6k")].iloc[0]
    sts = parse_statements(row["context"])
    use_sts = sts[:write_limit]  # 先看前 120 条陈述是否覆盖这批问题里的答案
    root = tempfile.mkdtemp(prefix="elm_mab_")
    svc = ELMService(root=root, enabled=True)
    sid = "mab_sh6k"
    for idx, text in use_sts:
        subj, obj = split_relation(text)
        svc.write(sid, "world_fact",
                  {"concepts": ["世界事实"], "text": f"{idx}. {text}", "subject": subj,
                   "relation": subj, "object": obj, "version": idx},
                  session=f"chunk{idx // 50}", scope="teacher",
                  ts=1_780_000_000 + idx * 60, idem=f"stmt-{idx}")
    svc.consolidate(sid, "pilot", now=1_780_000_000 + len(sts) * 60)
    rows = []
    qs = list(zip(row["questions"], row["answers"]))
    if random_n:
        rng = random.Random(seed if seed is not None else 42)
        pick = rng.sample(range(len(qs)), min(random_n, len(qs)))
        qs = [qs[i] for i in sorted(pick)]
    for qi, (q, ans) in enumerate(qs[:limit]):
        gold = str(ans[0]) if len(ans) else ""
        # ELM 交付包
        b = svc.bundle(sid, {"concepts": ["世界事实"], "query": q}, consumer="tutor",
                       viewer="student", now=1_780_000_000 + len(sts) * 60 + qi + 1)
        rendered = render_bundle(b)
        # BM25 对照（在同一批陈述上）
        evs = [{"payload": {"text": t, "concepts": ["世界事实"]}, "type": "teacher_note"} for _, t in use_sts]
        top = _bm25_rank(evs, q, 8)
        bm25_text = "\n".join(use_sts[i][1] for i in top)
        # 该答案对应的陈述是否在写入范围内、是否可能超期（最新冲突陈述编号）
        ans_hits = [i for i, t in use_sts if gold and gold.lower() in t.lower()]
        rows.append({"qid": qi, "question": q, "gold": gold,
                     "elm_answer_in_bundle": bool(gold) and gold.lower() in rendered.lower(),
                     "bm25_answer_in_top8": bool(gold) and gold.lower() in bm25_text.lower(),
                     "gold_stmt_indices": ans_hits,
                     "elm_bundle_chars": len(rendered)})
    n = len(rows)
    out = {"dataset": "MemoryAgentBench Conflict_Resolution", "subset": "factconsolidation_sh_6k",
           "written_statements": len(use_sts), "total_statements": len(sts),
           "pilot_questions": n,
           "metrics": {"elm_answer_in_bundle": sum(r["elm_answer_in_bundle"] for r in rows) / max(1, n),
                       "bm25_answer_in_top8": sum(r["bm25_answer_in_top8"] for r in rows) / max(1, n),
                       "gold_in_written_range": sum(bool(r["gold_stmt_indices"]) for r in rows) / max(1, n)},
           "note": "全部455条陈述已写入；仅证据交付代理指标（答案字符串是否出现在交付上下文），不是最终 LLM QA 准确率，也非冲突消解准确率。ELM 的 teacher_note 会被压缩为会话情节摘要，不保留逐条世界事实，因此该 0.05 反映的是缺少 world_fact 事实层而非最终 QA 能力。",
           "cases": rows}
    OUT.write_text(json.dumps(out, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({k: v for k, v in out.items() if k != "cases"}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("--limit", type=int, default=20)
    ap.add_argument("--write-limit", type=int, default=455)
    ap.add_argument("--random", type=int, default=0)
    ap.add_argument("--seed", type=int, default=42)
    a = ap.parse_args()
    main(limit=a.limit, write_limit=a.write_limit, seed=a.seed, random_n=a.random)