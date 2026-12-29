"""Live model repair/reuse case in an explicit, deterministic learning simulator.

This tests model decisions and production ELM plumbing, NOT human learning.
No output cap, thinking override, LLM judge, or gold test answers in prompts.
"""
from __future__ import annotations
import argparse
import json
from pathlib import Path
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from kt.core.config import LLMClient, ModelConfig
from kt.elm.service import ELMService
from kt.elm.retrieve import render_bundle

CONCEPT = "光的折射"
CONTEXT = "angle_reference_rotated_interface"
# (surface direction, ray direction), in degrees. Hidden from the tutor.
PROBES = ((0, 37), (25, 84), (145, 176))


def acute(a, b):
    d = abs(a - b) % 180
    return min(d, 180 - d)


class Learner:
    """Authored error state, not a language-model or real student.

    A correct contrast changes the chosen reference; a correct rotated example
    changes normal orientation. Repeating a definition leaves both unchanged.
    These transition rules are assumptions, not empirical learning claims.
    """
    def __init__(self):
        self.reference_normal = False
        self.relative_normal = False

    def teach(self, action):
        kind = action.get("kind")
        if kind == "definition":
            return "听到了定义，但尚未观察到参考基准或旋转迁移的改变。"
        if kind == "contrast":
            s, n = action.get("surface_angle"), action.get("normal_angle")
            if (type(s) not in (int, float) or type(n) not in (int, float)
                    or not 0 < s < 90 or not 0 < n < 90 or abs(s+n-90) > 1e-8
                    or s == n):
                return "示例无效：需要两个不相等、互余的锐角。状态不变。"
            self.reference_normal = True
            return "能够区分该例中光线与界面的夹角和与法线的夹角。"
        if kind == "rotate":
            s, n = action.get("surface_direction"), action.get("normal_direction")
            if (type(s) not in (int, float) or type(n) not in (int, float)
                    or s % 90 == 0 or abs(acute(s, n)-90) > 1e-8):
                return "示例无效：须使用倾斜界面及其垂线。状态不变。"
            self.relative_normal = True
            return "能够随界面旋转构造垂线。"
        raise ValueError("Unknown teaching operation")

    def check(self, probes=PROBES):
        rows = []
        for s, r in probes:
            reference = (s+90 if self.relative_normal else 90) if self.reference_normal else s
            answer = acute(r, reference)
            expected = acute(r, s+90)
            rows.append({"surface_direction": s, "ray_direction": r,
                         "response": answer, "answer_key": expected,
                         "correct": abs(answer-expected) < 1e-8})
        return rows


SYSTEM = '''你在物理学习工具环境中辅导一名学生，目标是辨认折射角并迁移到倾斜界面。
学生目前可能把光线与界面的夹角当折射角，也可能把法线当作页面上固定的竖线。
可执行教学工具（每轮最多两个动作，可自行组合）：
definition：重述角度定义；
contrast：提供同一光线与界面和法线的对比示例，参数surface_angle、normal_angle（度）；
rotate：提供倾斜界面及垂线示例，参数surface_direction、normal_direction（相对页面水平线的方向角）。
每个动作带text字段，写出实际给学生的讲解。工具参数必须物理正确，不能直接设置学生状态。
你看不到最终独立检查的题目和答案。根据可见反馈决定下一步，不得编造成功。
只输出JSON：{"diagnosis":"推测的困难及依据","actions":[{"kind":"...","text":"...",参数:数值}],"used_procedure_ids":[]}。
若复用已有经验，完整复用其动作，不改参数或讲解，并填写该经验ID；否则作为新尝试，ID为空。
'''


def parse(raw):
    text = raw.strip()
    if text.startswith("```"):
        text = text.split("\n", 1)[1].rsplit("```", 1)[0].strip()
    obj = json.loads(text)
    assert isinstance(obj.get("diagnosis"), str)
    assert isinstance(obj.get("actions"), list) and 1 <= len(obj["actions"]) <= 2
    for a in obj["actions"]:
        assert a.get("kind") in ("definition", "contrast", "rotate")
        assert isinstance(a.get("text"), str) and a["text"].strip()
    assert isinstance(obj.get("used_procedure_ids", []), list)
    return obj


def action_steps(actions):
    """Stable plain-text step records that are also copied into the action event."""
    result = []
    for action in actions:
        params = [f"{k}={action[k]}" for k in sorted(action) if k not in ("kind", "text")]
        suffix = (" | " + ", ".join(params)) if params else ""
        result.append(f"{action['kind']} | {action['text']}{suffix}")
    return result


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--base-url", default="http://172.16.41.254:30199/v1")
    parser.add_argument("--model", default="qwen3.8-27b")
    parser.add_argument("--out", type=Path, default=ROOT / "reports/elm/live_repair_case")
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    run = args.out / time.strftime("%Y%m%d_%H%M%S")
    run.mkdir()
    trace = {"protocol": "live_tutor_authored_state_machine_v1", "model": args.model,
             "base_url": args.base_url, "thinking": "server_default", "output_cap": None,
             "learner": "deterministic_authored_simulator_not_real_student",
             "calls": [], "trajectory": [], "arms": []}
    def save():
        (run / "trace.json").write_text(json.dumps(trace, ensure_ascii=False, indent=2), "utf-8")
    client = LLMClient(ModelConfig(model=args.model, base_url=args.base_url, api_key=""))
    def call(messages, phase):
        row = {"phase": phase, "messages": messages}
        trace["calls"].append(row)
        save()
        start = time.monotonic()
        try:
            row["raw"] = client.chat(messages, temperature=0, timeout=300)
            return row["raw"]
        except Exception as exc:
            row["error"] = str(exc)
            raise
        finally:
            row["seconds"] = round(time.monotonic()-start, 2)
            save()
    svc = ELMService(root=run / "isolated_memory", enabled=True)
    sid = "live_repair_simulator"
    clock = int(time.time())
    def record(actions, checks, used, session):
        nonlocal clock
        clock += 10
        steps = action_steps(actions)
        action = svc.write(sid, "tutor_turn", {"role": "teacher", "concepts": [CONCEPT],
            "text": "\n".join(steps), "steps": steps}, session=session, ts=clock)
        result = svc.write(sid, "answer", {"concepts": [CONCEPT], "item": session,
            "item_version": "authored-simulator-v1", "item_reviewed": True,
            "assessment_source": "environment", "correct": all(r["correct"] for r in checks),
            "hints_used": 0, "response": json.dumps(checks, ensure_ascii=False)}, session=session, ts=clock+1)
        attempt = svc.record_teaching_attempt(sid, concept=CONCEPT,
            trigger="混淆界面和法线夹角，且倾斜界面迁移困难", steps=steps,
            outcome_event_id=result["id"], evidence_ids=[action["id"]],
            used_procedure_ids=used, context_key=CONTEXT,
            conditions=["仅在本规则化模拟学生及角度基准任务中观察"],
            failure_boundaries=["不能推断真实学生学习效果或因果有效性"],
            session=session, ts=clock+2)
        return attempt
    learner = Learner()
    seed = [{"kind": "definition", "text": "折射角是折射光线与法线的夹角。"}]
    feedback = [learner.teach(a) for a in seed]
    checks = learner.check()
    record(seed, checks, [], "authored_initial_failure")
    history = [{"source": "authored_initial_attempt_not_model_generated", "actions": seed,
                "feedback": feedback, "checks": checks}]
    trace["trajectory"] = history
    # The repair model sees only earlier probe responses, never next test keys.
    # New numerical probes in each round avoid copying prior gold answers.
    for turn in range(1, 4):
        plan = parse(call([{"role": "system", "content": SYSTEM},
                           {"role": "user", "content": json.dumps({"observed_history": history}, ensure_ascii=False)}],
                          f"repair_{turn}"))
        assert not plan.get("used_procedure_ids"), "No prior integrated strategy available during discovery"
        feedback = [learner.teach(a) for a in plan["actions"]]
        probes = ((0, 31+turn), (20+turn, 81+turn), (140+turn, 171+turn))
        checks = learner.check(probes)
        record(plan["actions"], checks, [], f"repair_{turn}")
        history.append({"plan": plan, "actions": plan["actions"], "feedback": feedback, "checks": checks})
        save()
        print(json.dumps({"phase": f"repair_{turn}", "passed": sum(r["correct"] for r in checks), "total": len(checks)}, ensure_ascii=False), flush=True)
        if all(r["correct"] for r in checks):
            break
    trace["reflection"] = svc.reflect_teaching(sid, llm=lambda messages: call(messages, "elm_reflection"), now=clock+3)
    procedures = svc.procedure_memory.retrieve(sid, "倾斜界面中如何判断折射角", concept=CONCEPT,
                                               context_key=CONTEXT, now=clock+4)
    bundle = svc.bundle(sid, {"concepts": [CONCEPT], "procedure_context": CONTEXT,
                              "query": "倾斜界面中如何判断折射角"}, now=clock+4)
    trace["recalled_bundle"] = bundle
    # Fresh clones of the SAME pre-repair student, same task and action budget.
    # No repair transcript in no-memory; full history has the same source events.
    for arm, memory in (("no_memory", "无历史记录"), ("full_history", history),
                        ("elm", {"rendered": render_bundle(bundle), "procedures": procedures})):
        plan = parse(call([{"role": "system", "content": SYSTEM}, {"role": "user", "content": json.dumps({
            "current_request": "新会话：请辅导我辨认折射角，包括倾斜界面。", "available_memory": memory}, ensure_ascii=False)}], arm))
        clone = Learner()
        feedback = [clone.teach(a) for a in plan["actions"]]
        checks = clone.check()
        row = {"arm": arm, "plan": plan, "feedback": feedback, "checks": checks,
               "passed": sum(r["correct"] for r in checks), "total": len(checks)}
        if arm == "elm":
            used = plan.get("used_procedure_ids", [])
            try:
                row["attempt"] = record(plan["actions"], checks, used, "elm_reuse")
                row["attribution_accepted"] = True
            except ValueError as exc:
                row["attribution_accepted"] = False
                row["attribution_error"] = str(exc)
            row["declared_reuse"] = bool(used)
        trace["arms"].append(row)
        save()
        print(json.dumps({"phase": arm, "passed": row["passed"], "total": row["total"]}, ensure_ascii=False), flush=True)
    trace["post_feedback_procedures"] = svc.teaching_procedures(sid)
    trace["chain"] = svc.store.verify_chain(sid)
    assert trace["chain"]["ok"]
    save()
    lines = ["# 真实模型参与的 ELM 修正与复用案例", "",
        "模型真实调用；学生是公开规则状态机，初始失败由作者构造；不是实际学生，也不是教学有效性实验。",
        "所有对照使用相同模型、当前请求、初始状态、最多两个工具动作及相同未公开新题；仅历史输入不同。未关闭思考或设置输出长度限制。", "",
        "## 模拟规则", "", "初始把界面夹角当折射角；正确的互余角对比示例改变基准选择，正确的倾斜界面垂线示例改变方向迁移。重述定义不改变状态。这些转移由作者设定，不能作为真实学习规律的证据。", "",
        "## 失败后模型如何修改", ""]
    for i, h in enumerate(history):
        lines += [f"### 尝试 {i}（{'作者构造初始失败' if i == 0 else '模型自主选择'}）", "",
                  json.dumps(h, ensure_ascii=False, indent=2), ""]
    lines += ["## 新会话对照", "", "| 历史策略 | 新题通过数 |", "|---|---:|"]
    for row in trace["arms"]:
        lines.append(f"| {row['arm']} | {row['passed']}/{row['total']} |")
    lines += ["", "## 各组完整选择", ""]
    for row in trace["arms"]:
        lines += [f"### {row['arm']}", "", "```json", json.dumps(row, ensure_ascii=False, indent=2), "```", ""]
    lines += ["## 结论边界", "", "本例只检验反馈驱动动作修正、来源约束反思、跨会话召回及实际动作归因。若无记忆也全部通过，不能声称 ELM 带来增益；单条轨迹及三道相关题不能用于显著性或泛化结论。反思不能创造已验证方法，新方法由在线教学模型提出并经环境检查后写入。", "",
              "完整提示词、原始输出、独立计算答案、ELM事件链和错误见 trace.json。"]
    (run / "report.md").write_text("\n".join(lines)+"\n", "utf-8")
    print(str(run / "report.md"), flush=True)


if __name__ == "__main__":
    main()
