"""Isolated synthetic regression demonstration; no LLM or real student records."""
from pathlib import Path
import json
import tempfile
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from kt.elm.service import ELMService
from kt.elm.retrieve import render_bundle

OUT = ROOT / "reports/elm/procedure_regression_example_v2"
TS = 1780000000
C = "光的折射"


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    log = []
    with tempfile.TemporaryDirectory(prefix="fixture_", dir=OUT) as root:
        svc = ELMService(root=root, enabled=True)
        sid = "regression_fixture"

        def attempt(n, step, answer_text, correct, verified, used=(), context="unspecified"):
            action = svc.write(sid, "tutor_turn", {"concepts": [C], "role": "teacher", "text": step},
                               session=f"session{n}", ts=TS+n*100)
            result = svc.write(sid, "answer", {"concepts": [C], "item": f"fixture{n}",
                "item_version": "fixture-v1", "item_reviewed": verified,
                "assessment_source": "teacher" if verified else "guided_tutor_ai",
                "correct": correct, "response": answer_text, "hints_used": 0},
                session=f"session{n}", ts=TS+n*100+1)
            event = svc.record_teaching_attempt(sid, concept=C, trigger="学生混淆折射角与界面夹角",
                steps=[step], conditions=["只针对角度基准混淆，先确认学生当前困难"],
                failure_boundaries=["不能推广到折射方向或其他学生，也不能断言永久掌握"],
                outcome_event_id=result["id"], evidence_ids=[action["id"]],
                used_procedure_ids=used, context_key=context, session=f"session{n}", ts=TS+n*100+2)
            log.append({"phase": f"attempt_{n}", "action": action, "answer": result, "attempt": event})
            return event

        attempt(1, "重述折射角是折射光线与法线的夹角", "光线与界面成60度，所以折射角60度", False, True)
        attempt(2, "先画垂直界面的法线，再判断光线与法线的夹角", "另一道题中光线与界面成50度，折射角40度", True, True)
        integrated = svc.reflect_teaching(sid, now=TS+250)
        before = svc.bundle(sid, {"concepts": [C], "query": "学生又把光线与界面的角当成折射角，怎么提示"}, now=TS+260)
        pid = before["procedures"][0]["id"]
        assert len(before["procedures"]) == 1
        assert before["procedures"][0]["successes"] == 1
        assert before["procedures"][0]["contrasts"]
        timeline = []
        for n in (3, 4, 5):
            attempt(n, "先画垂直界面的法线，再判断光线与法线的夹角",
                    "独立变式检查仍混淆角度基准", False, True, used=[pid])
            procedure = next(p for p in svc.teaching_procedures(sid) if p["id"] == pid)
            timeline.append({"after_attempt": n, "successes": procedure["successes"],
                             "failures": procedure["failures"], "utility": procedure["utility"],
                             "status": procedure["status"]})
        after = svc.bundle(sid, {"concepts": [C], "query": "怎样提示角度定义"}, now=TS+550)
        assert not after["procedures"] and timeline[-1]["status"] == "dormant"
        # A separate AI-only result must not turn into a verified teaching method.
        attempt(6, "让学生朗读角度定义后检查", "模型认为回答正确", True, False)
        svc.reflect_teaching(sid, now=TS+650)
        candidate = next(p for p in svc.teaching_procedures(sid) if p["steps"] == ["让学生朗读角度定义后检查"])
        assert candidate["status"] == "candidate" and candidate["verified_outcomes"] == 0
        # Regression for context-specific correction: direction failures must
        # not erase the success observed on angle-definition exercises.
        sid = "context_regression_fixture"
        step = "先画垂直界面的法线，再判断光线与法线的夹角"
        attempt(1, step, "角度基准题独立正确", True, True, context="angle_definition")
        svc.reflect_teaching(sid, now=TS+150)
        context_pid = svc.teaching_procedures(sid)[0]["id"]
        for n in (2, 3, 4):
            attempt(n, step, "检查偏折方向仍错，本步骤未解决方向判断", False, True,
                    used=[context_pid], context="direction_reasoning")
        context_row = svc.teaching_procedures(sid)[0]
        known = svc.procedure_memory.retrieve(sid, "折射角定义", concept=C, now=TS+450, context_key="angle_definition")
        failed = svc.procedure_memory.retrieve(sid, "偏折方向", concept=C, now=TS+450, context_key="direction_reasoning")
        unknown = svc.procedure_memory.retrieve(sid, "透镜", concept=C, now=TS+450, context_key="unobserved")
        assert known and known[0]["successes"] == 1 and known[0]["failures"] == 0
        assert not failed and not unknown and context_row["status"] == "active"
        report = {"source": "synthetic_regression_fixture_not_classroom_evidence", "llm_calls": 0,
                  "reflection_mode": "deterministic_grouping_not_model_dreaming",
                  "integrated": integrated, "before_bundle": before,
                  "before_prompt_memory": render_bundle(before), "feedback_timeline": timeline,
                  "after_bundle": after, "ai_only_candidate": candidate, "event_log": log,
                  "context_specific_example": {"procedure": context_row, "original_context_recalled": bool(known),
                      "failed_context_recalled": bool(failed), "unknown_context_recalled": bool(unknown)},
                  "event_chain": svc.store.verify_chain("regression_fixture"),
                  "context_event_chain": svc.store.verify_chain(sid)}
        assert report["event_chain"]["ok"]
    (OUT / "trace.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), "utf-8")
    lines = ["# ELM 教学经验循环：回归样例", "",
        "这是隔离的合成回归夹具，不是真实学生或教学效果实验。结果标签由脚本提供，teacher表示构造的核验来源，并非实际教师审阅。本次未调用模型；反思使用已观察步骤的确定性聚合。", "",
        "## 1. 两种尝试及其结果", "",
        "- 尝试A：重复角度定义。构造的独立检查仍把界面夹角当折射角，标记未通过。",
        "- 尝试B：先画法线，再比较夹角。另一道构造检查回答40度，标记通过。",
        "- 这不是因果对照实验，只是为验证代码提供已知输入。", "",
        "## 2. 写入与反思", "",
        "每次先写教师步骤和answer事件，再将步骤绑定到该结果。ELM检查同一学生、先后顺序、题目审核字段及结果来源。reflect_teaching聚合方法，保留失败对照，不能编造新步骤。",
        "", "## 3. 后续召回给模型的经验部分", "", "```text"]
    lines.extend(line for line in report["before_prompt_memory"].splitlines() if "教学经验" in line or "对照尝试" in line)
    lines += ["```", "", "此时B状态为active，成功1次，效用为(1+1)/(1+0+2)=0.6667。A仍未形成成功方法，只作为失败对照。", "",
        "## 4. 实际使用后反馈", "", "后续三次明确记录采用B，且独立核验失败。仅被召回而未使用的方法不记入反馈。", "",
        "| 新增失败次数 | 累计成功 | 累计失败 | 效用 | 状态 |", "|---|---:|---:|---:|---|"]
    for i, row in enumerate(timeline, 1):
        lines.append(f"| {i} | {row['successes']} | {row['failures']} | {row['utility']} | {row['status']} |")
    lines += ["", "三次失败后B进入dormant，下一次正式经验检索不再返回B；原始尝试与证据仍在账本，不被删掉。这个阈值是工程规则，尚未实验调优。", "",
        "## 5. 防止虚假成功", "", "另构造一次模型自评正确、未审核的结果，只形成candidate，verified_outcomes=0，不作为成功方法推荐。", "",
        "## 6. 新增：失败不再跨情境误伤", "",
        "第二名隔离的合成学生：同样的画法线步骤，在angle_definition情境中一次成功，在direction_reasoning情境中三次失败。使用的步骤确实相同，但训练目标不同。",
        "", "| 查询情境 | 成功/失败 | 状态 | 是否返回 |", "|---|---|---|---|",
        "| 角度基准 | 1/0 | active，明确标注仅一次成功 | 是 |",
        "| 偏折方向 | 0/3 | dormant | 否 |",
        "| 未观察情境 | 无证据 | 不推断可迁移 | 否 |", "",
        "未指定情境时，保留分情境统计并要求核查适用性，不伪装成已经知道本次属于哪一种情境。",
        "声明采用策略时必须与该策略的实际步骤序列一致，否则拒绝把结果更新到该策略。原始回归报告保留在procedure_regression_example目录，本版另存，不覆盖旧结果。", "",
        "## 如何复现", "", "`python scripts/demo_elm_procedure_regression.py`", "",
        "完整输入事件、方法记录、召回bundle与反馈状态见同目录trace.json。原学生数据与既有实验结果均未修改。"]
    (OUT / "example.md").write_text("\n".join(lines) + "\n", "utf-8")
    print(json.dumps({"passed": True, "llm_calls": 0, "feedback_timeline": timeline,
                      "report": str(OUT / "example.md")}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
