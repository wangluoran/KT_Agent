#!/usr/bin/env python3
"""MemoryAgentBench Conflict_Resolution 四系统评测（ELM / BM25 / ReMe / GrepMem）。

- 数据：FactConsolidation single-hop / multi-hop，6k / 32k 四个子集；
- 同一套语句上下文：sh 与 mh 共用同一份 context 时只构建一次记忆；
- 统一上下文预算（默认 2048 estimated tokens，ceil(0.82*chars) 启发式）；
- 统一答题模型（默认 SiliconFlow Qwen/Qwen3-8B，关闭 thinking，temperature=0）；
- 支持断点续跑：contexts_*.json、answers.jsonl 均增量落盘；
- 输出：results/full_<source>.json、results/summary.md。

用法：
  python scripts/eval_memoryagentbench_cr_qwen.py --build-contexts
  python scripts/eval_memoryagentbench_cr_qwen.py --run-qa
  python scripts/eval_memoryagentbench_cr_qwen.py --all
"""
from __future__ import annotations

import argparse
import asyncio
import hashlib
import json
import math
import os
import re
import shutil
import sys
import tempfile
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))

import pandas as pd  # noqa: E402
from dotenv import load_dotenv  # noqa: E402
from openai import OpenAI  # noqa: E402

from eval_memoryagentbench_cr_elm import parse_statements, split_relation, DATA  # noqa: E402
from eval_memoryagentbench_cr_full import BM25Index, norm  # noqa: E402
import v4_memory_harness as v4h  # noqa: E402

from kt.elm.service import ELMService  # noqa: E402
from kt.elm.retrieve import render_bundle, bundle as retrieve_bundle  # noqa: E402

DEFAULT_SOURCES = [
    "factconsolidation_sh_6k",
    "factconsolidation_mh_6k",
    "factconsolidation_sh_32k",
    "factconsolidation_mh_32k",
]
DEFAULT_SYSTEMS = ["elm", "bm25", "reme", "grepmem"]
OUT_DIR = ROOT / "data" / "external" / "memory_agent_bench" / "qwen3_8b_nothink_all"
SYSTEM_PROMPT = (
    "You are a memory QA assistant. Answer the question using ONLY the provided memory context. "
    "Give the shortest exact answer, no explanation. If not found, reply exactly: UNKNOWN"
)
EN_STOP = {
    "the", "a", "an", "is", "was", "are", "were", "be", "been", "being", "am",
    "of", "in", "on", "at", "to", "for", "by", "with", "from", "as", "into", "about",
    "and", "or", "but", "if", "then", "than", "that", "this", "these", "those",
    "what", "which", "who", "whom", "whose", "where", "when", "why", "how",
    "did", "do", "does", "done", "has", "have", "had", "can", "could", "would", "should",
    "its", "his", "her", "their", "our", "my", "your", "it", "he", "she", "they", "we",
    "not", "no", "yes", "any", "all", "some", "there", "here",
}
_LOCK = threading.Lock()


def est_tokens(text: str) -> int:
    return v4h.est_tokens(text)


def trim_budget(text: str, budget: int) -> tuple[str, int, bool]:
    return v4h.trim_text(text, budget)


def pack_complete_lines(text: str, budget: int) -> tuple[str, int, bool]:
    """Pack whole lines without cutting a fact statement mid-line or exceeding budget."""
    lines = text.splitlines()
    kept = []
    for line in lines:
        candidate = "\n".join(kept + [line])
        if est_tokens(candidate) > budget:
            break
        kept.append(line)
    out = "\n".join(kept)
    return out, est_tokens(out), len(kept) < len(lines)


def load_grouped_sources(sources: list[str], limit_questions: int = 0):
    df = pd.read_parquet(DATA)
    by_source = {}
    for _, row in df.iterrows():
        src = row["metadata"].get("source")
        if src in sources:
            by_source[src] = row
    groups: dict[str, dict] = {}
    for src in sources:
        if src not in by_source:
            raise KeyError(f"source not found: {src}")
        row = by_source[src]
        sts = parse_statements(row["context"])
        key = hashlib.md5(row["context"].encode("utf-8")).hexdigest()[:12]
        g = groups.setdefault(key, {"key": key, "sts": sts, "context": row["context"], "sources": []})
        qs = []
        for i, (q, ans) in enumerate(zip(row["questions"], row["answers"])):
            if limit_questions and i >= limit_questions:
                break
            gold = str(ans[0]) if len(ans) else ""
            qs.append((i, str(q), gold))
        g["sources"].append({"source": src, "questions": qs})
    return groups


def build_elm_contexts(sts, queries, budget):
    tmp = tempfile.mkdtemp(prefix="elm_mab_qwen_")
    try:
        svc = ELMService(root=tmp, enabled=True)
        sid = "mab_" + hashlib.md5("\n".join(t for _, t in sts).encode("utf-8")).hexdigest()[:8]
        now0 = 1_780_000_000
        for idx, text in sts:
            subj, obj = split_relation(text)
            svc.write(sid, "world_fact", {
                "concepts": ["世界事实"], "text": f"{idx}. {text}", "subject": subj,
                "relation": subj, "object": obj, "version": idx,
            }, session=f"chunk{idx // 100}", scope="teacher", ts=now0 + idx * 60, idem=f"stmt-{idx}")
        svc.consolidate(sid, "full_pilot", now=now0 + len(sts) * 60)
        rows = []
        for i, (q, _) in enumerate(queries):
            now_q = now0 + len(sts) * 60 + i + 1
            b = retrieve_bundle(sid, {"concepts": ["世界事实"], "query": q}, consumer="tutor",
                                viewer="student", now=now_q, root=svc.root)
            text, used, truncated = trim_budget(render_bundle(b), budget)
            rows.append({"text": text, "tokens": used, "truncated": truncated})
        return rows
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def build_bm25_contexts(sts, queries, budget):
    bm = BM25Index(sts)
    rows = []
    for q, _ in queries:
        raw = "\n".join(bm.top(q, 8))
        text, used, truncated = trim_budget(raw, budget)
        rows.append({"text": text, "tokens": used, "truncated": truncated})
    return rows


def _build_reme_sync(sts, queries, budget, note_size: int = 5):
    ws = Path(tempfile.mkdtemp(prefix="reme_mab_qwen_"))
    try:
        async def _run():
            app = await v4h._reme_open_app(ws)
            try:
                for c, start in enumerate(range(0, len(sts), note_size)):
                    chunk = sts[start:start + note_size]
                    content = "\n".join(f"{idx}. {text}" for idx, text in chunk) + "\n"
                    await v4h._reme_job(
                        app, "write",
                        path=f"daily/2026-12-22/chunk{c:03d}.md",
                        name=f"chunk{c:03d}",
                        description=f"FactConsolidation world facts statements {start + 1}-{start + len(chunk)}",
                        content=content,
                    )
            finally:
                await v4h._reme_close_app(app)
            app = await v4h._reme_open_app(ws)
            try:
                rows = []
                for q, _ in queries:
                    # 细粒度陈述级文件（默认5条/文件），避免粗chunk在预算截断时把目标事实切掉
                    resp = await v4h._reme_job(app, "search", query=q, limit=20)
                    meta = getattr(resp, "metadata", None) or {}
                    results = meta.get("results") or []
                    if not results and getattr(resp, "answer", None):
                        results = [{"text": str(resp.answer), "path": ""}]
                    raw = "\n".join(str(r.get("text") or "") for r in results if r.get("text"))
                    text, used, truncated = pack_complete_lines(raw, budget)
                    rows.append({"text": text, "tokens": used, "truncated": truncated,
                                 "n_hits": len(results)})
                return rows
            finally:
                await v4h._reme_close_app(app)
        return asyncio.run(_run())
    finally:
        shutil.rmtree(ws, ignore_errors=True)


def build_grepmem_contexts(sts, queries, budget):
    if str(v4h.GREPMEM_DIR) not in sys.path:
        sys.path.insert(0, str(v4h.GREPMEM_DIR))
    from agents.common import grep_history
    history = []
    for idx, text in sts:
        history.append(f"[fact {idx}]\n{text}\n")

    def terms_for(query: str) -> list[str]:
        toks = [w.lower() for w in re.findall(r"[A-Za-z0-9]{2,}", query)]
        return list(dict.fromkeys(t for t in toks if t and t not in EN_STOP))

    rows = []
    for q, _ in queries:
        terms = terms_for(q)
        df = {t: sum(1 for h in history if re.search(r"\b" + re.escape(t) + r"\b", h, re.I)) for t in terms}
        valid = [t for t in terms if df[t] > 0]
        if valid:
            min_df = min(df[t] for t in valid)
            # 只用提问中真正有区分度的词：允许比最稀有词高3倍以内且不超过语料10%；
            # 避免 associated/famous 等高频关系词把match列表灌满，返回到doc order前30条后丢掉后文事实。
            ranked = [t for t in valid if df[t] <= max(2, min(int(0.1 * len(history)), 3 * min_df))]
            if not ranked:
                ranked = [t for t in valid if df[t] <= max(2, int(0.5 * len(history)))]
            ranked = sorted(ranked, key=lambda t: (df[t], -len(t)))[:3]
        else:
            ranked = []
        pat = "|".join(r"\b" + re.escape(t) + r"\b" for t in ranked) if ranked else "(?!x)x"
        # 事实陈述已是单行原子文本，context_lines=0 避免把相邻无关事实粘进候选；
        # 按整行装包，避免预算截断切断一条事实。
        out = grep_history(history, pat, max_matches=30, offset=0, context_lines=0)
        text, used, truncated = pack_complete_lines(out, budget)
        rows.append({"text": text, "tokens": used, "truncated": truncated,
                     "pattern": pat, "pattern_terms": ranked})
    return rows


def build_group_contexts(group: dict, systems: list[str], budget: int):
    sts = group["sts"]
    queries = []
    source_index = []
    for s in group["sources"]:
        for idx, q, gold in s["questions"]:
            queries.append((q, gold))
            source_index.append((s["source"], idx))
    out = {"group_key": group["key"], "n_statements": len(sts), "budget_tokens": budget,
           "systems": {}, "rows": {s["source"]: [] for s in group["sources"]}}
    for sysname in systems:
        t0 = time.time()
        print(f"[contexts] group={group['key']} n_stmts={len(sts)} system={sysname} queries={len(queries)}", flush=True)
        if sysname == "elm":
            built = build_elm_contexts(sts, queries, budget)
        elif sysname == "bm25":
            built = build_bm25_contexts(sts, queries, budget)
        elif sysname == "reme":
            built = _build_reme_sync(sts, queries, budget)
        elif sysname == "grepmem":
            built = build_grepmem_contexts(sts, queries, budget)
        else:
            raise ValueError(f"unknown system: {sysname}")
        out["systems"][sysname] = {
            "n_queries": len(built),
            "avg_tokens": round(sum(x["tokens"] for x in built) / max(1, len(built)), 1),
            "max_tokens": max((x["tokens"] for x in built), default=0),
            "truncated_queries": sum(1 for x in built if x["truncated"]),
            "build_seconds": round(time.time() - t0, 1),
        }
        for (src, idx), (q, gold), b in zip(source_index, queries, built):
            out["rows"][src].append({"idx": idx, "question": q, "gold": gold,
                                     "system": sysname, **b})
        print(f"[contexts] done group={group['key']} system={sysname} {out['systems'][sysname]}", flush=True)
    # 按 source -> idx -> system 重组，便于后续读取
    packed = {"group_key": group["key"], "n_statements": len(sts), "budget_tokens": budget,
              "systems": out["systems"], "rows": {}}
    acc = {}
    for src, rows in out["rows"].items():
        for r in rows:
            key = r["idx"]
            acc.setdefault((src, key), {"idx": r["idx"], "question": r["question"], "gold": r["gold"],
                                        "contexts": {}})["contexts"][r["system"]] = {
                k: v for k, v in r.items() if k not in ("idx", "question", "gold", "system")
            }
    for (src, idx), r in acc.items():
        packed["rows"].setdefault(src, []).append(r)
    for src in packed["rows"]:
        packed["rows"][src].sort(key=lambda x: x["idx"])
    return packed


def ask(client, model: str, context: str, question: str, retries: int = 6) -> str:
    user = f"Memory context:\n{context}\n\nQuestion: {question}\nAnswer:"
    last = None
    for attempt in range(retries):
        try:
            resp = client.chat.completions.create(
                model=model, temperature=0, max_tokens=128,
                messages=[{"role": "system", "content": SYSTEM_PROMPT},
                          {"role": "user", "content": user}],
                extra_body={"enable_thinking": False},
            )
            content = (resp.choices[0].message.content or "").strip()
            if not content:
                raise RuntimeError(f"empty content finish_reason={resp.choices[0].finish_reason}")
            return content
        except Exception as exc:  # noqa: BLE001
            last = exc
            msg = f"{type(exc).__name__}: {exc}"
            wait = 4 * (attempt + 1) + (os.getpid() % 3)
            if "429" in msg or "RateLimit" in msg or "rate" in msg.lower() or "timeout" in msg.lower():
                wait *= 2
            if attempt < retries - 1:
                time.sleep(wait)
                continue
            raise
    raise RuntimeError(f"API 调用失败: {last}")


def load_answers(path: Path) -> dict[str, dict]:
    done = {}
    if not path.exists():
        return done
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        try:
            r = json.loads(line)
        except ValueError:
            continue
        if r.get("answer") and not r.get("error"):
            done[f"{r['source']}::{r['system']}::{r['idx']}"] = r
    return done


def run_qa(contexts_by_group: dict, sources: list[str], systems: list[str], out_dir: Path,
           provider: str, model_override: str, workers: int, limit: int = 0):
    load_dotenv(ROOT / ".env")
    if provider == "siliconflow":
        base, key = os.getenv("SILICONFLOW_BASE_URL"), os.getenv("SILICONFLOW_API_KEY")
        model = model_override or os.getenv("COACH_MODEL") or "Qwen/Qwen3-8B"
    else:
        base, key = os.getenv("BASE_URL"), os.getenv("API_KEY")
        model = model_override or os.getenv("MODEL")
    if not (base and key and model):
        raise RuntimeError(f"缺少 {provider} 的 base/key/model 配置")
    client = OpenAI(base_url=base, api_key=key, timeout=90, max_retries=0)

    jobs = []
    for src in sources:
        group = contexts_by_group[src]
        for row in group["rows"][src]:
            for sysname in systems:
                ctx = row["contexts"].get(sysname)
                if ctx is None:
                    continue
                jobs.append((src, sysname, row["idx"], row["question"], row["gold"], ctx))
    if limit:
        # 仅用于 smoke：每个 source×system 取前 limit 条
        buckets = {}
        for j in jobs:
            buckets.setdefault((j[0], j[1]), []).append(j)
        jobs = [x for k in buckets for x in buckets[k][:limit]]
    ans_path = out_dir / ("answers_smoke.jsonl" if limit else "answers.jsonl")
    done = load_answers(ans_path)
    pending = [j for j in jobs if f"{j[0]}::{j[1]}::{j[2]}" not in done]
    print(json.dumps({"provider": provider, "model": model, "jobs": len(jobs), "already_done": len(jobs) - len(pending),
                      "pending": len(pending), "workers": workers}, ensure_ascii=False), flush=True)
    t0 = time.time()
    if pending:
        ans_path.parent.mkdir(parents=True, exist_ok=True)
        fh = ans_path.open("a", encoding="utf-8")

        def work(job):
            src, sysname, idx, question, gold, ctx = job
            t = time.time()
            rec = {"source": src, "system": sysname, "idx": idx, "question": question, "gold": gold,
                   "model": model, "context_tokens": ctx.get("tokens")}
            try:
                ans = ask(client, model, ctx["text"], question)
                rec["answer"], rec["error"] = ans, ""
            except Exception as exc:  # noqa: BLE001
                rec["answer"], rec["error"] = "", f"{type(exc).__name__}: {exc}"
            rec["latency"] = round(time.time() - t, 2)
            with _LOCK:
                fh.write(json.dumps(rec, ensure_ascii=False) + "\n")
                fh.flush()
                os.fsync(fh.fileno())
            return rec

        completed = errors = 0
        with ThreadPoolExecutor(max_workers=max(1, workers)) as ex:
            futs = [ex.submit(work, j) for j in pending]
            for fut in as_completed(futs):
                rec = fut.result()
                completed += 1
                if rec.get("error"):
                    errors += 1
                if completed % 10 == 0 or completed == len(futs):
                    print(json.dumps({"progress": completed, "total": len(futs), "errors": errors,
                                      "elapsed_s": round(time.time() - t0, 1)}, ensure_ascii=False), flush=True)
        fh.close()


def summarize(contexts_by_group: dict, sources: list[str], systems: list[str], out_dir: Path,
              answers_path: Path, model: str):
    done = load_answers(answers_path)
    results_dir = out_dir / "results"
    results_dir.mkdir(parents=True, exist_ok=True)
    summary = {}
    for src in sources:
        group = contexts_by_group[src]
        rows = group["rows"][src]
        cases = []
        system_metrics = {}
        for sysname in systems:
            preds = {}
            for row in rows:
                rec = done.get(f"{src}::{sysname}::{row['idx']}")
                if rec:
                    preds[row["idx"]] = rec
            n = len(rows)
            correct = 0
            errors = 0
            for row in rows:
                rec = preds.get(row["idx"], {})
                goldn = norm(row["gold"])
                pred = rec.get("answer", "")
                err = rec.get("error", "")
                ok = bool(goldn) and goldn in norm(pred) and "unknown" not in pred.lower() and not err
                correct += int(ok)
                errors += int(bool(err))
                cases.append({"source": src, "system": sysname, "idx": row["idx"],
                              "question": row["question"], "gold": row["gold"],
                              "context_tokens": row["contexts"].get(sysname, {}).get("tokens"),
                              "prediction": pred, "error": err, "correct": ok})
            answered = n - errors
            system_metrics[sysname] = {
                "qa_accuracy": round(correct / max(1, n), 4),
                "qa_accuracy_answered_only": round(correct / max(1, answered), 4) if answered else None,
                "correct": correct, "n_questions": n, "errors": errors,
            }
        results = {"dataset": "MemoryAgentBench Conflict_Resolution", "source": src,
                   "n_statements": group["n_statements"], "n_questions": len(rows),
                   "model": model, "budget_tokens": group["budget_tokens"],
                   "metrics": system_metrics, "cases": cases}
        (results_dir / f"full_{src}.json").write_text(json.dumps(results, ensure_ascii=False, indent=2) + "\n",
                                                      encoding="utf-8")
        summary[src] = system_metrics

    lines = ["# MemoryAgentBench Conflict Resolution — ELM / BM25 / ReMe / GrepMem", "",
             f"- 答题模型：`{model}`（thinking disabled, temperature=0）",
             "- 指标：exact-match substring accuracy，UNKNOWN/接口错误计为错误；同时报告 errors",
             "- 上下文预算：2048 estimated tokens（ceil(0.82*chars)，所有系统统一截断）", "",
             "| 子集 | 系统 | 准确率 | 正确/题数 | errors | 已答题准确率 |",
             "|---|---|---:|---:|---:|---:|"]
    for src in sources:
        for sysname in systems:
            m = summary[src][sysname]
            lines.append(f"| {src} | {sysname} | {m['qa_accuracy']*100:.1f}% | {m['correct']}/{m['n_questions']} | "
                         f"{m['errors']} | {m['qa_accuracy_answered_only']*100:.1f}% |")
    (out_dir / "summary.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    (out_dir / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n",
                                          encoding="utf-8")
    print("\n".join(lines), flush=True)
    return summary


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--sources", default=",".join(DEFAULT_SOURCES))
    ap.add_argument("--systems", default=",".join(DEFAULT_SYSTEMS))
    ap.add_argument("--budget-tokens", type=int, default=2048)
    ap.add_argument("--out-dir", default=str(OUT_DIR))
    ap.add_argument("--provider", choices=["siliconflow", "main"], default="siliconflow")
    ap.add_argument("--model", default="")
    ap.add_argument("--workers", type=int, default=3)
    ap.add_argument("--limit", type=int, default=0, help="smoke only: each source×system first N")
    ap.add_argument("--build-contexts", action="store_true")
    ap.add_argument("--run-qa", action="store_true")
    ap.add_argument("--all", action="store_true")
    ap.add_argument("--rebuild-contexts", action="store_true")
    args = ap.parse_args()
    if not (args.build_contexts or args.run_qa or args.all):
        args.all = True

    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    sources = [x.strip() for x in args.sources.split(",") if x.strip()]
    systems = [x.strip() for x in args.systems.split(",") if x.strip()]
    load_dotenv(ROOT / ".env")
    model = args.model or (os.getenv("COACH_MODEL") or "Qwen/Qwen3-8B" if args.provider == "siliconflow" else os.getenv("MODEL"))

    groups = load_grouped_sources(sources, limit_questions=args.limit)
    contexts_by_group = {}
    for key, group in groups.items():
        ctx_file = out_dir / f"contexts_{key}.json"
        need = args.build_contexts or args.all or not ctx_file.exists()
        if args.rebuild_contexts and ctx_file.exists():
            ctx_file.unlink()
            need = True
        if need and not ctx_file.exists():
            packed = build_group_contexts(group, systems, args.budget_tokens)
            ctx_file.write_text(json.dumps(packed, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        if ctx_file.exists():
            packed = json.loads(ctx_file.read_text(encoding="utf-8"))
            # 如果本次要求了新的 system 但缓存里没有，补建
            missing = [s for s in systems if s not in packed.get("systems", {})]
            if missing:
                packed = build_group_contexts(group, systems, args.budget_tokens)
                ctx_file.write_text(json.dumps(packed, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
            for src in packed["rows"]:
                contexts_by_group[src] = packed

    if args.run_qa or args.all:
        answers_path = out_dir / ("answers_smoke.jsonl" if args.limit else "answers.jsonl")
        run_qa(contexts_by_group, sources, systems, out_dir, args.provider, args.model,
               args.workers, limit=args.limit)
        summarize(contexts_by_group, sources, systems, out_dir, answers_path, model)


if __name__ == "__main__":
    main()