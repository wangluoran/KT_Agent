#!/usr/bin/env python3
"""Fair ReMe agent evaluation on MemoryAgentBench FactConsolidation.

This follows ReMe's documented benchmark workflow more closely than the old
single-shot file-native baseline:
  * memory construction uses ReMe's `auto_memory` job (LLM-extracted daily notes);
  * answering uses ReMe's own `search` / `read` jobs in a multi-turn tool loop;
  * like the GrepMem agent adapter, total delivered evidence is capped at 2048
    estimated tokens to match the common single-turn memory budget;
  * both memory extraction and answering use Qwen/Qwen3-8B without thinking.

The result is an adapted ReMe pipeline on a base Qwen3-8B, not an official
ReMe paper score (their benchmark runs use their own stronger LLM settings).
"""
from __future__ import annotations

import argparse
import asyncio
import contextlib
import io
import json
import multiprocessing as mp
import os
import re
import shutil
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REME_DIR = Path(os.environ.get("REME_HOME", r"C:\Users\15515\Desktop\harness\ReMe"))
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / ".reme_deps"))
if str(REME_DIR) not in sys.path:
    sys.path.insert(0, str(REME_DIR))

from dotenv import load_dotenv  # noqa: E402
from openai import AsyncOpenAI  # noqa: E402

import eval_memoryagentbench_cr_qwen as ev  # noqa: E402

DEFAULT_OUT = ROOT / "data" / "external" / "memory_agent_bench" / "qwen3_8b_nothink_reme_agent"
BUDGET = 2048
MAX_CALLS = 10
CHUNK_FACTS = 50
MAX_OUTPUT_TOKENS = 8192
DATE = "2026-01-01"
SYSTEM_PROMPT = """You are a memory QA agent. Your long-term memory is stored as ReMe markdown notes inside a local workspace. The notes contain chronologically ingested world-fact statements labeled `[fact N]`; a larger N means the statement was ingested later. Earlier statements may be outdated: when statements conflict about the same subject and relation, the statement with the LARGEST fact number is the current/valid one. Explicitly compare fact numbers before deciding.

Tools:
- search(query): search the ReMe workspace memory and return the most relevant note snippets with file paths and line numbers.
- read(path, start_line, end_line): read a specific range of a workspace note.

How to work:
- You MUST call search at least once before answering; do not rely on prior knowledge.
- You may call search multiple times with different queries. For multi-hop questions, first find the intermediate entity in the latest valid fact, then search for that entity in a new call.
- Use read only when a snippet is insufficient.
- After enough evidence, stop calling tools and reply with ONLY the shortest exact answer (a phrase, no explanation, no boxed wrapper). If truly not found, reply UNKNOWN."""

SEARCH_TOOL = {
    "type": "function",
    "function": {
        "name": "search",
        "description": "Search the ReMe workspace memory notes. Returns relevant snippets with workspace-relative file paths and line numbers.",
        "parameters": {
            "type": "object",
            "properties": {
                "query": {"type": "string", "description": "Search query (entity names and relation keywords)."},
            },
            "required": ["query"],
        },
    },
}
READ_TOOL = {
    "type": "function",
    "function": {
        "name": "read",
        "description": "Read a markdown note from the ReMe workspace.",
        "parameters": {
            "type": "object",
            "properties": {
                "path": {"type": "string", "description": "Workspace-relative markdown path."},
                "start_line": {"type": "integer", "description": "1-based start line."},
                "end_line": {"type": "integer", "description": "1-based end line."},
            },
            "required": ["path"],
        },
    },
}
TOOLS = [SEARCH_TOOL, READ_TOOL]


def _setup_env():
    load_dotenv(ROOT / ".env")
    os.environ["LLM_BACKEND"] = "openai"
    os.environ["LLM_MODEL_NAME"] = os.getenv("COACH_MODEL") or "Qwen/Qwen3-8B"
    os.environ["LLM_BASE_URL"] = os.environ["SILICONFLOW_BASE_URL"]
    os.environ["LLM_API_KEY"] = os.environ["SILICONFLOW_API_KEY"]


def _app_kwargs(ws: Path):
    from reme.components.service.cli_service import prepare_start_config

    kw = prepare_start_config({"config": "default", "workspace_dir": str(ws), "log_to_console": False})
    kw["environment"] = {}
    llm = kw["components"]["as_llm"]["default"]
    llm["extra_body"] = {"enable_thinking": False}
    llm["parameters"].update({"max_tokens": MAX_OUTPUT_TOKENS, "temperature": 0.0})
    steps = kw["jobs"]["auto_memory"].get("steps", [])
    kw["jobs"]["auto_memory"]["steps"] = [s for s in steps if s.get("backend") != "auto_tag_step"]
    kw["components"]["agent_wrapper"]["default"]["react_config"]["max_iters"] = 12
    if os.getenv("REME_EMBEDDING") == "1":
        emb_model = os.getenv("REME_EMBEDDING_MODEL", "BAAI/bge-m3")
        kw["components"]["as_embedding"] = {
            "default": {
                "backend": "openai",
                "model": emb_model,
                "credential": {
                    "api_key": os.environ["SILICONFLOW_API_KEY"],
                    "base_url": os.environ["SILICONFLOW_BASE_URL"],
                },
                "dimensions": 1024,
            }
        }
        kw["components"]["embedding_store"] = {
            "default": {"backend": "local", "as_embedding": "default"}
        }
        kw["components"]["file_store"]["default"]["embedding_store"] = "default"
    return kw


async def _open_app(ws: Path):
    from loguru import logger
    from reme.core.application import Application

    app = Application(**_app_kwargs(ws))
    with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
        await app.start()
    try:
        logger.remove()
    except Exception:
        pass
    return app


async def _close_app(app):
    from loguru import logger

    try:
        logger.remove()
    except Exception:
        pass
    with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
        await app.close()
    try:
        logger.remove()
    except Exception:
        pass


def _collect_workspace_notes(ws: Path):
    """Collect actual fact-bearing markdown notes written by auto_memory."""
    notes = []
    daily_root = ws / "daily"
    if not daily_root.is_dir():
        return notes
    for p in sorted(daily_root.rglob("*.md")):
        try:
            content = p.read_text(encoding="utf-8")
        except Exception:
            continue
        # Day index files such as daily/2026-01-01.md carry no fact labels.
        if "[fact " not in content:
            continue
        notes.append({"name": p.name, "content": content})
    return notes


def _run_auto_memory_once(gkey, cidx, chunk, hint, attempt):
    ws = Path(tempfile.mkdtemp(prefix=f"reme_mab_{gkey}_{cidx:03d}_{attempt}_"))
    try:
        text = "\n".join(f"[fact {i}] {t}" for i, t in chunk)
        prev = ""
        if attempt > 0:
            prev = (
                "IMPORTANT: You must actually call the daily_write tool and create the daily memory note. "
                "Do not merely claim that you created it. Use the daily_write tool now. "
            )
        t0 = time.time()

        async def run():
            app = await _open_app(ws)
            try:
                resp = await app.run_job(
                    "auto_memory",
                    messages=[{"role": "user", "name": "user", "content": prev + text}],
                    session_id=f"mab-{gkey}-{cidx:03d}-a{attempt}",
                    date=DATE,
                    memory_hint=hint,
                )
                return resp
            finally:
                await _close_app(app)

        resp = asyncio.run(run())
        notes = _collect_workspace_notes(ws)
        return resp, notes, round(time.time() - t0, 2)
    finally:
        shutil.rmtree(ws, ignore_errors=True)


def _build_chunk_worker(task):
    """Build one ReMe auto_memory chunk; verify notes/fact coverage and retry/supplement if missing."""
    gkey, cidx, chunk, hint = task
    _setup_env()
    fact_ids = [i for i, _ in chunk]
    attempts = []
    notes = []
    resp = None
    best_resp = None
    best_covered = -1
    total_sec = 0.0
    for attempt in range(2):
        resp, attempt_notes, sec = _run_auto_memory_once(gkey, cidx, chunk, hint, attempt)
        total_sec += sec
        attempt_covered = set()
        for n in attempt_notes:
            attempt_covered.update(int(x) for x in re.findall(r"\[fact\s+(\d+)\]", n["content"]))
        attempt_missing = [i for i in fact_ids if i not in attempt_covered]
        attempts.append({
            "attempt": attempt, "success": bool(resp.success), "sec": sec,
            "n_notes": len(attempt_notes), "missing": len(attempt_missing),
        })
        if len(attempt_covered) > best_covered or (len(attempt_covered) == best_covered and attempt_notes and not notes):
            best_covered = len(attempt_covered)
            notes = attempt_notes
            best_resp = resp
        # Accept when a real note was written and at least 90% of labels survived.
        if attempt_notes and len(attempt_missing) <= max(2, len(chunk) // 10):
            notes = attempt_notes
            best_resp = resp
            break
    resp = best_resp or resp

    covered = set()
    for n in notes:
        covered.update(int(x) for x in re.findall(r"\[fact\s+(\d+)\]", n["content"]))
    missing = [i for i, t in chunk if i not in covered]
    supplemented = 0
    llm_note = bool(notes)
    if missing:
        # Guarantee every fact is present in the ReMe workspace even if the 8B
        # extraction model omitted some: append a raw fallback note for missing facts only.
        text = "\n".join(f"[fact {i}] {t}" for i, t in chunk if i in set(missing))
        notes.append({
            "name": f"fact-supplement-{gkey}-c{cidx:03d}.md",
            "content": f"# Fact supplement for chunk {cidx}\n\n{text}\n",
        })
        supplemented = len(missing)
    return {
        "gkey": gkey,
        "cidx": cidx,
        "n_facts": len(chunk),
        "first_fact": chunk[0][0],
        "last_fact": chunk[-1][0],
        "success": bool(resp and resp.success) and bool(notes),
        "llm_note": llm_note,
        "answer": str(resp.answer if resp else "")[:500],
        "seconds": round(total_sec, 2),
        "attempts": attempts,
        "supplemented_facts": supplemented,
        "n_notes": len(notes),
        "notes": notes,
    }


def _build_workspace(group: dict, out_dir: Path, processes: int, chunk_facts: int, force: bool = False) -> dict:
    """Build or reuse a ReMe workspace for one context group."""
    gkey = group["key"]
    ws = out_dir / f"workspace_{gkey}"
    manifest_path = out_dir / f"memory_{gkey}.json"
    notes_dir = ws / "daily" / DATE
    if not force and manifest_path.exists() and notes_dir.is_dir() and list(notes_dir.glob("*.md")):
        meta = json.loads(manifest_path.read_text(encoding="utf-8"))
        if meta.get("complete") and meta.get("n_facts") == len(group["sts"]):
            print(json.dumps({"memory_reuse": gkey, "n_notes": len(list(notes_dir.glob("*.md")))}, ensure_ascii=False), flush=True)
            return meta
    if ws.exists():
        shutil.rmtree(ws, ignore_errors=True)
    notes_dir.mkdir(parents=True, exist_ok=True)
    hint = (
        "The user message is an ordered list of world-fact statements labeled `[fact N]`. "
        "A larger N was ingested later. Preserve EVERY statement's fact label, subject, relation and value; "
        "do not omit facts. When a later fact supersedes an earlier one, keep the newer value and note the update/conflict."
    )
    chunks = [group["sts"][i:i + chunk_facts] for i in range(0, len(group["sts"]), chunk_facts)]
    tasks = [(gkey, i, ch, hint) for i, ch in enumerate(chunks)]
    print(json.dumps({"memory_build": gkey, "facts": len(group["sts"]), "chunks": len(chunks), "processes": processes}, ensure_ascii=False), flush=True)
    t0 = time.time()
    results = []
    if processes > 1 and len(tasks) > 1:
        with mp.get_context("spawn").Pool(processes=min(processes, len(tasks))) as pool:
            for r in pool.imap_unordered(_build_chunk_worker, tasks):
                results.append(r)
                print(json.dumps({"memory_chunk_done": r["cidx"], "ok": r["success"], "sec": r["seconds"], "n_notes": len(r["notes"]), "done": len(results), "total": len(tasks)}, ensure_ascii=False), flush=True)
    else:
        for t in tasks:
            r = _build_chunk_worker(t)
            results.append(r)
            print(json.dumps({"memory_chunk_done": r["cidx"], "ok": r["success"], "sec": r["seconds"], "n_notes": len(r["notes"]), "done": len(results), "total": len(tasks)}, ensure_ascii=False), flush=True)
    results.sort(key=lambda r: r["cidx"])
    for r in results:
        for j, note in enumerate(r["notes"]):
            safe = re.sub(r"[^A-Za-z0-9_.-]+", "-", note["name"])[:80]
            fn = f"c{r['cidx']:03d}-{j}-{safe}"
            if not fn.endswith(".md"):
                fn += ".md"
            (notes_dir / fn).write_text(note["content"], encoding="utf-8")
    meta = {
        "gkey": gkey,
        "n_facts": len(group["sts"]),
        "n_chunks": len(chunks),
        "chunk_facts": chunk_facts,
        "n_notes": len(list(notes_dir.glob("*.md"))),
        "supplemented_facts": sum(r.get("supplemented_facts", 0) for r in results),
        "complete": all(r["success"] and r["notes"] for r in results),
        "seconds": round(time.time() - t0, 1),
        "chunks": [{k: v for k, v in r.items() if k != "notes"} for r in results],
    }
    manifest_path.write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({"memory_built": gkey, "complete": meta["complete"], "notes": meta["n_notes"], "sec": meta["seconds"]}, ensure_ascii=False), flush=True)
    return meta


def _format_search_results(resp):
    meta = getattr(resp, "metadata", None) or {}
    results = meta.get("results") or []
    lines = []
    for r in results:
        text = str(r.get("text") or "").strip()
        if not text:
            continue
        path = r.get("path") or ""
        start = r.get("start_line") or r.get("start") or ""
        end = r.get("end_line") or r.get("end") or ""
        loc = f"{path}:{start}-{end}" if path else "result"
        lines.append(f"=== {loc} ===\n{text}")
    return "\n".join(lines)


def _msg_dict(msg):
    d = msg.model_dump(exclude_none=True)
    out = {"role": "assistant", "content": d.get("content") or ""}
    if d.get("tool_calls"):
        out["tool_calls"] = d["tool_calls"]
    return out


async def run_one(client, model, app, question, gold, max_calls=MAX_CALLS, budget=BUDGET, reme_lock=None):
    messages = [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": f"Question: {question}\n\nUse the search tool to locate facts in the ReMe memory before answering."},
    ]
    used_evidence = 0
    search_calls = 0
    read_calls = 0
    trace = []
    answer = ""
    error = ""
    for step in range(14):
        force_final = (search_calls + read_calls) >= max_calls
        kwargs = dict(model=model, temperature=0, max_tokens=384, messages=messages,
                      extra_body={"enable_thinking": False})
        if not force_final:
            kwargs["tools"] = TOOLS
            kwargs["tool_choice"] = "auto"
        try:
            resp = await client.chat.completions.create(**kwargs)
        except Exception as exc:  # noqa: BLE001
            error = f"{type(exc).__name__}: {exc}"
            break
        msg = resp.choices[0].message
        content = (msg.content or "").strip()
        if msg.tool_calls and not force_final:
            messages.append(_msg_dict(msg))
            for tc in msg.tool_calls:
                name = (tc.function.name or "").lower()
                try:
                    args = json.loads(tc.function.arguments or "{}")
                except Exception:
                    args = {}
                remaining = max(0, budget - used_evidence)
                if remaining <= 0:
                    out, used, trunc = "Error: evidence budget exhausted; answer with the evidence already seen.", 0, True
                else:
                    try:
                        if name == "search":
                            query = str(args.get("query") or "").strip()
                            if not query:
                                raw = "Error: missing query"
                            else:
                                if reme_lock is None:
                                    r = await app.run_job("search", query=query, limit=8)
                                else:
                                    async with reme_lock:
                                        r = await app.run_job("search", query=query, limit=8)
                                raw = _format_search_results(r) if r.success else f"Error: {r.answer}"
                            search_calls += 1
                            rec = {"step": step, "tool": "search", "query": query}
                        elif name == "read":
                            path = str(args.get("path") or "").strip()
                            kw = {"path": path}
                            if args.get("start_line") is not None:
                                kw["start_line"] = int(args["start_line"])
                            if args.get("end_line") is not None:
                                kw["end_line"] = int(args["end_line"])
                            if reme_lock is None:
                                r = await app.run_job("read", **kw)
                            else:
                                async with reme_lock:
                                    r = await app.run_job("read", **kw)
                            raw = str(r.answer or "") if r.success else f"Error: {r.answer}"
                            read_calls += 1
                            rec = {"step": step, "tool": "read", **kw}
                        else:
                            raw = f"Error: unknown tool {name}"
                            rec = {"step": step, "tool": name}
                        out, used, trunc = ev.pack_complete_lines(raw, remaining)
                        if not out:
                            out, used, trunc = "(no complete line fits in remaining evidence budget)", 0, True
                    except Exception as exc:  # noqa: BLE001
                        out, used, trunc = f"Error: {type(exc).__name__}: {exc}", 0, True
                        rec = {"step": step, "tool": name}
                used_evidence += used
                rec.update({"used_tokens": used, "truncated": trunc})
                trace.append(rec)
                messages.append({"role": "tool", "tool_call_id": tc.id, "content": out})
            if (search_calls + read_calls) >= max_calls:
                messages.append({"role": "user", "content": "Your tool-call budget is used up. Give the shortest exact answer now, using only the evidence you have seen."})
            continue
        if not content:
            error = error or "empty content without tool call"
            break
        answer = content
        trace.append({"step": step, "final_answer": answer[:200], "used_tokens": 0, "truncated": False})
        break
    if not answer and not error:
        try:
            resp = await client.chat.completions.create(model=model, temperature=0, max_tokens=128, messages=messages,
                                                        extra_body={"enable_thinking": False})
            answer = (resp.choices[0].message.content or "").strip()
        except Exception as exc:  # noqa: BLE001
            error = f"{type(exc).__name__}: {exc}"
    return {"answer": answer, "error": error, "search_calls": search_calls, "read_calls": read_calls,
            "evidence_tokens": used_evidence, "trace": trace}


async def _run_group_queries(group, jobs, ws: Path, out_dir: Path, client, model, workers: int, max_questions: int):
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
    if max_questions:
        pending = pending[:max_questions]
    if not pending:
        return
    app = await _open_app(ws)
    await asyncio.sleep(2.0)
    sem = asyncio.Semaphore(max(1, workers))
    lock = asyncio.Lock()
    fh = ans_path.open("a", encoding="utf-8")

    async def work(job):
        src, gkey, sts, idx, q, gold = job
        async with sem:
            t = time.time()
            res = await run_one(client, model, app, q, gold, reme_lock=lock)
            goldn = ev.norm(gold)
            pred = res.get("answer", "")
            ok = bool(goldn) and goldn in ev.norm(pred) and "unknown" not in pred.lower() and not res.get("error")
            rec = {"source": src, "idx": idx, "question": q, "gold": gold, "model": model,
                   "memory_mode": "reme_auto_memory_qwen3_8b_plus_search_read_agent",
                   "correct": ok, "latency": round(time.time() - t, 2), **res}
            with ev._LOCK:
                fh.write(json.dumps(rec, ensure_ascii=False) + "\n")
                fh.flush()
            return rec

    t0 = time.time()
    completed = errors = 0
    tasks = [asyncio.create_task(work(j)) for j in pending]
    for fut in asyncio.as_completed(tasks):
        rec = await fut
        completed += 1
        errors += int(bool(rec.get("error")))
        if completed % 10 == 0 or completed == len(tasks):
            print(json.dumps({"progress": completed, "total": len(tasks), "errors": errors, "elapsed_s": round(time.time() - t0, 1)}, ensure_ascii=False), flush=True)
    fh.close()
    await _close_app(app)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--sources", default=",".join(ev.DEFAULT_SOURCES))
    ap.add_argument("--limit", type=int, default=0, help="questions per source; 0 = all")
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--memory-processes", type=int, default=4)
    ap.add_argument("--chunk-facts", type=int, default=CHUNK_FACTS)
    ap.add_argument("--out", default=str(DEFAULT_OUT))
    ap.add_argument("--model", default="")
    ap.add_argument("--rebuild-memory", action="store_true")
    ap.add_argument("--memory-only", action="store_true")
    args = ap.parse_args()
    _setup_env()
    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)
    model = args.model or os.getenv("COACH_MODEL") or "Qwen/Qwen3-8B"
    sources = [s.strip() for s in args.sources.split(",") if s.strip()]
    groups = ev.load_grouped_sources(sources, limit_questions=args.limit)
    # group jobs by context key
    grouped_jobs = {}
    for src in sources:
        for g in groups.values():
            for s in g["sources"]:
                if s["source"] == src:
                    for idx, q, gold in s["questions"]:
                        grouped_jobs.setdefault(g["key"], []).append((src, g["key"], g["sts"], idx, q, gold))
    for gkey, g in groups.items():
        meta = _build_workspace(g, out_dir, args.memory_processes, args.chunk_facts, force=args.rebuild_memory)
        if not meta.get("complete"):
            print(json.dumps({"warning": "memory_build_incomplete", "gkey": gkey}, ensure_ascii=False), flush=True)
    if args.memory_only:
        return
    base, key = os.getenv("SILICONFLOW_BASE_URL"), os.getenv("SILICONFLOW_API_KEY")
    if not (base and key):
        raise RuntimeError("missing SILICONFLOW_BASE_URL/API_KEY")
    client = AsyncOpenAI(base_url=base, api_key=key, timeout=120, max_retries=0)

    async def run_all():
        for gkey, g in groups.items():
            jobs = grouped_jobs.get(gkey, [])
            print(json.dumps({"query_group": gkey, "jobs": len(jobs), "workers": args.workers}, ensure_ascii=False), flush=True)
            await _run_group_queries(g, jobs, out_dir / f"workspace_{gkey}", out_dir, client, model, args.workers, 0)
        await client.close()

    asyncio.run(run_all())
    # summarize
    allrows = []
    ans_path = out_dir / "answers.jsonl"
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
        summary[src] = {
            "qa_accuracy": round(c / len(rows), 4), "correct": c, "n": len(rows), "errors": e,
            "avg_search_calls": round(sum(r.get("search_calls", 0) for r in rows) / len(rows), 2),
            "avg_read_calls": round(sum(r.get("read_calls", 0) for r in rows) / len(rows), 2),
            "avg_evidence_tokens": round(sum(r.get("evidence_tokens", 0) for r in rows) / len(rows), 1),
        }
    (out_dir / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=False))


if __name__ == "__main__":
    main()