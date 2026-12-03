"""ELM 门面：业务层唯一入口。

设计约束：
- bundle() 同步、无网络；LLM 只在离线巩固/候选抽取时可选；
- 所有写操作 best-effort，失败不阻断学习（调用方负责 try/except）；
- 时间可注入（now），便于重放与测试。
"""
from __future__ import annotations

import os
import threading
import time
from pathlib import Path

from kt.elm import belief as belief_mod
from kt.elm import governance
from kt.elm import replay as replay_mod
from kt.elm import retrieve
from kt.elm.belief_store import BeliefStore
from kt.elm.schema import safe_sid
from kt.elm.consolidate import Consolidator
from kt.elm.episode import EpisodeStore
from kt.elm.facts import FactStore, active as active_facts
from kt.elm.schema import make_event
from kt.elm import io_utils
from kt.elm.store import EventStore
from kt.paths import STUDENTS_DIR

_LOCK = threading.Lock()
_SERVICE: "ELMService | None" = None


def _evidence(event_type: str, payload: dict) -> dict:
    p = payload or {}
    if event_type in ("answer", "review"):
        if p.get("correct"):
            hints = int(p.get("hints_used") or 0)
            kind = "success"
            weight = 1.0 if hints == 0 else 0.5
            if p.get("is_review"):
                weight = 1.3
            return {"kind": kind, "weight": weight}
        return {"kind": "failure", "weight": 0.8}
    if p.get("unknown"):
        return {"kind": "unknown", "weight": 0.0}
    return {"kind": "neutral", "weight": 0.0}


def answer_evidence(item: dict, selected: str) -> dict:
    """Bind an answer to a content version and optional authored error taxonomy."""
    from kt.questions.quality import approved, fingerprint

    options = [str(x) for x in (item.get("options") or [])]
    selected_text, selected_id = str(selected or "").strip(), ""
    letters = "ABCDEFGH"
    if len(selected_text) == 1 and selected_text.upper() in letters[:len(options)]:
        idx = letters.index(selected_text.upper())
        selected_id, selected_text = letters[idx], options[idx]
    else:
        for idx, option in enumerate(options):
            if selected_text == option:
                selected_id = letters[idx]
                break
    result = {"item_version": fingerprint(item), "item_status": str(item.get("status") or "legacy"),
              "item_reviewed": approved(item), "selected_option_id": selected_id,
              "selected_option_text": selected_text}
    mappings = item.get("option_misconceptions") or item.get("misconceptions_by_option") or {}
    signal = mappings.get(selected_id) if isinstance(mappings, dict) and selected_id else None
    if isinstance(signal, dict) and signal.get("id") and signal.get("text"):
        result["misconception_id"] = str(signal["id"])[:100]
        result["misconception_text"] = str(signal["text"])[:160]
    return result


class ELMService:
    def __init__(self, root: str | Path | None = None, enabled: bool | None = None):
        self.root = Path(root) if root is not None else STUDENTS_DIR
        self.enabled = (os.environ.get("ELM_ENABLED", "1") != "0") if enabled is None else bool(enabled)
        self.store = EventStore(self.root)
        self.belief_store = BeliefStore(self.root)
        self.fact_store = FactStore(self.root)
        self.episode_store = EpisodeStore(self.root)
        self.consolidator = Consolidator(self.root)

    # ── 写入 ──
    def write(
        self, sid: str, type: str, payload: dict | None = None, *,
        session: str = "", source: dict | None = None, scope: str = "private",
        ts: int | None = None, idem: str | None = None,
    ) -> dict | None:
        if not self.enabled:
            return None
        payload = payload or {}
        event = make_event(sid, type, payload, session=session, source=source, scope=scope,
                           ts=ts, idem=idem, evidence=_evidence(type, payload))
        with io_utils.lock_for(self.store.events_path(sid)):
            try:
                event = self.store.append(sid, event)
            except Exception as exc:
                self._record_write_failure(sid, event, "append", exc)
                raise
            try:
                self.belief_store.update(sid, [event], self.store)
            except Exception as exc:
                try:
                    self.belief_store.rebuild(sid, store=self.store)
                    self._record_write_failure(sid, event, "snapshot_recovered", exc)
                except Exception as recovery_exc:
                    self._record_write_failure(sid, event, "snapshot_recovery", recovery_exc)
                    raise RuntimeError("作答已写入事件账本，但学生状态快照待重建") from recovery_exc
            return event

    def write_many(self, sid: str, events: list[dict]) -> int:
        if not self.enabled:
            return 0
        written = []
        with io_utils.lock_for(self.store.events_path(sid)):
            for event in events:
                try:
                    written.append(self.store.append(sid, event))
                except Exception as exc:
                    self._record_write_failure(sid, event, "append", exc)
                    raise
            if written:
                try:
                    self.belief_store.update(sid, written, self.store)
                except Exception as exc:
                    try:
                        self.belief_store.rebuild(sid, store=self.store)
                        self._record_write_failure(sid, written[-1], "snapshot_recovered", exc)
                    except Exception as recovery_exc:
                        self._record_write_failure(sid, written[-1], "snapshot_recovery", recovery_exc)
                        raise RuntimeError("事件已写入账本，但学生状态快照待重建") from recovery_exc
        return len(written)

    def _record_write_failure(self, sid: str, event: dict, phase: str, exc: Exception) -> None:
        """Record diagnostic metadata only; never copy answer text into the failure log."""
        row = {"at": int(time.time()), "event_id": event.get("id", ""),
               "event_type": event.get("type", ""), "phase": phase,
               "error_type": type(exc).__name__}
        path = self.root / safe_sid(sid) / "elm" / "write_failures.jsonl"
        try:
            io_utils.append_jsonl(path, row)
        except Exception:
            pass

    def retract_item_evidence(self, sid: str, item_id: str, current_version: str,
                              reason: str, actor: str = "teacher") -> dict:
        """Append retractions for answer events whose item version is obsolete, then rebuild."""
        if not item_id or not current_version:
            raise ValueError("题目 ID 和当前版本指纹不能为空")
        allowed_reasons = {"question_corrected", "answer_key_corrected", "figure_corrected",
                           "item_invalidated"}
        reason_code = reason if reason in allowed_reasons else "question_corrected"
        rows = self.store.read(sid)
        already = {str((e.get("payload") or {}).get("event_id") or "")
                   for e in rows if e.get("type") == "evidence_retract"}
        targets = [e for e in rows if e.get("type") in ("answer", "review")
                   and (e.get("payload") or {}).get("item") == item_id
                   and (e.get("payload") or {}).get("item_version")
                   and (e.get("payload") or {}).get("item_version") != current_version
                   and e.get("id") not in already]
        legacy = sum(1 for e in rows if e.get("type") in ("answer", "review")
                     and (e.get("payload") or {}).get("item") == item_id
                     and not (e.get("payload") or {}).get("item_version"))
        written = []
        for target in targets:
            written.append(self.write(sid, "evidence_retract", {
                "event_id": target["id"], "item_id": item_id,
                "old_version": (target.get("payload") or {}).get("item_version"),
                "current_version": current_version, "reason": reason_code,
            }, session=target.get("session", ""), source={"actor": actor, "app": "elm"},
                idem=f"retract:{target['id']}:{current_version}"))
        if written:
            self.rebuild(sid)
            governance.audit(sid, actor, "retract_item_evidence",
                             f"item={item_id} events={len(written)} reason={reason_code}", root=self.root)
        return {"retracted": len(written), "legacy_unversioned": legacy,
                "event_ids": [e["id"] for e in written]}

    def resolve_concepts(self, sid: str, query: str, explicit: list[str] | None = None) -> list[str]:
        """Resolve only exact known concept mentions; never use a whole message as a label."""
        if explicit:
            return list(dict.fromkeys(str(x).strip() for x in explicit if str(x).strip()))[:6]
        text = str(query or "").strip()
        if not text:
            return []
        known = {str(b.get("subject") or "") for b in self.beliefs(sid, "concept").values()}
        known.update(str(f.get("subject") or "") for f in self.facts(sid))
        known.update(str(c) for ep in self.episodes(sid) for c in (ep.get("concepts") or []))
        return sorted((label for label in known if label and label in text), key=lambda x: (-len(x), x))[:4]

    # ── 读取 ──
    def beliefs(self, sid: str, kind: str | None = None) -> dict:
        doc = self.belief_store.load(sid)
        items = doc.get("beliefs") or {}
        if kind:
            items = {k: v for k, v in items.items() if v.get("kind") == kind}
        return items

    def facts(self, sid: str, now: int | None = None) -> list[dict]:
        return active_facts(self.fact_store.load(sid), now=now)

    def episodes(self, sid: str) -> list[dict]:
        return [ep for ep in self.episode_store.load(sid) if not ep.get("redacted")]

    def reactivate_misconceptions(self, sid: str, subject: str,
                                  now: int | None = None) -> int:
        """复习失败时复活该概念的休眠错因；返回复活条数。"""
        if not subject:
            return 0
        now = int(now if now is not None else time.time())
        facts = self.fact_store.load(sid)
        changed = 0
        for f in facts:
            if (f.get("subject") == subject and f.get("kind") == "misconception"
                    and f.get("status") == "dormant"):
                f["status"] = "confirmed"
                f["last_confirmed"] = now
                f.pop("dormant_reason", None)
                changed += 1
        if changed:
            self.fact_store.save(sid, facts)
        return changed

    def bundle(self, sid: str, context: dict, consumer: str = "tutor",
               viewer: str = "student", now: int | None = None,
               ablation: str = "full") -> dict:
        return retrieve.bundle(sid, context, consumer=consumer, viewer=viewer,
                               now=now, root=self.root, ablation=ablation)

    def consolidate(self, sid: str, trigger: str = "manual", now: int | None = None) -> dict:
        return self.consolidator.run(sid, trigger=trigger, now=now)

    # ── 治理 ──
    def forget(self, sid: str, item_id: str, actor: str = "student", mode: str = "tombstone") -> dict:
        return governance.forget(sid, item_id, actor=actor, mode=mode, root=self.root)

    def export(self, sid: str) -> dict:
        return governance.export(sid, root=self.root)

    def audit(self, sid: str, limit: int = 100) -> list[dict]:
        return governance.read_audit(sid, limit=limit, root=self.root)

    # ── 概览与校验 ──
    def summary(self, sid: str, now: int | None = None) -> dict:
        now = int(now if now is not None else time.time())
        events = self.store.read(sid)
        failure_path = self.root / safe_sid(sid) / "elm" / "write_failures.jsonl"
        failures = io_utils.read_jsonl(failure_path)
        beliefs = self.beliefs(sid, kind="concept")
        facts = self.facts(sid, now=now)
        episodes = self.episodes(sid)
        weak = sorted(
            [b for b in beliefs.values() if b.get("attempts", 0) > 0],
            key=lambda b: (b["mu"], -b["attempts"]),
        )[:5]
        return {
            "sid": safe_sid(sid),
            "enabled": self.enabled,
            "events": len(events),
            "last_event_at": int(events[-1]["ts"]) if events else 0,
            "beliefs": len(beliefs),
            "facts": len(facts),
            "episodes": len(episodes),
            "weak_concepts": [
                {"concept": b["subject"], "mu": b["mu"], "status": b["status"], "attempts": b["attempts"]}
                for b in weak
            ],
            "chain_ok": self.store.verify_chain(sid)["ok"] if events else True,
            "write_failures": len(failures),
            "last_write_failure": failures[-1] if failures else None,
        }

    def verify(self, sid: str, rounds: int = 2) -> dict:
        return replay_mod.verify(self.store, sid, rounds=rounds)

    def rebuild(self, sid: str) -> dict:
        report = self.consolidator.rebuild(sid, trigger="rebuild")
        doc = self.belief_store.load(sid)
        return {"beliefs": len(doc.get("beliefs") or {}), "consolidate": report}


def get_elm_service() -> ELMService:
    global _SERVICE
    with _LOCK:
        if _SERVICE is None:
            _SERVICE = ELMService()
        return _SERVICE


def reset_elm_service() -> None:
    """测试用：清空全局单例。"""
    global _SERVICE
    with _LOCK:
        _SERVICE = None
