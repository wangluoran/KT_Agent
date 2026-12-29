"""Evidence-anchored procedural memory inspired by ReMe's extract/integrate loop.

The event ledger is authoritative. Reflections are candidates; replay reevaluates
their source outcomes so retractions and forget rules remain effective. No student
fact or grade is inferred from a procedural reflection.
"""
from __future__ import annotations

import hashlib
import json
import time
from pathlib import Path

from kt.elm import io_utils, governance
from kt.elm.schema import canonical, safe_sid, SCOPE_RANK
from kt.elm.store import EventStore
from kt.elm.experience import _similarity
from kt.paths import STUDENTS_DIR

KIND = "pedagogical_attempt"
REFLECTION = "pedagogical_reflection"
FORGET = "pedagogical_forget"


def outcome(event):
    """Only externally reviewed, independent answers are verified outcomes."""
    p = (event or {}).get("payload") or {}
    if (event or {}).get("type") not in ("answer", "review") or type(p.get("correct")) is not bool:
        return None
    if not p.get("item_reviewed") or p.get("assessment_source") not in ("teacher", "human", "answer_key", "environment"):
        return None
    if p.get("hints_used") or p.get("seen_answer"):
        return None
    return p["correct"]


def _identity(attempt):
    subskill = str(attempt.get("subskill") or "").strip()
    # Preserve old IDs for concept-only memories.
    return ((attempt["concept"], "skill:" + subskill, attempt["strategy_key"])
            if subskill else (attempt["concept"], attempt["strategy_key"]))


class ProcedureMemory:
    def __init__(self, root=None):
        self.root = Path(root) if root is not None else STUDENTS_DIR
        self.events = EventStore(self.root)

    def path(self, sid):
        return self.root / safe_sid(sid) / "elm" / "procedures.json"

    def _rows(self, sid):
        return self.events.effective_events(sid)

    def attempts(self, sid):
        events = self._rows(sid)
        by_id = {e["id"]: e for e in events}
        from kt.elm.episode import _episode_id
        forgotten = set(governance.load_tombstones(sid, self.root)["episodes"])
        hidden_sources = {e["id"] for e in events if _episode_id(e.get("session", ""),
            time.strftime("%Y%m%d", time.localtime(e["ts"]))) in forgotten}
        result = []
        for e in events:
            p = e.get("payload") or {}
            if e["type"] != "system" or p.get("kind") != KIND:
                continue
            ids = p.get("evidence_ids") or []
            if set(ids) & hidden_sources:
                continue
            evidence = [by_id[i] for i in ids if i in by_id]
            verification = outcome(by_id.get(p.get("outcome_event_id")))
            # Outcome or action evidence retracted -> not a verified experience.
            if len(evidence) != len(ids):
                verification = None
            result.append({"id": e["id"], "concept": p["concept"], "subskill": p.get("subskill", ""),
                "trigger": p["trigger"],
                "steps": p["steps"], "strategy_key": p["strategy_key"],
                "conditions": p.get("conditions", []), "failure_boundaries": p.get("failure_boundaries", []),
                "evidence_ids": ids, "outcome_event_id": p.get("outcome_event_id"),
                "used_procedure_ids": p.get("used_procedure_ids", []),
                "context_key": p.get("context_key", "unspecified"),
                "verified_outcome": verification,
                "status": "verified" if verification is not None else "provisional",
                "scope": e["scope"], "ts": e["ts"]})
        return result

    def record(self, service, sid, *, concept, trigger, steps, outcome_event_id, subskill="",
               evidence_ids, strategy_key="", conditions=(), failure_boundaries=(),
               used_procedure_ids=(), context_key="unspecified", session="", ts=None):
        if not service.enabled:
            return None
        steps = list(steps)
        if (not concept or not trigger or not steps or len(steps) > 12 or
                any(not isinstance(s, str) or not s.strip() or len(s) > 500 for s in steps)):
            raise ValueError("A teaching attempt needs a concept, trigger and 1–12 explicit steps")
        events = {e["id"]: e for e in self._rows(sid)}
        ids = list(dict.fromkeys([*evidence_ids, outcome_event_id]))
        if any(i not in events for i in ids):
            raise ValueError("Attempt evidence must belong to the same learner's effective ledger")
        assessment = events[outcome_event_id]
        if assessment["type"] not in ("answer", "review"):
            raise ValueError("Outcome must reference an answer/review event, not a model success claim")
        labels = assessment["payload"].get("concepts") or [assessment["payload"].get("concept")]
        if concept not in labels:
            raise ValueError("Outcome concept must match the attempt concept")
        if subskill and subskill not in (assessment["payload"].get("subskills") or
                                         assessment["payload"].get("skill_ids") or []):
            raise ValueError("Outcome subskill must match the authored answer subskill")
        action_material = "\n".join(canonical(events[i].get("payload", {})) for i in ids if i != outcome_event_id)
        if any((events[i]["ts"], events[i]["seq"]) > (assessment["ts"], assessment["seq"]) for i in ids):
            raise ValueError("Teaching actions cannot occur after the outcome they explain")
        if any(step not in action_material for step in steps):
            raise ValueError("Every teaching step must be present in the cited action evidence")
        now = int(ts if ts is not None else time.time())
        if any(events[i]["ts"] > now for i in ids):
            raise ValueError("Future evidence cannot be used")
        # All claimed procedure usage must already exist before this outcome.
        available = {p["id"]: p for p in self.rebuild(sid)
                     if p["created"] <= assessment["ts"] and p["concept"] == concept
                     and p.get("subskill", "") == str(subskill or "")}
        if not set(used_procedure_ids) <= set(available):
            raise ValueError("Unknown or future procedure usage")
        for pid in used_procedure_ids:
            if available[pid]["steps"] != steps:
                raise ValueError("Applied procedure steps must match the recorded action sequence")
        if not isinstance(context_key, str) or not context_key.strip() or len(context_key) > 160:
            raise ValueError("context_key must be a nonempty authored task-context identifier")
        step_key = hashlib.sha256(canonical(steps).encode()).hexdigest()[:16]
        key = (strategy_key.strip() + ":" if strategy_key.strip() else "") + step_key
        scope = min((events[i]["scope"] for i in ids), key=lambda s: SCOPE_RANK[s])
        payload = {"kind": KIND, "concept": concept, "subskill": str(subskill or "")[:160],
            "trigger": str(trigger)[:500], "steps": steps,
            "strategy_key": key, "conditions": [str(c)[:240] for c in conditions][:12],
            "failure_boundaries": [str(c)[:240] for c in failure_boundaries][:12],
            "outcome_event_id": outcome_event_id, "evidence_ids": ids,
            "context_key": context_key.strip(),
            "used_procedure_ids": list(dict.fromkeys(used_procedure_ids))}
        prior = next((e for e in self._rows(sid) if e.get("payload") == payload), None)
        if prior:
            return prior
        return service.write(sid, "system", payload, session=session, ts=now, scope=scope,
                             source={"app": "elm_procedure"},
                             idem="procedure_attempt:" + hashlib.sha256(canonical(payload).encode()).hexdigest())

    def reflect(self, service, sid, *, llm=None, now=None):
        """Recall/extract/integrate. LLM only proposes bounded, source-cited units."""
        if not service.enabled:
            return {"units": 0, "enabled": False}
        now = int(now if now is not None else time.time())
        attempts = [a for a in self.attempts(sid) if a["ts"] <= now][-80:]
        if not attempts:
            return {"units": 0}
        before = self.rebuild(sid)
        if llm:
            raw = llm([{"role": "system", "content": (
                "从教学尝试中提炼少量可复用方法，不复述每段对话。已有策略优先合并。"
                "成功与失败对照只支持候选经验，不能证明因果或跨学生有效。"
                "只用给出的尝试ID，steps必须逐字选自同strategy_key的原步骤，不新增未经验证的步骤。"
                "可用retrieval_key概括未来检索该方法的情境，用summary抽象共同教训；这两项只是有来源的归纳，不代表新实验验证。"
                "保留适用条件和失败边界；无可复用方法可返回空数组。"
                '只输出JSON:{"units":[{"attempt_ids":["..."],"steps":["..."],'
                '"conditions":["..."],"failure_boundaries":["..."]}]}')},
                {"role": "user", "content": json.dumps({"attempts": attempts, "existing": before}, ensure_ascii=False)}])
            doc = json.loads(raw)
            units = doc.get("units")
            if not isinstance(units, list) or len(units) > 8:
                raise ValueError("Reflection must contain at most 8 units")
        else:
            # Offline extraction integrates genuinely identical explicit procedures.
            groups = {}
            for a in attempts:
                groups.setdefault(_identity(a), []).append(a)
            units = [{"attempt_ids": [a["id"] for a in group], "steps": group[0]["steps"],
                      "conditions": list(dict.fromkeys(c for a in group for c in a["conditions"])),
                      "failure_boundaries": list(dict.fromkeys(c for a in group for c in a["failure_boundaries"]))}
                     for group in list(groups.values())[-8:]]
        by_id = {a["id"]: a for a in attempts}
        validated = []
        for unit in units:
            if not isinstance(unit, dict):
                raise ValueError("Invalid reflection unit")
            ids, steps = unit.get("attempt_ids"), unit.get("steps")
            if not isinstance(ids, list) or not ids or any(i not in by_id for i in ids):
                raise ValueError("Reflection cites unknown evidence")
            sources = [by_id[i] for i in ids]
            if len({_identity(a) for a in sources}) != 1:
                raise ValueError("Different procedures cannot be merged as one verified method")
            if not isinstance(steps, list) or not steps or not any(steps == a["steps"] for a in sources):
                raise ValueError("Reflection invented an unobserved procedure step")
            for field in ("conditions", "failure_boundaries"):
                if not isinstance(unit.get(field, []), list) or any(not isinstance(x, str) or len(x) > 300 for x in unit.get(field, [])):
                    raise ValueError("Invalid reflection conditions")
            for field in ("retrieval_key", "summary"):
                if not isinstance(unit.get(field, ""), str) or len(unit.get(field, "")) > 500:
                    raise ValueError("Invalid abstraction text")
            validated.append((unit, sources))
        for unit, sources in validated:
            payload = {"kind": REFLECTION, "attempt_ids": unit["attempt_ids"], "steps": unit["steps"],
                       "conditions": unit.get("conditions", []), "failure_boundaries": unit.get("failure_boundaries", []),
                       "retrieval_key": unit.get("retrieval_key", ""), "summary": unit.get("summary", ""),
                       "origin": "llm_reflection" if llm else "observed_procedure_grouping"}
            if any(e.get("payload") == payload for e in self._rows(sid)):
                continue
            service.write(sid, "system", payload, ts=now,
                scope=min((a["scope"] for a in sources), key=lambda s: SCOPE_RANK[s]),
                source={"app": "elm_procedure"}, idem="reflection:" + hashlib.sha256(canonical(payload).encode()).hexdigest())
        after = self.rebuild(sid)
        existing = {r["id"]: r for r in before}
        operations = [{"procedure_id": r["id"], "operation": "CREATE" if r["id"] not in existing else
                       "CORROBORATE_OR_REFINE" if r != existing[r["id"]] else "UNCHANGED"} for r in after]
        return {"units": len(validated), "integration": operations, "procedures": after}

    def rebuild(self, sid):
        attempts = self.attempts(sid)
        by_id = {a["id"]: a for a in attempts}
        ledger = self._rows(sid)
        forgotten = {e["payload"].get("procedure_id") for e in ledger
                     if e["type"] == "system" and e["payload"].get("kind") == FORGET}
        groups = {}
        for event in ledger:
            p = event.get("payload") or {}
            if event["type"] != "system" or p.get("kind") != REFLECTION:
                continue
            sources = [by_id[i] for i in p.get("attempt_ids", []) if i in by_id]
            if not sources:
                continue
            identity = _identity(sources[0])
            pid = "proc_" + hashlib.sha256(canonical(identity).encode()).hexdigest()[:16]
            if pid in forgotten:
                continue
            row = groups.setdefault(pid, {"id": pid, "concept": sources[0]["concept"],
                "subskill": str(sources[0].get("subskill") or ""),
                "strategy_key": sources[0]["strategy_key"],
                "trigger": sources[0]["trigger"], "created": event["ts"], "attempt_ids": [],
                "steps": p["steps"], "conditions": [], "failure_boundaries": [],
                "reflection_event_ids": [], "scope": event["scope"]})
            row["attempt_ids"] = list(dict.fromkeys(row["attempt_ids"] + [a["id"] for a in sources]))
            row["steps"] = p["steps"]
            row["retrieval_key"] = p.get("retrieval_key") or row.get("retrieval_key") or row["trigger"]
            row["summary"] = p.get("summary") or row.get("summary", "")
            row["abstraction_status"] = "source_grounded_hypothesis_not_independently_validated"
            row["scope"] = min([row["scope"], event["scope"], *[a["scope"] for a in sources]], key=lambda s: SCOPE_RANK[s])
            row["reflection_event_ids"].append(event["id"])
            for field in ("conditions", "failure_boundaries"):
                row[field] = list(dict.fromkeys(row[field] + p.get(field, [])))
        for row in groups.values():
            own = [by_id[i] for i in row["attempt_ids"]]
            uses = [a for a in attempts if row["id"] in a["used_procedure_ids"] and a not in own
                    and a.get("subskill", "") == row.get("subskill", "")]
            evidence = own + uses
            row["scope"] = min([row["scope"], *[a["scope"] for a in evidence]], key=lambda s: SCOPE_RANK[s])
            # Count each outcome once even when duplicate attempts refer to it.
            verified = {a["outcome_event_id"]: a["verified_outcome"] for a in evidence if a["verified_outcome"] is not None}
            successes = sum(v is True for v in verified.values())
            failures = sum(v is False for v in verified.values())
            row.update(successes=successes, failures=failures, verified_outcomes=len(verified),
                       utility=round((successes + 1) / (successes + failures + 2), 4),
                       status="active" if successes else "candidate",
                       provenance=list(dict.fromkeys(i for a in evidence for i in a["evidence_ids"])),
                       evidence_type="observed_association_not_causal", last_observed=max(a["ts"] for a in evidence))
            # Never let failures from a different authored context erase an
            # observed success in the original context. Unknown contexts remain
            # explicitly unspecified instead of inferring task similarity.
            contexts = {}
            for a in evidence:
                contexts.setdefault(a["context_key"], {})[a["outcome_event_id"]] = a["verified_outcome"]
            stats = {}
            for key, observations in contexts.items():
                ss = sum(v is True for v in observations.values())
                ff = sum(v is False for v in observations.values())
                stats[key] = {"successes": ss, "failures": ff,
                    "utility": round((ss + 1) / (ss + ff + 2), 4),
                    "status": "dormant" if ff >= 3 and ff > ss else "active" if ss else "candidate",
                    "evidence_strength": "repeated_observations" if ss >= 3 else "single_success" if ss == 1 else
                                         "limited_observations" if ss == 2 else "no_verified_success"}
            row["context_statistics"] = stats
            row["evidence_strength"] = "repeated_observations" if successes >= 3 else "limited_observations" if successes == 2 else "single_success" if successes == 1 else "no_verified_success"
            if stats and all(s["status"] != "active" for s in stats.values()) and any(s["status"] == "dormant" for s in stats.values()):
                row["status"] = "dormant"
            if not row["conditions"]:
                row["conditions"] = ["仅在相近题型与当前学生情境下参考；先核查适用性"]
            # Contrast is an observed alternative, never a claim that it caused the outcome.
            contrasts = [a for a in attempts
                if a["concept"] == row["concept"] and a.get("subskill", "") == row.get("subskill", "")
                and a["strategy_key"] != row["strategy_key"]
                and a["verified_outcome"] is False and a["ts"] <= row["last_observed"]][-10:]
            row["contrast_attempt_ids"] = [a["id"] for a in contrasts]
            row["contrasts"] = [{"attempt_id": a["id"], "steps": a["steps"],
                                  "evidence_ids": a["evidence_ids"], "outcome": "observed_failure"}
                                 for a in contrasts]
            if contrasts:
                row["scope"] = min([row["scope"], *[a["scope"] for a in contrasts]], key=lambda s: SCOPE_RANK[s])
        result = sorted(groups.values(), key=lambda r: r["id"])
        io_utils.write_json_atomic(self.path(sid), {"schema": 1, "procedures": result})
        return result

    def retrieve(self, sid, query, *, concept="", subskill="", viewer="student", k=3, now=None,
                 context_key=None, include_failure_only=False):
        allowed = {"student": {"private", "teacher", "class"}, "teacher": {"teacher", "class"},
                   "system": {"private", "teacher", "class"}}.get(viewer, set())
        current = int(now if now is not None else time.time())
        result = []
        for row in self.rebuild(sid):
            # Tutor consumers may request explicit failures as avoidance evidence.
            # Candidate procedures with no verified outcome remain hidden.
            if (row["status"] != "active" and not (include_failure_only and row["status"] == "candidate"
                                                     and row.get("failures", 0) > 0)
                    or row["scope"] not in allowed or
                    row["last_observed"] > current or row["created"] > current):
                continue
            if concept and concept != row["concept"]:
                continue
            if subskill and subskill != row.get("subskill", ""):
                continue
            if context_key is not None:
                selected = row["context_statistics"].get(context_key)
                if not selected or selected["status"] != "active":
                    continue
                row = {**row, "selection_context": context_key, "utility": selected["utility"],
                       "successes": selected["successes"], "failures": selected["failures"],
                       "evidence_strength": selected["evidence_strength"]}
            else:
                row = {**row, "selection_context": "not_specified_check_applicability"}
            text = " ".join([row["concept"], row.get("subskill", ""), row["retrieval_key"],
                             row["summary"], row["trigger"], *row["steps"], *row["conditions"]])
            rel = _similarity(query, text)
            if rel <= 0 and not concept:
                continue
            result.append({**row, "score": round(0.7 * rel + 0.3 * row["utility"], 4)})
        return sorted(result, key=lambda r: (-r["score"], r["id"]))[:max(0, k)]

    def forget(self, service, sid, pid, ts=None):
        if not any(p["id"] == pid for p in self.rebuild(sid)):
            return {"ok": False, "msg": "教学经验不存在"}
        service.write(sid, "system", {"kind": FORGET, "procedure_id": pid}, ts=ts,
                      source={"app": "elm_procedure"}, idem="forget:" + pid)
        self.rebuild(sid)
        return {"ok": True, "item": pid}
