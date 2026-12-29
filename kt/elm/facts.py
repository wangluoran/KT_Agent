"""事实层：关于学生的稳定陈述（错因/偏好/策略/目标/约束）。

写入规则：
- LLM 只能提 candidate；确认需要跨情境证据或教师确认；
- 同义合并（字符序列相似度 ≥ 0.86）；
- 反证只降置信度并保留，不静默删除；
- TTL 到期转 retired，检索不再返回。
"""
from __future__ import annotations

import difflib
import hashlib
import re
import time
from pathlib import Path
from typing import Iterable

from kt.elm import io_utils
from kt.elm.schema import safe_sid
from kt.paths import STUDENTS_DIR

FACT_KINDS = ("misconception", "preference", "strategy", "goal", "constraint", "self_assessment", "world_fact")
STATUSES = ("candidate", "confirmed", "dormant", "retired")
TTL_DAYS = {
    "world_fact": 3650,
    "misconception": 90,
    "preference": 180,
    "strategy": 120,
    "goal": 60,
    "constraint": 365,
    "self_assessment": 30,
}
SIM_THRESHOLD = 0.82
MAX_ACTIVE = 80
MOMENTUM = 0.25

_PUNCT = re.compile(r"[\s，。！？、,.!?;；:：\"'“”‘’()（）\[\]【】—\-_/]+")


def normalize(text: str) -> str:
    return _PUNCT.sub("", str(text or "")).lower()


def fact_id(kind: str, subject: str, text: str) -> str:
    material = f"{kind}|{subject}|{normalize(text)}"
    return "fact_" + hashlib.sha1(material.encode("utf-8")).hexdigest()[:12]


def similarity(a: str, b: str) -> float:
    return difflib.SequenceMatcher(None, normalize(a), normalize(b)).ratio()


def make_fact(
    kind: str,
    subject: str,
    text: str,
    *,
    scope: str = "private",
    status: str = "candidate",
    omega: float = 0.5,
    ts: int | None = None,
    provenance: list[str] | None = None,
    source: dict | None = None,
    misconception_id: str = "",
    ttl_days: int | None = None,
    relation: str = "",
    obj: str = "",
    version: int = 0,
) -> dict:
    if kind not in FACT_KINDS:
        raise ValueError(f"未知事实类型: {kind}")
    now = int(ts if ts is not None else time.time())
    return {
        "id": fact_id(kind, subject, text),
        "kind": kind,
        "subject": subject,
        "text": text,
        "status": status,
        "omega": round(float(omega), 4),
        "count": 1,
        "created": now,
        "last_confirmed": now,
        "ttl_days": int(ttl_days if ttl_days is not None else TTL_DAYS[kind]),
        "scope": scope,
        "provenance": list(provenance or [])[-20:],
        "source": source or {"kind": "rule"},
        "misconception_id": misconception_id,
        "relation": relation,
        "object": obj,
        "version": int(version or 0),
    }


def _merge_provenance(a: list[str], b: list[str]) -> list[str]:
    seen: set[str] = set()
    out: list[str] = []
    for x in list(a) + list(b):
        if x and x not in seen:
            seen.add(x)
            out.append(x)
    return out[-30:]


def merge(facts: list[dict], candidate: dict, *, now: int | None = None) -> tuple[list[dict], str]:
    """把候选事实并入列表，返回 (facts, action)，action ∈ added/merged/ignored。"""
    facts = [dict(f) for f in facts]
    now = int(now if now is not None else candidate.get("last_confirmed") or time.time())

    # 世界事实：同一 subject+relation 的新版本覆盖旧版本（版本号/时间较大者胜），
    # 旧事实保留为 retired 以便审计，但不进入活跃召回。
    if candidate.get("kind") == "world_fact":
        key = (candidate.get("subject"), candidate.get("relation") or candidate.get("subject"))
        old = [f for f in facts if f.get("kind") == "world_fact" and
               (f.get("subject"), f.get("relation") or f.get("subject")) == key]
        cand_ver = (int(candidate.get("version") or 0), int(candidate.get("last_confirmed") or 0), candidate.get("text", ""))
        if old:
            newest = max(old, key=lambda f: (int(f.get("version") or 0), int(f.get("last_confirmed") or 0), f.get("text", "")))
            if cand_ver == (int(newest.get("version") or 0), int(newest.get("last_confirmed") or 0), newest.get("text", "")) or cand_ver < (int(newest.get("version") or 0), int(newest.get("last_confirmed") or 0), newest.get("text", "")):
                if candidate.get("text") == newest.get("text"):
                    return facts, "ignored"
                return facts, "ignored"
            for f in old:
                if f.get("status") != "retired":
                    f["status"] = "retired"
                    f["superseded_by"] = candidate.get("id")
        candidate["status"] = "confirmed"
        facts.append(candidate)
        return facts, "added"

    target = None
    for f in facts:
        if f.get("kind") != candidate["kind"] or f.get("subject") != candidate["subject"]:
            continue
        if (f.get("kind") == "misconception" and f.get("misconception_id") and
                candidate.get("misconception_id") and f["misconception_id"] != candidate["misconception_id"]):
            continue
        if f.get("status") in ("retired", "dormant"):
            continue
        if f.get("id") == candidate["id"] or similarity(f.get("text", ""), candidate["text"]) >= SIM_THRESHOLD:
            target = f
            break

    if target is None:
        facts.append(candidate)
        return _enforce_cap(facts, now), "added"

    prior = set(target.get("provenance") or [])
    novel = set(candidate.get("provenance") or []) - prior
    # Re-running consolidation over the same evidence must be idempotent.
    if candidate.get("provenance") and target.get("provenance") and not novel:
        return facts, "ignored"

    # 同一事实被再次观察到：置信度动量上升，计数 +1
    target["count"] = int(target.get("count", 1)) + max(1, len(novel))
    if target.get("status") == "dormant":
        target["status"] = "confirmed"
        target.pop("dormant_reason", None)
    target["omega"] = round(float(target["omega"]) + MOMENTUM * (1.0 - float(target["omega"])), 4)
    target["last_confirmed"] = now
    target["provenance"] = _merge_provenance(target.get("provenance") or [], candidate.get("provenance") or [])
    from kt.elm.schema import SCOPE_RANK
    target["scope"] = min((target.get("scope", "private"), candidate.get("scope", "private")),
                          key=lambda s: SCOPE_RANK.get(s, 0))
    if candidate.get("misconception_id") and not target.get("misconception_id"):
        target["misconception_id"] = candidate["misconception_id"]
    if target["count"] >= 2 and target.get("status") == "candidate":
        target["status"] = "confirmed"
    return _enforce_cap(facts, now), "merged"


def _enforce_cap(facts: list[dict], now: int) -> list[dict]:
    active = [f for f in facts if f.get("status") != "retired" and f.get("kind") != "world_fact"]
    if len(active) <= MAX_ACTIVE:
        return facts
    # 超出上限：把置信度最低、最久未确认的转 retired
    order = sorted(
        active,
        key=lambda f: (float(f.get("omega", 0.0)), int(f.get("last_confirmed", 0))),
    )
    retire = {id(f) for f in order[: len(active) - MAX_ACTIVE]}
    for f in facts:
        if id(f) in retire:
            f["status"] = "retired"
    return facts


def weaken_for_absence(facts: list[dict], subject: str, now: int, factor: float = 0.85) -> list[dict]:
    """同一主题上出现反证（连续做对/不再出现该错因）时温和降权。"""
    for f in facts:
        if f.get("subject") != subject or f.get("status") == "retired":
            continue
        if f.get("kind") != "misconception":
            continue
        f["omega"] = round(float(f.get("omega", 0.5)) * factor, 4)
        if f["omega"] < 0.4:
            f["status"] = "retired"
    return facts


def retire_misconceptions(facts: list[dict], subject: str, mu: float, status: str,
                          consecutive_correct: int = 0) -> list[dict]:
    """学生在该概念上已稳定掌握时，淘汰旧的错因事实（保留反证痕迹）。"""
    corrected = int(consecutive_correct or 0) >= 3 and status in (
        "independent", "transferred", "retained")
    mastered = float(mu) >= 0.75 and status in ("independent", "transferred", "retained")
    if not corrected and not mastered:
        return facts
    for f in facts:
        if f.get("subject") == subject and f.get("kind") == "misconception" and f.get("status") != "retired":
            # 休眠而非删除：不再被检索，但保留记录；再次出错会复活
            f["status"] = "dormant"
            f["dormant_reason"] = "corrected" if corrected else "mastered"
    return facts


def retire_stale(facts: list[dict], subject: str, recent_answers: list[dict], window: int = 6) -> list[dict]:
    """最近 window 次作答里不再出现该错误选项 → 该错因已陈旧。"""
    recent = recent_answers[-window:]
    if len(recent) < window:
        return facts
    wrong_opts = set()
    for e in recent:
        p = e.get("payload") or {}
        if p.get("correct"):
            continue
        for key in ("response", "selected", "answer"):
            if p.get(key):
                wrong_opts.add(str(p[key]).strip().upper()[:12])
    for f in facts:
        if f.get("subject") != subject or f.get("kind") != "misconception" or f.get("status") == "retired":
            continue
        mid = str(f.get("misconception_id") or "")
        opt = mid.split(":", 1)[1] if mid.startswith("option:") else ""
        if opt and opt not in wrong_opts:
            f["status"] = "retired"
            f["retired_reason"] = "stale"
    return facts


def active(facts: Iterable[dict], now: int | None = None) -> list[dict]:
    now = int(now if now is not None else time.time())
    out = []
    for f in facts:
        if f.get("status") in ("retired", "dormant"):
            continue
        ttl = int(f.get("ttl_days") or 0)
        if ttl and now - int(f.get("last_confirmed") or f.get("created") or 0) > ttl * 86400:
            continue
        out.append(f)
    return out


class FactStore:
    def __init__(self, root: str | Path | None = None):
        self.root = Path(root) if root is not None else STUDENTS_DIR

    def path(self, sid: str) -> Path:
        return self.root / safe_sid(sid) / "elm" / "facts.json"

    def load(self, sid: str) -> list[dict]:
        doc = io_utils.read_json(self.path(sid), None) or {}
        return list(doc.get("facts") or [])

    def save(self, sid: str, facts: list[dict]) -> None:
        io_utils.write_json_atomic(self.path(sid), {"schema": 1, "facts": facts})
