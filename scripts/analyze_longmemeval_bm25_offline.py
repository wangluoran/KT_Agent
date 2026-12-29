"""Offline BM25 diagnostic on all 500 LongMemEval_S questions.

Replicates the message-level BM25 used by scripts/eval_longmemeval_qa.py
(top-5 messages over history minus the last 5 turns) and reports, per
question type, whether the gold evidence is reachable at all.
No LLM or embedding calls are made.
"""
from __future__ import annotations
import json
import math
import statistics
import sys
from collections import defaultdict
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from scripts.elm_public_memory_eval import _bm25, _parse_date, _tokens, _turn_text

DATA = ROOT / "data/benchmarks/longmemeval/longmemeval_s_cleaned.json"


def history(row):
    sessions = zip(row["haystack_dates"], row["haystack_session_ids"], row["haystack_sessions"])
    cutoff = _parse_date(row["question_date"])
    messages, labeled = [], []
    for date, session, turns in sorted(sessions, key=lambda item: _parse_date(item[0]) or datetime.min):
        if cutoff and date and _parse_date(date) > cutoff:
            continue
        for index, turn in enumerate(turns):
            mid = f"{session}:{index}"
            role = turn.get("role", "record") if isinstance(turn, dict) else "record"
            messages.append({"id": mid, "session": session, "date": date, "text": _turn_text(turn), "role": role})
            if isinstance(turn, dict) and turn.get("has_answer") is True:
                labeled.append(mid)
    return messages, labeled


def jaccard(a, b):
    sa, sb = set(_tokens(a)), set(_tokens(b))
    return len(sa & sb) / len(sa | sb) if sa and sb else 0.0


def main():
    raw = json.loads(DATA.read_text("utf-8"))
    agg = defaultdict(lambda: defaultdict(float))
    rows = defaultdict(list)
    for row in raw:
        qid = str(row["question_id"])
        qtype = "abstention" if qid.endswith("_abs") else row["question_type"]
        messages, labeled = history(row)
        older, recent = messages[:-5], messages[-5:]
        gold_sessions = set(map(str, row.get("answer_session_ids") or []))
        gold_msgs = set(labeled)
        gold_msg = next((m for m in older if m["id"] in gold_msgs), None)
        ranked = _bm25(row["question"], older)
        top5 = ranked[:5]
        top_sess = {m["session"] for m in top5}
        top_ids = {m["id"] for m in top5}
        recent_ids = {m["id"] for m in recent}
        recent_sess = {m["session"] for m in recent}
        rec = {
            "any_sess": bool(top_sess & gold_sessions),
            "all_sess": gold_sessions <= top_sess,
            "any_msg": bool(top_ids & gold_msgs),
            "all_msg": gold_msgs <= top_ids,
            "recent_hit": bool((gold_msgs & recent_ids) or (gold_sessions & recent_sess)),
            "first_msg_rank": next((i + 1 for i, m in enumerate(ranked) if m["id"] in gold_msgs), None),
            "first_sess_rank": next((i + 1 for i, m in enumerate(ranked) if m["session"] in gold_sessions), None),
            "q_msg_jaccard": jaccard(row["question"], gold_msg["text"] if gold_msg else ""),
            "n_gold_sess": len(gold_sessions),
        }
        rows[qtype].append(rec)
        a = agg[qtype]
        a["n"] += 1
        for key in ("any_sess", "all_sess", "any_msg", "all_msg", "recent_hit"):
            a[key] += int(rec[key])

    print(f"{'type':28s} {'N':>3s} {'any_sess':>8s} {'all_sess':>8s} {'any_msg':>7s} {'all_msg':>7s} {'recent5':>7s} {'med_jac':>7s}")
    for t in sorted(rows, key=lambda x: -len(rows[x])):
        a = agg[t]
        n = int(a["n"])
        med_jac = statistics.median(r["q_msg_jaccard"] for r in rows[t])
        print(f"{t:28s} {n:3d} {a['any_sess']/n:8.1%} {a['all_sess']/n:8.1%} {a['any_msg']/n:7.1%} "
              f"{a['all_msg']/n:7.1%} {a['recent_hit']/n:7.1%} {med_jac:7.3f}")


if __name__ == "__main__":
    main()