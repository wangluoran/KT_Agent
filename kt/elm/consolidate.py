"""巩固：情节压缩 → 候选事实 → 合并/反证 → 图谱重建。

可重复执行：已处理的会话不会重复抽事实；巩固进度记在 meta.json。
"""
from __future__ import annotations

from pathlib import Path

from kt.elm import episode as episode_mod
from kt.elm import extract
from kt.elm import facts as facts_mod
from kt.elm import graph as graph_mod
from kt.elm import governance
from kt.elm import io_utils
from kt.elm.belief_store import BeliefStore
from kt.elm.facts import FactStore
from kt.elm.episode import EpisodeStore
from kt.elm.schema import safe_sid
from kt.elm.store import EventStore
from kt.paths import STUDENTS_DIR

MAX_PROCESSED = 400
MEMORY_VERSION = 2


class Consolidator:
    def __init__(self, root: str | Path | None = None):
        self.root = Path(root) if root is not None else STUDENTS_DIR
        self.store = EventStore(self.root)
        self.beliefs = BeliefStore(self.root)
        self.facts = FactStore(self.root)
        self.episodes = EpisodeStore(self.root)

    def meta_path(self, sid: str) -> Path:
        return self.root / safe_sid(sid) / "elm" / "meta.json"

    def load_meta(self, sid: str) -> dict:
        meta = io_utils.read_json(self.meta_path(sid), None)
        return meta or {"schema": 1, "consolidated_seq": 0, "processed_sessions": []}

    def save_meta(self, sid: str, meta: dict) -> None:
        io_utils.write_json_atomic(self.meta_path(sid), meta)

    def graph_path(self, sid: str) -> Path:
        return self.root / safe_sid(sid) / "elm" / "graph.json"

    def run(self, sid: str, trigger: str = "manual", now: int | None = None,
            _rebuilding: bool = False) -> dict:
        raw_events = self.store.read(sid)
        events = self.store.effective_events(sid)
        report = {
            "sid": safe_sid(sid), "trigger": trigger, "changed": False,
            "sessions": 0, "episodes": 0, "facts_added": 0, "facts_merged": 0,
            "facts_retired": 0, "graph": {"nodes": 0, "edges": 0}, "last_seq": 0,
        }
        if not raw_events:
            return report

        meta = self.load_meta(sid)
        if not _rebuilding and meta.get("memory_version", 1) < MEMORY_VERSION:
            return self.rebuild(sid, trigger="memory_v2_upgrade", now=now)
        consolidated = int(meta.get("consolidated_seq") or 0)
        pending_raw = [e for e in raw_events if int(e.get("seq", 0)) > consolidated]
        report["last_seq"] = int(raw_events[-1]["seq"])
        if not pending_raw:
            return report

        if not _rebuilding and any(e.get("type") == "evidence_retract" for e in pending_raw):
            return self.rebuild(sid, trigger=trigger, now=now)

        pending = [e for e in pending_raw if e.get("id") in {x.get("id") for x in events}]

        if _rebuilding:
            self.beliefs.rebuild(sid, events=events, store=self.store)
        else:
            self.beliefs.update(sid, raw_events, self.store)

        touched: list[str] = []
        for e in pending:
            s = e.get("session") or ""
            if s and s not in touched:
                touched.append(s)
        if not _rebuilding:
            by_id = {e.get("id"): e for e in raw_events}
            for event in pending_raw:
                if event.get("type") != "evidence_retract":
                    continue
                target = by_id.get((event.get("payload") or {}).get("event_id")) or {}
                session = target.get("session") or ""
                if session and session not in touched:
                    touched.append(session)

        processed = set(meta.get("processed_sessions") or [])
        all_episodes = {ep["id"]: ep for ep in self.episodes.load(sid)}
        facts = self.facts.load(sid)
        forgotten = governance.load_tombstones(sid, self.root)

        for session in touched:
            sevents = [e for e in events if (e.get("session") or "") == session]
            ep = episode_mod.build(sid, session, sevents)
            if not ep:
                for eid, prior in list(all_episodes.items()):
                    if prior.get("session") == session and not prior.get("redacted"):
                        all_episodes.pop(eid, None)
                continue
            if ep["id"] in forgotten["episodes"]:
                prior = all_episodes.get(ep["id"]) or {"id": ep["id"], "session": session}
                prior.update(redacted=True, summary="", concepts=[], provenance=[])
                all_episodes[ep["id"]] = prior
                continue
            all_episodes[ep["id"]] = ep
            report["episodes"] += 1

            candidates = extract.candidates_from_episode(ep, sevents, now=ep["ended"])
            for cand in candidates:
                if governance.fact_forgotten(cand, forgotten):
                    continue
                facts, action = facts_mod.merge(facts, cand, now=ep["ended"])
                if action == "added":
                    report["facts_added"] += 1
                elif action == "merged":
                    report["facts_merged"] += 1

            failed: dict[str, int] = {}
            for e in sevents:
                p = e.get("payload") or {}
                if e.get("type") not in ("answer", "review") or p.get("correct"):
                    continue
                for c in p.get("concepts") or ([p["concept"]] if p.get("concept") else []):
                    failed[str(c)] = failed.get(str(c), 0) + 1
            if session not in processed and ep["outcome"]["independent"] >= 2:
                for concept in ep["concepts"]:
                    if not failed.get(concept):
                        facts = facts_mod.weaken_for_absence(facts, concept, ep["ended"])

            processed.add(session)
            report["sessions"] += 1

        # Explicit error evidence is aggregated across the complete effective
        # history rather than requiring repeats in one session.
        facts = [f for f in facts if not (f.get("kind") == "misconception" and
                 (f.get("source") or {}).get("kind") == "rule")]
        for fact in extract.cross_session_misconceptions(events):
            if not governance.fact_forgotten(fact, forgotten):
                facts.append(fact)
        # 世界事实事件：直接进入 world_fact 层，同 subject+relation 新版本覆盖旧版本。
        # 用字典索引做 O(1) 冲突定位，避免 262k 行（数万条陈述）下 O(N^2) 扫描。
        wf_latest = {}
        wf_groups = {}
        for f in facts:
            if f.get("kind") == "world_fact":
                key = (f.get("subject"), f.get("relation") or f.get("subject"))
                wf_groups.setdefault(key, []).append(f)
                if f.get("status") != "retired":
                    cur = wf_latest.get(key)
                    if cur is None or (int(f.get("version") or 0), int(f.get("last_confirmed") or 0), f.get("text", "")) > (
                            int(cur.get("version") or 0), int(cur.get("last_confirmed") or 0), cur.get("text", "")):
                        wf_latest[key] = f
        for ev in events:
            if ev.get("type") != "world_fact":
                continue
            p = ev.get("payload") or {}
            if governance.fact_forgotten({"kind": "world_fact", "subject": str(p.get("subject") or ""),
                                          "text": str(p.get("text") or ""), "id": ""}, forgotten):
                continue
            cand = facts_mod.make_fact(
                "world_fact", str(p.get("subject") or ""), str(p.get("text") or ""),
                scope=ev.get("scope", "teacher"), status="confirmed", omega=0.95,
                ts=int(ev.get("ts") or 0), provenance=[ev.get("id", "")],
                source={"kind": "world_fact_event", "rule": "statement_ingest"},
                relation=str(p.get("relation") or p.get("subject") or ""),
                obj=str(p.get("object") or ""), version=int(p.get("version") or 0),
                ttl_days=3650)
            key = (cand.get("subject"), cand.get("relation") or cand.get("subject"))
            cur = wf_latest.get(key)
            cver = (int(cand.get("version") or 0), int(cand.get("last_confirmed") or 0), cand.get("text", ""))
            if cur is not None:
                curver = (int(cur.get("version") or 0), int(cur.get("last_confirmed") or 0), cur.get("text", ""))
                if cver <= curver:
                    continue
                for old in wf_groups.get(key, []):
                    if old.get("status") != "retired":
                        old["status"] = "retired"
                        old["superseded_by"] = cand.get("id")
            facts.append(cand)
            wf_groups.setdefault(key, []).append(cand)
            wf_latest[key] = cand
            report["facts_added"] += 1
        belief_map = (self.beliefs.load(sid).get("beliefs") or {})
        for concept in {c for ep in all_episodes.values() for c in (ep.get("concepts") or [])}:
            b = belief_map.get(f"concept::{concept}")
            if b:
                cross = [f for f in facts if (f.get("source") or {}).get("rule") == "cross_session_explicit_misconception"]
                facts = cross + facts_mod.retire_misconceptions(
                    [f for f in facts if (f.get("source") or {}).get("rule") != "cross_session_explicit_misconception"],
                    concept, float(b.get("mu", 0)), str(b.get("status", "")),
                    int(b.get("consecutive_correct", 0)))
        report["facts_retired"] = sum(1 for f in facts if f.get("status") == "retired")
        self.facts.save(sid, facts)

        episodes = sorted(all_episodes.values(), key=lambda e: int(e.get("started", 0)))
        self.episodes.save(sid, episodes)

        belief_doc = self.beliefs.load(sid)
        graph = graph_mod.build(belief_doc.get("beliefs") or {}, facts, episodes)
        io_utils.write_json_atomic(self.graph_path(sid), graph)
        report["graph"] = {"nodes": len(graph["nodes"]), "edges": len(graph["edges"])}

        meta = dict(meta)
        meta.update({
            "schema": 1,
            "memory_version": MEMORY_VERSION,
            "consolidated_seq": int(raw_events[-1]["seq"]),
            "processed_sessions": sorted(processed)[-MAX_PROCESSED:],
            "last_run": int(now if now is not None else raw_events[-1]["ts"]),
            "last_trigger": trigger,
        })
        self.save_meta(sid, meta)
        report["changed"] = True
        return report

    def rebuild(self, sid: str, trigger: str = "rebuild", now: int | None = None) -> dict:
        """Rebuild event-derived state while preserving manual facts and forget rules."""
        retained_facts = [f for f in self.facts.load(sid)
                          if (f.get("source") or {}).get("kind") not in
                          ("rule", "llm_extract", "self_report", "teacher_note") and not f.get("forgotten")]
        retained_episodes = [ep for ep in self.episodes.load(sid) if ep.get("redacted")]
        self.facts.save(sid, retained_facts)
        self.episodes.save(sid, retained_episodes)
        self.save_meta(sid, {"schema": 1, "consolidated_seq": 0, "processed_sessions": []})
        self.beliefs.rebuild(sid, store=self.store)
        return self.run(sid, trigger=trigger, now=now, _rebuilding=True)

    def load_graph(self, sid: str) -> dict:
        return io_utils.read_json(self.graph_path(sid), {"nodes": [], "edges": []}) or {"nodes": [], "edges": []}
