"""学习闭环（P0）：今日计划 → 作答反馈 → 掌握更新 → 间隔复习。

面向"个人自学 + 人工编写内容"：
  - 内容：全局题库 data/content/bank（题目带 concepts/options/answer/explanation/difficulty）
          课程概念 DAG data/content/courses.json（可编辑；缺省由题库概念自动生成）
  - 学生：data/students/<id>/{mastery.json, review.json, interactions.jsonl}

闭环要点：
  1) 按概念掌握度与先修门控选"当前该练的概念"，按难度匹配（目标正确率 ~0.7）
  2) 判题即时反馈（对错 + 解析，可选 LLM 错因诊断）
  3) 用指数滑动更新概念掌握度；达标标记已掌握、解锁后续概念
  4) SM-2 简化版间隔复习：答错的题很快回来，答对的间隔拉长
"""
from __future__ import annotations

import json
import os
import random
import time
from collections import defaultdict
from kt.storage import StatePath as Path
from kt.storage import StorageUnavailable

from kt.graph.query import concept_depth
from kt.graph.store import GraphStore
from kt.paths import CONTENT_DIR, student_dir
from kt.questions.kt_signal import predict_for_targets
from kt.questions.planner import plan_daily
from kt.questions.validate import validate_item
from kt.questions.pipeline import is_visible
from kt.review import scheduler as review_sched

COURSE_PATH = CONTENT_DIR / "courses.json"
QUESTION_V2 = os.environ.get("QUESTION_V2", "1") != "0"
REVIEW_V2 = os.environ.get("REVIEW_V2", "1") != "0"
MASTER_THRESHOLD = 0.8      # 掌握阈值
MASTER_MIN_ATTEMPTS = 3     # 至少作答次数
NEW_PER_SESSION = 6         # 每次新练题数上限

# 难度层 L1~L4 的目标难度（题库 difficulty 0~1）；用于把同一知识点的题
# 按就近原则分到各层，保证切换难度时题目集确实不同。
LEVEL_TARGET = {1: 0.22, 2: 0.42, 3: 0.58, 4: 0.75}


class StudyService:
    def __init__(self, agent, question_gen=None):
        self.agent = agent
        # 按知识点+难度生成题池（可选注入）；为空时只用题库
        self.question_gen = question_gen
        # ELM 记忆服务（由 web 层注入）
        self.elm = None
        # 概念图谱（KG2/KG3）；缺失时自动退回旧逻辑
        self.graph_store = GraphStore()

    # ── 课程 DAG ──
    def _all_questions(self) -> list[dict]:
        return self.agent.bank.list() if self.agent.bank else []

    def _question_by_id(self, pid: str) -> dict | None:
        """题库优先，未命中再查 AI 生成题池（生成题不在 bank 里）。"""
        q = self.agent.bank.get(pid) if self.agent.bank else None
        if q:
            return q
        if self.question_gen is not None and str(pid).startswith("gq-"):
            try:
                return self.question_gen.get(pid)
            except StorageUnavailable:
                raise
            except Exception:  # noqa: BLE001
                return None
        return None

    def course(self) -> dict:
        """读取课程概念 DAG；不存在则由题库概念自动生成并落盘。"""
        if COURSE_PATH.exists():
            try:
                return json.loads(COURSE_PATH.read_text("utf-8"))
            except StorageUnavailable:
                raise
            except Exception:  # noqa: BLE001
                pass
        # 引导：从题库概念生成平坦 DAG（先修关系留空，教师可编辑）
        concepts = []
        seen = set()
        for q in self._all_questions():
            for c in (q.get("concepts") or []):
                c = str(c).strip()
                if c and c not in seen:
                    seen.add(c)
                    concepts.append({"name": c, "prereqs": []})
        course = {"title": "默认课程", "concepts": concepts,
                  "updated": time.strftime("%Y-%m-%d %H:%M:%S")}
        self.save_course(course)
        return course

    def save_course(self, course: dict) -> dict:
        course["updated"] = time.strftime("%Y-%m-%d %H:%M:%S")
        CONTENT_DIR.mkdir(parents=True, exist_ok=True)
        COURSE_PATH.write_text(json.dumps(course, ensure_ascii=False, indent=1), "utf-8")
        return course

    # ── 学生状态 ──
    def _mastery_path(self, sid: str) -> Path:
        return student_dir(sid) / "mastery.json"

    def _review_path(self, sid: str) -> Path:
        return student_dir(sid) / "review.json"

    def _stats_path(self, sid: str) -> Path:
        return student_dir(sid) / "question_stats.json"

    def _load_json(self, p: Path, default):
        if p.exists():
            try:
                return json.loads(p.read_text("utf-8"))
            except StorageUnavailable:
                raise
            except Exception:  # noqa: BLE001
                return default
        return default

    def _save_json(self, p: Path, data):
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps(data, ensure_ascii=False, indent=1), "utf-8")

    def mastery(self, sid: str) -> dict:
        return self._load_json(self._mastery_path(sid), {})

    def review(self, sid: str) -> dict:
        return self._load_json(self._review_path(sid), {})

    def stats(self, sid: str) -> dict:
        """每题作答统计：{problem_id: {seen, correct, wrong, last}}。"""
        return self._load_json(self._stats_path(sid), {})

    def mistakes(self, sid: str, limit: int = 20) -> dict:
        """做错过的题（按最近作答时间倒序），用于“我的学习 · 错题本”。"""
        stats = self.stats(sid)
        bank = {str(q.get("id")): q for q in self._all_questions()}
        items = []
        for pid, s in stats.items():
            if int(s.get("wrong", 0)) <= 0:
                continue
            q = bank.get(pid)
            if not q and self.question_gen is not None:
                try:
                    q = self.question_gen.get(pid)
                except StorageUnavailable:
                    raise
                except Exception:  # noqa: BLE001
                    q = None
            if not q:
                continue
            items.append({
                "problem_id": pid,
                "text": q.get("text") or "",
                "options": q.get("options") or [],
                "answer": q.get("answer") or "",
                "concepts": q.get("concepts") or [],
                "wrong": int(s.get("wrong", 0)),
                "seen": int(s.get("seen", 0)),
                "last": int(s.get("last", 0)),
            })
        items.sort(key=lambda x: x["last"], reverse=True)
        return {"student_id": sid, "count": len(items), "items": items[:max(1, limit)]}

    @staticmethod
    def _weight(pid: str, stats: dict) -> float:
        """抽题权重：新题高、错题高、做过且全对的低。"""
        s = stats.get(pid) or {}
        seen = int(s.get("seen", 0))
        wrong = int(s.get("wrong", 0))
        correct = int(s.get("correct", 0))
        if seen == 0:
            return 2.5
        w = 1.0 + 3.0 * wrong
        if wrong == 0 and correct >= seen:
            w *= 0.2
        return w

    @staticmethod
    def _weighted_sample(items: list[dict], weight_fn, k: int) -> list[dict]:
        """按权重不放回抽样。"""
        pool = list(items)
        out: list[dict] = []
        while pool and len(out) < k:
            weights = [max(0.0001, weight_fn(q)) for q in pool]
            pick = random.choices(range(len(pool)), weights=weights, k=1)[0]
            out.append(pool.pop(pick))
        return out

    # ── 选题：难度匹配 + 先修门控 ──
    def _question_pool_by_concept(self) -> dict[str, list[str]]:
        pool: dict[str, list[str]] = defaultdict(list)
        for q in self._all_questions():
            for c in (q.get("concepts") or []):
                pool[str(c).strip()].append(q["id"])
        return pool

    def _level_slice(self, pids: list[str], qs_all: dict, level: int) -> list[str]:
        """把某知识点的题按目标难度就近分到 L1~L4（互不重叠），返回指定层的题。"""
        buckets: dict[int, list[str]] = {1: [], 2: [], 3: [], 4: []}
        for pid in pids:
            d = float(qs_all[pid].get("difficulty") or 0.5)
            best = min((1, 2, 3, 4), key=lambda L: (abs(d - LEVEL_TARGET[L]), L))
            buckets[best].append(pid)
        chosen = buckets.get(level, [])
        if not chosen:
            # 该层无题（题目太少）：用最接近该层目标的题兜底，避免空白
            chosen = sorted(pids, key=lambda p: abs(float(qs_all[p].get("difficulty") or 0.5)
                                                    - LEVEL_TARGET.get(level, 0.5)))[:2]
        return chosen

    def plan(self, sid: str, size: int = 8, concept: str | None = None,
             level: int = 0, module: str = "", refresh: bool = False) -> dict:
        """生成练习：指定 concept 时返回该关卡的题；否则返回今日计划（复习 + 新练）。

        level 1~4：按难度层出题，并从「题库分层题 + 该层生成题池」中随机抽题，
                   每次进入都可能不同；level 0：不分层。
        module：知识点所属模块，用于生成题池的缓存键。
        """
        qs_all = {q["id"]: q for q in self._all_questions()}

        # 关卡模式：只出该知识点（或该知识点所属的）题目
        if concept:
            lv = int(level or 0)
            pool = self._question_pool_by_concept()
            bank_qs = [qs_all[pid] for pid in pool.get(concept, []) if pid in qs_all]
            gen_qs: list[dict] = []
            if QUESTION_V2:
                # 不再只取“精确难度层”：题库每层只有 0~2 道，先取该概念全部题，
                # 再用难度偏好加权；生成池也跨层复用。
                if refresh and self.question_gen is not None and 1 <= lv <= 4:
                    try:
                        self.question_gen.top_up(concept, module, lv,
                                                 n=min(3, max(2, size // 3)), timeout=20)
                    except StorageUnavailable:
                        raise
                    except Exception:  # noqa: BLE001
                        pass
                if self.question_gen is not None and 1 <= lv <= 4:
                    try:
                        gen_qs = self.question_gen.pool_all(concept, module)
                    except StorageUnavailable:
                        raise
                    except Exception:  # noqa: BLE001
                        gen_qs = []
                    try:
                        self.question_gen.ensure_async(concept, module, lv, n=4)
                    except StorageUnavailable:
                        raise
                    except Exception:  # noqa: BLE001
                        pass
            elif 1 <= lv <= 4 and bank_qs:
                # 回滚路径：恢复精确难度层切片
                keep = set(self._level_slice([q["id"] for q in bank_qs], qs_all, lv))
                bank_qs = [q for q in bank_qs if q["id"] in keep]
                if self.question_gen is not None:
                    try:
                        gen_qs = self.question_gen.pool(concept, module, lv)
                    except StorageUnavailable:
                        raise
                    except Exception:  # noqa: BLE001
                        gen_qs = []
            combined = [q for q in (list(bank_qs) + list(gen_qs)) if is_visible(q) and validate_item(q)["ok"]]
            target = LEVEL_TARGET.get(lv, 0.5)
            kt_probs = {}
            if QUESTION_V2:
                try:
                    kt_probs = predict_for_targets(self.agent, sid, combined, [{"concept": concept}])
                except StorageUnavailable:
                    raise
                except Exception:  # noqa: BLE001
                    kt_probs = {}

            def _level_weight(q):
                diff = abs(float(q.get("difficulty") or 0.5) - target)
                proximity = 1.0 if diff <= 0.15 else max(0.25, 1.0 - diff)
                p = kt_probs.get(str(q.get("id") or ""))
                kt_factor = 1.0
                if p is not None:
                    band = 0.0 if 0.6 <= p <= 0.8 else min(1.0, abs(p - 0.7) / 0.3)
                    kt_factor = 0.55 + 0.45 * (1.0 - band)
                return self._weight(str(q.get("id") or ""), stats) * proximity * kt_factor

            stats = self.stats(sid)
            chosen = self._weighted_sample(combined, _level_weight, max(1, size))
            items = []
            for q in chosen:
                extra = {"concept": concept, "level": lv,
                         "planner_reason": f"你选择了「{concept}」"}
                p = kt_probs.get(str(q.get("id") or ""))
                if p is not None:
                    extra["p_correct"] = p
                items.append(self._public_item(q, reason="level", extra=extra))
            return {"student_id": sid, "concept": concept, "level": lv,
                    "count": len(items), "items": items}

        review = self.review(sid)
        # 复习队列里可能有 AI 生成题（不在 bank 中），补查后一并参与到期复习。
        qs = dict(qs_all)
        for pid in review:
            if pid not in qs:
                q = self._question_by_id(pid)
                if q:
                    qs[pid] = q
        pool = self._question_pool_by_concept()
        mastery = self.mastery(sid)
        now = int(time.time())

        items: list[dict] = []
        used: set[str] = set()

        graph = self.graph_store.load()
        depth = concept_depth(graph) if graph.get("nodes") else {}

        # 1) 到期复习：概念级队列优先（Q3），旧每题 SM-2 只做兜底
        items_by_concept: dict[str, list[dict]] = defaultdict(list)
        for q in qs.values():
            for c in (q.get("concepts") or []):
                c = str(c).strip()
                if c:
                    items_by_concept[c].append(q)
        concept_queue = []
        if REVIEW_V2 and graph.get("nodes"):
            try:
                if review:
                    review_sched.migrate_legacy(sid, items_by_concept, review)
                concept_queue = review_sched.queue(sid, graph, items_by_concept, now=now)
            except StorageUnavailable:
                raise
            except Exception:  # noqa: BLE001
                concept_queue = []
        if concept_queue:
            for entry in concept_queue:
                if len(items) >= size:
                    break
                q = entry["item"]
                pid = str(q.get("id"))
                if pid in used:
                    continue
                items.append(self._public_item(
                    q, reason="review",
                    extra={"due": entry["due"],
                           "target_concept": entry["concept"],
                           "interval_days": entry.get("interval"),
                           "is_review": True,
                           "planner_reason": f"「{entry['concept']}」到期，复习一次"}))
                used.add(pid)
        elif (not REVIEW_V2) or (not review_sched.has_schedule(sid)):
            def _due_key(x):
                pid, r = x
                q = qs.get(pid) or {}
                ds = [depth.get(f"concept:{c}", 99) for c in (q.get("concepts") or [])]
                return (min(ds) if ds else 99, r.get("due", 0))

            due = sorted(((pid, r) for pid, r in review.items()
                          if r.get("due", 0) <= now and pid in qs), key=_due_key)
            for pid, r in due:
                if len(items) >= size:
                    break
                q = qs[pid]
                concepts = q.get("concepts") or []
                items.append(self._public_item(
                    q, reason="review",
                    extra={"due": r.get("due"),
                           "target_concept": concepts[0] if concepts else None,
                           "is_review": True,
                           "planner_reason": "到期复习，先做"}))
                used.add(pid)

        # 2) ELM 出题规划（Q2）：读 beliefs/facts/episodes + 先修图
        planner_meta = None
        if QUESTION_V2 and self.elm is not None and graph.get("nodes") and len(items) < size:
            try:
                plan = plan_daily(
                    self.elm, sid, graph, list(qs.values()),
                    stats=self.stats(sid),
                    limit=max(1, size - len(items)),
                    kt_provider=lambda items, targets: predict_for_targets(
                        self.agent, sid, items, targets))
            except StorageUnavailable:
                raise
            except Exception:  # noqa: BLE001
                plan = None
            if plan and plan.get("picks"):
                planner_meta = {"source": "elm+graph", "targets": plan["targets"],
                                "kt_predictions": plan.get("kt_count", 0)}
                for pick in plan["picks"]:
                    if len(items) >= size:
                        break
                    pid = str(pick["item"].get("id"))
                    if pid in used or pid not in qs:
                        continue
                    extra = {"concept": pick["target_concept"],
                             "planner_reason": pick["reason"]}
                    if pick.get("p_correct") is not None:
                        extra["p_correct"] = pick["p_correct"]
                    items.append(self._public_item(
                        qs[pid], reason=pick["reason_code"], extra=extra))
                    used.add(pid)

        # 3) 旧逻辑兜底：只补空位
        if len(items) < size:
            course = self.course()
            concepts = [c["name"] for c in course.get("concepts", [])] or list(pool.keys())
            prereqs = {c["name"]: list(c.get("prereqs") or []) for c in course.get("concepts", [])}
            mastered = {c for c in concepts if mastery.get(c, {}).get("mastered")}

            def prereq_ok(c: str) -> bool:
                return all(p in mastered for p in prereqs.get(c, []))

            cands = [c for c in concepts if c not in mastered and pool.get(c) and prereq_ok(c)]
            if not cands:
                cands = [c for c in concepts if c not in mastered and pool.get(c)] or list(pool.keys())
            cands.sort(key=lambda c: mastery.get(c, {}).get("mastery", 0.0))

            for c in cands:
                if len(items) >= size:
                    break
                cur_m = mastery.get(c, {}).get("mastery", 0.0)
                cand_pids = [pid for pid in pool.get(c, []) if pid not in used]
                cand_pids.sort(key=lambda pid: abs(float(qs[pid].get("difficulty") or 0.5) - (cur_m + 0.15)))
                for pid in cand_pids:
                    if len(items) >= size:
                        break
                    items.append(self._public_item(qs[pid], reason="new", extra={"concept": c}))
                    used.add(pid)

        result = {"student_id": sid, "count": len(items), "items": items}
        if planner_meta:
            result["planner"] = planner_meta
        return result

    @staticmethod
    def _public_item(q: dict, reason: str, extra: dict | None = None) -> dict:
        return {
            "problem_id": q.get("id"),
            "text": q.get("text") or "",
            "options": q.get("options") or [],
            "concepts": q.get("concepts") or [],
            "difficulty": q.get("difficulty"),
            "reason": reason,
            **(extra or {}),
        }

    # ── 判题 + 反馈 + 更新 ──
    @staticmethod
    def _norm(s: str) -> str:
        return str(s or "").strip().lower().replace(" ", "")

    def _judge(self, q: dict, selected: str) -> int:
        """返回 1/0。choice 题把字母序号归一化为选项文本再比对。"""
        ans = str(q.get("answer") or "").strip()
        opts = [str(o) for o in (q.get("options") or [])]
        sel = str(selected or "").strip()
        if opts:
            def to_text(x: str) -> str:
                if len(x) == 1 and x.upper() in "ABCDEFGH" and "ABCDEFGH".index(x.upper()) < len(opts):
                    return opts["ABCDEFGH".index(x.upper())]
                return x
            return 1 if self._norm(to_text(sel)) == self._norm(to_text(ans)) else 0
        return 1 if self._norm(sel) == self._norm(ans) else 0

    def answer(self, sid: str, problem_id: str, selected: str) -> dict:
        q = self._question_by_id(problem_id)
        if not q:
            return {"ok": False, "msg": f"未找到题目 {problem_id}"}

        label = self._judge(q, selected)
        now = int(time.time())
        concepts = [str(c) for c in (q.get("concepts") or []) if str(c).strip()]
        is_review = False
        try:
            due_now = review_sched.due_concepts(sid, now=now) if REVIEW_V2 else {}
            is_review = any(c in due_now for c in concepts)
        except StorageUnavailable:
            raise
        except Exception:  # noqa: BLE001
            is_review = False
        if getattr(self, "elm", None) is not None:
            try:
                self.elm.write(
                    sid, "answer",
                    {"concepts": concepts, "correct": bool(label), "item": problem_id,
                     "response": selected, "family": concepts[0] if concepts else "",
                     "is_review": is_review, "context": problem_id,
                     "hints_used": 0, **self.elm.answer_evidence(q, selected)},
                    session="study", source={"app": "study"}, ts=now,
                )
            except StorageUnavailable:
                raise
            except Exception:  # noqa: BLE001
                pass

        # 每题作答统计（用于加权抽题：错题/新题权重高，全对旧题低）
        qstats = self.stats(sid)
        st = qstats.get(problem_id) or {"seen": 0, "correct": 0, "wrong": 0}
        st["seen"] = int(st.get("seen", 0)) + 1
        if label == 1:
            st["correct"] = int(st.get("correct", 0)) + 1
        else:
            st["wrong"] = int(st.get("wrong", 0)) + 1
        st["last"] = now
        qstats[problem_id] = st
        self._save_json(self._stats_path(sid), qstats)

        # 掌握度更新（每概念指数滑动）
        mastery = self.mastery(sid)
        before_mastered = {c for c, v in mastery.items() if v.get("mastered")}
        changes = []
        for c in (q.get("concepts") or []):
            c = str(c).strip()
            if not c:
                continue
            m = mastery.get(c) or {"mastery": 0.0, "attempts": 0, "correct": 0, "mastered": False}
            m["attempts"] += 1
            m["correct"] += label
            alpha = max(0.15, 1.0 / (m["attempts"] + 1))
            m["mastery"] = round(m["mastery"] + alpha * (label - m["mastery"]), 4)
            m["mastered"] = bool(m["mastery"] >= MASTER_THRESHOLD and m["attempts"] >= MASTER_MIN_ATTEMPTS)
            m["updated"] = now
            mastery[c] = m
            changes.append({"concept": c, "mastery": m["mastery"], "mastered": m["mastered"]})
        self._save_json(self._mastery_path(sid), mastery)

        # 概念级复习调度（Q3）
        review_interval = None
        if REVIEW_V2 and getattr(self, "elm", None) is not None:
            try:
                allq = self._all_questions()
                byc: dict[str, list[dict]] = defaultdict(list)
                for qq in allq:
                    for cc in (qq.get("concepts") or []):
                        cc = str(cc).strip()
                        if cc:
                            byc[cc].append(qq)
                legacy = self.review(sid)
                if legacy:
                    review_sched.migrate_legacy(sid, byc, legacy)
                review_sched.ensure(sid)
                beliefs = self.elm.beliefs(sid, "concept")
                bmap = {b.get("subject"): b for b in beliefs.values()} if isinstance(beliefs, dict) else {}
                for c in concepts:
                    b = bmap.get(c) or {}
                    res = review_sched.update(
                        sid, c, correct=bool(label),
                        status=str(b.get("status") or "attempted"),
                        attempts=int(b.get("attempts") or 0),
                        item=problem_id, now=now)
                    if res.get("scheduled"):
                        review_interval = res.get("interval")
                    if not label:
                        self.elm.reactivate_misconceptions(sid, c, now=now)
            except StorageUnavailable:
                raise
            except Exception:  # noqa: BLE001
                review_interval = None

        # 新解锁 / 新掌握
        after_mastered = {c for c, v in mastery.items() if v.get("mastered")}
        newly_mastered = sorted(after_mastered - before_mastered)
        course = self.course()
        prereqs = {c["name"]: list(c.get("prereqs") or []) for c in course.get("concepts", [])}
        newly_unlocked = [c for c, pre in prereqs.items()
                          if all(p in after_mastered for p in pre) and not all(p in before_mastered for p in pre)
                          and c not in before_mastered]

        # 游戏化：XP / 连击前的存档（连击由前端会话内维护）/ 连续天数 / 每日目标
        reward = self._reward(sid, q, label)

        # 间隔复习调度（SM-2 简化）
        review = self.review(sid)
        r = review.get(problem_id) or {"interval": 0, "ease": 2.5, "reps": 0, "lapses": 0}
        if label == 1:
            r["reps"] += 1
            r["interval"] = 1 if r["reps"] == 1 else (3 if r["reps"] == 2 else round(max(1, r["interval"]) * r["ease"]))
            r["ease"] = round(min(2.8, r["ease"] + 0.05), 3)
        else:
            r["reps"] = 0
            r["lapses"] += 1
            r["interval"] = 1
            r["ease"] = round(max(1.3, r["ease"] - 0.2), 3)
        r["due"] = now + max(1, int(r["interval"])) * 86400
        r["last"] = now
        review[problem_id] = r
        self._save_json(self._review_path(sid), review)

        # 累积交互（供 KT 数值预测）
        try:
            self.agent.record_interaction(sid, problem_id, bool(label))
        except StorageUnavailable:
            raise
        except Exception:  # noqa: BLE001
            pass

        feedback = self._feedback(q, selected, label)
        return {
            "ok": True,
            "correct": bool(label),
            "answer": q.get("answer") or "",
            "explanation": q.get("explanation") or "",
            "feedback": feedback,
            "concepts": changes,
            "next_due_days": review_interval if review_interval is not None else r["interval"],
            "is_review": bool(is_review),
            "reward": reward,
            "newly_mastered": newly_mastered,
            "newly_unlocked": newly_unlocked,
        }

    # ── 游戏化激励 ──
    def _gamify_path(self, sid: str) -> Path:
        return student_dir(sid) / "gamify.json"

    def gamify(self, sid: str) -> dict:
        return self._load_json(self._gamify_path(sid), {
            "xp": 0, "streak": 0, "last_active_date": "", "daily_date": "",
            "daily_xp": 0, "daily_correct": 0, "total_correct": 0, "daily_goal": 20,
        })

    @staticmethod
    def _today() -> str:
        return time.strftime("%Y-%m-%d")

    @staticmethod
    def _yesterday() -> str:
        return time.strftime("%Y-%m-%d", time.localtime(time.time() - 86400))

    @staticmethod
    def _level(xp: int) -> int:
        return 1 + int(xp) // 100

    def _reward(self, sid: str, q: dict, label: int) -> dict:
        g = self.gamify(sid)
        today = self._today()
        # 连续天数
        if g.get("last_active_date") != today:
            g["streak"] = (g.get("streak", 0) + 1) if g.get("last_active_date") == self._yesterday() else 1
            g["last_active_date"] = today
        # 每日重置
        if g.get("daily_date") != today:
            g["daily_date"] = today
            g["daily_xp"] = 0
            g["daily_correct"] = 0
        diff = float(q.get("difficulty") or 0.5)
        gain = (10 + int(diff * 10)) if label == 1 else 3
        g["xp"] = g.get("xp", 0) + gain
        g["daily_xp"] = g.get("daily_xp", 0) + gain
        g["daily_correct"] = g.get("daily_correct", 0) + label
        g["total_correct"] = g.get("total_correct", 0) + label
        self._save_json(self._gamify_path(sid), g)
        return {"xp_gain": gain, "xp": g["xp"], "level": self._level(g["xp"]),
                "streak": g["streak"], "daily_xp": g["daily_xp"],
                "daily_goal": g.get("daily_goal", 20), "daily_correct": g["daily_correct"]}

    def map(self, sid: str) -> dict:
        """关卡地图：按课程顺序返回各知识点状态（mastered / current 推荐 / open 可练）。

        不上锁：所有未掌握知识点均可自由练习；current 仅表示"推荐下一个"。
        """
        course = self.course()
        mastery = self.mastery(sid)
        mastered = {c["name"] for c in course.get("concepts", []) if mastery.get(c["name"], {}).get("mastered")}
        nodes = []
        current_set = False
        for c in course.get("concepts", []):
            name = c["name"]
            m = mastery.get(name, {})
            if name in mastered:
                state = "mastered"
            elif not current_set:
                state = "current"
                current_set = True
            else:
                state = "open"
            nodes.append({"name": name, "module": c.get("module", ""), "state": state,
                          "mastery": m.get("mastery", 0.0), "attempts": m.get("attempts", 0),
                          "prereqs": c.get("prereqs") or []})
        g = self.gamify(sid)
        return {"title": course.get("title", ""), "nodes": nodes,
                "xp": g.get("xp", 0), "level": self._level(g.get("xp", 0)),
                "streak": g.get("streak", 0), "daily_xp": g.get("daily_xp", 0),
                "daily_correct": g.get("daily_correct", 0), "daily_goal": g.get("daily_goal", 20),
                "threshold": MASTER_THRESHOLD}

    def _feedback(self, q: dict, selected: str, label: int) -> str:
        ans = q.get("answer") or ""
        exp = (q.get("explain_ok" if label else "explain_bad")
               or q.get("explanation") or "").strip()
        if label == 1:
            return "答对了！" + (("\n" + exp) if exp else "")
        base = f"答错了，正确答案是「{ans}」。"
        if exp:
            base += "\n" + exp
        # 可选：LLM 错因诊断（已配置时，短)
        client = self.agent._client() if hasattr(self.agent, "_client") else None
        if client is not None:
            try:
                ctx = (f"题目：{(q.get('text') or '')[:200]}\n选项：{q.get('options')}\n"
                       f"正确答案：{ans}\n学生选择：{selected}\n考察知识点：{q.get('concepts')}")
                out = client.chat([{"role": "system", "content":
                                    "你是耐心的辅导老师，用一两句话指出学生为什么错（概念不清/审题/计算等），并给一句改进建议。中文，简洁，不要 Markdown。"},
                                   {"role": "user", "content": ctx}], temperature=0.3, max_tokens=600, timeout=6)
                if out and out.strip():
                    base += "\n\n错因诊断：" + out.strip()
            except StorageUnavailable:
                raise
            except Exception:  # noqa: BLE001
                pass
        return base

    # ── 进度 / 复习 ──
    def progress(self, sid: str) -> dict:
        course = self.course()
        mastery = self.mastery(sid)
        concepts = []
        mastered = {c["name"] for c in course.get("concepts", []) if mastery.get(c["name"], {}).get("mastered")}
        for c in course.get("concepts", []):
            name = c["name"]
            m = mastery.get(name, {})
            pre = list(c.get("prereqs") or [])
            concepts.append({
                "name": name,
                "mastery": m.get("mastery", 0.0),
                "attempts": m.get("attempts", 0),
                "mastered": bool(m.get("mastered")),
                "unlocked": all(p in mastered for p in pre),
                "prereqs": pre,
            })
        return {"student_id": sid, "threshold": MASTER_THRESHOLD, "concepts": concepts}

    def review_queue(self, sid: str, limit: int = 12) -> list[dict]:
        """概念级到期队列（Q3）；REVIEW_V2=0 时关闭。"""
        if not REVIEW_V2:
            return []
        qs = {q["id"]: q for q in self._all_questions()}
        by_concept: dict[str, list[dict]] = defaultdict(list)
        for q in qs.values():
            for c in (q.get("concepts") or []):
                c = str(c).strip()
                if c:
                    by_concept[c].append(q)
        graph = self.graph_store.load()
        legacy = self.review(sid)
        if legacy:
            try:
                review_sched.migrate_legacy(sid, by_concept, legacy)
            except StorageUnavailable:
                raise
            except Exception:  # noqa: BLE001
                pass
        return review_sched.queue(sid, graph if graph.get("nodes") else None,
                                  by_concept, limit=limit)

    def review_due(self, sid: str) -> dict:
        now = int(time.time())
        queue = self.review_queue(sid)
        if queue:
            due = [{"problem_id": e["item"].get("id"),
                    "due": e["due"],
                    "overdue_days": e["overdue_days"],
                    "target_concept": e["concept"],
                    "interval_days": e.get("interval"),
                    "is_review": True,
                    "text": (e["item"].get("text") or "")[:80]} for e in queue]
            return {"student_id": sid, "due_count": len(due),
                    "source": "concept", "due": due}
        if REVIEW_V2 and review_sched.has_schedule(sid):
            return {"student_id": sid, "due_count": 0, "source": "concept", "due": []}

        # 旧每题 SM-2 仅作迁移期兜底
        qs = {q["id"]: q for q in self._all_questions()}
        review = self.review(sid)
        graph = self.graph_store.load()
        depth = concept_depth(graph) if graph.get("nodes") else {}

        def _key(x):
            pid, r = x
            q = qs.get(pid) or self._question_by_id(pid) or {}
            ds = [depth.get(f"concept:{c}", 99) for c in (q.get("concepts") or [])]
            return (min(ds) if ds else 99, r.get("due", 0))

        due = []
        for pid, r in sorted(review.items(), key=_key):
            if r.get("due", 0) > now:
                continue
            q = qs.get(pid) or self._question_by_id(pid)
            if not q:
                continue
            concepts = q.get("concepts") or []
            due.append({"problem_id": pid, "due": r.get("due"),
                        "overdue_days": round((now - r.get("due", now)) / 86400, 1),
                        "target_concept": concepts[0] if concepts else None,
                        "text": (q.get("text") or "")[:80]})
        return {"student_id": sid, "due_count": len(due), "source": "legacy", "due": due}
