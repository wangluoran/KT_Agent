"""v4 物理长教学记录记忆评测统一 harness（只构建交付上下文，不调用任何外部 API）。

实现 docs/v4_memory_eval_protocol.md 的最小可复现版本：
- 全部系统吃同一份 canonical documents（记录正文 + 课堂纪要），不带 gold/reference/scoring；
- 统一 8192 token 启发式预算（ceil(0.82 * chars)），所有系统实际交付不得超过预算；
- 支持 bm25 / recent / elm_offline / reme_native / grepmem_grep；
- 不包含 full_ledger；
- 输出每个查询的交付 token、概念命中与证据课次命中诊断，供后续接答题模型与评分器。

用法：
  python scripts/v4_memory_harness.py --limit-cases 1 --systems bm25,recent,elm_offline,reme_native,grepmem_grep --out reports/v4_memory_protocol/pilot.json
"""
from __future__ import annotations

import argparse
import asyncio
import contextlib
import io
import json
import math
import os
import re
import shutil
import sys
import tempfile
import time
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

DATA = ROOT / "data" / "evaluation" / "kt_agent_physics_long_teaching_v4" / "dataset.json"
DEFAULT_OUT = ROOT / "reports" / "v4_memory_protocol" / "pilot.json"
REME_DIR = Path(os.environ.get("REME_HOME", r"C:\Users\15515\Desktop\harness\ReMe"))
GREPMEM_DIR = Path(os.environ.get("GREPMEM_HOME", r"C:\Users\15515\Desktop\harness\GrepMem\GrepMem"))
FACTOR = 0.82  # 与 v4 元数据 estimated_tokens_heuristic 保持一致：ceil(0.82 * chars)
_BIGRAM = re.compile(r"[\u4e00-\u9fffA-Za-z0-9]+")


def est_tokens(text: str) -> int:
    return max(1, int(math.ceil(len(str(text or "")) * FACTOR)))


def tokens(text: str) -> list[str]:
    out: list[str] = []
    for seg in _BIGRAM.findall(str(text or "")):
        if re.fullmatch(r"[\u4e00-\u9fff]+", seg):
            if len(seg) == 1:
                out.append(seg)
            else:
                out.extend(seg[i:i + 2] for i in range(len(seg) - 1))
        else:
            out.append(seg.lower())
    return out


def build_docs(case: dict) -> list[dict]:
    docs: list[dict] = []
    order = 0
    for sess in case["record"]["sessions"]:
        s = int(str(sess["session_id"]).split("_s")[1])
        docs.append({
            "doc_id": f"{case['id']}_s{s:02d}_summary",
            "session": s,
            "student": case["student"],
            "concept": "课堂纪要",
            "kind": "summary",
            "text": sess["summary"],
            "order": order,
        })
        order += 1
        for r in sess["records"]:
            docs.append({
                "doc_id": f"{case['id']}_s{s:02d}_{r['id']}",
                "session": s,
                "student": r.get("student", case["student"]),
                "concept": r.get("concept", ""),
                "kind": "record",
                "text": r["text"],
                "order": order,
            })
            order += 1
    return docs


def pack_ranked(docs: list[dict], budget: int) -> tuple[str, int]:
    parts: list[str] = []
    used = 0
    for d in docs:
        c = est_tokens(d["text"])
        if used + c > budget:
            continue
        parts.append(d["text"])
        used += c
    return "\n\n".join(parts), used


def trim_text(text: str, budget: int) -> tuple[str, int, bool]:
    max_chars = int(budget / FACTOR)
    if len(text) <= max_chars:
        return text, est_tokens(text), False
    trimmed = text[:max_chars]
    return trimmed, est_tokens(trimmed), True


def pack_elm_lines(text: str, budget: int) -> tuple[str, int, bool]:
    """Pack complete ELM bundle lines (state rows / evidence rows) without
    cutting a source record mid-sentence. Mirrors pack_ranked's skip-if-overflow
    semantics instead of raw string slicing."""
    max_chars = int(budget / FACTOR)
    kept, used, chars = [], 0, 0
    for line in text.split("\n"):
        cost = est_tokens(line)
        extra = len(line) + (1 if kept else 0)
        if used + cost > budget or chars + extra > max_chars:
            continue
        kept.append(line)
        used += cost
        chars += extra
    return "\n".join(kept), used, False


def bm25_rows(docs: list[dict], query: str) -> list[dict]:
    docs_tokens = [tokens(d["text"]) for d in docs]
    n = len(docs_tokens)
    avgdl = sum(len(d) for d in docs_tokens) / max(1, n)
    df = Counter()
    for d in docs_tokens:
        df.update(set(d))
    q = tokens(query)
    scored = []
    for i, (doc, d) in enumerate(zip(docs, docs_tokens)):
        tf = Counter(d)
        score = 0.0
        for term in q:
            if term not in tf:
                continue
            idf = math.log(1.0 + (n - df[term] + 0.5) / (df[term] + 0.5))
            denom = tf[term] + 1.5 * (0.25 + 0.75 * len(d) / max(avgdl, 1e-9))
            score += idf * (tf[term] * 2.5 / denom)
        scored.append((score, i))
    scored.sort(key=lambda x: (-x[0], -x[1]))
    return [docs[i] for _, i in scored]


def diagnostics(query: dict, text: str) -> dict:
    concepts = query.get("focus_concepts") or []
    evidence = query.get("evidence_sessions") or []
    concept_hit = any(c and c in text for c in concepts)
    evidence_hit = None
    if evidence:
        evidence_hit = any(
            re.search(rf"第\s*{int(s)}\s*(?:次课|周|节课|次)", text) is not None
            for s in evidence
        )
    return {"focus_concept_hit": bool(concept_hit), "evidence_session_hit": evidence_hit}


def run_non_elm(case: dict, queries: list[dict], budget: int) -> dict[str, list[dict]]:
    docs = build_docs(case)
    out = {}
    for q in queries:
        ranked = bm25_rows(docs, q["query"])
        # 去掉所有 BM25 得分为 0 的检索结果时也保持稳定：按原排序取到预算
        text, used = pack_ranked(ranked, budget)
        diag = diagnostics(q, text)
        out.setdefault("bm25", []).append({
            "query_id": q["id"], "category": q["category"], "tokens": used,
            "budget_utilization": round(used / budget, 4), "truncated": False,
            "retrieval": "bm25_char_bigram_record_level", **diag, "delivered_text": text,
        })
        recent_docs = sorted(docs, key=lambda d: (d["session"], d["order"]), reverse=True)
        text2, used2 = pack_ranked(recent_docs, budget)
        diag2 = diagnostics(q, text2)
        out.setdefault("recent", []).append({
            "query_id": q["id"], "category": q["category"], "tokens": used2,
            "budget_utilization": round(used2 / budget, 4), "truncated": False,
            "retrieval": "recent_records_and_summaries", **diag2, "delivered_text": text2,
        })
    return out


def run_elm(case: dict, queries: list[dict], budget: int) -> tuple[list[dict], dict]:
    from kt.elm.extraction import build_event_kwargs
    from kt.elm.hybrid import HybridMemoryRetriever
    from kt.elm.retrieve import render_bundle
    from kt.elm.schema import make_event
    from kt.elm.service import ELMService

    docs = build_docs(case)
    tmp = Path(tempfile.mkdtemp(prefix=f"v4elm_{case['id']}_"))

    def offline_store(_name):
        raise RuntimeError("offline_no_vector_store")

    retriever = HybridMemoryRetriever(
        tmp, embedder=None, store_factory=offline_store,
        max_chunks=48, max_chars=int(budget / FACTOR), candidate_k=60,
    )
    svc = ELMService(root=tmp, enabled=True, hybrid_retriever=retriever)
    sid = case["id"]
    base_ts = 1_780_000_000
    t0 = time.time()
    events = []
    for idx, d in enumerate(docs):
        spec = build_event_kwargs(d["text"], d["concept"], d["student"], doc_id=d["doc_id"],
                                  kind=d["kind"], target_student=case["student"])
        events.append(make_event(
            sid, spec["type"], spec["payload"],
            session=f"s{d['session']:02d}", source={}, scope="class",
            ts=base_ts + d["session"] * 1000 + (idx % 900),
            idem=d["doc_id"], evidence=spec["evidence"],
        ))
    svc.write_many(sid, events)
    ingest_seconds = round(time.time() - t0, 2)
    now = base_ts + 40000
    rows: list[dict] = []
    try:
        for q in queries:
            bundle = svc.bundle(sid, {"query": q["query"], "concepts": []}, consumer="tutor",
                                viewer="teacher", now=now)
            rendered = render_bundle(bundle)
            pre_tokens = est_tokens(rendered)
            text, used, truncated = pack_elm_lines(rendered, budget)
            diag = diagnostics(q, text)
            nm_ev = len(bundle.get("retrieved_evidence") or [])
            rows.append({
                "query_id": q["id"], "category": q["category"], "tokens": used,
                "budget_utilization": round(used / budget, 4), "truncated": truncated,
                "pre_trim_tokens": pre_tokens, "retrieved_evidence_count": nm_ev,
                "learning_route": (bundle.get("learning_state") or {}).get("route"),
                "structured_state_beliefs": len((bundle.get("learning_state") or {}).get("beliefs") or []),
                "dense_status": (bundle.get("retrieval") or {}).get("dense_status"),
                "recency_policy": (bundle.get("retrieval") or {}).get("recency_policy"),
                "retrieval": (bundle.get("retrieval") or {}).get("mode"),
                **diag, "delivered_text": text,
            })
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    info = {"n_docs": len(docs), "ingest_seconds": ingest_seconds}
    return rows, info


def run_grepmem(case: dict, queries: list[dict], budget: int) -> tuple[list[dict], dict]:
    if str(GREPMEM_DIR) not in sys.path:
        sys.path.insert(0, str(GREPMEM_DIR))
    from agents.common import grep_history

    docs = build_docs(case)
    history: list[str] = []
    for i, d in enumerate(docs):
        header = (f"[turn {i} session={d['session']} student={d['student']} "
                  f"concept={d['concept']} kind={d['kind']} doc={d['doc_id']}]")
        history.append(header + "\n" + d["text"] + "\n")

    def query_terms(query: str) -> list[str]:
        terms: list[str] = []
        for span in re.findall(r"[\u4e00-\u9fff]{2,}", query):
            terms.extend(span[i:i + 2] for i in range(len(span) - 1))
        terms.extend(w.lower() for w in re.findall(r"[A-Za-z0-9]{2,}", query))
        stop = {"什么", "怎么", "哪一", "一个", "一下", "需要", "请给", "给出", "最近", "具体",
                "现在", "如果", "应该", "包含", "以及", "针对", "结合", "长期", "表现", "偏好"}
        return list(dict.fromkeys(t for t in terms if t not in stop))

    def pattern_for(query: str) -> tuple[str, list[str]]:
        terms = query_terms(query)
        df = {t: sum(1 for h in history if t in h.lower()) for t in terms}
        ranked = sorted((t for t in terms if 0 < df[t] <= max(2, int(0.9 * len(history)))),
                        key=lambda t: (-df[t], -len(t)))[:4]
        if not ranked:
            return "(?!x)x", []
        return "|".join(re.escape(t) for t in ranked), ranked

    rows: list[dict] = []
    for q in queries:
        pat, used_terms = pattern_for(q["query"])
        out = grep_history(history, pat, max_matches=30, offset=0, context_lines=1)
        pre_tokens = est_tokens(out)
        text, used, truncated = trim_text(out, budget)
        diag = diagnostics(q, text)
        rows.append({
            "query_id": q["id"], "category": q["category"], "tokens": used,
            "budget_utilization": round(used / budget, 4), "truncated": truncated,
            "pre_trim_tokens": pre_tokens, "pattern": pat, "pattern_terms": used_terms,
            "retrieval": "grepmem_grep_history_deterministic_pattern",
            **diag, "delivered_text": text,
        })
    info = {"n_history_entries": len(history), "policy_note": "deterministic query-bigram pattern; no RL policy model"}
    return rows, info


async def _reme_open_app(ws: Path):
    if str(REME_DIR) not in sys.path:
        sys.path.insert(0, str(REME_DIR))
    from loguru import logger
    from reme.core.application import Application
    from reme.components.service.cli_service import prepare_start_config
    kw = prepare_start_config({"config": "default", "workspace_dir": str(ws)})
    kw["environment"] = {}
    app = Application(**kw)
    with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
        await app.start()
    try:
        logger.remove()
    except Exception:
        pass
    return app


async def _reme_close_app(app):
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


async def _reme_job(app, job_name, **kwargs):
    with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
        return await app.run_job(job_name, **kwargs)


def run_reme(case: dict, queries: list[dict], budget: int) -> tuple[list[dict], dict]:
    docs = build_docs(case)
    ws = Path(tempfile.mkdtemp(prefix=f"v4reme_{case['id']}_"))
    sessions: dict[int, list[dict]] = {}
    for d in docs:
        sessions.setdefault(int(d["session"]), []).append(d)
    notes: dict[int, str] = {}
    for s in sorted(sessions):
        items = sorted(sessions[s], key=lambda x: x["order"])
        notes[s] = "\n\n".join(x["text"] for x in items) + "\n"

    async def _run():
        t0 = time.time()
        app = await _reme_open_app(ws)
        try:
            for s in sorted(notes):
                await _reme_job(
                    app, "write",
                    path=f"daily/2026-12-22/s{s:02d}.md",
                    name=f"s{s:02d}",
                    description=f"{case['student']} 物理课堂记录 第{s}次课",
                    content=notes[s],
                )
        finally:
            await _reme_close_app(app)
        ingest_s = round(time.time() - t0, 2)
        rows: list[dict] = []
        app = await _reme_open_app(ws)
        try:
            for q in queries:
                resp = await _reme_job(app, "search", query=q["query"], limit=20)
                meta = getattr(resp, "metadata", None) or {}
                results = meta.get("results") or []
                if not results and getattr(resp, "answer", None):
                    results = [{"text": str(resp.answer), "path": ""}]
                raw = "\n".join(str(r.get("text") or "") for r in results if r.get("text"))
                pre_tokens = est_tokens(raw)
                text, used, truncated = trim_text(raw, budget)
                diag = diagnostics(q, text)
                rows.append({
                    "query_id": q["id"], "category": q["category"], "tokens": used,
                    "budget_utilization": round(used / budget, 4), "truncated": truncated,
                    "pre_trim_tokens": pre_tokens, "n_hits": len(results),
                    "retrieval": "reme_file_native_search_no_llm",
                    **diag, "delivered_text": text,
                })
        finally:
            await _reme_close_app(app)
        return rows, {"n_docs": len(docs), "n_notes": len(notes), "ingest_seconds": ingest_s}

    try:
        return asyncio.run(_run())
    finally:
        shutil.rmtree(ws, ignore_errors=True)


def summarize(rows: list[dict], budget: int) -> dict:
    n = len(rows)
    if not n:
        return {"n_queries": 0}
    ev_rows = [r for r in rows if r.get("evidence_session_hit") is not None]
    return {
        "n_queries": n,
        "avg_delivered_tokens": round(sum(r["tokens"] for r in rows) / n, 1),
        "max_delivered_tokens": max(r["tokens"] for r in rows),
        "avg_budget_utilization": round(sum(r["budget_utilization"] for r in rows) / n, 4),
        "focus_concept_hit_rate": round(sum(1 for r in rows if r["focus_concept_hit"]) / n, 4),
        "evidence_session_hit_rate": (round(sum(1 for r in ev_rows if r["evidence_session_hit"]) / len(ev_rows), 4)
                                      if ev_rows else None),
        "truncated_queries": sum(1 for r in rows if r.get("truncated")),
        "over_budget_queries": sum(1 for r in rows if r["tokens"] > budget),
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dataset", default=str(DATA))
    ap.add_argument("--budget-tokens", type=int, default=8192)
    ap.add_argument("--systems", default="bm25,recent,elm_offline,reme_native,grepmem_grep")
    ap.add_argument("--limit-cases", type=int, default=0)
    ap.add_argument("--case-ids", default="")
    ap.add_argument("--out", default=str(DEFAULT_OUT))
    args = ap.parse_args()

    dataset = json.loads(Path(args.dataset).read_text(encoding="utf-8"))
    cases = dataset["cases"]
    if args.case_ids:
        wanted = {x.strip() for x in args.case_ids.split(",") if x.strip()}
        cases = [c for c in cases if c["id"] in wanted]
    elif args.limit_cases > 0:
        cases = cases[:args.limit_cases]
    systems = [x.strip() for x in args.systems.split(",") if x.strip()]
    budget = args.budget_tokens

    all_rows: dict[str, list[dict]] = {s: [] for s in systems}
    elm_infos = []
    reme_infos = []
    grepmem_infos = []
    for case in cases:
        queries = case["queries"]
        non_elm = run_non_elm(case, queries, budget) if any(s in systems for s in ("bm25", "recent")) else {}
        for s in ("bm25", "recent"):
            if s in systems and s in non_elm:
                all_rows[s].extend(non_elm[s])
        if "elm_offline" in systems:
            rows, info = run_elm(case, queries, budget)
            all_rows["elm_offline"].extend(rows)
            elm_infos.append({"case_id": case["id"], **info})
        if "reme_native" in systems:
            rows, info = run_reme(case, queries, budget)
            all_rows["reme_native"].extend(rows)
            reme_infos.append({"case_id": case["id"], **info})
        if "grepmem_grep" in systems:
            rows, info = run_grepmem(case, queries, budget)
            all_rows["grepmem_grep"].extend(rows)
            grepmem_infos.append({"case_id": case["id"], **info})

    summary = {s: summarize(rows, budget) for s, rows in all_rows.items() if rows}
    result = {
        "dataset": dataset["dataset_name"],
        "protocol": "docs/v4_memory_eval_protocol.md",
        "budget_tokens": budget,
        "token_estimator": "ceil(0.82 * chars) shared across all systems; heuristic, not model tokenizer",
        "cases_tested": [c["id"] for c in cases],
        "n_cases_tested": len(cases),
        "systems": summary,
        "elm_ingest": elm_infos,
        "reme_ingest": reme_infos,
        "grepmem_info": grepmem_infos,
        "rows": all_rows,
    }
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({k: v for k, v in result.items() if k != "rows"},
                     ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()