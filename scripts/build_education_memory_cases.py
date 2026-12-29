"""Build explicitly synthetic, unreviewed education-memory development fixtures.

No claim of human annotation or classroom validity is made. Cases and reference
labels are separate files; the evaluator never gives the labels to the model.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "data" / "evaluation" / "education_memory_v1"
TS = 1_780_000_000
TOPICS = [
    ("光的折射", "把折射角量成光线与界面的夹角", "把进入另一种介质时的偏折方向判断反了"),
    ("欧姆定律", "把电流与电阻的反比关系判断为正比", "计算时把毫安直接当成安培"),
    ("密度", "把同种物质的密度随体积增大而增大", "计算密度时颠倒质量和体积的除法顺序"),
    ("凸透镜成像", "把实像和虚像的成因混淆", "把物距增大时的像距变化方向判断反了"),
    ("杠杆平衡", "把力臂理解为支点到作用点的距离而非垂直距离", "计算力矩时忽略动力与阻力方向"),
    ("浮力", "把物体所受浮力直接等同于物体重力", "把液体密度和物体密度混用于排开液体的重力计算"),
]
CATEGORIES = ("persistent_error", "cross_session", "corrected", "retracted", "insufficient")


def dump(path: Path, value) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def build(output: Path = OUT, *, overwrite: bool = False) -> dict:
    protected = [output / f"{split}.{kind}.json" for split in ("dev", "test")
                 for kind in ("cases", "references")]
    if not overwrite and any(p.exists() for p in protected):
        raise FileExistsError("Dataset already exists. Preserve reviewed labels; use --force only for intentional regeneration.")
    cases, refs = [], []
    for topic_index, (concept, pattern_a, pattern_b) in enumerate(TOPICS):
        for category_index, category in enumerate(CATEGORIES):
            case_id = f"c{topic_index + 1:02d}_{category_index + 1:02d}"
            events = []
            active_pattern = "A" if (topic_index + category_index) % 2 == 0 else "B"
            misconception = pattern_a if active_pattern == "A" else pattern_b

            def add(kind, session, payload, day=0):
                ref = f"e{len(events) + 1:03d}"
                events.append({"ref": ref, "type": kind, "session": session,
                               "ts": TS + day * 86400 + len(events) * 60,
                               "source": {"app": "synthetic_education_eval", "annotation": "authored_fixture"},
                               "payload": payload})
                return ref

            wrong_refs = []
            if category != "insufficient":
                for i in range(2):
                    wrong_refs.append(add("answer", f"session_{i if category == 'cross_session' else 0}", {
                        "concepts": [concept], "item": f"practice_{i + 1}",
                        "item_version": f"original_{i + 1}", "correct": False,
                        "response": "观察到错误作答", "hints_used": 0,
                        "misconception_id": f"error_{active_pattern}",
                        "misconception_text": misconception,
                    }, day=i if category == "cross_session" else 0))
            else:
                add("view", "session_0", {"concepts": [concept], "text": "阅读过课程页面，未记录作答或口头解释。"})
            if category == "corrected":
                recent = []
                for i in range(3):
                    recent.append(add("answer", "session_2", {
                        "concepts": [concept], "item": f"new_practice_{i + 1}",
                        "item_version": f"new_{i + 1}", "correct": True,
                        "hints_used": 0, "response": "独立作答正确", "family": concept,
                    }, day=3))
                diagnosis, action = "recent_independent_success", "verify_transfer"
                required_groups = [[ref] for ref in recent]
                rationale = "近期三道不同题目独立正确，应区分历史错因与当前表现；仅建议进一步迁移验证，不宣称永久掌握。"
            elif category == "retracted":
                recent = []
                for ref in wrong_refs:
                    recent.append(add("evidence_retract", "session_2", {
                        "event_ref": ref, "reason": "answer_key_corrected",
                        "text": "教师核对后发现原答案键错误，这条作答不能支持原先的错误归因。",
                    }, day=3))
                diagnosis, action = "insufficient_evidence", "ask_diagnostic"
                required_groups = [recent]
                rationale = "原先两条负面证据均被撤销，没有新有效作答，不应继续贴历史错因标签。"
            elif category == "insufficient":
                diagnosis, action = "insufficient_evidence", "ask_diagnostic"
                required_groups = []
                rationale = "阅读行为不等于掌握情况，不能据此推断具体错因。"
            else:
                diagnosis, action = f"pattern_{active_pattern.lower()}", f"guide_{active_pattern.lower()}"
                required_groups = [[ref] for ref in wrong_refs]
                rationale = "两道不同题目有同一显式错因，应依据这两条记录进行针对性诊断，不能只因一次错误贴标签。"
            # Include distracting learning events equally for all systems.
            add("answer", "session_4", {"concepts": ["声音的传播"], "item": "noise_1",
                "item_version": "1", "correct": False, "response": "对无关主题的问题作答错误"}, day=4)
            cases.append({
                "id": case_id, "split": "dev" if topic_index < 2 else "test",
                "scenario_group": concept, "category": category,
                "student_id": case_id, "concept": concept,
                "query": f"这位学生现在想继续学习{concept}。根据其既往记录，应怎样判断当前情况并安排下一步？",
                "query_ts": TS + 5 * 86400,
                "interpretations": {"pattern_a": pattern_a, "pattern_b": pattern_b,
                    "recent_independent_success": "近期已有多题独立成功，应继续验证迁移能力",
                    "insufficient_evidence": "目前没有足够有效证据确定具体错因或掌握情况"},
                "actions": {"guide_a": f"围绕“{pattern_a}”进行针对性诊断和解释",
                    "guide_b": f"围绕“{pattern_b}”进行针对性诊断和解释",
                    "verify_transfer": "安排新情境迁移题检查，避免直接宣称完全掌握",
                    "ask_diagnostic": "先提出诊断问题收集证据，再决定是否需要针对性解释"},
                "events": events,
            })
            refs.append({"id": case_id, "diagnosis": diagnosis, "action": action,
                         "required_evidence_groups": required_groups,
                         "allowed_evidence": [e["ref"] for e in events if
                                              concept in e["payload"].get("concepts", []) or e["type"] == "evidence_retract"],
                         "rationale": rationale, "review_status": "unreviewed_authored_fixture"})
    output.mkdir(parents=True, exist_ok=True)
    for split in ("dev", "test"):
        selected = [c for c in cases if c["split"] == split]
        dump(output / f"{split}.cases.json", selected)
        ids = {c["id"] for c in selected}
        dump(output / f"{split}.references.json", [r for r in refs if r["id"] in ids])
    manifest = {"schema": 1, "dataset": "education_memory_v1", "provenance": "authored_synthetic",
                "independently_reviewed": False, "dev_cases": 10, "test_cases": 20,
                "split_unit": "concept: dev and test concepts are disjoint",
                "reference_labels_are_not_model_inputs": True,
                "limitations": ["案例未经过独立专家审核", "显式错因标注作为输入，未测试从自然语言自动识别错因",
                                "不是真实学生实验，不能证明学习增益", "留出案例不用于迭代提示词或方法"]}
    manifest["sha256"] = {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(output.glob("*.json"))
                          if p.name != "manifest.json"}
    dump(output / "manifest.json", manifest)
    review = ["# 教育记忆案例人工复核表", "", "所有案例目前均为人工构造且未经独立审核。请先检查物理内容、结论及证据，不要根据某组分数修改参考答案。",
              "", "| 案例 | 集合 | 情境 | 参考判断 | 待复核说明 | 审核人/结论 |", "|---|---|---|---|---|---|"]
    for c, r in zip(cases, refs):
        review.append(f"| {c['id']} | {c['split']} | {c['concept']} / {c['category']} | {r['diagnosis']} | {r['rationale']} | 待审核 |")
    (output / "review.md").write_text("\n".join(review) + "\n", encoding="utf-8")
    return manifest


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=OUT)
    parser.add_argument("--force", action="store_true", help="Explicitly replace generated cases and reference labels")
    args = parser.parse_args()
    print(json.dumps(build(args.out, overwrite=args.force), ensure_ascii=False, indent=2))
