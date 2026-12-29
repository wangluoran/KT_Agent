"""情节层：把一次会话压成可检索、可引用的摘要。"""
from __future__ import annotations

import hashlib
import time
from pathlib import Path

from kt.elm import io_utils
from kt.elm.schema import safe_sid
from kt.paths import STUDENTS_DIR
from kt.elm import teaching


def _episode_id(session: str, date: str) -> str:
    material = f"{session or 'adhoc'}|{date}"
    return "ep_" + hashlib.sha1(material.encode("utf-8")).hexdigest()[:10]


def build(sid: str, session: str, events: list[dict]) -> dict | None:
    if not events:
        return None
    events = sorted(events, key=lambda e: int(e.get("seq", 0)))
    started, ended = int(events[0]["ts"]), int(events[-1]["ts"])
    answers = [e for e in events if e.get("type") in ("answer", "review")]
    correct = [e for e in answers if (e.get("payload") or {}).get("correct")]
    independent = [
        e for e in correct
        if not (e.get("payload") or {}).get("hints_used")
        and not (e.get("payload") or {}).get("seen_answer")
        and not (e.get("payload") or {}).get("is_review")
    ]
    hints = [e for e in events if e.get("type") == "hint"]
    helps = [e for e in events if e.get("type") == "help"]
    max_hint = max([int((h.get("payload") or {}).get("level") or 1) for h in hints] or [0])

    concepts: list[str] = []
    failed: dict[str, int] = {}
    for e in events:
        p = e.get("payload") or {}
        for c in p.get("concepts") or ([p["concept"]] if p.get("concept") else []):
            c = str(c)
            if c not in concepts:
                concepts.append(c)
            if e.get("type") in ("answer", "review") and not p.get("correct"):
                failed[c] = failed.get(c, 0) + 1

    lesson = ""
    for e in events:
        src = e.get("source") or {}
        if src.get("lesson"):
            lesson = str(src["lesson"])
            break

    date = time.strftime("%Y%m%d", time.localtime(started))
    summary = _summary(answers, correct, independent, hints, helps, max_hint, failed, concepts)
    summary, excerpts, pending, pending_ids = teaching.summary(events, summary)
    # A derived record may never become more visible than its source events.
    scopes = [e.get("scope", "private") for e in events]
    from kt.elm.schema import SCOPE_RANK
    scope = min(scopes, key=lambda s: SCOPE_RANK.get(s, 0))
    signals: list[str] = []
    if max_hint >= 2:
        signals.append(f"hint_level_{max_hint}")
    for c, n in failed.items():
        if n >= 2:
            signals.append(f"repeat_failure:{c}")
    if independent:
        signals.append("independent_success")

    return {
        "id": _episode_id(session, date),
        "sid": safe_sid(sid),
        "session": session,
        "lesson": lesson,
        "started": started,
        "ended": ended,
        "summary": summary,
        "schema": 2,
        "excerpts": excerpts,
        "pending_task": pending,
        "pending_provenance": pending_ids,
        "signals": signals,
        "outcome": {
            "answers": len(answers),
            "correct": len(correct),
            "independent": len(independent),
            "hints": len(hints),
            "helps": len(helps),
            "max_hint": max_hint,
        },
        "concepts": concepts[:12],
        "scope": scope,
        "provenance": [e["id"] for e in events][-30:],
        "created": ended,
    }


def _summary(answers, correct, independent, hints, helps, max_hint, failed, concepts) -> str:
    if not answers:
        return "本次只浏览了内容，没有作答。"
    parts = [f"作答 {len(answers)} 题，答对 {len(correct)} 题，独立完成 {len(independent)} 题"]
    if hints:
        parts.append(f"用了 {len(hints)} 次提示（最高第 {max_hint} 层）")
    if helps:
        parts.append(f"看了 {len(helps)} 次讲解")
    hard = [f"{c}（错 {n} 次）" for c, n in failed.items() if n >= 2]
    if hard:
        parts.append("主要困难：" + "、".join(hard[:3]))
    elif failed:
        parts.append("有零散错误：" + "、".join(list(failed)[:3]))
    elif concepts:
        parts.append("本次没有明显卡点")
    return "；".join(parts) + "。"


class EpisodeStore:
    def __init__(self, root: str | Path | None = None):
        self.root = Path(root) if root is not None else STUDENTS_DIR

    def path(self, sid: str) -> Path:
        return self.root / safe_sid(sid) / "elm" / "episodes.json"

    def load(self, sid: str) -> list[dict]:
        doc = io_utils.read_json(self.path(sid), None) or {}
        return list(doc.get("episodes") or [])

    def save(self, sid: str, episodes: list[dict]) -> None:
        episodes = sorted(episodes, key=lambda e: int(e.get("started", 0)))
        io_utils.write_json_atomic(self.path(sid), {"schema": 1, "episodes": episodes})

    def upsert(self, sid: str, episode: dict) -> list[dict]:
        items = self.load(sid)
        for i, old in enumerate(items):
            if old.get("id") == episode["id"]:
                items[i] = episode
                break
        else:
            items.append(episode)
        self.save(sid, items)
        return items
