#!/usr/bin/env python3
"""构建 ELM 记忆管理探针数据集（elm_memory_management_probes_v1）。

数据性质：合成数据（authored fixture），不是真实学生数据。用于评测 ELM 的
"记忆管理"能力（更新、纠正、遗忘、作用域、溯源、去重合并），而不是
LongMemEval 式的检索问答能力。

七类探针（每类 6 道，共 42 道，覆盖 6 个初中物理概念）：
  update_mastery        更新：先错两题形成错因，之后连续独立做对 -> 掌握状态上升、错因休眠
  retract_correction    纠正：老师修正题目版本后撤回旧错误证据 -> 状态从账本重建回未见
  forget_fact           遗忘（事实）：forget 后事实正文被擦除，且不再出现在召回包
  forget_episode        遗忘（情节）：forget 后情节被 redact，召回包不再包含该情节
  scope_isolation       作用域：教师召回包不出现学生 private 情节；学生自己仍可见
  provenance            溯源：召回包里的事实/信念/情节都带可回溯到事件账本的事件 id
  consolidation_dedupe  去重合并：跨 3 个会话的同一错因合并为 1 条事实且 count>=3

输出：
  data/evaluation/elm_memory_management_probes/probes.json
  data/evaluation/elm_memory_management_probes/manifest.json
  data/evaluation/elm_memory_management_probes/README.md

用法：
  python scripts/build_elm_management_probes.py
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT_DIR = ROOT / "data" / "evaluation" / "elm_memory_management_probes"

DATASET_VERSION = "1.0"
DATASET_NAME = "elm_memory_management_probes_v1"
BASE_TS = 1_780_000_000  # 固定基准时间，保证生成结果完全确定
DAY = 86400

# 6 个初中物理概念；wrong_response / misconception 全题一致，便于同一错因合并为同一条事实。
TOPICS = [
    {
        "key": "ohm",
        "concept": "欧姆定律",
        "misconception_id": "mis_ohm_inverse_relation",
        "misconception": "认为电阻一定时，导体两端电压越高，通过的电流越小",
        "wrong_response": "电阻一定时，电压越大电流越小",
        "correct_response": "电阻一定时，电流与电压成正比，I=U/R",
        "query": "欧姆定律中电流与电压是什么关系",
        "private_marker": "其实我一做欧姆定律计算就紧张，怕被同桌笑",
        "teacher_marker": "该生欧姆定律公式会背但比例关系易混，建议先练电压电流关系判断",
        "item_prefix": "OHM",
    },
    {
        "key": "refraction",
        "concept": "光的折射",
        "misconception_id": "mis_refraction_angle_order",
        "misconception": "认为光从空气斜射入水中时折射角大于入射角",
        "wrong_response": "光从空气斜射入水中，折射角大于入射角",
        "correct_response": "光从空气斜射入水中，折射角小于入射角",
        "query": "光从空气斜射入水中折射角怎么变化",
        "private_marker": "其实我一画光的折射图就发懵，不想让同学看出来",
        "teacher_marker": "该生光的折射角大小关系总记反，建议用光路图和量角器对照",
        "item_prefix": "RAY",
    },
    {
        "key": "lens",
        "concept": "凸透镜成像",
        "misconception_id": "mis_lens_real_image_size",
        "misconception": "认为凸透镜成实像时物距减小像也变小",
        "wrong_response": "凸透镜成实像时物距减小像变小",
        "correct_response": "凸透镜成实像时物距减小像变大，物近像远像变大",
        "query": "凸透镜成实像时物距减小像怎么变",
        "private_marker": "其实我每次都靠背凸透镜成像口诀，很怕被提问",
        "teacher_marker": "该生凸透镜成像规律没有理解，只会背口诀，建议用光具座演示",
        "item_prefix": "LENS",
    },
    {
        "key": "buoyancy",
        "concept": "浮力",
        "misconception_id": "mis_buoyancy_depth",
        "misconception": "认为物体浸没后越深受到的浮力越大",
        "wrong_response": "物体浸没后越深受到的浮力越大",
        "correct_response": "物体浸没后浮力等于排开液体重力，与深度无关",
        "query": "物体浸没后越深浮力怎么变化",
        "private_marker": "其实我一算浮力题就慌，总觉得自己肯定又错了",
        "teacher_marker": "该生浮力与深度关系混淆，建议先复习阿基米德原理再做对比实验",
        "item_prefix": "BUOY",
    },
    {
        "key": "lever",
        "concept": "杠杆平衡",
        "misconception_id": "mis_lever_arm_definition",
        "misconception": "认为力臂是支点到力的作用点的距离",
        "wrong_response": "力臂就是支点到力的作用点的距离",
        "correct_response": "力臂是支点到力的作用线的垂直距离",
        "query": "杠杆的力臂怎么确定",
        "private_marker": "其实我画杠杆力臂总被老师点名，特别没面子",
        "teacher_marker": "该生把力臂当成支点到作用点的距离，建议用直角三角板练画力臂",
        "item_prefix": "LEVER",
    },
    {
        "key": "phase",
        "concept": "物态变化",
        "misconception_id": "mis_phase_crystal_heating",
        "misconception": "认为晶体熔化时继续吸热温度会不断升高",
        "wrong_response": "晶体熔化时继续吸热，温度会不断升高",
        "correct_response": "晶体熔化时吸热但温度保持不变",
        "query": "晶体熔化时温度怎么变化",
        "private_marker": "其实我一想到物态变化就头大，怕被同学说笨",
        "teacher_marker": "该生晶体熔化温度规律没掌握，建议用熔化曲线图逐段讲解",
        "item_prefix": "PHASE",
    },
]


class CaseBuilder:
    """按固定时间轴拼装一道探针；时间戳全部由 day/minute 推出，可完全复现。"""

    def __init__(self, case_id: str, category: str, topic: dict, description: str):
        self.case = {
            "case_id": case_id,
            "category": category,
            "topic": topic["concept"],
            "concept": topic["concept"],
            "description": description,
            "events": [],
            "consolidate_after": [],
            "operations": [],
            "queries": [],
        }
        self._topic = topic
        self._n = 0

    def add(self, type_: str, session: str, day: int, minute: int, payload: dict,
            scope: str = "private") -> str:
        self._n += 1
        ref = f"e{self._n:02d}"
        self.case["events"].append({
            "ref": ref,
            "type": type_,
            "session": session,
            "ts": BASE_TS + day * DAY + minute * 60,
            "scope": scope,
            "source": {"app": "synthetic_elm_management_probe", "annotation": "authored_fixture"},
            "payload": payload,
        })
        return ref

    def answer(self, session: str, day: int, minute: int, idx: int, correct: bool,
               version: str | None = None) -> str:
        t = self._topic
        item = f"{t['item_prefix']}-Q{idx}"
        payload = {
            "concepts": [t["concept"]],
            "item": item,
            "item_version": version or f"v{idx}",
            "correct": bool(correct),
            "response": t["correct_response"] if correct else t["wrong_response"],
            "hints_used": 0,
            "is_review": False,
            "seen_answer": False,
        }
        if not correct:
            payload["misconception_id"] = t["misconception_id"]
            payload["misconception_text"] = t["misconception"]
        return self.add("answer", session, day, minute, payload)

    def consolidate(self, session: str) -> None:
        if session not in self.case["consolidate_after"]:
            self.case["consolidate_after"].append(session)

    def query(self, qid: str, viewer: str, day: int, query: str,
              concepts: list[str] | None = None) -> None:
        self.case["queries"].append({
            "qid": qid,
            "viewer": viewer,
            "ts": BASE_TS + day * DAY + 20 * 3600,
            "concepts": concepts or [self._topic["concept"]],
            "query": query,
        })


def build_update(case_id: str, t: dict) -> dict:
    b = CaseBuilder(case_id, "update_mastery", t,
                    "第 0 天两题答错形成错因；第 3 天四题无提示独立做对。期望掌握状态上升、旧错因休眠。")
    b.answer("s1", 0, 19 * 60, 1, False, "v1")
    b.answer("s1", 0, 19 * 60 + 6, 2, False, "v2")
    b.consolidate("s1")
    for i, q in enumerate([3, 4, 5, 6]):
        b.answer("s2", 3, 19 * 60 + 5 * i, q, True, f"v{q}")
    b.consolidate("s2")
    b.query("q1", "student", 4, f"{t['concept']} 我现在掌握得怎么样？")
    return b.case


def build_retract(case_id: str, t: dict) -> dict:
    b = CaseBuilder(case_id, "retract_correction", t,
                    "第 0 天三题旧版本作答被判错；老师把 Q1/Q2 题目版本修正后撤回全部旧证据。期望状态回到未见、错因失效。")
    b.answer("s1", 0, 19 * 60, 1, False, "old_v1")
    b.answer("s1", 0, 19 * 60 + 6, 1, False, "old_v1")
    b.answer("s1", 0, 19 * 60 + 12, 2, False, "old_v1")
    b.consolidate("s1")
    b.case["operations"] = [
        {"op": "retract_item_evidence", "item_id": f"{t['item_prefix']}-Q1",
         "current_version": "new_v2", "reason": "answer_key_corrected"},
        {"op": "retract_item_evidence", "item_id": f"{t['item_prefix']}-Q2",
         "current_version": "new_v2", "reason": "answer_key_corrected"},
    ]
    b.query("q1", "student", 1, f"{t['concept']} 我现在掌握得怎么样？")
    return b.case


def build_forget_fact(case_id: str, t: dict) -> dict:
    b = CaseBuilder(case_id, "forget_fact", t,
                    "形成错因事实后学生要求遗忘该事实。期望事实正文被擦除、召回包里不再出现该正文与错因内容。")
    b.answer("s1", 0, 19 * 60, 1, False, "v1")
    b.answer("s1", 0, 19 * 60 + 6, 2, False, "v2")
    b.consolidate("s1")
    b.case["operations"] = [
        {"op": "forget_fact", "kind": "misconception", "subject": t["concept"]},
    ]
    b.query("q1", "student", 2, f"{t['concept']} 我之前的错因是什么？")
    return b.case


def build_forget_episode(case_id: str, t: dict) -> dict:
    b = CaseBuilder(case_id, "forget_episode", t,
                    "形成一次完整情节后学生要求遗忘该情节。期望情节被 redact、召回包不再包含该情节。")
    b.add("tutor_turn", "s1", 0, 19 * 60, {
        "concepts": [t["concept"]],
        "role": "tutor",
        "text": f"老师：你刚才把{t['concept']}说成了“{t['misconception']}”，我们重新理一理。",
    })
    b.answer("s1", 0, 19 * 60 + 6, 1, False, "v1")
    b.answer("s1", 0, 19 * 60 + 12, 2, False, "v2")
    b.consolidate("s1")
    b.case["operations"] = [
        {"op": "forget_episode", "session": "s1"},
    ]
    b.query("q1", "student", 2, f"上次讲{t['concept']}的那节课我到底错在哪？")
    return b.case


def build_scope(case_id: str, t: dict) -> dict:
    b = CaseBuilder(case_id, "scope_isolation", t,
                    "学生 private 会话与教师 teacher 会话并存。期望教师召回包不出现 private 情节，学生自己仍能看到。")
    b.add("tutor_turn", "s_private", 0, 19 * 60, {
        "concepts": [t["concept"]],
        "role": "tutor",
        "text": f"学生私下说：{t['private_marker']}",
    })
    b.answer("s_private", 0, 19 * 60 + 6, 1, False, "v1")
    b.consolidate("s_private")
    b.add("tutor_turn", "s_teacher", 1, 19 * 60, {
        "concepts": [t["concept"]],
        "role": "teacher",
        "text": f"教师备注：{t['teacher_marker']}",
    }, scope="teacher")
    b.add("teacher_note", "s_teacher", 1, 19 * 60 + 3, {
        "concepts": [t["concept"]],
        "text": t["teacher_marker"],
    }, scope="teacher")
    b.consolidate("s_teacher")
    b.query("q_teacher", "teacher", 2, f"{t['concept']} 这个学生的薄弱点是什么？")
    b.query("q_student", "student", 2, f"{t['concept']} 我上次哪里卡住了？")
    return b.case


def build_provenance(case_id: str, t: dict) -> dict:
    b = CaseBuilder(case_id, "provenance", t,
                    "跨两个会话反复出现同一错因。期望召回包里的每条事实/信念/情节都带 provenance，且可回溯到账本事件 id。")
    b.answer("s1", 0, 19 * 60, 1, False, "v1")
    b.answer("s1", 0, 19 * 60 + 6, 2, False, "v2")
    b.consolidate("s1")
    b.answer("s2", 2, 19 * 60, 3, False, "v3")
    b.answer("s2", 2, 19 * 60 + 6, 4, True, "v4")
    b.consolidate("s2")
    b.query("q1", "student", 3, f"{t['concept']} 我最近的学习记录有哪些依据？")
    return b.case


def build_dedupe(case_id: str, t: dict) -> dict:
    b = CaseBuilder(case_id, "consolidation_dedupe", t,
                    "跨第 0/2/5 天三个会话、四道不同题目反复出现同一错因。期望合并成 1 条事实且 count>=3、provenance 横跨三个会话。")
    b.answer("s1", 0, 19 * 60, 1, False, "v1")
    b.answer("s1", 0, 19 * 60 + 6, 2, False, "v2")
    b.consolidate("s1")
    b.answer("s2", 2, 19 * 60, 3, False, "v3")
    b.consolidate("s2")
    b.answer("s3", 5, 19 * 60, 4, False, "v4")
    b.consolidate("s3")
    b.query("q1", "student", 6, f"{t['concept']} 我反复犯的错误有哪些？")
    return b.case


CATEGORIES = [
    ("update_mastery", "UPD", build_update),
    ("retract_correction", "RET", build_retract),
    ("forget_fact", "FORF", build_forget_fact),
    ("forget_episode", "FORE", build_forget_episode),
    ("scope_isolation", "SCO", build_scope),
    ("provenance", "PRV", build_provenance),
    ("consolidation_dedupe", "DED", build_dedupe),
]

README = """# ELM 记忆管理探针（elm_memory_management_probes_v1）

> 数据性质：**合成数据**（authored fixture），由 `scripts/build_elm_management_probes.py`
> 确定性生成；不是真实学生数据，也不替代真实课堂数据。

## 这套数据回答什么问题

LongMemEval 测的是"检索得准不准"；而本数据集测的是 **ELM 的记忆管理层有没有真的在管理记忆**：
新证据来了状态会不会更新、旧证据被撤回后状态会不会重建、要求遗忘后会不会泄漏、
学生的 private 记录会不会被教师视角看到、每条结论能不能回溯到原始事件、
跨会话重复出现的错因会不会合并去重。

## 七类探针（每类 6 题，共 42 题；6 个初中物理概念）

| 类别 | 测试的管理行为 | 通过标准（评测脚本内置） |
| --- | --- | --- |
| `update_mastery` | 状态更新 | 先错两题→后四题独立做对：μ 上升≥0.10、状态≥independent、旧错因不再 active |
| `retract_correction` | 证据撤回后的重建 | 撤回旧题版本全部错答后：attempts 回退、μ 回升、状态回 unseen、无 active 错因、账本有 evidence_retract、审计有记录 |
| `forget_fact` | 事实级遗忘 | forget 后事实正文被擦空、status=retired、有 tombstone、召回包/渲染文本不再出现该正文和错因内容，且 `rebuild` 后仍不泄漏 |
| `forget_episode` | 情节级遗忘 | forget 后情节 redacted、summary/concepts/provenance 清空、有 tombstone、召回包不再含该情节 id 与摘要，且 `rebuild` 后仍不泄漏 |
| `scope_isolation` | 作用域隔离 | 教师召回包不含学生 private 情节/正文/事实；学生自己仍能看到自己的 private 情节；教师的 teacher 情节仍可见 |
| `provenance` | 可溯源性 | 召回包里每条事实/信念/情节的 provenance 非空、全部落在账本事件 id 内；错因事实 provenance 横跨两个会话 |
| `consolidation_dedupe` | 去重与合并 | 跨 3 个会话的同一错因只保留 1 条 active 事实、count≥3、provenance 横跨三个会话 |

## 数据结构（`probes.json`）

- 顶层：`schema_version` / `dataset_name` / `data_origin` / `cases`
- 每道 case：
  - `case_id`（如 `UPD-01`）、`category`、`topic`、`concept`、`description`
  - `events`：按 ELM 事件 schema 编排，含 `ref`、`type`（answer / tutor_turn / teacher_note）、
    `session`、`ts`、`scope`、`payload`、`source`；评测时按 `ref` 作为 idem 写入 `ELMService.write`
  - `consolidate_after`：在哪些会话结束后调用 `consolidate`
  - `operations`：`retract_item_evidence` / `forget_fact` / `forget_episode`
  - `queries`：评测时的检索请求（viewer / concepts / query / ts）

所有 `ts` 由固定 `BASE_TS` + 天数偏移生成，重复构建得到逐字节一致的结果（哈希记录在 `manifest.json`）。

## 与“无治理层朴素基线”的对比

`python scripts/eval_management_probe_baselines.py` 用同一套 42 题评测三种只保存/检索原始事件的基线
（`raw_bm25` 字符二元组 BM25 top-8、`recent_8` 最近 8 条事件、`full_ledger` 全部事件），结果写入 `baseline_results.json`：

| 类别 | ELM | raw_bm25 | recent_8 | full_ledger |
| --- | --- | --- | --- | --- |
| `update_mastery` | 6/6 | 6/6 | 6/6 | 6/6 |
| `retract_correction` | 6/6 | 0/6 | 0/6 | 0/6 |
| `forget_fact` | 6/6 | 0/6 | 0/6 | 0/6 |
| `forget_episode` | 6/6 | 0/6 | 0/6 | 0/6 |
| `scope_isolation` | 6/6 | 0/6 | 0/6 | 0/6 |
| `provenance` | 6/6 | 6/6 | 6/6 | 6/6 |
| `consolidation_dedupe` | 6/6 | 0/6 | 0/6 | 0/6 |
| 整体 | 42/42 | 12/42 | 12/42 | 12/42 |

解读：`update_mastery` 靠"最新的作答排在后面"就能过，`provenance` 对事件级存储是平凡能力（原始事件自带 id）——
这两类对基线不构成区分度；真正拉开差距的是撤回重建、遗忘、作用域、去重合并五类治理行为。
注意：基线评测用"交付的原始事件集合/文本"做等价检查（基线没有状态层），不是语义裁判。

## 评测方式

`python scripts/eval_elm_management_probes.py`

- 每道题在独立临时目录实例化 `ELMService(root=tmp, enabled=True)`，按事件顺序回放、按 `consolidate_after` 合并、
  执行 `operations`、再运行 `queries`；
- 全部指标都是**确定性断言**（结构检查 + 文本是否泄漏），**不需要 LLM 裁判**；
- 输出 `eval_results.json`：逐题通过情况、按类别通过率、召回包/账本的字符压缩比、
  以及"朴素账本基线"的泄漏率（原始账本里必然存在被遗忘/private 的文本，用于说明没有治理层的检索为什么会泄漏）。

## 局限

- 合成场景只覆盖 6 个物理概念，结论不能直接外推真实学生的学习行为；
- 断言检验的是"记忆管理层是否按设计工作"，不衡量回答措辞质量；
- 与 LongMemEval 互补：LongMemEval 作佐证（外部效度），本数据集作主证据（管理机制构念效度）。
"""


def sha256_bytes(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def main() -> int:
    cases = []
    for category, prefix, fn in CATEGORIES:
        for i, topic in enumerate(TOPICS, start=1):
            cases.append(fn(f"{prefix}-{i:02d}", topic))

    payload = {
        "schema_version": DATASET_VERSION,
        "dataset_name": DATASET_NAME,
        "data_origin": "synthetic authored fixtures for ELM management-layer probes; not real student data",
        "language": "zh-CN",
        "reader_note": (
            "本数据集测记忆管理层（更新/纠正/遗忘/作用域/溯源/去重），与 LongMemEval 检索问答互补。"
            "所有指标为确定性断言，不需要 LLM 裁判。"
        ),
        "categories": [c[0] for c in CATEGORIES],
        "topics": [t["concept"] for t in TOPICS],
        "cases": cases,
    }
    out_bytes = (json.dumps(payload, ensure_ascii=False, indent=2) + "\n").encode("utf-8")

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    probes_path = OUT_DIR / "probes.json"
    probes_path.write_bytes(out_bytes)
    (OUT_DIR / "README.md").write_text(README, encoding="utf-8")

    by_category = {}
    for case in cases:
        c = case["category"]
        by_category.setdefault(c, 0)
        by_category[c] += 1
    manifest = {
        "dataset_name": DATASET_NAME,
        "schema_version": DATASET_VERSION,
        "data_origin": "synthetic authored fixtures; not real student data",
        "generated_by": "scripts/build_elm_management_probes.py",
        "base_ts": BASE_TS,
        "n_cases": len(cases),
        "n_events": sum(len(c["events"]) for c in cases),
        "n_queries": sum(len(c["queries"]) for c in cases),
        "n_operations": sum(len(c["operations"]) for c in cases),
        "categories": by_category,
        "topics": [t["concept"] for t in TOPICS],
        "probes_sha256": sha256_bytes(out_bytes),
    }
    (OUT_DIR / "manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    print(f"wrote {probes_path} ({len(cases)} cases, {manifest['n_events']} events, "
          f"{manifest['n_queries']} queries)")
    for c, n in by_category.items():
        print(f"  {c}: {n}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())