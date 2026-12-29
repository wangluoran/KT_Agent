"""ELM 门面：业务层唯一入口。

设计约束：
- bundle() 同步；混合召回启用时调用嵌入与Qdrant，不调用生成模型；
- 所有写操作 best-effort，失败不阻断学习（调用方负责 try/except）；
- 时间可注入（now），便于重放与测试。
"""
from __future__ import annotations

import os
import threading
import time
from pathlib import Path

from kt.elm import belief as belief_mod
from kt.elm import governance
from kt.elm import learning_summary
from kt.elm import replay as replay_mod
from kt.elm import retrieve
from kt.elm.belief_store import BeliefStore
from kt.elm.schema import safe_sid
from kt.elm.consolidate import Consolidator
from kt.elm.episode import EpisodeStore
from kt.elm.experience import ExperienceStore
from kt.elm.procedure import ProcedureMemory
from kt.elm.facts import FactStore, active as active_facts
from kt.elm.schema import make_event
from kt.elm import io_utils
from kt.elm.store import EventStore
from kt.paths import STUDENTS_DIR

_LOCK = threading.Lock()
_SERVICE: "ELMService | None" = None


def _evidence(event_type: str, payload: dict) -> dict:
    p = payload or {}
    if event_type in ("answer", "review"):
        if p.get("correct"):
            hints = int(p.get("hints_used") or 0)
            kind = "success"
            weight = 1.0 if hints == 0 else 0.5
            if p.get("is_review"):
                weight = 1.3
            return {"kind": kind, "weight": weight}
        return {"kind": "failure", "weight": 0.8}
    if p.get("unknown"):
        return {"kind": "unknown", "weight": 0.0}
    return {"kind": "neutral", "weight": 0.0}


def answer_evidence(item: dict, selected: str) -> dict:
    """Bind an answer to a content version and optional authored error taxonomy."""
    from kt.questions.quality import approved, fingerprint

    options = [str(x) for x in (item.get("options") or [])]
    selected_text, selected_id = str(selected or "").strip(), ""
    letters = "ABCDEFGH"
    if len(selected_text) == 1 and selected_text.upper() in letters[:len(options)]:
        idx = letters.index(selected_text.upper())
        selected_id, selected_text = letters[idx], options[idx]
    else:
        for idx, option in enumerate(options):
            if selected_text == option:
                selected_id = letters[idx]
                break
    result = {"item_version": fingerprint(item), "item_status": str(item.get("status") or "legacy"),
              "item_reviewed": approved(item), "selected_option_id": selected_id,
              "selected_option_text": selected_text}
    subskills = item.get("subskills") or item.get("skill_ids") or []
    if isinstance(subskills, (str, dict)):
        subskills = [subskills]
    normalized_skills = []
    for skill in subskills if isinstance(subskills, list) else []:
        value = (skill.get("id") or skill.get("name")) if isinstance(skill, dict) else skill
        if str(value or "").strip():
            normalized_skills.append(str(value).strip()[:120])
    if normalized_skills:
        result["subskills"] = list(dict.fromkeys(normalized_skills))[:12]
    mappings = item.get("option_misconceptions") or item.get("misconceptions_by_option") or {}
    signal = mappings.get(selected_id) if isinstance(mappings, dict) and selected_id else None
    if isinstance(signal, dict) and signal.get("id") and signal.get("text"):
        result["misconception_id"] = str(signal["id"])[:100]
        result["misconception_text"] = str(signal["text"])[:160]
    return result


class ELMService:
    def __init__(self, root: str | Path | None = None, enabled: bool | None = None,
                 hybrid_retriever=None):
        self.root = Path(root) if root is not None else STUDENTS_DIR
        self.enabled = (os.environ.get("ELM_ENABLED", "1") != "0") if enabled is None else bool(enabled)
        self.store = EventStore(self.root)
        self.belief_store = BeliefStore(self.root)
        self.fact_store = FactStore(self.root)
        self.episode_store = EpisodeStore(self.root)
        self.experience_store = ExperienceStore(self.root)
        self.procedure_memory = ProcedureMemory(self.root)
        self.consolidator = Consolidator(self.root)
        self.hybrid_retriever = hybrid_retriever
        # Normal application instances use configured embeddings. Explicit isolated
        # roots (tests/evaluations) must opt in, avoiding accidental external calls.
        if hybrid_retriever is None and (root is None or self.root.resolve() == STUDENTS_DIR.resolve()):
            from kt.elm.hybrid import configured_retriever
            self.hybrid_retriever = configured_retriever(self.root)

    # ── 写入 ──
    def write(
        self, sid: str, type: str, payload: dict | None = None, *,
        session: str = "", source: dict | None = None, scope: str = "private",
        ts: int | None = None, idem: str | None = None,
    ) -> dict | None:
        if not self.enabled:
            return None
        payload = payload or {}
        event = make_event(sid, type, payload, session=session, source=source, scope=scope,
                           ts=ts, idem=idem, evidence=_evidence(type, payload))
        with io_utils.lock_for(self.store.events_path(sid)):
            try:
                event = self.store.append(sid, event)
            except Exception as exc:
                self._record_write_failure(sid, event, "append", exc)
                raise
            try:
                self.belief_store.update(sid, [event], self.store)
            except Exception as exc:
                try:
                    self.belief_store.rebuild(sid, store=self.store)
                    self._record_write_failure(sid, event, "snapshot_recovered", exc)
                except Exception as recovery_exc:
                    self._record_write_failure(sid, event, "snapshot_recovery", recovery_exc)
                    raise RuntimeError("作答已写入事件账本，但学生状态快照待重建") from recovery_exc
            return event

    def write_many(self, sid: str, events: list[dict]) -> int:
        if not self.enabled:
            return 0
        written = []
        with io_utils.lock_for(self.store.events_path(sid)):
            try:
                written = self.store.append_many(sid, events)
            except Exception as exc:
                for event in events:
                    self._record_write_failure(sid, event, "append", exc)
                raise
            if written:
                try:
                    self.belief_store.update(sid, written, self.store)
                except Exception as exc:
                    try:
                        self.belief_store.rebuild(sid, store=self.store)
                        self._record_write_failure(sid, written[-1], "snapshot_recovered", exc)
                    except Exception as recovery_exc:
                        self._record_write_failure(sid, written[-1], "snapshot_recovery", recovery_exc)
                        raise RuntimeError("事件已写入账本，但学生状态快照待重建") from recovery_exc
        return len(written)

    def _record_write_failure(self, sid: str, event: dict, phase: str, exc: Exception) -> None:
        """Record diagnostic metadata only; never copy answer text into the failure log."""
        row = {"at": int(time.time()), "event_id": event.get("id", ""),
               "event_type": event.get("type", ""), "phase": phase,
               "error_type": type(exc).__name__}
        path = self.root / safe_sid(sid) / "elm" / "write_failures.jsonl"
        try:
            io_utils.append_jsonl(path, row)
        except Exception:
            pass

    def retract_item_evidence(self, sid: str, item_id: str, current_version: str,
                              reason: str, actor: str = "teacher") -> dict:
        """Append retractions for answer events whose item version is obsolete, then rebuild."""
        if not item_id or not current_version:
            raise ValueError("题目 ID 和当前版本指纹不能为空")
        allowed_reasons = {"question_corrected", "answer_key_corrected", "figure_corrected",
                           "item_invalidated"}
        reason_code = reason if reason in allowed_reasons else "question_corrected"
        rows = self.store.read(sid)
        already = {str((e.get("payload") or {}).get("event_id") or "")
                   for e in rows if e.get("type") == "evidence_retract"}
        targets = [e for e in rows if e.get("type") in ("answer", "review")
                   and (e.get("payload") or {}).get("item") == item_id
                   and (e.get("payload") or {}).get("item_version")
                   and (e.get("payload") or {}).get("item_version") != current_version
                   and e.get("id") not in already]
        legacy = sum(1 for e in rows if e.get("type") in ("answer", "review")
                     and (e.get("payload") or {}).get("item") == item_id
                     and not (e.get("payload") or {}).get("item_version"))
        written = []
        for target in targets:
            written.append(self.write(sid, "evidence_retract", {
                "event_id": target["id"], "item_id": item_id,
                "old_version": (target.get("payload") or {}).get("item_version"),
                "current_version": current_version, "reason": reason_code,
            }, session=target.get("session", ""), source={"actor": actor, "app": "elm"},
                idem=f"retract:{target['id']}:{current_version}"))
        if written:
            self.rebuild(sid)
            governance.audit(sid, actor, "retract_item_evidence",
                             f"item={item_id} events={len(written)} reason={reason_code}", root=self.root)
        return {"retracted": len(written), "legacy_unversioned": legacy,
                "event_ids": [e["id"] for e in written]}

    def resolve_concepts(self, sid: str, query: str, explicit: list[str] | None = None) -> list[str]:
        """Resolve only exact known concept mentions; never use a whole message as a label."""
        if explicit:
            return list(dict.fromkeys(str(x).strip() for x in explicit if str(x).strip()))[:6]
        text = str(query or "").strip()
        if not text:
            return []
        known = {str(b.get("subject") or "") for b in self.beliefs(sid, "concept").values()}
        known.update(str(f.get("subject") or "") for f in self.facts(sid))
        known.update(str(c) for ep in self.episodes(sid) for c in (ep.get("concepts") or []))
        return sorted((label for label in known if label and label in text), key=lambda x: (-len(x), x))[:4]

    # ── 读取 ──
    def beliefs(self, sid: str, kind: str | None = None) -> dict:
        doc = self.belief_store.load(sid)
        items = doc.get("beliefs") or {}
        if kind:
            items = {k: v for k, v in items.items() if v.get("kind") == kind}
        return items

    def facts(self, sid: str, now: int | None = None) -> list[dict]:
        return active_facts(self.fact_store.load(sid), now=now)

    def episodes(self, sid: str) -> list[dict]:
        return [ep for ep in self.episode_store.load(sid) if not ep.get("redacted")]

    def reactivate_misconceptions(self, sid: str, subject: str,
                                  now: int | None = None) -> int:
        """复习失败时复活该概念的休眠错因；返回复活条数。"""
        if not subject:
            return 0
        now = int(now if now is not None else time.time())
        facts = self.fact_store.load(sid)
        changed = 0
        for f in facts:
            if (f.get("subject") == subject and f.get("kind") == "misconception"
                    and f.get("status") == "dormant"):
                f["status"] = "confirmed"
                f["last_confirmed"] = now
                f.pop("dormant_reason", None)
                changed += 1
        if changed:
            self.fact_store.save(sid, facts)
        return changed

    def bundle(self, sid: str, context: dict, consumer: str = "tutor",
               viewer: str = "student", now: int | None = None,
               ablation: str = "full") -> dict:
        if self.enabled:
            # Local replay upgrades old derived files; it does not rewrite events.
            self.consolidator.run(sid, trigger="before_recall", now=now)
        result = retrieve.bundle(sid, context, consumer=consumer, viewer=viewer,
                                 now=now, root=self.root, ablation=ablation)
        result["procedures"] = []
        if self.enabled and ablation == "full" and consumer in ("tutor", "lesson_gen"):
            concepts = result["context"]["concepts"]
            subskills = result["context"].get("subskills", [])
            result["procedures"] = self.procedure_memory.retrieve(sid, str(context.get("query") or " ".join(concepts)),
                concept=concepts[0] if len(concepts) == 1 else "", viewer=viewer, now=now,
                include_failure_only=consumer in ("tutor", "lesson_gen"),
                subskill=(str(context.get("procedure_subskill") or
                              (subskills[0] if len(subskills) == 1 else ""))),
                context_key=context.get("procedure_context"))
        result["procedure_char_estimate"] = sum(len(str(p)) for p in result["procedures"])
        result['retrieved_evidence'] = []
        result['retrieval'] = {'mode': 'legacy_rules', 'dense_status': 'not_configured'}
        use_hybrid = self.enabled and ablation == 'full' and self.hybrid_retriever is not None
        if not use_hybrid:
            result['learning_state'] = self._learning_state(sid, result, context, viewer=viewer, now=now)
        if use_hybrid:
            query = str(context.get('query') or ' '.join(result['context']['concepts']))
            evidence, diagnostics = self.hybrid_retriever.search(sid, query, viewer=viewer, now=now)
            result['retrieved_evidence'] = evidence
            result['retrieval'] = diagnostics
            # Dense retrieval returns bounded source excerpts. Never expand one
            # matching event back into its full session episode: that defeats the
            # retrieval budget and reintroduces unrelated conversation turns.
            legacy_episodes = result.get('episodes', [])
            result['episodes'] = []
            result['retrieval']['episode_expansion'] = {
                'policy': 'disabled_when_hybrid_evidence_present',
                'legacy_episode_candidates_dropped': len(legacy_episodes),
                'reason': 'source excerpts are already present; full-session summaries would duplicate and broaden context',
            }
            # Structured state is independent from lexical/vector hits. If no
            # scored evidence exists, say so instead of dressing raw dialogue up
            # as a learner model.
            result['learning_state'] = self._learning_state(sid, result, context, viewer=viewer, now=now)
        return result

    def _learning_state(self, sid: str, bundle: dict, context: dict | None = None,
                        viewer: str = "student", now: int | None = None) -> dict:
        """Expose evidence-backed learner state selected for this request."""
        context = context or {}
        raw_beliefs = BeliefStore(self.root).load(sid).get('beliefs') or {}
        concepts = context.get('concepts') or context.get('concept') or []
        if isinstance(concepts, str):
            concepts = [concepts]
        concepts = {str(x).strip() for x in concepts if str(x).strip()}
        subskills = context.get('subskills') or context.get('skill_ids') or []
        if isinstance(subskills, str):
            subskills = [subskills]
        subskills = {str(x.get('id') or x.get('name') or '').strip() if isinstance(x, dict)
                     else str(x).strip() for x in subskills}
        subskills.discard('')
        # Open-ended queries often carry no explicit concept/subskill. In that case
        # do not dump the whole learner state into the bundle; only expose items
        # directly cited by retrieved evidence (or nothing if there is no evidence).
        if not concepts and not subskills:
            # Aggregate route: no explicit concept was supplied, but this is a
            # teaching question about the learner. Rebuild the intent-ranked
            # learner overview from the ELM ledger instead of returning only
            # beliefs cited by lexical hits.
            events = EventStore(self.root).effective_events(sid)
            overview = learning_summary.build_learning_overview(
                raw_beliefs.values(), events, str(context.get('query') or ''),
                viewer=viewer, now=now, max_items=14)
            if overview['beliefs']:
                return {
                    'status': 'evidence_backed_estimate',
                    'route': 'aggregate_learning_state',
                    'intents': overview['intents'],
                    'concepts': [], 'subskills': [],
                    'total_concepts': overview['total_concepts'],
                    'mastered_concepts': overview['mastered_concepts'],
                    'early_window': overview['early_window'],
                    'recent_window': overview['recent_window'],
                    'beliefs': overview['beliefs'], 'facts': [], 'interventions': [],
                    'message': learning_summary.render_overview_header(overview),
                }
            cited = set(bundle.get('citations') or [])
            for ev in bundle.get('retrieved_evidence') or []:
                cited.update(ev.get('provenance') or [])
                if ev.get('event_id'):
                    cited.add(ev['event_id'])
            cited.discard('')
            beliefs = [b for b in bundle.get('beliefs', [])
                       if cited and set(b.get('provenance') or []) & cited]
            facts = [f for f in bundle.get('facts', [])
                     if cited and set(f.get('provenance') or []) & cited]
            procedures = [p for p in bundle.get('procedures', [])
                          if cited and set(p.get('provenance') or p.get('evidence_ids') or []) & cited]
        else:
            def compact(b: dict) -> dict:
                return {
                    'subject': b.get('subject', ''), 'kind': b.get('kind', 'concept'),
                    'status': b.get('status', 'unseen'), 'mu': b.get('mu'),
                    'omega': b.get('omega'), 'attempts': int(b.get('attempts') or 0),
                    'success': b.get('success', 0.0), 'failure': b.get('failure', 0.0),
                    'independent': int(b.get('independent') or 0),
                    'transfer': int(b.get('transfer') or 0),
                    'hints': int(b.get('hints') or 0),
                    'consecutive_fail': int(b.get('consecutive_fail') or 0),
                    'consecutive_correct': int(b.get('consecutive_correct') or 0),
                    'consecutive_independent': int(b.get('consecutive_independent') or 0),
                    'misconceptions': sorted(
                        ({'text': str(m.get('text') or m.get('id') or ''),
                          'count': int(m.get('count') or 0),
                          'last_seen': int(m.get('last_seen') or 0)}
                         for m in (b.get('misconceptions') or {}).values()),
                        key=lambda x: (-x['count'], -x['last_seen']))[:3],
                    'ts': int(b.get('updated') or 0),
                    'provenance': list(b.get('provenance') or [])[-10:],
                }
            selected = [b for b in raw_beliefs.values()
                        if (b.get('kind') == 'concept' and b.get('subject') in concepts) or
                        (b.get('kind') == 'skill' and b.get('subject') in subskills)]
            beliefs = [compact(b) for b in selected]
            facts = [f for f in bundle.get('facts', [])
                     if f.get('subject') in concepts]
            procedures = [p for p in bundle.get('procedures', [])
                          if (not concepts or p.get('concept') in concepts) and
                          (not subskills or p.get('subskill', '') in subskills)]
        if not beliefs and not facts and not procedures:
            return {
                'status': 'insufficient_structured_evidence',
                'concepts': sorted(concepts), 'subskills': sorted(subskills),
                'message': '当前没有与本题匹配的结构化作答/掌握状态；原始对话证据不能单独证明掌握或错因。',
                'beliefs': [], 'facts': [], 'interventions': [],
            }
        return {
            'status': 'evidence_backed_estimate',
            'route': 'explicit_concept_state',
            'concepts': sorted(concepts), 'subskills': sorted(subskills),
            'beliefs': beliefs,
            'facts': [{k: f.get(k) for k in (
                'kind', 'subject', 'text', 'status', 'evidence_state', 'omega', 'count', 'ts', 'provenance',
                'epistemic_type')}
                for f in facts],
            'interventions': [{k: p.get(k) for k in (
                'id', 'concept', 'trigger', 'steps', 'conditions', 'failure_boundaries',
                'context_statistics', 'successes', 'failures', 'evidence_strength',
                'evidence_type', 'provenance', 'status')}
                for p in procedures],
            'message': '状态是带来源的历史估计；需结合当前作答核查，不等同于永久能力标签。',
        }

    def consolidate(self, sid: str, trigger: str = "manual", now: int | None = None) -> dict:
        return self.consolidator.run(sid, trigger=trigger, now=now)

    def record_teaching_attempt(self, sid: str, **kwargs) -> dict | None:
        return self.procedure_memory.record(self, sid, **kwargs)

    def reflect_teaching(self, sid: str, *, llm=None, now=None) -> dict:
        return self.procedure_memory.reflect(self, sid, llm=llm, now=now)

    def teaching_procedures(self, sid: str) -> list[dict]:
        return self.procedure_memory.rebuild(sid)

    # ── ReMe 风格经验层 ──
    def learn_experience(self, sid: str, **kwargs) -> dict:
        """记录一条经客观结果标注的程序性经验。"""
        return self.experience_store.learn(sid, **kwargs)

    def experience_feedback(self, sid: str, experience_id: str, *, success: bool,
                            evidence: list[str] | None = None,
                            ts: int | None = None) -> dict | None:
        return self.experience_store.feedback(sid, experience_id, success=success,
                                              evidence=evidence or [], ts=ts)

    def retrieve_experiences(self, sid: str, query: str, *, k: int = 5,
                             min_utility: float = 0.0,
                             now: int | None = None) -> list[dict]:
        return self.experience_store.retrieve(sid, query, k=k,
                                              min_utility=min_utility, now=now)

    # ── 治理 ──
    def forget(self, sid: str, item_id: str, actor: str = "student", mode: str = "tombstone") -> dict:
        if item_id.startswith("proc_"):
            result = self.procedure_memory.forget(self, sid, item_id)
            governance.audit(sid, actor, "forget_procedure", item_id, root=self.root)
            return result
        return governance.forget(sid, item_id, actor=actor, mode=mode, root=self.root)

    def export(self, sid: str) -> dict:
        return governance.export(sid, root=self.root)

    def audit(self, sid: str, limit: int = 100) -> list[dict]:
        return governance.read_audit(sid, limit=limit, root=self.root)

    # ── 概览与校验 ──
    def summary(self, sid: str, now: int | None = None) -> dict:
        now = int(now if now is not None else time.time())
        events = self.store.read(sid)
        failure_path = self.root / safe_sid(sid) / "elm" / "write_failures.jsonl"
        failures = io_utils.read_jsonl(failure_path)
        beliefs = self.beliefs(sid, kind="concept")
        facts = self.facts(sid, now=now)
        episodes = self.episodes(sid)
        weak = sorted(
            [b for b in beliefs.values() if b.get("attempts", 0) > 0],
            key=lambda b: (b["mu"], -b["attempts"]),
        )[:5]
        return {
            "sid": safe_sid(sid),
            "enabled": self.enabled,
            "events": len(events),
            "last_event_at": int(events[-1]["ts"]) if events else 0,
            "beliefs": len(beliefs),
            "facts": len(facts),
            "episodes": len(episodes),
            "weak_concepts": [
                {"concept": b["subject"], "mu": b["mu"], "status": b["status"], "attempts": b["attempts"]}
                for b in weak
            ],
            "chain_ok": self.store.verify_chain(sid)["ok"] if events else True,
            "write_failures": len(failures),
            "last_write_failure": failures[-1] if failures else None,
        }

    def verify(self, sid: str, rounds: int = 2) -> dict:
        return replay_mod.verify(self.store, sid, rounds=rounds)

    def rebuild(self, sid: str) -> dict:
        report = self.consolidator.rebuild(sid, trigger="rebuild")
        doc = self.belief_store.load(sid)
        return {"beliefs": len(doc.get("beliefs") or {}), "consolidate": report}


def get_elm_service() -> ELMService:
    global _SERVICE
    with _LOCK:
        if _SERVICE is None:
            _SERVICE = ELMService()
        return _SERVICE


def reset_elm_service() -> None:
    """测试用：清空全局单例。"""
    global _SERVICE
    with _LOCK:
        _SERVICE = None
