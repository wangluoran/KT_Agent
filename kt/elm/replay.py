"""重放：从事件日志确定性重建信念，并校验一致性。"""
from __future__ import annotations

from kt.elm import belief as belief_mod
from kt.elm.belief_store import BeliefStore
from kt.elm.store import EventStore


def rebuild(store: EventStore, sid: str, persist: bool = True) -> dict:
    events = store.effective_events(sid)
    beliefs = belief_mod.beliefs_from_events(events)
    if persist:
        bstore = BeliefStore(store.root)
        raw = store.read(sid)
        last = raw[-1] if raw else None
        bstore.save(sid, {
            "schema": 1,
            "as_of_seq": int(last["seq"]) if last else 0,
            "as_of_hash": last["hash"] if last else "",
            "beliefs": beliefs,
        })
    return beliefs


def verify(store: EventStore, sid: str, rounds: int = 2) -> dict:
    """重放 rounds 次，比较摘要；同时与当前快照比较。"""
    digests = [belief_mod.replay_digest(rebuild(store, sid, persist=False)) for _ in range(max(1, rounds))]
    snapshot = BeliefStore(store.root).load(sid)
    snapshot_digest = belief_mod.replay_digest(snapshot.get("beliefs") or {}) if snapshot.get("beliefs") else ""
    return {
        "sid": sid,
        "deterministic": len(set(digests)) == 1,
        "digest": digests[0] if digests else "",
        "snapshot_matches": snapshot_digest == digests[0] if snapshot_digest else False,
        "events": len(store.read(sid)),
    }
