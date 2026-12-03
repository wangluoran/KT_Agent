"""把旧学生状态迁移为 ELM 事件（幂等、可回滚）。

用法：
  python scripts/migrate_elm.py --dry-run
  python scripts/migrate_elm.py
  python scripts/migrate_elm.py --student <student_id>

迁移内容：
- interactions.jsonl → answer 事件（session 按日期分组）
- learning/evidence.json / profile.json → system 事件（只留痕，不改变信念）
不迁移：原始 token、密钥、聊天全文。
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from kt.elm import io_utils  # noqa: E402
from kt.elm.belief_store import BeliefStore  # noqa: E402
from kt.elm.consolidate import Consolidator  # noqa: E402
from kt.elm.schema import make_event, safe_sid  # noqa: E402
from kt.elm.store import EventStore  # noqa: E402
from kt.paths import STUDENTS_DIR  # noqa: E402


def _day(ts: int) -> str:
    return time.strftime("%Y%m%d", time.localtime(ts))


def _evidence(correct: bool) -> dict:
    return {"kind": "success", "weight": 1.0} if correct else {"kind": "failure", "weight": 0.8}


def migrate_student(sid: str, root: Path, dry_run: bool = False) -> dict:
    root = Path(root)
    safe = safe_sid(sid)
    base = root / safe
    store = EventStore(root)
    consolidator = Consolidator(root)
    meta = consolidator.load_meta(sid)
    report = {"sid": safe, "skipped": False, "events": 0, "sessions": 0, "notes": []}

    if meta.get("migrated_v1"):
        report["skipped"] = True
        return report

    existing = {e["id"] for e in store.read(sid)}
    events: list[dict] = []

    inter = base / "interactions.jsonl"
    if inter.exists():
        for i, line in enumerate(inter.read_text("utf-8").splitlines()):
            if not line.strip():
                continue
            try:
                rec = json.loads(line)
            except ValueError:
                continue
            ts = int(rec.get("timestamp") or rec.get("ts") or time.time())
            concepts = [str(c) for c in (rec.get("concepts") or []) if str(c).strip()]
            correct = bool(int(rec.get("label", 0)))
            ev = make_event(
                sid, "answer",
                {
                    "concepts": concepts,
                    "correct": correct,
                    "item": str(rec.get("problem_id") or ""),
                    "family": concepts[0] if concepts else "",
                    "hints_used": 0,
                    "migrated": True,
                },
                session="migrated:" + _day(ts),
                source={"kind": "migrated", "from": "interactions.jsonl"},
                ts=ts, idem=f"migrated:interactions:{i}",
                evidence=_evidence(correct),
            )
            if ev["id"] not in existing:
                events.append(ev)

    for name in ("learning/evidence.json", "profile.json"):
        p = base / name
        if not p.exists():
            continue
        try:
            payload = json.loads(p.read_text("utf-8"))
        except ValueError:
            continue
        ts = int(p.stat().st_mtime)
        ev = make_event(
            sid, "system", {"migrated": name, "snapshot": payload},
            session="migrated:" + _day(ts), source={"kind": "migrated", "from": name},
            ts=ts, idem=f"migrated:{name}",
        )
        if ev["id"] not in existing:
            events.append(ev)

    report["events"] = len(events)
    report["sessions"] = len({e["session"] for e in events})
    if dry_run or not events:
        return report

    for ev in sorted(events, key=lambda e: (e["ts"], e["id"])):
        store.append(sid, ev)
    BeliefStore(root).rebuild(sid, store=store)
    consolidator.run(sid, trigger="migrate")

    meta = consolidator.load_meta(sid)
    meta.update({"migrated_v1": True, "migrated_at": int(time.time()), "migrated_events": len(events)})
    consolidator.save_meta(sid, meta)
    report["notes"].append("consolidated")
    return report


def candidates(root: Path) -> list[str]:
    root = Path(root)
    if not root.exists():
        return []
    out = []
    for d in sorted(root.iterdir()):
        if not d.is_dir():
            continue
        if (d / "interactions.jsonl").exists() or (d / "learning").exists() or (d / "profile.json").exists():
            out.append(d.name)
    return out


def migrate_all(root: Path | None = None, dry_run: bool = False, only: str | None = None) -> list[dict]:
    root = Path(root) if root is not None else STUDENTS_DIR
    ids = [only] if only else candidates(root)
    return [migrate_student(sid, root, dry_run=dry_run) for sid in ids]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--student", default=None)
    ap.add_argument("--root", default=None)
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()
    root = Path(args.root) if args.root else STUDENTS_DIR
    reports = migrate_all(root, dry_run=args.dry_run, only=args.student)
    total = sum(r["events"] for r in reports)
    for r in reports:
        if r["events"] or not r["skipped"]:
            print(f"{r['sid']}: events={r['events']} sessions={r['sessions']} skipped={r['skipped']}")
    print(f"TOTAL events={total} students={len(reports)} dry_run={args.dry_run}")


if __name__ == "__main__":
    main()
