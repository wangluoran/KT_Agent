"""事件账本：按学生分目录的 append-only 存储。

目录：<root>/<sid>/memory/events.jsonl
- append 时补 seq/prev/hash，形成哈希链；
- 同一 id 重复 append 直接返回已存在事件（幂等）；
- verify_chain 可检出篡改、断链、序号跳变。
"""
from __future__ import annotations

from kt.storage import StatePath as Path
from kt.storage import StorageUnavailable

from kt.elm import io_utils
from kt.elm.schema import (
    SchemaError,
    event_hash,
    safe_sid,
    validate_event,
    verify_event,
)
from kt.paths import STUDENTS_DIR


class EventStore:
    def __init__(self, root: str | Path | None = None):
        self.root = Path(root) if root is not None else STUDENTS_DIR
        self._last: dict[str, dict] = {}
        self._ids: dict[str, set[str]] = {}

    # ── 路径 ──
    def elm_dir(self, sid: str) -> Path:
        return self.root / safe_sid(sid) / "elm"

    def events_path(self, sid: str) -> Path:
        return self.elm_dir(sid) / "events.jsonl"

    # ── 读取 ──
    def read(self, sid: str, since_seq: int = 0, limit: int | None = None) -> list[dict]:
        path = self.events_path(sid)
        with io_utils.lock_for(path):
            rows = io_utils.read_jsonl(path)
        rows = [r for r in rows if int(r.get("seq", 0)) > since_seq]
        if limit is not None:
            rows = rows[-limit:]
        return rows

    def _ensure(self, sid: str) -> None:
        sid = safe_sid(sid)
        if sid in self._ids:
            return
        rows = io_utils.read_jsonl(self.events_path(sid))
        self._ids[sid] = {r.get("id", "") for r in rows}
        if rows:
            self._last[sid] = rows[-1]

    def last(self, sid: str) -> dict | None:
        sid = safe_sid(sid)
        rows = self.read(sid)
        self._last[sid] = rows[-1] if rows else None
        self._ids[sid] = {row.get("id", "") for row in rows}
        return self._last[sid]

    def count(self, sid: str) -> int:
        return len(self.read(sid))

    # ── 写入 ──
    def append(self, sid: str, event: dict) -> dict:
        sid = safe_sid(sid)
        path = self.events_path(sid)
        # Lock the whole read → sequence/hash → append transaction. Reload under the
        # lock so separate EventStore instances cannot append with a stale chain head.
        with io_utils.lock_for(path):
            event = dict(event)
            event["sid"] = sid
            validate_event(event)
            rows = io_utils.read_jsonl(path)
            self._ids[sid] = {row.get("id", "") for row in rows}
            last = rows[-1] if rows else None
            if event["id"] in self._ids[sid]:
                existing = next((row for row in rows if row.get("id") == event["id"]), None)
                if existing is not None:
                    self._last[sid] = last
                    return existing
                raise SchemaError("事件 id 重复但无法回读")
            event["seq"] = int(last["seq"]) + 1 if last else 1
            event["prev"] = last["hash"] if last else ""
            event["hash"] = event_hash(event)
            io_utils.append_jsonl(path, event)
            self._last[sid] = event
            self._ids[sid].add(event["id"])
            return event

    def append_many(self, sid: str, events: list[dict]) -> list[dict]:
        """在同一把锁内按序追加一批事件，保持哈希链/幂等语义，只做一次批量落盘。"""
        sid = safe_sid(sid)
        if not events:
            return []
        path = self.events_path(sid)
        with io_utils.lock_for(path):
            rows = io_utils.read_jsonl(path)
            by_id = {row.get("id", ""): row for row in rows}
            last = rows[-1] if rows else None
            out: list[dict] = []
            pending: list[dict] = []
            for raw in events:
                event = dict(raw)
                event["sid"] = sid
                validate_event(event)
                if event["id"] in by_id:
                    out.append(by_id[event["id"]])
                    continue
                event["seq"] = int(last["seq"]) + 1 if last else 1
                event["prev"] = last["hash"] if last else ""
                event["hash"] = event_hash(event)
                by_id[event["id"]] = event
                last = event
                out.append(event)
                pending.append(event)
            if pending:
                io_utils.append_jsonl_many(path, pending)
                self._last[sid] = last
                self._ids[sid] = set(by_id)
            return out

    # ── 校验 ──
    def verify_chain(self, sid: str) -> dict:
        rows = self.read(sid)
        errors: list[str] = []
        seen: set[str] = set()
        prev_hash = ""
        expect_seq = 1
        for row in rows:
            if row.get("id") in seen:
                errors.append(f"重复 id: {row.get('id')}")
            seen.add(row.get("id"))
            if not verify_event(row):
                errors.append(f"哈希不匹配: {row.get('id')}")
            if row.get("prev", "") != prev_hash:
                errors.append(f"断链: {row.get('id')}")
            if int(row.get("seq", -1)) != expect_seq:
                errors.append(f"序号跳变: {row.get('id')} seq={row.get('seq')} 期望={expect_seq}")
            prev_hash = row.get("hash", "")
            expect_seq += 1
        return {"ok": not errors, "checked": len(rows), "errors": errors[:20]}

    def effective_events(self, sid: str) -> list[dict]:
        """Ledger events excluding answer evidence explicitly retracted later."""
        rows = self.read(sid)
        retracted = {str((e.get("payload") or {}).get("event_id") or "")
                     for e in rows if e.get("type") == "evidence_retract"}
        return [e for e in rows if e.get("id") not in retracted
                and e.get("type") != "evidence_retract"]


def event_index(events: list[dict]) -> dict[str, dict]:
    return {e["id"]: e for e in events}
