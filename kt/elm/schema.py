"""ELM 事件 schema：类型、作用域、规范化、哈希链与校验。

事件是唯一事实源：不可变、只追加、可重放。所有字段都参与哈希，
因此修改任何历史字段都会破坏链，可被 verify_chain 检出。
"""
from __future__ import annotations

import hashlib
import json
import time
from typing import Any

SCHEMA_VERSION = 1

EVENT_TYPES = {
    "session_start",
    "session_end",
    "view",
    "answer",
    "hint",
    "help",
    "redo",
    "review",
    "tutor_turn",
    "coach_speak",
    "teacher_note",
    "world_fact",
    "self_report",
    "system",
    "evidence_retract",
}

SCOPES = ("private", "teacher", "class", "research")
EVIDENCE_KINDS = ("success", "failure", "unknown", "neutral")

# 作用域可见性：数字越大越公开；检索时按查看者角色取上限
SCOPE_RANK = {"private": 0, "teacher": 1, "class": 2, "research": 3}


class SchemaError(ValueError):
    """事件不符合 schema。"""


def safe_sid(student_id: str) -> str:
    s = "".join(c for c in str(student_id) if c.isalnum() or c in "._-@")
    return s or "_anon"


def canonical(obj: Any) -> str:
    return json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def sha1_hex(text: str) -> str:
    return hashlib.sha1(text.encode("utf-8")).hexdigest()


def make_event(
    sid: str,
    type: str,
    payload: dict | None = None,
    *,
    session: str = "",
    source: dict | None = None,
    scope: str = "private",
    ts: int | None = None,
    idem: str | None = None,
    evidence: dict | None = None,
) -> dict:
    """构造事件（不含 seq/prev/hash，由 EventStore.append 补齐）。"""
    if type not in EVENT_TYPES:
        raise SchemaError(f"未知事件类型: {type}")
    if scope not in SCOPES:
        raise SchemaError(f"非法作用域: {scope}")
    payload = payload or {}
    now = int(ts if ts is not None else time.time())
    material = {
        "sid": safe_sid(sid),
        "session": session,
        "type": type,
        "ts": now,
        "payload": payload,
        "idem": idem or "",
    }
    evt_id = "evt_" + sha1_hex(canonical(material))[:16]
    return {
        "id": evt_id,
        "schema": SCHEMA_VERSION,
        "sid": safe_sid(sid),
        "seq": 0,
        "ts": now,
        "session": session,
        "type": type,
        "scope": scope,
        "source": source or {},
        "payload": payload,
        "evidence": evidence or {"kind": "neutral", "weight": 0.0},
        "prev": "",
        "hash": "",
    }


def event_hash(event: dict) -> str:
    body = {k: v for k, v in event.items() if k != "hash"}
    return sha1_hex(canonical(body))


def validate_event(event: dict) -> dict:
    if not isinstance(event, dict):
        raise SchemaError("事件必须是 dict")
    required = ("id", "schema", "sid", "seq", "ts", "type", "scope", "payload",
                "evidence", "prev", "hash")
    for key in required:
        if key not in event:
            raise SchemaError(f"缺少字段: {key}")
    if event["schema"] != SCHEMA_VERSION:
        raise SchemaError(f"schema 版本不匹配: {event['schema']}")
    if event["type"] not in EVENT_TYPES:
        raise SchemaError(f"未知事件类型: {event['type']}")
    if event["scope"] not in SCOPES:
        raise SchemaError(f"非法作用域: {event['scope']}")
    if not isinstance(event["payload"], dict):
        raise SchemaError("payload 必须是 dict")
    if not isinstance(event["evidence"], dict) or event["evidence"].get("kind") not in EVIDENCE_KINDS:
        raise SchemaError("evidence.kind 非法")
    if not isinstance(event["seq"], int) or event["seq"] < 0:
        raise SchemaError("seq 必须是非负整数")
    if not isinstance(event["ts"], int) or event["ts"] <= 0:
        raise SchemaError("ts 必须是正整数")
    return event


def verify_event(event: dict) -> bool:
    return event.get("hash") == event_hash(event)
