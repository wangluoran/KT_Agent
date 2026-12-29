#!/usr/bin/env python3
"""Faithful GrepMem-style multi-turn agent adapter for the v4 long teaching dataset.

This uses GrepMem's documented strategy (append-only log + iterative grep_history
tool calls) rather than the earlier deterministic one-shot regex approximation.
The official RL weights are not public, so the answering policy is base Qwen3-8B
without thinking.  Total retrieved evidence across all tool calls is capped at the
same 8192 estimated-token budget used by the other v4 systems.
"""
from __future__ import annotations

import argparse
import json
import os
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
from score_kt_agent_physics_long_teaching_v4 import score_query  # noqa: E402
from v4_memory_harness import build_docs  # noqa: E402

GREPMEM_DIR = Path(os.environ.get("GREPMEM_HOME", r"C:\Users\15515\Desktop\harness\GrepMem\GrepMem"))
if str(GREPMEM_DIR) not in sys.path:
    sys.path.insert(0, str(GREPMEM_DIR))
from agents.common import GREP_TOOL_SPEC, grep_call  # noqa: E402

DATA = ROOT / "data" / "evaluation" / "kt_agent_physics_long_teaching_v4" / "dataset.json"
OUT_DIR = ROOT / "reports" / "v4_memory_protocol" / "qwen3_8b_nothink_all_grepmem_agent"
BUDGET = 8192
MAX_CALLS = 8
MAX_STEPS = 10

SYSTEM_TEMPLATE = """你是初中物理教学记忆助手。你的完整原始交互历史是只追加的教学档案日志，按时间顺序记录每次课的课堂纪要和课堂记录。每条日志以 `[turn i session=... student=... concept=... kind=... doc=...]` 开头；turn 越大表示越晚，同一概念/学生若出现多次结果，较晚的课次通常代表最新状态（但仍要结合查询时间范围判断）。

当前工作上下文已被压缩，但完整原始日志可通过 grep_history 工具检索：
- grep_history(pattern, max_matches, offset, context_lines, count)：对完整原始日志做不区分大小写的 Python 正则检索，返回结果按日志条目分组；可用 count=true 只看匹配行数，用 offset 翻页，用 context_lines 获取邻近行。
- 之前的 grep_history 输出不会再被检索；需要新线索时请换一个更具体的关键词再次调用。

工作要求：
- 目标学生：{student}。回答前必须调用 grep_history，不要凭先验知识或猜测回答。
- 日志中混有同班其他学生；请通过条目头部 student 字段区分目标学生与同班干扰，优先采用目标学生的记录，不要把其他学生的表现当作目标学生的事实。
- 对复杂问题分多次检索：先找概念、课次、错误表现等线索，再根据第一次结果中出现的原文措辞或课次继续检索；若结果太多，缩小 pattern 或翻页。
- 涉及学生表现时，写明物理概念、错误表现或判断依据、具体课次和可执行教学建议；优先使用原文措辞，控制在400字以内；上下文不足时明确说明不能确定，不要编造。
- 获得足够证据后停止调用工具，直接输出给教师的最终回答。"""


def make_history(docs):
    history = []
    for i, d in enumerate(docs):
        header = (f"[turn {i} session={d['session']} student={d['student']} "
                  f"concept={d['concept']} kind={d['kind']} doc={d['doc_id']}]")
        history.append(header + "\n" + d["text"] + "\n")
    return history


def _msg_dict(msg):
    d = msg.model_dump(exclude_none=True)
    out = {"role": "assistant", "content": d.get("content") or ""}
    if d.get("tool_calls"):
        out["tool_calls"] = d["tool_calls"]
    return out


def run_one(client, model, history, case, q, max_calls=MAX_CALLS, budget=BUDGET):
    system = SYSTEM_TEMPLATE.format(student=case["student"])
    messages = [
        {"role": "system", "content": system},
        {"role": "user", "content": f"教师问题：{q['query']}\n\n请先使用 grep_history 检索教学档案，再给出最终回答。"},
    ]
    used_evidence = 0
    grep_calls = 0
    trace = []
    answer = ""
    error = ""
    nudges = 0
    for step in range(MAX_STEPS):
        force_final = grep_calls >= max_calls
        kwargs = dict(model=model, temperature=0, max_tokens=700, messages=messages,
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
                    out, used, trunc = "Error: missing pattern", 0, False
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
                messages.append({"role": "user", "content": "检索次数已用完，请基于已经看到的证据直接给出最终回答。"})
            continue
        if grep_calls == 0 and nudges < 2 and not error:
            nudges += 1
            messages.append({"role": "assistant", "content": content or ""})
            messages.append({"role": "user", "content": "请先调用 grep_history 检索教学档案，不要直接凭猜测回答。"})
            continue
        if not content:
            error = error or "empty content without tool call"
            break
        answer = content
        trace.append({"step": step, "final_answer": answer[:300], "used_tokens": 0, "truncated": False})
        break
    if not answer and not error:
        try:
            resp = client.chat.completions.create(model=model, temperature=0, max_tokens=500, messages=messages,
                                                  extra_body={"enable_thinking": False})
            answer = (resp.choices[0].message.content or "").strip()
        except Exception as exc:  # noqa: BLE001
            error = f"{type(exc).__name__}: {exc}"
    return {"answer": answer, "error": error, "grep_calls": grep_calls,
            "evidence_tokens": used_evidence, "trace": trace}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--limit-cases", type=int, default=0)
    ap.add_argument("--workers", type=int, default=6)
    ap.add_argument("--out", default=str(OUT_DIR))
    ap.add_argument("--max-calls", type=int, default=MAX_CALLS)
    args = ap.parse_args()
    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)
    load_dotenv(ROOT / ".env")
    base, key = os.getenv("SILICONFLOW_BASE_URL"), os.getenv("SILICONFLOW_API_KEY")
    model = os.getenv("COACH_MODEL") or "Qwen/Qwen3-8B"
    if not (base and key):
        raise RuntimeError("missing SILICONFLOW_BASE_URL/API_KEY")
    client = OpenAI(base_url=base, api_key=key, timeout=120, max_retries=0)
    dataset = json.loads(DATA.read_text(encoding="utf-8"))
    cases = dataset["cases"][: args.limit_cases] if args.limit_cases else dataset["cases"]
    jobs = []
    for case in cases:
        docs = build_docs(case)
        history = make_history(docs)
        for q in case["queries"]:
            jobs.append((case, q, history))
    ans_path = out_dir / "answers.jsonl"
    done = {}
    if ans_path.exists():
        for line in ans_path.read_text(encoding="utf-8").splitlines():
            if line.strip():
                try:
                    r = json.loads(line)
                    done[r["query_id"]] = r
                except ValueError:
                    pass
    pending = [j for j in jobs if j[1]["id"] not in done]
    print(json.dumps({"model": model, "jobs": len(jobs), "already_done": len(jobs) - len(pending),
                      "pending": len(pending), "workers": args.workers}, ensure_ascii=False), flush=True)
    t0 = time.time()
    with ans_path.open("a", encoding="utf-8") as fh:
        def work(job):
            case, q, history = job
            t = time.time()
            res = run_one(client, model, history, case, q, max_calls=args.max_calls)
            sc = score_query(q, res.get("answer", ""))
            rec = {"case_id": case["id"], "query_id": q["id"], "category": q["category"],
                   "question": q["query"], "answer": res.get("answer", ""), "score": sc["score"],
                   "detail": sc["detail"], "error": res.get("error", ""), "grep_calls": res.get("grep_calls", 0),
                   "evidence_tokens": res.get("evidence_tokens", 0), "latency": round(time.time() - t, 2),
                   "trace": res.get("trace", [])}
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
                if completed % 10 == 0 or completed == len(futs):
                    print(json.dumps({"progress": completed, "total": len(futs), "errors": errors,
                                      "elapsed_s": round(time.time() - t0, 1)}, ensure_ascii=False), flush=True)
    rows = []
    if ans_path.exists():
        for line in ans_path.read_text(encoding="utf-8").splitlines():
            if line.strip():
                try:
                    rows.append(json.loads(line))
                except ValueError:
                    pass
    scores = [r["score"] for r in rows]
    by_cat = {}
    for r in rows:
        by_cat.setdefault(r["category"], []).append(r["score"])
    summary = {
        "system": "grepmem_agent_base_qwen3_8b",
        "n_queries": len(rows),
        "overall_score": round(sum(scores) / max(1, len(scores)), 2),
        "errors": sum(1 for r in rows if r.get("error")),
        "avg_grep_calls": round(sum(r.get("grep_calls", 0) for r in rows) / max(1, len(rows)), 2),
        "avg_evidence_tokens": round(sum(r.get("evidence_tokens", 0) for r in rows) / max(1, len(rows)), 1),
        "by_category": {k: round(sum(v) / len(v), 2) for k, v in sorted(by_cat.items())},
    }
    (out_dir / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=False))


if __name__ == "__main__":
    main()