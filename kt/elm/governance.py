"""治理：作用域、审计、导出、删除。

- 作用域过滤在检索层（SCOPE_BY_VIEWER）；
- 删除分两种：事实/情节可下线（tombstone，不再被检索），信念不能单独删（由证据推导）；
- 审计只记"谁在什么时候做了什么"，不记正文。
"""
from __future__ import annotations

import time
from pathlib import Path

from kt.elm import facts as facts_mod
from kt.elm import io_utils
from kt.elm.schema import safe_sid
from kt.elm.belief_store import BeliefStore
from kt.elm.episode import EpisodeStore
from kt.elm.facts import FactStore
from kt.paths import STUDENTS_DIR


def tombstone_path(sid: str, root: str | Path | None = None) -> Path:
    root = Path(root) if root is not None else STUDENTS_DIR
    return root / safe_sid(sid) / "elm" / "forget_rules.json"


def load_tombstones(sid: str, root: str | Path | None = None) -> dict:
    doc = io_utils.read_json(tombstone_path(sid, root), None) or {}
    return {"facts": list(doc.get("facts") or []), "episodes": list(doc.get("episodes") or [])}


def _save_tombstones(sid: str, rules: dict, root: str | Path | None = None) -> None:
    io_utils.write_json_atomic(tombstone_path(sid, root), rules)


def fact_forgotten(fact: dict, rules: dict) -> bool:
    return any(r.get("id") == fact.get("id") for r in rules.get("facts") or [])


def audit_path(sid: str, root: str | Path | None = None) -> Path:
    root = Path(root) if root is not None else STUDENTS_DIR
    return root / safe_sid(sid) / "elm" / "audit.jsonl"


def audit(sid: str, actor: str, action: str, detail: str = "",
          root: str | Path | None = None, ts: int | None = None) -> dict:
    entry = {
        "ts": int(ts if ts is not None else time.time()),
        "actor": str(actor or "system")[:64],
        "action": str(action)[:32],
        "detail": str(detail)[:120],
    }
    io_utils.append_jsonl(audit_path(sid, root), entry)
    return entry


def read_audit(sid: str, limit: int = 100, root: str | Path | None = None) -> list[dict]:
    rows = io_utils.read_jsonl(audit_path(sid, root))
    return rows[-limit:]


def forget(sid: str, item_id: str, actor: str = "student", mode: str = "tombstone",
           root: str | Path | None = None) -> dict:
    root = Path(root) if root is not None else STUDENTS_DIR
    item_id = str(item_id or "")

    if item_id.startswith("fact_") or item_id.startswith("fact::"):
        fid = item_id.split("::", 1)[1] if item_id.startswith("fact::") else item_id
        store = FactStore(root)
        facts = store.load(sid)
        hit = None
        for f in facts:
            if f.get("id") == fid:
                f["status"] = "retired"
                f["forgotten"] = True
                f["forgotten_at"] = int(time.time())
                hit = f
                break
        if not hit:
            return {"ok": False, "msg": "未找到该事实"}
        mid = str(hit.get("misconception_id") or "")
        raw_text = str(hit.get("text") or "")
        body = raw_text.split("反复出现：", 1)[-1].strip() if raw_text else ""
        if body and len(body) >= 4:
            # 情节摘要是由事件派生的记录，不能比被遗忘的事实活得更久：
            # 把情节摘要/摘录里对该错因原文的引用一并抹掉，但保留情节本身。
            ep_store = EpisodeStore(root)
            eps = ep_store.load(sid)
            ep_changed = False
            placeholder = "[已遗忘的错因]"
            def _scrub(v):
                if isinstance(v, str):
                    return v.replace(body, placeholder) if body in v else v
                if isinstance(v, list):
                    return [_scrub(x) for x in v]
                if isinstance(v, dict):
                    return {k: _scrub(x) for k, x in v.items()}
                return v
            for ep in eps:
                for key in ("summary", "excerpts", "pending_task"):
                    if key in ep:
                        new_v = _scrub(ep[key])
                        if new_v != ep[key]:
                            ep[key] = new_v
                            ep_changed = True
            if ep_changed:
                ep_store.save(sid, eps)
        rules = load_tombstones(sid, root)
        rules["facts"] = [r for r in rules["facts"] if r.get("id") != fid]
        rule_entry = {"id": fid, "forgotten_at": hit["forgotten_at"]}
        if mid:
            rule_entry["misconception_id"] = mid
        rules["facts"].append(rule_entry)
        _save_tombstones(sid, rules, root)
        # The suppression rule stores only a digest; scrub the retired fact body.
        hit["text"] = ""
        hit["provenance"] = []
        hit["misconception_id"] = ""
        store.save(sid, facts)
        if mid:
            # 遗忘同一错因时，信念快照里派生出的错因描述也要一起下线，
            # 否则召回包里的信念文本仍会把被遗忘的错因内容带给模型。
            belief_store = BeliefStore(root)
            bdoc = belief_store.load(sid)
            changed = False
            for belief in (bdoc.get("beliefs") or {}).values():
                mcs = belief.get("misconceptions") or {}
                if mid in mcs:
                    mcs.pop(mid, None)
                    belief["misconceptions"] = mcs
                    changed = True
            if changed:
                belief_store.save(sid, bdoc)
        audit(sid, actor, "forget_fact", fid, root=root)
        return {"ok": True, "mode": mode, "item": fid}

    if item_id.startswith("ep_") or item_id.startswith("episode::"):
        eid = item_id.split("::", 1)[1] if item_id.startswith("episode::") else item_id
        store = EpisodeStore(root)
        episodes = store.load(sid)
        hit = None
        for ep in episodes:
            if ep.get("id") == eid:
                ep["redacted"] = True
                ep["summary"] = ""
                ep["concepts"] = []
                ep["provenance"] = []
                hit = ep
                break
        if not hit:
            return {"ok": False, "msg": "未找到该情节"}
        rules = load_tombstones(sid, root)
        if eid not in rules["episodes"]:
            rules["episodes"].append(eid)
        _save_tombstones(sid, rules, root)
        store.save(sid, episodes)
        audit(sid, actor, "forget_episode", eid, root=root)
        return {"ok": True, "mode": mode, "item": eid}

    if item_id.startswith("belief::"):
        audit(sid, actor, "forget_belief_refused", item_id, root=root)
        return {"ok": False, "msg": "信念由作答证据推导；请通过作答纠错撤销对应证据"}

    return {"ok": False, "msg": "不支持的记忆类型"}


def export(sid: str, root: str | Path | None = None) -> dict:
    root = Path(root) if root is not None else STUDENTS_DIR
    beliefs = BeliefStore(root).load(sid).get("beliefs") or {}
    facts = FactStore(root).load(sid)
    episodes = EpisodeStore(root).load(sid)
    clean_facts = []
    for f in facts:
        if f.get("forgotten"):
            continue
        clean_facts.append({k: v for k, v in f.items() if k not in ("provenance",)})
    clean_eps = []
    for ep in episodes:
        if ep.get("redacted"):
            continue
        clean_eps.append({k: v for k, v in ep.items() if k != "provenance"})
    clean_beliefs = {}
    for key, b in beliefs.items():
        clean_beliefs[key] = {k: v for k, v in b.items() if k != "provenance"}
    audit(sid, "student", "export", f"facts={len(clean_facts)} episodes={len(clean_eps)}", root=root)
    return {
        "sid": safe_sid(sid),
        "exported_at": int(time.time()),
        "beliefs": clean_beliefs,
        "facts": clean_facts,
        "episodes": clean_eps,
        "note": "不包含内部哈希、事件原文与审计日志；完整事件可在教师授权下另行导出。",
    }
