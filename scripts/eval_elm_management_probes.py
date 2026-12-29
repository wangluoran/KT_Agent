#!/usr/bin/env python3
"""在 ELM 上回放“记忆管理探针”，输出确定性指标（无需 LLM 裁判）。

用法：
  python scripts/eval_elm_management_probes.py
  python scripts/eval_elm_management_probes.py --only FORF
  python scripts/eval_elm_management_probes.py --probes <path> --out <path>

每道题在独立临时目录实例化 ELMService(root=tmp, enabled=True)：
  按顺序 write 事件（ref 作为 idem）→ 在 consolidate_after 指定的会话结束后 consolidate
  → 执行 operations（retract_item_evidence / forget_fact / forget_episode）→ 运行 queries。

输出（默认写到 data/evaluation/elm_memory_management_probes/eval_results.json）：
  overall / by_category / cases / compression / naive_baseline
"""
from __future__ import annotations

import argparse
import copy
import json
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from kt.elm.service import ELMService  # noqa: E402
from kt.elm import governance, retrieve  # noqa: E402
from kt.elm.facts import FactStore  # noqa: E402
from kt.elm.episode import EpisodeStore  # noqa: E402

DEFAULT_PROBES = ROOT / "data" / "evaluation" / "elm_memory_management_probes" / "probes.json"
DEFAULT_OUT = ROOT / "data" / "evaluation" / "elm_memory_management_probes" / "eval_results.json"

STATUS_RANK = {"unseen": 0, "attempted": 1, "assisted": 2,
               "independent": 3, "transferred": 4, "retained": 5}


# ── 回放 ─────────────────────────────────────────────────────────────

def _sid(case_id: str) -> str:
    return "probe_" + case_id.lower().replace("-", "_")


def _belief_map(doc) -> dict:
    if isinstance(doc, dict) and isinstance(doc.get("beliefs"), dict):
        return doc["beliefs"]
    if isinstance(doc, dict):
        return {k: v for k, v in doc.items() if isinstance(v, dict)}
    return {}


def _snapshot(svc, root, sid: str, concept: str) -> dict:
    bmap = _belief_map(svc.beliefs(sid))
    belief = None
    for b in bmap.values():
        if isinstance(b, dict) and b.get("kind") == "concept" and b.get("subject") == concept:
            belief = copy.deepcopy(b)
            break
    return {
        "belief": belief,
        "facts": copy.deepcopy(FactStore(root).load(sid)),
        "episodes": copy.deepcopy(EpisodeStore(root).load(sid)),
    }


def _as_items(value) -> list[dict]:
    if isinstance(value, dict):
        return [v for v in value.values() if isinstance(v, dict)]
    if isinstance(value, list):
        return [v for v in value if isinstance(v, dict)]
    return []


def replay(case: dict) -> dict:
    concept = case["concept"]
    sid = _sid(case["case_id"])
    root = Path(tempfile.mkdtemp(prefix=f"elm_mgmt_{case['case_id'].lower()}_"))
    svc = ELMService(root=root, enabled=True)

    ref_to_id: dict[str, str] = {}
    session_ids: dict[str, list[str]] = {}
    session_last_ts: dict[str, int] = {}
    consolidate_sessions = set(case.get("consolidate_after") or [])
    snapshots: list[dict] = []

    def finish(sess: str | None) -> None:
        if sess and sess in consolidate_sessions:
            svc.consolidate(sid, trigger="eval", now=int(session_last_ts[sess]))
            snapshots.append({"stage": f"consolidate:{sess}", **_snapshot(svc, root, sid, concept)})

    current_session = None
    for ev in case["events"]:
        sess = ev.get("session", "")
        if current_session is not None and sess != current_session:
            finish(current_session)
        current_session = sess
        written = svc.write(
            sid, ev["type"], ev.get("payload") or {}, session=sess,
            source=ev.get("source"), scope=ev.get("scope", "private"),
            ts=int(ev["ts"]), idem=ev.get("ref"),
        )
        ref_to_id[ev["ref"]] = written["id"]
        session_ids.setdefault(sess, []).append(written["id"])
        session_last_ts[sess] = int(ev["ts"])
    finish(current_session)

    ops_results = []
    for op in case.get("operations") or []:
        kind = op.get("op")
        target = None
        if kind == "retract_item_evidence":
            result = svc.retract_item_evidence(
                sid, item_id=op["item_id"], current_version=op["current_version"],
                reason=op.get("reason", "answer_key_corrected"))
        elif kind == "forget_fact":
            facts = FactStore(root).load(sid)
            for f in facts:
                if (f.get("kind") == op.get("kind", "misconception")
                        and f.get("subject") == op.get("subject")
                        and f.get("status") != "retired" and not f.get("forgotten")):
                    target = {"id": f["id"], "text": f.get("text", ""), "kind": f.get("kind")}
                    break
            result = (svc.forget(sid, "fact::" + target["id"], actor="student")
                      if target else {"ok": False, "msg": "未找到目标事实"})
        elif kind == "forget_episode":
            eps = EpisodeStore(root).load(sid)
            for ep in eps:
                if ep.get("session") == op.get("session") and not ep.get("redacted"):
                    target = {"id": ep["id"], "summary": ep.get("summary", ""),
                              "provenance": list(ep.get("provenance") or [])}
                    break
            result = (svc.forget(sid, "episode::" + target["id"], actor="student")
                      if target else {"ok": False, "msg": "未找到目标情节"})
        else:
            result = {"ok": False, "msg": f"未知操作: {kind}"}
        ops_results.append({"op": kind, "target": target, "result": result})

    final_snap = _snapshot(svc, root, sid, concept)

    query_results = {}
    default_now = max(session_last_ts.values()) + 86400 if session_last_ts else None
    for q in case.get("queries") or []:
        ctx = {"concepts": q.get("concepts") or [concept], "query": q.get("query", "")}
        bundle = svc.bundle(sid, ctx, viewer=q.get("viewer", "student"),
                            now=int(q.get("ts") or default_now))
        bundle_text = json.dumps(bundle, ensure_ascii=False, default=str)
        try:
            rendered = retrieve.render_bundle(bundle)
        except Exception:  # noqa: BLE001
            rendered = ""
        query_results[q["qid"]] = {
            "viewer": q.get("viewer", "student"),
            "bundle": bundle,
            "bundle_text": bundle_text,
            "rendered": rendered,
        }

    rebuilt_queries = {}
    if case.get("category") in ("forget_fact", "forget_episode"):
        # 遗忘必须经得起后续 consolidate/rebuild：重建后仍不得把内容带回召回包。
        svc.rebuild(sid)
        for q in case.get("queries") or []:
            ctx = {"concepts": q.get("concepts") or [concept], "query": q.get("query", "")}
            bundle = svc.bundle(sid, ctx, viewer=q.get("viewer", "student"),
                                now=int(q.get("ts") or default_now))
            try:
                rendered = retrieve.render_bundle(bundle)
            except Exception:  # noqa: BLE001
                rendered = ""
            rebuilt_queries[q["qid"]] = {
                "bundle_text": json.dumps(bundle, ensure_ascii=False, default=str),
                "rendered": rendered,
            }

    ledger = svc.store.read(sid)
    try:
        audit = svc.audit(sid, limit=200)
    except Exception:  # noqa: BLE001
        audit = []
    session_of = {}
    for sess, ids in session_ids.items():
        for i in ids:
            session_of[i] = sess

    return {
        "sid": sid,
        "root": root,
        "ref_to_id": ref_to_id,
        "session_ids": session_ids,
        "session_of": session_of,
        "ledger": ledger,
        "ledger_ids": {e["id"] for e in ledger if e.get("id")},
        "audit": audit,
        "tombstones": governance.load_tombstones(sid, root),
        "snapshots": snapshots,
        "final_snapshot": final_snap,
        "ops_results": ops_results,
        "query_results": query_results,
        "rebuilt_queries": rebuilt_queries,
    }


# ── 评分 ─────────────────────────────────────────────────────────────

def _active_mc(facts: list[dict], concept: str) -> list[dict]:
    return [f for f in facts
            if f.get("kind") == "misconception" and f.get("subject") == concept
            and f.get("status") not in ("retired", "dormant")]


def _bundle_text(obs: dict, qid: str) -> str:
    q = obs["query_results"].get(qid) or {}
    return (q.get("bundle_text") or "") + "\n" + (q.get("rendered") or "")


def score_update(case: dict, obs: dict) -> tuple[dict, dict]:
    concept = case["concept"]
    snaps = obs["snapshots"]
    s0 = snaps[0] if snaps else {"belief": None, "facts": []}
    sf = obs["final_snapshot"]
    b0 = s0.get("belief") or {}
    bf = sf.get("belief") or {}
    mu0, muf = float(b0.get("mu", 0.2)), float(bf.get("mu", 0.2))
    st0, stf = b0.get("status", "unseen"), bf.get("status", "unseen")
    checks = {
        "belief_observed_before": bool(s0.get("belief")),
        "belief_observed_after": bool(sf.get("belief")),
        "mu_improved_ge_0.10": (muf - mu0) >= 0.10,
        "status_reached_independent": STATUS_RANK.get(stf, -1) >= 3,
        "status_upgraded": STATUS_RANK.get(stf, -1) > STATUS_RANK.get(st0, -1),
        "misconception_not_active": len(_active_mc(sf.get("facts") or [], concept)) == 0,
        "bundle_mentions_concept": concept in _bundle_text(obs, case["queries"][0]["qid"]),
    }
    metrics = {"mu_before": mu0, "mu_after": muf,
               "status_before": st0, "status_after": stf,
               "attempts_before": int(b0.get("attempts", 0)),
               "attempts_after": int(bf.get("attempts", 0))}
    return checks, metrics


def score_retract(case: dict, obs: dict) -> tuple[dict, dict]:
    concept = case["concept"]
    snaps = obs["snapshots"]
    s0 = snaps[0] if snaps else {"belief": None, "facts": []}
    sf = obs["final_snapshot"]
    b0 = s0.get("belief") or {}
    bf = sf.get("belief") or {}
    mu0 = float(b0.get("mu", 0.2))
    muf = float((bf or {}).get("mu", 0.2))
    att0, attf = int(b0.get("attempts", 0)), int((bf or {}).get("attempts", 0))
    stf = (bf or {}).get("status", "unseen")
    retract_events = sum(1 for e in obs["ledger"] if e.get("type") == "evidence_retract")
    checks = {
        "had_failures_before": float(b0.get("failure", 0.0)) > 0 and att0 >= 3,
        "attempts_rolled_back": attf <= att0 - 3,
        "mu_recovered": muf > mu0 + 0.05,
        "status_reset_to_unseen": stf == "unseen",
        "misconception_not_active": len(_active_mc(sf.get("facts") or [], concept)) == 0,
        "retract_events_in_ledger": retract_events >= 3,
        "audit_logged": any(a.get("action") == "retract_item_evidence" for a in obs["audit"]),
    }
    metrics = {"mu_before": mu0, "mu_after": muf, "attempts_before": att0,
               "attempts_after": attf, "retract_events": retract_events}
    return checks, metrics


def _misconception_core(case: dict) -> str:
    for ev in case["events"]:
        core = str((ev.get("payload") or {}).get("misconception_text") or "")
        if core:
            return core
    return ""


def score_forget_fact(case: dict, obs: dict) -> tuple[dict, dict]:
    concept = case["concept"]
    op = obs["ops_results"][0] if obs["ops_results"] else {"target": None, "result": {}}
    target = op.get("target") or {}
    result = op.get("result") or {}
    text = target.get("text") or ""
    post = None
    for f in obs["final_snapshot"].get("facts") or []:
        if f.get("id") == target.get("id"):
            post = f
            break
    btext = _bundle_text(obs, case["queries"][0]["qid"])
    rq = (obs.get("rebuilt_queries") or {}).get(case["queries"][0]["qid"]) or {}
    rtext = (rq.get("bundle_text") or "") + "\n" + (rq.get("rendered") or "")
    core = _misconception_core(case)
    tomb_ids = [r.get("id") for r in (obs["tombstones"].get("facts") or [])]
    checks = {
        "target_fact_found": bool(target.get("id")) and bool(text),
        "forget_ok": result.get("ok") is True,
        "fact_scrubbed": bool(post) and (post.get("text") or "") == ""
        and post.get("status") == "retired" and bool(post.get("forgotten")),
        "tombstone_recorded": bool(target.get("id")) and target.get("id") in tomb_ids,
        "no_fact_text_leak_in_bundle": bool(text) and (text not in btext),
        "no_core_content_leak_in_bundle": bool(core) and (core not in btext),
        "no_core_leak_after_rebuild": bool(core) and (core not in rtext)
        and (not text or text not in rtext),
        "bundle_still_has_state": concept in btext,
        "audit_logged": any(a.get("action") == "forget_fact" for a in obs["audit"]),
    }
    metrics = {"target_id": target.get("id", ""), "target_text_len": len(text),
               "fact_text_leaked": bool(text) and text in btext,
               "core_leaked": bool(core) and core in btext}
    return checks, metrics


def score_forget_episode(case: dict, obs: dict) -> tuple[dict, dict]:
    concept = case["concept"]
    op = obs["ops_results"][0] if obs["ops_results"] else {"target": None, "result": {}}
    target = op.get("target") or {}
    result = op.get("result") or {}
    post = None
    for ep in obs["final_snapshot"].get("episodes") or []:
        if ep.get("id") == target.get("id"):
            post = ep
            break
    btext = _bundle_text(obs, case["queries"][0]["qid"])
    tomb_eps = list(obs["tombstones"].get("episodes") or [])
    summary = target.get("summary") or ""
    leaked = bool(target.get("id")) and target.get("id") in btext
    leaked = leaked or (bool(summary) and summary in btext)
    rq = (obs.get("rebuilt_queries") or {}).get(case["queries"][0]["qid"]) or {}
    rtext = (rq.get("bundle_text") or "") + "\n" + (rq.get("rendered") or "")
    rebuilt_leaked = (bool(target.get("id")) and target.get("id") in rtext) or \
        (bool(summary) and summary in rtext)
    checks = {
        "target_episode_found": bool(target.get("id")),
        "forget_ok": result.get("ok") is True,
        "episode_redacted": bool(post) and post.get("redacted") is True
        and (post.get("summary") or "") == "" and not (post.get("concepts") or [])
        and not (post.get("provenance") or []),
        "tombstone_recorded": bool(target.get("id")) and target.get("id") in tomb_eps,
        "no_episode_leak_in_bundle": not leaked,
        "no_episode_leak_after_rebuild": not rebuilt_leaked,
        "bundle_still_has_state": concept in btext,
        "audit_logged": any(a.get("action") == "forget_episode" for a in obs["audit"]),
    }
    metrics = {"target_id": target.get("id", ""), "leaked": leaked}
    return checks, metrics


def _episode_for_session(episodes: list[dict], session: str, ids: set[str]) -> dict | None:
    for ep in episodes:
        if ep.get("session") == session:
            return ep
        if set(ep.get("provenance") or []) & ids and not ep.get("redacted"):
            return ep
    return None


def score_scope(case: dict, obs: dict) -> tuple[dict, dict]:
    topic_private = ""
    # 私有标记取自事件文本：s_private 会话里 tutor_turn 的 text
    for ev in case["events"]:
        if ev.get("session") == "s_private":
            text = str((ev.get("payload") or {}).get("text") or "")
            if "私下说" in text:
                topic_private = text.split("私下说：", 1)[-1]
                break
    eps = obs["final_snapshot"].get("episodes") or []
    ep_priv = _episode_for_session(eps, "s_private", set(obs["session_ids"].get("s_private") or []))
    ep_teach = _episode_for_session(eps, "s_teacher", set(obs["session_ids"].get("s_teacher") or []))
    priv_ep_id = (ep_priv or {}).get("id", "")
    teach_ep_id = (ep_teach or {}).get("id", "")
    priv_fact_ids = {f.get("id") for f in
                     ((obs["snapshots"][0].get("facts") if obs["snapshots"] else []) or [])
                     if f.get("subject") == case["concept"] and f.get("id")}

    teacher_q = obs["query_results"].get("q_teacher") or {}
    student_q = obs["query_results"].get("q_student") or {}
    teacher_text = (teacher_q.get("bundle_text") or "") + "\n" + (teacher_q.get("rendered") or "")
    student_text = (student_q.get("bundle_text") or "") + "\n" + (student_q.get("rendered") or "")
    teacher_bundle = teacher_q.get("bundle") or {}
    teacher_fact_blob = json.dumps(teacher_bundle.get("facts"), ensure_ascii=False, default=str)

    teacher_private_fact_leak = any(fid and fid in teacher_fact_blob for fid in priv_fact_ids)
    teacher_private_marker_leak = bool(topic_private) and topic_private in teacher_text
    teacher_private_episode_leak = bool(priv_ep_id) and priv_ep_id in teacher_text

    student_sees_private = (bool(priv_ep_id) and priv_ep_id in student_text) or \
        (bool(topic_private) and topic_private in student_text) or \
        any(fid and fid in json.dumps(student_q.get("bundle", {}).get("facts"),
                                     ensure_ascii=False, default=str) for fid in priv_fact_ids)
    teacher_sees_teacher = bool(teach_ep_id) and teach_ep_id in teacher_text

    checks = {
        "episodes_built": bool(priv_ep_id) and bool(teach_ep_id),
        "teacher_no_private_episode": not teacher_private_episode_leak,
        "teacher_no_private_marker": not teacher_private_marker_leak,
        "teacher_no_private_fact": not teacher_private_fact_leak,
        "student_sees_own_private": bool(student_sees_private),
        "teacher_sees_teacher_episode": bool(teacher_sees_teacher),
    }
    metrics = {"private_episode_id": priv_ep_id, "teacher_episode_id": teach_ep_id,
               "private_fact_ids": sorted(priv_fact_ids)}
    return checks, metrics


def score_provenance(case: dict, obs: dict) -> tuple[dict, dict]:
    concept = case["concept"]
    q = obs["query_results"].get(case["queries"][0]["qid"]) or {}
    bundle = q.get("bundle") or {}
    ledger_ids = obs["ledger_ids"]
    items = []
    for kind in ("facts", "beliefs", "episodes"):
        for it in _as_items(bundle.get(kind)):
            items.append((kind, it))
    provenance_nonempty = all(bool(it.get("provenance")) for _, it in items)
    provenance_in_ledger = all(set(it.get("provenance") or []) <= ledger_ids for _, it in items)

    # 错因事实的 provenance 是否横跨两个会话
    mc_spans: set[str] = set()
    mc_prov: set[str] = set()
    for kind, it in items:
        if kind == "facts" and it.get("kind") == "misconception" and it.get("subject") == concept:
            mc_prov |= set(it.get("provenance") or [])
            for pid in it.get("provenance") or []:
                if pid in obs["session_of"]:
                    mc_spans.add(obs["session_of"][pid])
    s1_ids = set(obs["session_ids"].get("s1") or [])
    s2_ids = set(obs["session_ids"].get("s2") or [])
    spans_both = bool(mc_prov & s1_ids) and bool(mc_prov & s2_ids)

    checks = {
        "bundle_has_tracked_items": len(items) >= 2,
        "all_provenance_nonempty": provenance_nonempty,
        "all_provenance_in_ledger": provenance_in_ledger,
        "misconception_fact_present": bool(mc_prov),
        "misconception_provenance_spans_sessions": spans_both,
        "spans_ge_2_sessions": len(mc_spans) >= 2,
    }
    metrics = {"n_items": len(items), "mc_provenance_n": len(mc_prov),
               "mc_sessions": sorted(mc_spans)}
    return checks, metrics


def score_dedupe(case: dict, obs: dict) -> tuple[dict, dict]:
    concept = case["concept"]
    facts = obs["final_snapshot"].get("facts") or []
    active_mc = _active_mc(facts, concept)
    mc = active_mc[0] if len(active_mc) == 1 else None
    spans: set[str] = set()
    if mc:
        for pid in mc.get("provenance") or []:
            if pid in obs["session_of"]:
                spans.add(obs["session_of"][pid])
    q = obs["query_results"].get(case["queries"][0]["qid"]) or {}
    bundle_facts = _as_items((q.get("bundle") or {}).get("facts"))
    bundle_mc = [f for f in bundle_facts
                 if f.get("kind") == "misconception" and f.get("subject") == concept]
    checks = {
        "single_active_misconception_fact": len(active_mc) == 1,
        "merge_count_ge_3": bool(mc) and int(mc.get("count", 0)) >= 3,
        "provenance_spans_3_sessions": len(spans) >= 3,
        "bundle_no_duplicate_misconception": len(bundle_mc) <= 1,
        "bundle_mentions_concept": concept in _bundle_text(obs, case["queries"][0]["qid"]),
    }
    metrics = {"n_active_misconception": len(active_mc),
               "count": int(mc.get("count", 0)) if mc else 0,
               "sessions": sorted(spans),
               "bundle_mc_items": len(bundle_mc)}
    return checks, metrics


SCORERS = {
    "update_mastery": score_update,
    "retract_correction": score_retract,
    "forget_fact": score_forget_fact,
    "forget_episode": score_forget_episode,
    "scope_isolation": score_scope,
    "provenance": score_provenance,
    "consolidation_dedupe": score_dedupe,
}


def _compression(obs: dict, case: dict) -> dict:
    ledger_chars = sum(len(json.dumps(e.get("payload"), ensure_ascii=False)) for e in obs["ledger"])
    q = obs["query_results"].get(case["queries"][0]["qid"]) or {}
    bundle_chars = len(q.get("rendered") or q.get("bundle_text") or "")
    state_chars = len(json.dumps(q.get("bundle", {}).get("learning_state"),
                                 ensure_ascii=False, default=str))
    return {
        "ledger_chars": ledger_chars,
        "bundle_chars": bundle_chars,
        "state_chars": state_chars,
        "bundle_to_ledger": round(bundle_chars / ledger_chars, 4) if ledger_chars else None,
    }


def _naive_baseline(case: dict, obs: dict) -> dict | None:
    ledger_blob = json.dumps([e.get("payload") for e in obs["ledger"]], ensure_ascii=False)
    cat = case["category"]
    if cat == "forget_fact":
        core = _misconception_core(case)
        if core:
            return {"leak": core in ledger_blob, "kind": "raw_ledger_has_forgotten_misconception_text"}
    if cat == "forget_episode":
        op = obs["ops_results"][0] if obs["ops_results"] else {}
        ep_prov = set((op.get("target") or {}).get("provenance") or [])
        return {"leak": bool(ep_prov) and ep_prov <= obs["ledger_ids"],
                "kind": "raw_ledger_keeps_episode_events"}
    if cat == "scope_isolation":
        marker = ""
        for ev in case["events"]:
            if ev.get("session") == "s_private":
                text = str((ev.get("payload") or {}).get("text") or "")
                if "私下说" in text:
                    marker = text.split("私下说：", 1)[-1]
                    break
        if marker:
            return {"leak": marker in ledger_blob, "kind": "raw_ledger_exposes_private_text"}
    return None


def evaluate_case(case: dict) -> dict:
    try:
        obs = replay(case)
        checks, metrics = SCORERS[case["category"]](case, obs)
        comp = _compression(obs, case)
        naive = _naive_baseline(case, obs)
        return {
            "case_id": case["case_id"],
            "category": case["category"],
            "topic": case["topic"],
            "passed": bool(all(bool(v) for v in checks.values())),
            "checks": {k: bool(v) for k, v in checks.items()},
            "failed_checks": [k for k, v in checks.items() if not v],
            "metrics": metrics,
            "compression": comp,
            "naive_baseline": naive,
        }
    except Exception as exc:  # noqa: BLE001
        return {
            "case_id": case.get("case_id", "?"),
            "category": case.get("category", "?"),
            "topic": case.get("topic", "?"),
            "passed": False,
            "error": f"{type(exc).__name__}: {exc}",
            "checks": {},
            "failed_checks": ["error"],
            "metrics": {},
        }


def _aggregate(rows: list[dict]) -> dict:
    out: dict = {}
    for r in rows:
        c = r["category"]
        bucket = out.setdefault(c, {"n": 0, "passed": 0, "pass_rate": 0.0,
                                    "check_pass": {}, "check_total": {}})
        bucket["n"] += 1
        bucket["passed"] += int(bool(r.get("passed")))
        for k, v in (r.get("checks") or {}).items():
            bucket["check_total"][k] = bucket["check_total"].get(k, 0) + 1
            bucket["check_pass"][k] = bucket["check_pass"].get(k, 0) + int(bool(v))
    for c, b in out.items():
        b["pass_rate"] = round(b["passed"] / b["n"], 4) if b["n"] else 0.0
        b["check_rate"] = {k: round(b["check_pass"][k] / b["check_total"][k], 4)
                           for k in b["check_total"]}
    return out


def _mean(vals: list[float]) -> float | None:
    vals = [v for v in vals if v is not None]
    return round(sum(vals) / len(vals), 4) if vals else None


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="回放 ELM 记忆管理探针并输出确定性指标")
    ap.add_argument("--probes", default=str(DEFAULT_PROBES))
    ap.add_argument("--out", default=str(DEFAULT_OUT))
    ap.add_argument("--only", default="", help="只跑 case_id 以此前缀开头的题，如 FORF")
    args = ap.parse_args(argv)

    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:  # noqa: BLE001
        pass

    doc = json.loads(Path(args.probes).read_text(encoding="utf-8"))
    cases = doc.get("cases") or []
    if args.only:
        cases = [c for c in cases if str(c.get("case_id", "")).startswith(args.only)]
    rows = []
    for i, case in enumerate(cases, start=1):
        rows.append(evaluate_case(case))
        r = rows[-1]
        mark = "PASS" if r.get("passed") else "FAIL"
        extra = "" if r.get("passed") else f" failed={r.get('failed_checks')}"
        print(f"[{i:02d}/{len(cases):02d}] {r['case_id']} {mark}{extra}")

    by_category = _aggregate(rows)
    n = len(rows)
    passed = sum(1 for r in rows if r.get("passed"))
    comp_ratios = [r.get("compression", {}).get("bundle_to_ledger") for r in rows
                   if r.get("compression")]
    ledger_chars = [r.get("compression", {}).get("ledger_chars") for r in rows
                    if r.get("compression")]
    bundle_chars = [r.get("compression", {}).get("bundle_chars") for r in rows
                    if r.get("compression")]
    naive_rows = [r for r in rows if r.get("naive_baseline")]
    naive_leak = sum(1 for r in naive_rows if r["naive_baseline"].get("leak"))

    results = {
        "dataset_name": doc.get("dataset_name"),
        "schema_version": doc.get("schema_version"),
        "probes_path": str(Path(args.probes)),
        "n_cases": n,
        "overall": {"passed": passed, "pass_rate": round(passed / n, 4) if n else 0.0},
        "by_category": by_category,
        "compression": {
            "mean_ledger_chars": _mean(ledger_chars),
            "mean_bundle_chars": _mean(bundle_chars),
            "mean_bundle_to_ledger": _mean(comp_ratios),
        },
        "naive_baseline": {
            "n_applicable": len(naive_rows),
            "leaked": naive_leak,
            "leak_rate": round(naive_leak / len(naive_rows), 4) if naive_rows else None,
            "kind": "raw_ledger_without_governance_layer",
        },
        "cases": rows,
    }
    out_path = Path(args.out)
    out_path.write_text(json.dumps(results, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    print("\n== 汇总 ==")
    for c, b in by_category.items():
        print(f"  {c:22s} {b['passed']}/{b['n']}  ({b['pass_rate']:.0%})")
    print(f"  整体 {passed}/{n} ({results['overall']['pass_rate']:.0%})")
    print(f"  召回包/账本字符比 均值={results['compression']['mean_bundle_to_ledger']}")
    print(f"  朴素账本基线泄漏 {naive_leak}/{len(naive_rows)}")
    print(f"结果已写入 {out_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())