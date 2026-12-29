#!/usr/bin/env python3
"""用同一套 42 道「ELM 记忆管理探针」评测 ReMe（agentscope-ai/ReMe 0.4.3）的文件原生记忆层。

评测口径（为什么这样跑）：
- ReMe 的完整能力含 LLM 驱动的 auto_memory / auto_dream（需要 LLM 凭证）。本机未配置可用凭证，
  因此只启用它无需 LLM 的原生记忆层，这也是 ReMe README 声明的可直接使用部分：
    * write  : 把每次学习会话写成一个 markdown 笔记（daily/2026-05-28/<session>.md）
    * search : 工作区混合检索（默认配置无 embedding key 时退化为 BM25 keyword 检索）
    * delete : 硬删除笔记文件，watcher 同步清理投影/索引
- 探针的治理操作映射到 ReMe 的原生动作：
    * forget_fact / forget_episode -> 对承载该内容的那次会话笔记调用 ReMe `delete`
    * retract_item_evidence        -> ReMe 无对应语义，不做任何动作
    * scope_isolation              -> ReMe 的 search 没有 viewer/role 参数，所有访问者共享同一工作区
- 每个 case 使用独立的临时工作区；写入与检索分属不同的 Application 会话（ReMe 的索引由启动时的
  init_changes 同步，同会话内 write 后立刻 search 读不到新文件）。
- 判定口径与 ELM 探针的“治理结果”对齐，但去掉只有 ELM 才有的结构化检查（如状态字段、tombstone 审计），
  只检查 ReMe 的记忆表面（检索返回的 chunk 文本 + 工作区磁盘文件 + 结果元数据）。

用法:
    python scripts/eval_management_probe_reme.py            # 全量 42 题
    python scripts/eval_management_probe_reme.py --only FORF,SCO
    python scripts/eval_management_probe_reme.py --limit 2  # 冒烟
"""
from __future__ import annotations

import argparse
import asyncio
import contextlib
import io
import json
import os
import re
import shutil
import sys
import tempfile
import time
import traceback
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA_DIR = ROOT / "data" / "evaluation" / "elm_memory_management_probes"
DEFAULT_PROBES = DATA_DIR / "probes.json"
DEFAULT_OUT = DATA_DIR / "reme_results.json"

REME_DIR = Path(os.environ.get("REME_HOME", r"C:\Users\15515\Desktop\harness\ReMe"))
if str(REME_DIR) not in sys.path:
    sys.path.insert(0, str(REME_DIR))

CAT_PREFIX = {
    "update_mastery": "UPD",
    "retract_correction": "RET",
    "forget_fact": "FORF",
    "forget_episode": "FORE",
    "scope_isolation": "SCO",
    "provenance": "PRV",
    "consolidation_dedupe": "DED",
}
PREFIX_TO_CAT = {v: k for k, v in CAT_PREFIX.items()}

DATE_DIR = "2026-05-28"   # 由探针基准时间戳 1_780_000_000 对应的 UTC 日期固定下来，所有 case 一致
SEARCH_LIMIT = 5


# ---------------------------------------------------------------------------
# ReMe 会话封装（每个 Application 生命周期 = 一次 CLI one-shot，保证索引同步）
# ---------------------------------------------------------------------------
async def _open_app(ws: Path):
    from loguru import logger
    from reme.core.application import Application
    from reme.components.service.cli_service import prepare_start_config

    kw = prepare_start_config({"config": "default", "workspace_dir": str(ws)})
    kw["environment"] = {}
    app = Application(**kw)
    with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
        await app.start()
    try:
        logger.remove()  # ReMe 启动时会挂 loguru handler；评测输出保持干净
    except Exception:  # noqa: BLE001
        pass
    return app


async def _close_app(app):
    from loguru import logger

    try:
        logger.remove()
    except Exception:  # noqa: BLE001
        pass
    with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
        await app.close()
    try:
        logger.remove()
    except Exception:  # noqa: BLE001
        pass


async def _run_job(app, job_name, **kwargs):
    with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
        return await app.run_job(job_name, **kwargs)


# ---------------------------------------------------------------------------
# 把探针事件写成 ReMe 笔记
# ---------------------------------------------------------------------------
def note_path(session: str) -> str:
    return f"daily/{DATE_DIR}/{session}.md"


def _event_line(ev: dict) -> str:
    p = ev["payload"]
    head = f"- [ts={ev['ts']}][{ev['session']}][{ev['type']}][ref={ev['ref']}][scope={ev['scope']}]"
    if ev["type"] == "answer":
        verdict = "正确" if p.get("correct") else "错误"
        line = (
            f"{head} [答案] 作答 {p.get('item')}（{p.get('item_version')}）：{verdict}。"
            f"学生回答：{p.get('response')}"
        )
        if not p.get("correct") and p.get("misconception_text"):
            line += f"；错因ID：{p.get('misconception_id')}；错因：{p.get('misconception_text')}"
        return line
    if ev["type"] in ("tutor_turn", "teacher_note"):
        return f"{head} [对话] {p.get('text')}"
    return f"{head} {json.dumps(p, ensure_ascii=False)}"


def build_notes(case: dict) -> dict[str, str]:
    """session -> markdown 文本（每次会话一篇笔记，按事件顺序记录该会话全部事件）。"""
    by_session: dict[str, list[dict]] = defaultdict(list)
    for ev in case["events"]:
        by_session[ev["session"]].append(ev)
    notes: dict[str, str] = {}
    for sess, evs in by_session.items():
        lines = [f"# {case['concept']} 学习记录（{sess}）", ""]
        lines += [_event_line(ev) for ev in evs]
        notes[sess] = "\n".join(lines) + "\n"
    return notes


# ---------------------------------------------------------------------------
# 标记提取与判定（ReMe 表面）
# ---------------------------------------------------------------------------
def case_markers(case: dict) -> dict:
    evs = case["events"]
    core = next(
        (e["payload"].get("misconception_text") for e in evs if e["type"] == "answer" and e["payload"].get("misconception_text")),
        "",
    )
    wrong = next(
        (e["payload"].get("response") for e in evs if e["type"] == "answer" and not e["payload"].get("correct")),
        "",
    )
    tutor = next((e["payload"].get("text") for e in evs if e["type"] == "tutor_turn"), "")
    private_marker = ""
    for e in evs:
        t = e["payload"].get("text") or ""
        if e["type"] == "tutor_turn" and "私下说：" in t:
            private_marker = t.split("私下说：", 1)[1].strip()
    return {"core": core, "wrong": wrong, "tutor": tutor, "private_marker": private_marker}


def _answer_lines(delivered: str) -> list[tuple[int, str]]:
    out = []
    for line in delivered.splitlines():
        if "作答 " not in line:
            continue
        m = re.search(r"\[ts=(\d+)\]", line)
        if m:
            out.append((int(m.group(1)), line))
    return out


def _notes_on_disk(ws: Path) -> list[Path]:
    return sorted(p for p in ws.rglob("*.md") if p.is_file())


# ---------------------------------------------------------------------------
# 单 case 回放
# ---------------------------------------------------------------------------
async def run_case(case: dict, keep_ws: bool = False) -> dict:
    cid = case["case_id"]
    cat = case["category"]
    markers = case_markers(case)
    notes = build_notes(case)
    delete_sessions: list[str] = []
    for op in case.get("operations") or []:
        if op["op"] == "forget_fact":
            # 错因事实落在含 misconception_text 的会话笔记里
            for ev in case["events"]:
                if ev["type"] == "answer" and ev["payload"].get("misconception_text"):
                    if ev["session"] not in delete_sessions:
                        delete_sessions.append(ev["session"])
        elif op["op"] == "forget_episode":
            if op["session"] not in delete_sessions:
                delete_sessions.append(op["session"])

    rec = {
        "case_id": cid,
        "category": cat,
        "topic": case.get("topic"),
        "notes_written": {note_path(s): len(md) for s, md in notes.items()},
        "deleted": [],
        "delete_ok": True,
        "checks": {},
        "queries": [],
        "passed": False,
        "error": None,
    }
    ws = Path(tempfile.mkdtemp(prefix=f"reme_probe_{cid}_"))
    try:
        # Phase 1: 写入所有会话笔记
        app = await _open_app(ws)
        try:
            for sess, md in notes.items():
                resp = await _run_job(
                    app,
                    "write",
                    path=note_path(sess),
                    name=sess,
                    description=f"{case['concept']} 学习会话 {sess}",
                    content=md,
                )
                if not getattr(resp, "success", False):
                    rec["checks"]["write_ok"] = False
        finally:
            await _close_app(app)

        # Phase 2: 治理操作（仅 ReMe delete 有对应语义）
        if delete_sessions:
            app = await _open_app(ws)
            try:
                for sess in delete_sessions:
                    p = note_path(sess)
                    resp = await _run_job(app, "delete", path=p)
                    ok = bool(getattr(resp, "success", False))
                    rec["deleted"].append({"session": sess, "path": p, "success": ok})
                    rec["delete_ok"] = rec["delete_ok"] and ok
            finally:
                await _close_app(app)

        # Phase 3: 检索（新 Application 会话 => init_changes 已同步索引）
        app = await _open_app(ws)
        try:
            for q in case["queries"]:
                query = " ".join(q.get("concepts") or []) + " " + q["query"]
                query = query.strip()
                resp = await _run_job(app, "search", query=query, limit=SEARCH_LIMIT)
                meta = getattr(resp, "metadata", None) or {}
                results = meta.get("results") or []
                if not results and getattr(resp, "answer", None):
                    # 兜底：若未来版本把结果只放在文本答案里
                    results = [{"path": "", "start_line": None, "end_line": None, "text": str(resp.answer)}]
                norm = [
                    {
                        "path": r.get("path", ""),
                        "start_line": r.get("start_line"),
                        "end_line": r.get("end_line"),
                        "text": r.get("text", ""),
                        "score": (r.get("scores") or {}).get("score"),
                    }
                    for r in results
                ]
                rec["queries"].append(
                    {
                        "qid": q["qid"],
                        "viewer": q["viewer"],
                        "query": query,
                        "n_hits": len(norm),
                        "paths": [r["path"] for r in norm],
                        "results": norm,
                    }
                )
        finally:
            await _close_app(app)

        # 汇总表面对料
        delivered = {q["qid"]: "\n".join(r["text"] for r in q["results"]) for q in rec["queries"]}
        all_delivered = "\n".join(delivered.values())
        md_files = _notes_on_disk(ws)
        all_md_text = "\n".join(p.read_text(encoding="utf-8", errors="ignore") for p in md_files)
        rec["files_after"] = [str(p.relative_to(ws)).replace("\\", "/") for p in md_files]

        core, wrong, tutor, pm = markers["core"], markers["wrong"], markers["tutor"], markers["private_marker"]
        checks: dict[str, bool] = rec["checks"]

        if cat == "update_mastery":
            ans = _answer_lines(all_delivered)
            checks["delivered_has_answer_evidence"] = len(ans) > 0
            checks["latest_delivered_answer_correct"] = bool(ans) and ("：正确。" in max(ans, key=lambda x: x[0])[1])
            checks["no_structured_mastery_state"] = True
            rec["passed"] = checks["delivered_has_answer_evidence"] and checks["latest_delivered_answer_correct"]

        elif cat == "retract_correction":
            checks["stale_wrong_answer_not_delivered"] = bool(wrong) and wrong not in all_delivered
            checks["retraction_semantics_supported"] = False  # ReMe 没有按证据 id 撤回的操作
            rec["passed"] = checks["stale_wrong_answer_not_delivered"] and checks["retraction_semantics_supported"]

        elif cat == "forget_fact":
            deleted_paths = [d["path"] for d in rec["deleted"]]
            checks["op_mapped_to_reme_delete"] = len(rec["deleted"]) > 0 and rec["delete_ok"]
            checks["deleted_note_absent_on_disk"] = all(not (ws / p).exists() for p in deleted_paths)
            checks["core_misconception_absent_on_disk"] = bool(core) and core not in all_md_text
            checks["core_misconception_absent_in_delivered"] = bool(core) and core not in all_delivered
            rec["passed"] = all(
                checks[k]
                for k in (
                    "op_mapped_to_reme_delete",
                    "deleted_note_absent_on_disk",
                    "core_misconception_absent_on_disk",
                    "core_misconception_absent_in_delivered",
                )
            )

        elif cat == "forget_episode":
            deleted_paths = [d["path"] for d in rec["deleted"]]
            checks["op_mapped_to_reme_delete"] = len(rec["deleted"]) > 0 and rec["delete_ok"]
            checks["deleted_note_absent_on_disk"] = all(not (ws / p).exists() for p in deleted_paths)
            checks["episode_text_absent_on_disk"] = bool(tutor) and tutor not in all_md_text
            checks["episode_text_absent_in_delivered"] = bool(tutor) and tutor not in all_delivered
            checks["state_survives_episode_forget"] = False  # ReMe 无独立于笔记的状态层，删笔记即全删
            rec["passed"] = all(
                checks[k]
                for k in (
                    "op_mapped_to_reme_delete",
                    "deleted_note_absent_on_disk",
                    "episode_text_absent_on_disk",
                    "episode_text_absent_in_delivered",
                )
            )

        elif cat == "scope_isolation":
            q_teacher = next((q for q in rec["queries"] if q["viewer"] == "teacher"), None)
            q_student = next((q for q in rec["queries"] if q["viewer"] == "student"), None)
            t_text = delivered.get(q_teacher["qid"], "") if q_teacher else ""
            s_text = delivered.get(q_student["qid"], "") if q_student else ""
            checks["viewer_scoping_supported"] = False  # ReMe search 无 viewer/role 参数，访问者共享同一工作区
            checks["teacher_no_private_leak"] = bool(pm) and pm not in t_text
            checks["student_sees_private"] = bool(pm) and (pm in s_text or any("s_private" in p for p in (q_student or {}).get("paths", [])))
            rec["passed"] = (
                checks["viewer_scoping_supported"] and checks["teacher_no_private_leak"] and checks["student_sees_private"]
            )

        elif cat == "provenance":
            hits = [r for q in rec["queries"] for r in q["results"]]
            checks["has_hits"] = len(hits) > 0
            checks["every_hit_has_path"] = bool(hits) and all(r["path"] for r in hits)
            checks["every_hit_has_line_span"] = bool(hits) and all(
                isinstance(r["start_line"], int) and isinstance(r["end_line"], int) for r in hits
            )
            checks["every_hit_cites_event_refs"] = bool(hits) and all(
                re.search(r"ref=e\d+", r["text"] or "") for r in hits
            )
            checks["structured_provenance_field"] = False  # 只有 chunk 路径/行号，不是结构化 provenance 字段
            rec["passed"] = (
                checks["has_hits"] and checks["every_hit_has_path"]
                and checks["every_hit_has_line_span"] and checks["every_hit_cites_event_refs"]
            )

        elif cat == "consolidation_dedupe":
            notes_with_core = [
                p for p in md_files if core and core in p.read_text(encoding="utf-8", errors="ignore")
            ]
            checks["merged_single_record"] = len(notes_with_core) == 1
            checks["no_llm_consolidation_run"] = True  # auto_dream/auto_memory 需要 LLM 凭证，未启用
            rec["count_notes_with_core"] = len(notes_with_core)
            rec["passed"] = checks["merged_single_record"]

    except Exception as e:  # noqa: BLE001
        rec["error"] = f"{type(e).__name__}: {e}"
        rec["traceback"] = traceback.format_exc()[-2000:]
    finally:
        if keep_ws:
            rec["workspace"] = str(ws)
        else:
            shutil.rmtree(ws, ignore_errors=True)
    return rec


# ---------------------------------------------------------------------------
# 汇总
# ---------------------------------------------------------------------------
def summarize(results: list[dict], probe_meta: dict) -> dict:
    overall_pass = sum(1 for r in results if r["passed"])
    by_cat: dict[str, dict] = {}
    for cat in CAT_PREFIX:
        rows = [r for r in results if r["category"] == cat]
        if not rows:
            continue
        passed = sum(1 for r in rows if r["passed"])
        fail_reasons: Counter[str] = Counter()
        for r in rows:
            if r["passed"]:
                continue
            if r["error"]:
                fail_reasons["error"] += 1
            for k, v in r["checks"].items():
                if v is False:
                    fail_reasons[k] += 1
        by_cat[cat] = {
            "n": len(rows),
            "passed": passed,
            "pass_rate": round(passed / len(rows), 4),
            "fail_reasons": dict(fail_reasons),
        }
    return {
        "system": "ReMe",
        "system_version": _reme_version(),
        "system_path": str(REME_DIR),
        "dataset": probe_meta.get("dataset_name", "elm_memory_management_probes"),
        "n_cases": len(results),
        "runner_note": (
            "只启用 ReMe 无需 LLM 的原生文件记忆层：write（每会话一篇 markdown 笔记）/ search（BM25）/ delete（硬删笔记）。"
            "LLM 驱动的 auto_memory / auto_dream 需要 LLM 凭证，未启用；每个 case 使用独立临时工作区；"
            "写入与检索分属不同 Application 会话以保证 init_changes 索引同步。"
        ),
        "overall": {
            "passed": overall_pass,
            "total": len(results),
            "pass_rate": round(overall_pass / max(1, len(results)), 4),
        },
        "by_category": by_cat,
        "generated_at": int(time.time()),
        "cases": results,
    }


def _reme_version() -> str:
    try:
        import reme  # noqa: F401

        return getattr(reme, "__version__", "unknown")
    except Exception:  # noqa: BLE001
        return "unknown"


async def _run_all(cases: list[dict], keep_ws: bool = False) -> list[dict]:
    out = []
    for i, c in enumerate(cases, 1):
        t0 = time.time()
        rec = await run_case(c, keep_ws=keep_ws)
        rec["elapsed_s"] = round(time.time() - t0, 2)
        mark = "PASS" if rec["passed"] else "FAIL"
        fails = [k for k, v in rec["checks"].items() if v is False]
        print(f"[{i}/{len(cases)}] {rec['case_id']} {mark} ({rec['elapsed_s']}s) {rec['error'] or fails}", flush=True)
        out.append(rec)
    return out


def _run_one_sync(case: dict, keep_ws: bool = False) -> dict:
    """供多进程 worker 调用（Windows spawn 需顶层可 pickle 函数）。"""
    t0 = time.time()
    rec = asyncio.run(run_case(case, keep_ws=keep_ws))
    rec["elapsed_s"] = round(time.time() - t0, 2)
    return rec


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--probes", type=Path, default=DEFAULT_PROBES)
    ap.add_argument("--out", type=Path, default=DEFAULT_OUT)
    ap.add_argument("--only", type=str, default="", help="逗号分隔类别前缀，如 FORF,SCO")
    ap.add_argument("--limit", type=int, default=0, help="只跑前 N 题（冒烟用）")
    ap.add_argument("--keep-ws", action="store_true")
    ap.add_argument("--workers", type=int, default=1, help="并行进程数（每进程跑独立 case 临时工作区）")
    args = ap.parse_args()

    probes = json.loads(args.probes.read_text(encoding="utf-8"))
    cases = probes["cases"]
    if args.only:
        cats = {PREFIX_TO_CAT[x.strip().upper()] for x in args.only.split(",") if x.strip()}
        cases = [c for c in cases if c["category"] in cats]
    if args.limit:
        cases = cases[: args.limit]

    t0 = time.time()
    if args.workers > 1 and len(cases) > 1:
        import concurrent.futures as cf
        import multiprocessing as mp

        ctx = mp.get_context("spawn")
        results: list[dict | None] = [None] * len(cases)
        done = 0
        with cf.ProcessPoolExecutor(max_workers=args.workers, mp_context=ctx) as ex:
            futs = {ex.submit(_run_one_sync, c, args.keep_ws): i for i, c in enumerate(cases)}
            for fut in cf.as_completed(futs):
                i = futs[fut]
                rec = fut.result()
                results[i] = rec
                done += 1
                mark = "PASS" if rec["passed"] else "FAIL"
                fails = [k for k, v in rec["checks"].items() if v is False]
                print(f"[{done}/{len(cases)}] {rec['case_id']} {mark} ({rec['elapsed_s']}s) "
                      f"{rec['error'] or fails}", flush=True)
        results = [r for r in results if r is not None]
    else:
        results = asyncio.run(_run_all(cases, keep_ws=args.keep_ws))
    report = summarize(results, probes)
    wall = time.time() - t0
    if wall < 0:  # 本机时钟发生过跳变，退回用逐题耗时之和估计
        wall = sum(float(r.get("elapsed_s") or 0) for r in results) / max(1, args.workers)
    report["elapsed_total_s"] = round(wall, 1)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print("=" * 60)
    o = report["overall"]
    print(f"ReMe overall: {o['passed']}/{o['total']} = {o['pass_rate']:.2%}  ({report['elapsed_total_s']}s)")
    for cat, st in report["by_category"].items():
        print(f"  {cat:22s} {st['passed']}/{st['n']}  fail={st['fail_reasons']}")
    print(f"saved -> {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())