#!/usr/bin/env python3
"""Faithful GrepMem-style agent adapter for MemoryAgentBench FactConsolidation.

This follows GrepMem's documented operating strategy rather than treating its
grep_history function as a one-shot static retriever:
  * full raw fact history is stored as an append-only plain-text log;
  * the answering policy has a compacted working context and iteratively calls
    the official `agents.common.grep_call` implementation;
  * the policy chooses regex patterns, pages/refines, and then answers;
  * total retrieved evidence is capped at 2048 estimated tokens to match the
    single-turn memory budget of the other systems;
  * base Qwen3-8B without RL weights is used, so results are an *adapter*
    (GrepMem strategy on a base model), not the official paper score.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))

from dotenv import load_dotenv  # noqa: E402
from openai import OpenAI  # noqa: E402

import eval_memoryagentbench_cr_qwen as ev  # noqa: E402

GREPMEM_DIR = Path(os.environ.get("GREPMEM_HOME", r"C:\Users\15515\Desktop\harness\GrepMem\GrepMem"))
if str(GREPMEM_DIR) not in sys.path:
    sys.path.insert(0, str(GREPMEM_DIR))
from agents.common import GREP_TOOL_SPEC, grep_call  # noqa: E402

SYSTEM_PROMPT = """You are a memory QA agent. Your full raw interaction history is an append-only plain-text log of world-fact statements ingested chronologically. Each entry is labeled `[fact N]`; a larger N means it was ingested later. Earlier statements may be outdated; when statements give conflicting values for the same subject and relation, the statement with the LARGEST fact number is the current/valid one. Explicitly compare fact numbers before deciding which version to trust.

Your working context has been compacted, but the complete original history remains searchable with the grep_history tool.

Tool:
- grep_history(pattern, max_matches, offset, context_lines, count): Python regular-expression search (case-insensitive) over the full raw history. It returns matching lines grouped under the history entry they came from. Use `count=true` to count matching lines, `offset` to page through many matches, and `context_lines` if nearby lines help. Earlier grep outputs are not searched.

How to work:
- You MUST call grep_history before answering; do not rely on prior knowledge.
- Use short, specific regexes (exact entity names or relations). For multi-hop questions, first find the intermediate entity from the latest valid fact, then call grep_history again with that new entity.
- If a match list is too long, narrow the pattern, use count=true, or page with offset.
- When you have enough evidence, stop calling tools and reply with ONLY the shortest exact answer (a phrase, no explanation, no boxed wrapper). If truly not found, reply UNKNOWN."""

MAX_GREP_CALLS = 10
MAX_STEPS = 12
BUDGET = 2048


def make_history(sts):
    return [f"[fact {idx}]\n{text}\n" for idx, text in sts]


def _msg_dict(msg):
    d = msg.model_dump(exclude_none=True)
    # keep only fields accepted by chat completions
    out = {"role": "assistant", "content": d.get("content") or ""}
    if d.get("tool_calls"):
        out["tool_calls"] = d["tool_calls"]
    return out


def run_one(client, model, history, question, gold, max_calls=MAX_GREP_CALLS, budget=BUDGET):
    messages = [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": f"Question: {question}\n\nUse grep_history to locate the facts needed to answer this question."},
    ]
    used_evidence = 0
    grep_calls = 0
    trace = []
    answer = ""
    error = ""
    for step in range(MAX_STEPS):
        force_final = grep_calls >= max_calls
        kwargs = dict(model=model, temperature=0, max_tokens=384, messages=messages,
                      extra_body={"enable_thinking": False})
        if not force_final:
            kwargs["tools"] = [GREP_TOOL_SPEC]
            kwargs["tool_choice"] = "auto"
        try:
            resp = client.chat.completions.create(**kwargs)
        except Exception as exc:  # noqa: BLE001
            error = f"{type(exc).__name__}: {exc}"
            break
        msg = resp.choices[0].message
        content = (msg.content or "").strip()
        if msg.tool_calls and not force_final:
            messages.append(_msg_dict(msg))
            for tc in msg.tool_calls:
                try:
                    args = json.loads(tc.function.arguments or "{}")
                except Exception:
                    args = {}
                pattern = str(args.get("pattern") or "")
                if not pattern:
                    out = "Error: missing pattern"
                    used = 0
                    trunc = False
                else:
                    try:
                        raw = grep_call(history, args)
                    except Exception as exc:  # noqa: BLE001
                        raw = f"Error: {type(exc).__name__}: {exc}"
                    remaining = max(0, budget - used_evidence)
                    if remaining <= 0:
                        out, used, trunc = "Error: evidence budget exhausted; answer with the evidence already seen.", 0, True
                    else:
                        out, used, trunc = ev.pack_complete_lines(raw, remaining)
                        if not out:
                            out, used, trunc = "(no complete line fits in remaining evidence budget)", 0, True
                used_evidence += used
                grep_calls += 1
                trace.append({"step": step, "pattern": pattern, "max_matches": args.get("max_matches"),
                              "offset": args.get("offset"), "context_lines": args.get("context_lines"),
                              "used_tokens": used, "truncated": trunc})
                messages.append({"role": "tool", "tool_call_id": tc.id, "content": out})
            if grep_calls >= max_calls:
                messages.append({"role": "user", "content": "Your grep call budget is used up. Give the shortest exact answer now, using only the evidence you have seen."})
            continue
        # final answer (or model answered without tool call)
        if not content:
            error = error or "empty content without tool call"
            break
        answer = content
        trace.append({"step": step, "final_answer": answer[:200], "used_tokens": 0, "truncated": False})
        break
    if not answer and not error:
        # forced final without tools
        try:
            resp = client.chat.completions.create(model=model, temperature=0, max_tokens=128, messages=messages, extra_body={"enable_thinking": False})
            answer = (resp.choices[0].message.content or "").strip()
        except Exception as exc:  # noqa: BLE001
            error = f"{type(exc).__name__}: {exc}"
    return {"answer": answer, "error": error, "grep_calls": grep_calls,
            "evidence_tokens": used_evidence, "trace": trace}


def load_jobs(sources, limit):
    groups = ev.load_grouped_sources(sources, limit_questions=limit)
    jobs = []
    for src in sources:
        # groups share context; find group containing src
        for g in groups.values():
            for s in g["sources"]:
                if s["source"] == src:
                    for idx, q, gold in s["questions"]:
                        jobs.append((src, g["key"], g["sts"], idx, q, gold))
    return jobs


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--sources", default=",".join(ev.DEFAULT_SOURCES))
    ap.add_argument("--limit", type=int, default=0, help="questions per source; 0 = all")
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--out", default=str(ROOT / "data/external/memory_agent_bench/qwen3_8b_nothink_grepmem_agent"))
    ap.add_argument("--model", default="")
    args = ap.parse_args()
    sources = [s.strip() for s in args.sources.split(",") if s.strip()]
    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)
    load_dotenv(ROOT / ".env")
    base, key = os.getenv("SILICONFLOW_BASE_URL"), os.getenv("SILICONFLOW_API_KEY")
    model = args.model or os.getenv("COACH_MODEL") or "Qwen/Qwen3-8B"
    if not (base and key):
        raise RuntimeError("missing SILICONFLOW_BASE_URL/API_KEY")
    client = OpenAI(base_url=base, api_key=key, timeout=120, max_retries=0)
    jobs = load_jobs(sources, args.limit)
    ans_path = out_dir / "answers.jsonl"
    done = {}
    if ans_path.exists():
        for line in ans_path.read_text(encoding="utf-8").splitlines():
            if line.strip():
                try:
                    r = json.loads(line)
                    done[f"{r['source']}::{r['idx']}"] = r
                except ValueError:
                    pass
    pending = [j for j in jobs if f"{j[0]}::{j[3]}" not in done]
    print(json.dumps({"model": model, "jobs": len(jobs), "already_done": len(jobs) - len(pending), "pending": len(pending), "workers": args.workers}, ensure_ascii=False), flush=True)
    histories = {}
    t0 = time.time()
    with ans_path.open("a", encoding="utf-8") as fh:
        def work(job):
            src, gkey, sts, idx, q, gold = job
            body = histories.setdefault(gkey, make_history(sts))
            t = time.time()
            res = run_one(client, model, body, q, gold)
            goldn = ev.norm(gold)
            pred = res.get("answer", "")
            ok = bool(goldn) and goldn in ev.norm(pred) and "unknown" not in pred.lower() and not res.get("error")
            rec = {"source": src, "idx": idx, "question": q, "gold": gold, "model": model,
                   "correct": ok, "latency": round(time.time() - t, 2), **res}
            with ev._LOCK:
                fh.write(json.dumps(rec, ensure_ascii=False) + "\n")
                fh.flush()
            return rec
        completed = errors = 0
        with ThreadPoolExecutor(max_workers=max(1, args.workers)) as ex:
            futs = [ex.submit(work, j) for j in pending]
            for fut in as_completed(futs):
                rec = fut.result()
                completed += 1
                errors += int(bool(rec.get("error")))
                if completed % 5 == 0 or completed == len(futs):
                    print(json.dumps({"progress": completed, "total": len(futs), "errors": errors, "elapsed_s": round(time.time() - t0, 1)}, ensure_ascii=False), flush=True)
    # summarize
    allrows = []
    if ans_path.exists():
        for line in ans_path.read_text(encoding="utf-8").splitlines():
            if line.strip():
                try:
                    allrows.append(json.loads(line))
                except ValueError:
                    pass
    summary = {}
    for src in sources:
        rows = [r for r in allrows if r["source"] == src]
        if not rows:
            continue
        c = sum(1 for r in rows if r.get("correct"))
        e = sum(1 for r in rows if r.get("error"))
        summary[src] = {"qa_accuracy": round(c / len(rows), 4), "correct": c, "n": len(rows), "errors": e,
                        "avg_grep_calls": round(sum(r.get("grep_calls", 0) for r in rows) / len(rows), 2),
                        "avg_evidence_tokens": round(sum(r.get("evidence_tokens", 0) for r in rows) / len(rows), 1)}
    (out_dir / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=False))


if __name__ == "__main__":
    main()