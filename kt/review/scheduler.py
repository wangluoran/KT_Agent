"""概念级复习调度（Q3）：按 ELM 状态定间隔，按图深度排序。"""
from __future__ import annotations

import json
import time
from kt.storage import StatePath as Path
from kt.storage import StorageUnavailable

from kt.paths import student_dir

BASE_DAYS = {
    "unstable": 1, "attempted": 2, "assisted": 3,
    "independent": 7, "transferred": 16, "retained": 35,
}
MASTERED = {"independent", "transferred", "retained"}
MAX_DAYS = 60


def path(sid: str) -> Path:
    return student_dir(sid) / "review_schedule.json"


def has_schedule(sid: str) -> bool:
    return path(sid).exists()


def ensure(sid: str) -> None:
    if not has_schedule(sid):
        save(sid, {"schema": 1, "concepts": {}})


def load(sid: str) -> dict:
    p = path(sid)
    if not p.exists():
        return {"schema": 1, "concepts": {}}
    try:
        doc = json.loads(p.read_text("utf-8"))
        doc.setdefault("schema", 1)
        doc.setdefault("concepts", {})
        return doc
    except StorageUnavailable:
        raise
    except Exception:  # noqa: BLE001
        return {"schema": 1, "concepts": {}}


def save(sid: str, doc: dict) -> None:
    p = path(sid)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(doc, ensure_ascii=False, indent=1), "utf-8")


def interval_days(status: str, correct: bool, *, hints: int = 0, previous: int = 0) -> int:
    base = BASE_DAYS.get(status, 2)
    if previous:
        interval = min(MAX_DAYS, max(base, round(previous * 1.5))) if correct else max(1, round(base * 0.5))
    else:
        interval = base
    if hints:
        interval = max(1, round(interval * 0.6))
    if not correct:
        interval = min(interval, 2)
    return max(1, min(MAX_DAYS, int(interval)))


def update(sid: str, concept: str, *, correct: bool, status: str,
           attempts: int = 0, hints: int = 0, item: str = "",
           now: int | None = None) -> dict:
    """更新一个概念的复习时间。首次学习（attempts<2 且未掌握）不排复习。"""
    now = int(now if now is not None else time.time())
    doc = load(sid)
    old = doc["concepts"].get(concept)
    if old is None and attempts < 2 and status not in MASTERED:
        return {"scheduled": False, "concept": concept, "due": 0}
    interval = interval_days(status, correct, hints=hints,
                             previous=int((old or {}).get("interval") or 0))
    entry = {
        "concept": concept,
        "due": now + interval * 86400,
        "interval": interval,
        "last": now,
        "reps": int((old or {}).get("reps") or 0) + (1 if correct else 0),
        "lapses": int((old or {}).get("lapses") or 0) + (0 if correct else 1),
        "last_item": item or str((old or {}).get("last_item") or ""),
        "last_status": status,
        "last_correct": bool(correct),
    }
    doc["concepts"][concept] = entry
    save(sid, doc)
    return {"scheduled": True, **entry}


def migrate_legacy(sid: str, items_by_concept: dict[str, list[dict]],
                   legacy: dict[str, dict]) -> int:
    """把旧 review.json（每题 SM-2）迁移成概念级 schedule；已有 schedule 不覆盖。"""
    doc = load(sid)
    if doc.get("concepts") or not legacy:
        return 0
    by_id = {str(q.get("id")): q for qs in items_by_concept.values() for q in qs}
    count = 0
    for pid, r in legacy.items():
        q = by_id.get(str(pid))
        if not q:
            continue
        concept = next((str(c).strip() for c in (q.get("concepts") or []) if str(c).strip()), "")
        if not concept or concept in doc["concepts"]:
            continue
        due = int(r.get("due") or 0)
        if not due:
            continue
        last = int(r.get("last") or 0)
        interval = max(1, min(MAX_DAYS, round((due - last) / 86400))) if last else 1
        doc["concepts"][concept] = {
            "concept": concept, "due": due, "interval": interval,
            "last": last, "reps": int(r.get("reps") or 0),
            "lapses": int(r.get("lapses") or 0),
            "last_item": str(pid), "last_status": "attempted",
            "last_correct": True, "migrated_from_legacy": True,
        }
        count += 1
    if count:
        save(sid, doc)
    return count


def due_concepts(sid: str, now: int | None = None) -> dict[str, dict]:
    now = int(now if now is not None else time.time())
    doc = load(sid)
    return {c: e for c, e in (doc.get("concepts") or {}).items()
            if int(e.get("due") or 0) and int(e["due"]) <= now}


def queue(sid: str, graph: dict | None, items_by_concept: dict[str, list[dict]],
          now: int | None = None, limit: int = 12) -> list[dict]:
    """概念级到期队列；每个概念挑一道与上次不同的题。"""
    now = int(now if now is not None else time.time())
    due = due_concepts(sid, now=now)
    if not due:
        return []
    depth = {}
    if graph:
        from kt.graph.query import concept_depth
        depth = concept_depth(graph)
    out = []
    for concept, e in sorted(due.items(), key=lambda kv: (
            depth.get(f"concept:{kv[0]}", 99), kv[1].get("due", 0))):
        cands = list(items_by_concept.get(concept) or [])
        last = str(e.get("last_item") or "")
        if last and len(cands) > 1:
            cands = [q for q in cands if str(q.get("id")) != last] or cands
        if not cands:
            continue
        item = cands[0]
        out.append({
            "concept": concept,
            "due": int(e["due"]),
            "interval": int(e.get("interval") or 0),
            "overdue_days": round((now - int(e["due"])) / 86400, 1),
            "item": item,
            "reason": "due",
            "last_item": last,
        })
        if len(out) >= limit:
            break
    return out
