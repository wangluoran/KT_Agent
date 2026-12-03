"""按知识点 + 难度层生成/缓存练习题池，供闯关随机抽题。

题库里每个知识点只有 4~5 道题，随机也抽不出变化；这里用 LLM 在首次进入
某知识点某难度时生成一池题（默认 8 道），落盘缓存，之后每次随机抽取。

缓存：data/content/generated/questions/<slug>.json
题目 id：gq-<slug>-<index>，StudyService 判题时通过 QuestionGenerator.get 反查。
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import threading
import time
import uuid
from kt.storage import StatePath as Path
from kt.storage import StorageUnavailable
from typing import Optional

from kt.lesson_gen import LEVEL_GUIDE, _extract_json
from kt.paths import CONTENT_DIR
from kt.questions.pipeline import make_candidate, publish as publish_item
from kt.questions.quality import approved
from kt.harness import Harness, RunStore, Policy

QGEN_DIR = CONTENT_DIR / "generated" / "questions"
CAND_DIR = CONTENT_DIR / "generated" / "candidates"
POOL_SIZE = 8
MAX_POOL = 40
_INFLIGHT: set[str] = set()
_LOCK = threading.Lock()
_POOL_LOCKS: dict[str, threading.RLock] = {}
_LETTERS = "ABCD"

_SYS = """你是初中物理命题老师。按给定知识点和难度出单项选择题。
只输出一个 JSON 对象：{"questions":[{"stem":"题干","options":["选项1","选项2","选项3","选项4"],"answer":"A","explain_ok":"答对时的解析","explain_bad":"答错时的解析","difficulty":0.3}]}
要求：
- 每题 4 个选项，只有一个正确；answer 用 A/B/C/D。
- options 只写选项内容，不要写 "A." 之类的前缀。
- difficulty 是 0~1 的小数，与给定难度层一致。
- 各题情境尽量不同，不要重复；物理严谨，限人教版初中物理，中文口语化。
- 不要 Markdown、不要题号、不要额外字段。"""


def _atomic_json(path: Path, data: dict) -> None:
    from kt.storage import mysql_enabled
    if mysql_enabled(path):
        path.write_text(json.dumps(data,ensure_ascii=False,allow_nan=False),'utf-8')
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix(f".{uuid.uuid4().hex}.tmp")
    try:
        temp.write_text(json.dumps(data, ensure_ascii=False, indent=1), "utf-8")
        os.replace(temp, path)
    finally:
        temp.unlink(missing_ok=True)

_DIFF = {1: 0.25, 2: 0.45, 3: 0.6, 4: 0.75}


def qslug(module: str, concept: str, level: int) -> str:
    h = hashlib.md5(f"{module}|{concept}|{int(level or 0)}".encode("utf-8")).hexdigest()[:10]
    return f"q-{h}"


def _strip_prefix(s: str) -> str:
    return re.sub(r"^[A-Da-d][\.、:：\s]+", "", str(s).strip())


def _norm_question(raw: dict, i: int, concept: str, module: str, level: int,
                   slug: str) -> Optional[dict]:
    if not isinstance(raw, dict):
        return None
    stem = str(raw.get("stem") or raw.get("text") or "").strip()
    opts = raw.get("options") or []
    if isinstance(opts, dict):
        opts = [opts[k] for k in sorted(opts.keys())]
    opts = [_strip_prefix(o) for o in opts if str(o).strip()]
    if len(opts) < 2 or not stem:
        return None
    opts = opts[:4]
    ans_raw = str(raw.get("answer") or "").strip()
    letter = re.sub(r"[^A-Za-z]", "", ans_raw).upper()
    if len(letter) == 1 and len(ans_raw) <= 3 and letter in _LETTERS[:len(opts)]:
        ans = letter
    else:
        plain = _strip_prefix(ans_raw)
        if plain not in opts:
            # 答案对不上选项时宁可丢弃，也不能默认成 A 把正确答案判错。
            return None
        ans = _LETTERS[opts.index(plain)]
    try:
        diff = float(raw.get("difficulty"))
    except (TypeError, ValueError):
        diff = _DIFF.get(level, 0.5)
    diff = round(max(0.0, min(1.0, diff)), 2)
    return {
        "id": f"gq-{slug}-{i}",
        "text": stem,
        "options": opts,
        "answer": ans,
        "explanation": str(raw.get("explain_ok") or "").strip(),
        "explain_ok": str(raw.get("explain_ok") or "").strip(),
        "explain_bad": str(raw.get("explain_bad") or "").strip(),
        "concepts": [concept],
        "module": module,
        "level": level,
        "difficulty": diff,
        "generated": True,
    }


class QuestionGenerator:
    def __init__(self, agent):
        self.agent = agent
        self.harness = None
        QGEN_DIR.mkdir(parents=True, exist_ok=True)

    def _path(self, slug: str) -> Path:
        return QGEN_DIR / f"{slug}.json"

    def _load(self, slug: str) -> Optional[dict]:
        p = self._path(slug)
        if not p.exists():
            return None
        try:
            return json.loads(p.read_text("utf-8"))
        except StorageUnavailable:
            raise
        except Exception:  # noqa: BLE001
            return None

    def _save(self, slug: str, concept: str, module: str, level: int,
              questions: list[dict]) -> None:
        self._path(slug).write_text(json.dumps({
            "version": 1,
            "concept": concept,
            "module": module,
            "level": level,
            "generated_at": int(time.time()),
            "questions": questions,
        }, ensure_ascii=False, indent=1), "utf-8")

    def get(self, problem_id: str) -> Optional[dict]:
        """按 gq-<slug>-<i> 反查生成的题目。"""
        if not problem_id or not problem_id.startswith("gq-"):
            return None
        body = problem_id[3:]
        slug, _, _idx = body.rpartition("-")
        if not slug:
            return None
        data = self._load(slug)
        if not data:
            return None
        for q in data.get("questions", []):
            if q.get("id") == problem_id and approved(q):
                return q
        return None

    def _generate_raw(self, concept: str, module: str, level: int, n: int,
                 timeout: int = 45, target: dict | None = None) -> list[dict]:
        client = self.agent._client() if hasattr(self.agent, "_client") else None
        if client is None:
            raise RuntimeError("未配置出题模型；无法生成或审核题目")
        slug = qslug(module, concept, level)
        guide = LEVEL_GUIDE.get(level, "")
        user = f"知识点：{concept}。模块：{module or '初中物理'}。难度：{guide}请出 {n} 道单选题，只输出 JSON。"
        if target:
            user += (f"\n学生状态：{target.get('status') or '未学'}；"
                     f"掌握估计 {target.get('m') if target.get('m') is not None else '未知'}。")
            if target.get("misconception"):
                user += (f"\n目标错因：{target['misconception']}。"
                         "至少一个干扰项要针对这个错因，解析里说明为什么错。")
            if target.get("context"):
                user += f"\n情境建议：{target['context']}，避免与该生最近做过的题重复。"
            if target.get("concept2"):
                user += (f"\n这是一道跨章节综合题：必须同时考察「{concept}」和"
                         f"「{target['concept2']}」，难度不低于 0.7，解析要写出两个知识点的连接。")
        messages = [{"role": "system", "content": _SYS},
                    {"role": "user", "content": user}]
        for attempt in range(2):
            try:
                out = client.chat(messages, temperature=[0.6, 0.4][attempt],
                                  max_tokens=3200, timeout=timeout,
                                  response_format={"type": "json_object"},
                                  reasoning_effort="low", enable_thinking=False)
            except StorageUnavailable:
                raise
            except Exception as exc:  # noqa: BLE001
                if attempt == 1:
                    raise RuntimeError(f"出题模型请求失败：{exc}") from exc
                continue
            raw = _extract_json(out or "")
            if not isinstance(raw, dict):
                continue
            items = raw.get("questions")
            if not isinstance(items, list) or not items:
                continue
            qs = [q for i, it in enumerate(items)
                  if (q := _norm_question(it, i, concept, module, level, slug))]
            if qs:
                return qs
        raise RuntimeError("出题模型未返回有效题目 JSON")

    def bind_harness(self, harness):
        from kt.workflows.questions import register_questions
        if "questions.generate" not in harness.workflows:
            register_questions(harness, self)
        self.harness = harness

    def review_batch(self, target: dict, n: int, timeout: int = 60, actor: str = "system") -> dict:
        from kt.workflows.questions import QUESTION_TOOLS
        if self.harness is None:
            from kt.paths import DATA
            self.bind_harness(Harness(RunStore(DATA / "runtime" / "runs")))
        existing = self.pool_all(target["concept"], target.get("module", ""))
        task = self.harness.create("questions.generate", {"target": target, "count": max(1, min(10, n)),
                                   "timeout": timeout, "existing": existing}, owner=actor,
                                   policy=Policy(QUESTION_TOOLS, max_steps=100, max_calls=130, max_seconds=1800))
        run = self.harness.run(task["id"])
        result = run.get("result") or {"items": [], "accepted": 0}
        # Persist even rejected drafts and failed model calls; the harness keeps all observations.
        CAND_DIR.mkdir(parents=True, exist_ok=True)
        candidates = []
        for index, raw in enumerate(result["items"]):
            item = make_candidate(raw, generator="harness-qgen", prompt_version="quality-v1", created_by=actor,
                                  model=str((raw.get("quality_review") or {}).get("model", "")))
            item["id"] = f"cand-{task['id']}-{index}"
            item["status"] = "verified" if approved(item) else "candidate"
            item["harness_id"] = task["id"]
            candidates.append(item)
        result = {"items": candidates, "accepted": sum(approved(q) for q in candidates),
                  "harness_id": task["id"], "error": run.get("error", "")}
        _atomic_json(CAND_DIR / f"{task['id']}.json", {**result, "questions": candidates})
        return result

    def generate(self, concept: str, module: str, level: int, n: int,
                 timeout: int = 60, target: dict | None = None) -> list[dict]:
        request = {**(target or {}), "concept": concept, "module": module, "level": level}
        batch = self.review_batch(request, n, timeout)
        return [q for q in batch["items"] if approved(q)]

    def repair(self, item: dict, issues: list[str]) -> dict:
        client = self.agent._client()
        if client is None:
            raise RuntimeError("未配置修订模型")
        output = client.chat([{"role": "system", "content": _SYS +
                              "\n只修订给定题目，修复审核问题；仍输出 {questions:[一题]}。不要用无法提供的图。"},
                              {"role": "user", "content": json.dumps({"question": item, "issues": issues}, ensure_ascii=False)}],
                             response_format={"type": "json_object"}, temperature=0.2,
                             max_tokens=2200, timeout=60, enable_thinking=False)
        raw = _extract_json(output or "") or {}
        rows = raw.get("questions") or []
        revised = _norm_question(rows[0], 0, item["concepts"][0], item.get("module", ""),
                                 item.get("level", 1), "repair") if rows and isinstance(rows[0], dict) else None
        if not revised:
            raise RuntimeError("修订结果无效")
        revised.update(id=item["id"], concepts=item["concepts"], target=item.get("target", {}), status="candidate")
        return revised

    def generate_candidates(self, target: dict, n: int = 3,
                            timeout: int = 45, actor: str = "system") -> list[dict]:
        """按学生目标生成 candidate（不直接进学生题池）。"""
        concept = str(target.get("concept") or "").strip()
        if not concept:
            return []
        module = str(target.get("module") or "")
        level = max(1, min(4, int(target.get("level") or 1)))
        concept2 = str(target.get("concept2") or "").strip()
        batch = self.review_batch({**target, "concept": concept, "module": module, "level": level},
                                 max(1, n), timeout, actor=actor)
        if batch["error"]:
            raise RuntimeError(batch["error"])
        return batch["items"]

    def list_candidates(self, pending_only: bool = True) -> list[dict]:
        out = []
        if not CAND_DIR.exists():
            return out
        for p in sorted(CAND_DIR.glob("*.json")):
            try:
                data = json.loads(p.read_text("utf-8"))
            except StorageUnavailable:
                raise
            except Exception:  # noqa: BLE001
                continue
            for q in data.get("questions") or []:
                q = dict(q)
                if pending_only and q.get("status") not in ("candidate", "verified"):
                    continue
                q["_file"] = p.name
                out.append(q)
        return out

    def publish_candidate(self, cid: str, actor: str = "teacher") -> dict:
        if not CAND_DIR.exists():
            return {"ok": False, "msg": "没有候选目录"}
        for p in CAND_DIR.glob("*.json"):
            try:
                data = json.loads(p.read_text("utf-8"))
            except StorageUnavailable:
                raise
            except Exception:  # noqa: BLE001
                continue
            for q in data.get("questions") or []:
                if q.get("id") != cid:
                    continue
                if q.get("status") == "rejected":
                    return {"ok": False, "msg": "题目已被拒绝，不能发布"}
                pub = publish_item(q, reviewer=actor)
                if pub.get("status") != "published":
                    return {"ok": False, "msg": "校验未通过，不能发布",
                            "issues": (pub.get("validation") or {}).get("issues", [])}
                clean = {k: v for k, v in pub.items() if not k.startswith("_")}
                bank = self.agent.bank
                if bank and hasattr(bank, "list") and any(x.get("id") == cid for x in bank.list()):
                    return {"ok": True, "added": 0, "id": cid}
                added = self.agent.bank.import_batch([clean]) if self.agent.bank else {"added": 0}
                if not self.agent.bank:
                    return {"ok": False, "msg": "题库不可用，候选已保留"}
                q.clear()
                q.update(pub)
                p.write_text(json.dumps(data, ensure_ascii=False, indent=1), "utf-8")
                return {"ok": True, "added": added.get("added", 0), "id": cid}
        return {"ok": False, "msg": "未找到候选"}

    def publish_valid_cross(self, actor: str = "teacher") -> dict:
        """教师显式操作：发布所有校验通过、带两个概念的候选。"""
        ids = []
        if CAND_DIR.exists():
            for p in CAND_DIR.glob("*.json"):
                try:
                    data = json.loads(p.read_text("utf-8"))
                except StorageUnavailable:
                    raise
                except Exception:  # noqa: BLE001
                    continue
                for q in data.get("questions") or []:
                    if (q.get("status") in ("candidate", "verified")
                            and approved(q)
                            and len(q.get("concepts") or []) >= 2):
                        ids.append(q.get("id"))
        done = 0
        for cid in ids:
            if self.publish_candidate(cid, actor=actor).get("ok"):
                done += 1
        return {"ok": True, "published": done, "candidates": len(ids)}

    def reject_candidate(self, cid: str) -> dict:
        if not CAND_DIR.exists():
            return {"ok": False, "msg": "没有候选目录"}
        for p in CAND_DIR.glob("*.json"):
            try:
                data = json.loads(p.read_text("utf-8"))
            except StorageUnavailable:
                raise
            except Exception:  # noqa: BLE001
                continue
            for q in data.get("questions") or []:
                if q.get("id") == cid:
                    q["status"] = "rejected"
                    p.write_text(json.dumps(data, ensure_ascii=False, indent=1), "utf-8")
                    return {"ok": True, "id": cid}
        return {"ok": False, "msg": "未找到候选"}

    def pool(self, concept: str, module: str = "", level: int = 0) -> list[dict]:
        """只返回已缓存的题池（快，不触发生成）。"""
        concept = (concept or "").strip()
        if not concept or not (1 <= int(level) <= 4):
            return []
        data = self._load(qslug(module, concept, int(level))) or {}
        return [q for q in (data.get("questions") or []) if isinstance(q, dict) and approved(q)]

    def pool_all(self, concept: str, module: str = "") -> list[dict]:
        """该概念所有难度层的题池；用于避免某一层只有 0~1 道。"""
        out: dict[str, dict] = {}
        for lv in (1, 2, 3, 4):
            for q in self.pool(concept, module, lv):
                if q.get("id"):
                    out[str(q["id"])] = q
        return list(out.values())

    def top_up(self, concept: str, module: str, level: int, n: int = 3,
               timeout: int = 45) -> int:
        slug = qslug(module, concept, level)
        with _LOCK:
            lock = _POOL_LOCKS.setdefault(slug, threading.RLock())
        with lock:
            return self._top_up(concept, module, level, n, timeout)

    def _top_up(self, concept: str, module: str, level: int, n: int, timeout: int) -> int:
        """生成并合并新题到缓存，返回新增数量。已有题 id 保持不变。"""
        concept = (concept or "").strip()
        if not concept or not (1 <= int(level) <= 4):
            return 0
        level = int(level)
        slug = qslug(module, concept, level)
        data = self._load(slug) or {"questions": [], "next_index": 0}
        qs = [q for q in (data.get("questions") or []) if isinstance(q, dict)]
        next_i = int(data.get("next_index") or len(qs))
        approved_count = sum(approved(q) for q in qs)
        if approved_count >= MAX_POOL:
            return 0
        newqs = self.generate(concept, module, level, max(1, n), timeout=timeout)
        if not newqs:
            return 0
        seen = {q.get("text", "").strip() for q in qs}
        added = 0
        for q in newqs:
            if not approved(q):
                continue
            t = q.get("text", "").strip()
            if not t or t in seen:
                continue
            q["id"] = f"gq-{slug}-{next_i}"
            next_i += 1
            qs.append(q)
            approved_count += 1
            seen.add(t)
            added += 1
            if approved_count >= MAX_POOL:
                break
        _atomic_json(self._path(slug), {
            "version": 1, "concept": concept, "module": module, "level": level,
            "generated_at": int(time.time()), "next_index": next_i, "questions": qs,
        })
        return added

    def ensure_async(self, concept: str, module: str = "", level: int = 0,
                     n: int = 3) -> bool:
        """后台补题（不阻塞请求）。返回是否已启动。"""
        concept = (concept or "").strip()
        if not concept or not (1 <= int(level) <= 4):
            return False
        slug = qslug(module, concept, int(level))
        with _LOCK:
            if slug in _INFLIGHT:
                return False
            _INFLIGHT.add(slug)

        def run():
            try:
                self.top_up(concept, module, int(level), n)
            finally:
                with _LOCK:
                    _INFLIGHT.discard(slug)

        threading.Thread(target=run, daemon=True).start()
        return True
