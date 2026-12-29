"""ELM 的经验记忆层。

该模块借鉴 ReMe 的核心实验思想，但不把经验和学生事实混在一起：
经验描述的是“在某类情境下采取什么行动后得到什么结果”，事实描述的是
“学生具有什么状态”。经验可以被检索，也可以根据后续任务结果更新效用。

实现只依赖本地 JSON，便于离线重放和评测。它不调用模型，也不把模型生成的
内容自动提升为已确认的学生事实。
"""
from __future__ import annotations

import hashlib
import math
import re
import time
from pathlib import Path
from typing import Iterable

from kt.elm import io_utils
from kt.elm.schema import safe_sid
from kt.paths import STUDENTS_DIR

_TOKEN_RE = re.compile(r"[\u4e00-\u9fff]|[A-Za-z0-9_]+")


def _tokens(text: str) -> set[str]:
    return {x.lower() for x in _TOKEN_RE.findall(str(text or "")) if x.strip()}


def _id(trigger: str, action: str, outcome: str, source_key: str = "") -> str:
    raw = "|".join((source_key.strip(), trigger.strip(), action.strip(), outcome.strip()))
    return "exp_" + hashlib.sha1(raw.encode("utf-8")).hexdigest()[:14]


def _similarity(a: str, b: str) -> float:
    aa, bb = _tokens(a), _tokens(b)
    if not aa or not bb:
        return 0.0
    return len(aa & bb) / math.sqrt(len(aa) * len(bb))


class ExperienceStore:
    """保存、检索并根据任务结果更新程序性学习经验。"""

    def __init__(self, root: str | Path | None = None):
        self.root = Path(root) if root is not None else STUDENTS_DIR

    def path(self, sid: str) -> Path:
        return self.root / safe_sid(sid) / "elm" / "experiences.json"

    def load(self, sid: str) -> list[dict]:
        doc = io_utils.read_json(self.path(sid), None) or {}
        return list(doc.get("experiences") or [])

    def save(self, sid: str, experiences: Iterable[dict]) -> None:
        rows = sorted(experiences, key=lambda x: (-float(x.get("utility", 0.5)),
                                                    -int(x.get("updated", 0))))
        io_utils.write_json_atomic(self.path(sid), {"schema": 1, "experiences": rows})

    def learn(
        self,
        sid: str,
        *,
        trigger: str,
        action: str,
        outcome: str,
        conditions: Iterable[str] = (),
        success: bool | None = None,
        evidence: Iterable[str] = (),
        source: str = "experience",
        content: str = "",
        source_key: str = "",
        ts: int | None = None,
    ) -> dict:
        """从一次已完成的尝试中提炼或合并经验。

        ``success`` 只表示该尝试是否通过客观验收；未知时传 ``None``，避免把
        未验证的模型陈述当成成功经验。
        """
        now = int(ts if ts is not None else time.time())
        trigger, action, outcome = str(trigger).strip(), str(action).strip(), str(outcome).strip()
        if not trigger or not action:
            raise ValueError("trigger and action are required")
        row = {
            "id": _id(trigger, action, outcome, source_key),
            "trigger": trigger[:240],
            "action": action[:240],
            "outcome": outcome[:300],
            "content": str(content or ""),
            "source_key": str(source_key or ""),
            "conditions": [str(x)[:120] for x in conditions if str(x).strip()][:12],
            "utility": 0.65 if success is True else (0.35 if success is False else 0.5),
            "uses": 1,
            "successes": int(success is True),
            "failures": int(success is False),
            "status": "active",
            "created": now,
            "updated": now,
            "provenance": [str(x) for x in evidence if str(x).strip()][-20:],
            "source": source,
        }
        rows = self.load(sid)
        target = next((x for x in rows if x.get("id") == row["id"]), None)
        if target is None:
            rows.append(row)
            target = row
        else:
            target["uses"] = int(target.get("uses", 0)) + 1
            target["successes"] = int(target.get("successes", 0)) + int(success is True)
            target["failures"] = int(target.get("failures", 0)) + int(success is False)
            target["utility"] = round((float(target.get("utility", 0.5)) * 0.7) +
                                       (0.85 if success is True else 0.15 if success is False else 0.5) * 0.3, 4)
            target["updated"] = now
            if content and content not in str(target.get("content") or ""):
                target["content"] = (str(target.get("content") or "") + "\n\n" + content)
            target["provenance"] = list(dict.fromkeys(
                list(target.get("provenance") or []) + row["provenance"]))[-20:]
            if outcome and outcome not in str(target.get("outcome") or ""):
                target["outcome"] = (str(target.get("outcome") or "") + "；" + outcome)[:300]
        self.save(sid, rows)
        return dict(target)

    def feedback(self, sid: str, experience_id: str, *, success: bool,
                 evidence: Iterable[str] = (), ts: int | None = None) -> dict | None:
        now = int(ts if ts is not None else time.time())
        rows = self.load(sid)
        target = next((x for x in rows if x.get("id") == experience_id), None)
        if target is None:
            return None
        target["uses"] = int(target.get("uses", 0)) + 1
        target["successes"] = int(target.get("successes", 0)) + int(success)
        target["failures"] = int(target.get("failures", 0)) + int(not success)
        target["utility"] = round((float(target.get("utility", 0.5)) * 0.7) +
                                   (0.85 if success else 0.15) * 0.3, 4)
        target["updated"] = now
        target["provenance"] = list(dict.fromkeys(
            list(target.get("provenance") or []) + [str(x) for x in evidence if str(x).strip()]))[-20:]
        if target["utility"] < 0.2 and target["uses"] >= 3:
            target["status"] = "dormant"
        self.save(sid, rows)
        return dict(target)

    def retrieve(self, sid: str, query: str, *, k: int = 5,
                 min_utility: float = 0.0, now: int | None = None) -> list[dict]:
        """按词项相关性和历史效用检索，结果稳定且可解释。"""
        now = int(now if now is not None else time.time())
        out = []
        for row in self.load(sid):
            if row.get("status") != "active" or float(row.get("utility", 0.0)) < min_utility:
                continue
            text = " ".join((row.get("trigger", ""), row.get("action", ""),
                             row.get("outcome", ""), " ".join(row.get("conditions") or []),
                             row.get("content", "")))
            rel = _similarity(query, text)
            if rel <= 0:
                continue
            age_days = max(0.0, (now - int(row.get("updated", now))) / 86400.0)
            recency = math.exp(-age_days / 180.0)
            item = dict(row)
            item["score"] = round(0.65 * rel + 0.25 * float(row.get("utility", 0.5)) + 0.10 * recency, 4)
            out.append(item)
        return sorted(out, key=lambda x: (-x["score"], x["id"]))[:max(0, int(k))]

    def summary(self, sid: str) -> dict:
        rows = self.load(sid)
        return {
            "experiences": len(rows),
            "active": sum(x.get("status") == "active" for x in rows),
            "mean_utility": round(sum(float(x.get("utility", 0.5)) for x in rows) / max(1, len(rows)), 4),
            "uses": sum(int(x.get("uses", 0)) for x in rows),
        }
