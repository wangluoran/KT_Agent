"""信念快照：可增量更新，也可从事件全量重建。

beliefs.json 结构：
{"schema":1, "as_of_seq":N, "as_of_hash":"…", "beliefs":{ "concept::x": {...} }}
增量更新只在事件序号连续时使用；发现缺口就全量重建，避免静默错位。
"""
from __future__ import annotations

from pathlib import Path

from kt.elm import belief as belief_mod
from kt.elm import io_utils
from kt.elm.schema import safe_sid
from kt.elm.store import EventStore
from kt.paths import STUDENTS_DIR


class BeliefStore:
    def __init__(self, root: str | Path | None = None):
        self.root = Path(root) if root is not None else STUDENTS_DIR

    def path(self, sid: str) -> Path:
        return self.root / safe_sid(sid) / "elm" / "beliefs.json"

    def load(self, sid: str) -> dict:
        doc = io_utils.read_json(self.path(sid), None)
        if not doc or "beliefs" not in doc:
            return {"schema": 1, "as_of_seq": 0, "as_of_hash": "", "beliefs": {}}
        return doc

    def save(self, sid: str, doc: dict) -> None:
        io_utils.write_json_atomic(self.path(sid), doc)

    def rebuild(self, sid: str, events: list[dict] | None = None,
                store: EventStore | None = None) -> dict:
        if events is None:
            store = store or EventStore(self.root)
            events = store.effective_events(sid)
        else:
            retracted = {str((e.get("payload") or {}).get("event_id") or "")
                         for e in events if e.get("type") == "evidence_retract"}
            events = [e for e in events if e.get("id") not in retracted
                      and e.get("type") != "evidence_retract"]
        beliefs = belief_mod.beliefs_from_events(events)
        raw = store.read(sid) if store else events
        last = raw[-1] if raw else None
        doc = {
            "schema": 1,
            "as_of_seq": int(last["seq"]) if last else 0,
            "as_of_hash": last["hash"] if last else "",
            "beliefs": beliefs,
        }
        self.save(sid, doc)
        return doc

    def update(self, sid: str, events: list[dict], store: EventStore) -> dict:
        """把新事件增量并入快照；序号不连续时退化为全量重建。"""
        doc = self.load(sid)
        as_of = int(doc.get("as_of_seq", 0))
        pending = [e for e in events if int(e.get("seq", 0)) > as_of]
        if not pending:
            return doc
        if any(e.get("type") == "evidence_retract" for e in pending):
            return self.rebuild(sid, store=store)
        if int(pending[0].get("seq", 0)) != as_of + 1:
            return self.rebuild(sid, store=store)
        beliefs = dict(doc.get("beliefs") or {})
        for event in pending:
            for kind, subject in belief_mod.subjects_of(event):
                key = belief_mod.key_of(kind, subject)
                b = beliefs.get(key) or belief_mod.empty(kind, subject)
                beliefs[key] = belief_mod.apply_event(b, event)
        last = pending[-1]
        doc = {
            "schema": 1,
            "as_of_seq": int(last["seq"]),
            "as_of_hash": last["hash"],
            "beliefs": beliefs,
        }
        self.save(sid, doc)
        return doc

    def digest(self, sid: str) -> str:
        return belief_mod.replay_digest(self.load(sid).get("beliefs") or {})
