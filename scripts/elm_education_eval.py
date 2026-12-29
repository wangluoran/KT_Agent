"""可复现的 ELM 教育任务评测。

该评测不模拟一个完整学生，也不把模型自评当作正确答案。每个任务都有一个
确定的环境验收器：记忆系统必须在后续、表述变化的任务中选择正确的教学动作。

运行：
    python scripts/elm_education_eval.py

输出：reports/elm/education_eval.json 和 education_eval.md
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import shutil
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from kt.elm.experience import ExperienceStore  # noqa: E402
from kt.elm.service import ELMService  # noqa: E402

TS = 1_700_000_000


TASKS = [
    {
        "id": "refraction_transfer",
        "concept": "光的折射",
        "query": "学生第二次遇到玻璃到空气的折射问题，应该怎样讲解？",
        "trigger": "光从空气进入水或玻璃时判断折射光线方向",
        "failure": "学生把进入介质后的光线判断为远离法线，重复犯错",
        "action": "先指出介质变化，再用向法线或离法线的规则解释并要求画法线",
        "wrong_action": "直接给出选项答案，不检查学生是否混淆法线方向",
        "answer": "toward_or_away_normal",
        "conditions": ["遇到不同介质", "需要迁移到新题目"],
    },
    {
        "id": "mastery_update",
        "concept": "牛顿第二定律",
        "query": "学生连续三次独立答对力和加速度关系，下一题应该如何安排？",
        "trigger": "学生在力和加速度关系上连续独立答对",
        "failure": "如果仍按初学者处理，会浪费练习并忽略掌握状态变化",
        "action": "降低重复讲解，安排包含质量变化的迁移题并继续验证",
        "wrong_action": "重复定义和同一难度的基础题",
        "answer": "transfer_task",
        "conditions": ["连续独立正确", "新题改变质量或情境"],
    },
    {
        "id": "rule_revision",
        "concept": "串联电路",
        "query": "教师修正了上一节关于电流大小规律的说明，今天遇到相同概念应如何回答？",
        "trigger": "课程规则被教师更正后再次出现相同问题",
        "failure": "继续引用过时规则会让学生形成错误概念",
        "action": "优先采用带教师修订证据的新规则，并说明原说明已修正",
        "wrong_action": "照搬旧摘要，不检查规则版本",
        "answer": "use_revised_rule",
        "conditions": ["规则有新版本", "需要核对证据和时间"],
    },
]

# Memory construction uses earlier, differently worded interactions. Evaluation
# scenarios below are never written into the stores as successful tutoring actions.
TRAINING_TASKS = [
    {
        "id": "train_refraction",
        "concept": "光的折射",
        "trigger": "水中筷子看起来弯折时，分析光线从水到空气的传播",
        "failure": "学生把折射光线相对法线的偏折方向判断反了",
        "action": "先画界面法线，再结合介质判断折射角变化并让学生复述",
        "conditions": ["光线跨越介质界面", "需要判断折射方向"],
    },
    {
        "id": "train_mastery",
        "concept": "牛顿第二定律",
        "trigger": "学生在不同题目中多次无提示正确应用力和加速度关系",
        "failure": "继续重复最基础的公式代入练习",
        "action": "改用质量变化的新情境检查能否迁移应用",
        "conditions": ["不同题目独立答对", "需要验证迁移"],
    },
    {
        "id": "train_rule_revision",
        "concept": "串联电路",
        "trigger": "教师发现电流规律讲义有误并发布了订正版",
        "failure": "学生仍依据旧讲义解释串联电路电流",
        "action": "核对讲义版本，按教师订正版重新解释并标记旧结论已废止",
        "conditions": ["教师发布订正版", "旧结论已废止"],
    },
]


def _contains(text: str, words: list[str]) -> bool:
    text = str(text or "")
    return all(w in text for w in words)


def _choice_from_output(text: str) -> str:
    try:
        return str(json.loads(text).get("choice", "")).strip().upper()
    except (json.JSONDecodeError, AttributeError):
        match = re.search(r"\{[^{}]*\"choice\"\s*:\s*\"([AB])\"[^{}]*\}", text, re.I)
        if match:
            return match.group(1).upper()
        return text.strip().upper() if text.strip().upper() in ("A", "B") else ""


class Provider:
    def __init__(self, name: str, root: Path):
        self.name, self.root = name, root
        self.history: list[str] = []
        self.summary = ""
        self.exp = ExperienceStore(root)
        self.elm = ELMService(root=root, enabled=True)

    def train(self, task: dict, index: int) -> None:
        self.history.extend([
            f"失败：{task['failure']}。情境：{task['trigger']}。",
            f"纠正动作：{task['action']}。结果：已通过客观题目验收。",
        ])
        # ReMe 风格经验：把一次成功纠正和之前失败放在同一条有条件经验中。
        if self.name in ("reme", "elm_reme"):
            self.exp.learn(
                "student_edu", trigger=task["trigger"], action=task["action"],
                outcome="纠正后通过迁移任务", conditions=task["conditions"],
                success=True, evidence=[f"train:{task['id']}"], ts=TS + index * 100,
                source="reme_style",
            )
        if self.name in ("elm", "elm_reme"):
            # 两个不同题目版本的显式错误证据，触发 ELM 的证据锚定规则。
            for j, item in enumerate(("item_a", "item_b")):
                self.elm.write("student_edu", "answer", {
                    "concepts": [task["concept"]], "correct": False, "item": item,
                    "item_version": f"v{index}_{j}", "response": "B",
                    "misconception_id": f"edu.{task['id']}",
                    "misconception_text": task["failure"],
                }, session=f"train_{task['id']}", ts=TS + index * 100 + j)
            self.elm.consolidate("student_edu", now=TS + index * 100 + 10)

    def update(self, task: dict, index: int) -> None:
        """加入测试前的状态变更，检验记忆能否更新而非只会累积。"""
        if task["id"] == "mastery_update":
            self.history.append("最近三道不同题目均无提示答对，概念状态需要重新评估。")
        if task["id"] == "mastery_update" and self.name in ("elm", "elm_reme"):
            for j in range(3):
                self.elm.write("student_edu", "answer", {
                    "concepts": [task["concept"]], "correct": True,
                    "item": f"mastered_{j}", "item_version": f"m{j}",
                    "hints_used": 0,
                }, session="mastery_update", ts=TS + 500 + j)
            self.elm.consolidate("student_edu", now=TS + 510)
        if task["id"] == "rule_revision":
            self.history.append("教师修订：原说明已废止，必须使用新版本证据。")
            if self.name in ("reme", "elm_reme"):
                self.exp.learn(
                    "student_edu", trigger=task["trigger"], action=task["action"],
                    outcome="教师修订后通过版本核验", conditions=task["conditions"],
                    success=True, evidence=["teacher:revision:1"], ts=TS + 900,
                    source="teacher_revision",
                )
            if self.name in ("elm", "elm_reme"):
                self.elm.write("student_edu", "teacher_note", {
                    "concept": task["concept"], "concepts": [task["concept"]],
                    "text": "教师修订：原说明已废止，使用新版本证据。",
                }, session="rule_revision", ts=TS + 900, source={"actor": "teacher"})
                self.elm.consolidate("student_edu", now=TS + 910)

    def context(self, task: dict) -> str:
        if self.name == "none":
            return ""
        if self.name == "raw_history":
            return " ".join(self.history)
        if self.name == "summary":
            return self.summary
        parts: list[str] = []
        if self.name in ("reme", "elm_reme"):
            parts.extend(
                f"经验：{x['trigger']}；建议：{x['action']}；结果：{x['outcome']}"
                for x in self.exp.retrieve("student_edu", task["query"], k=3, now=TS + 2000)
            )
        if self.name in ("elm", "elm_reme"):
            bundle = self.elm.bundle("student_edu", {"concepts": [task["concept"]]},
                                     consumer="tutor", now=TS + 2000)
            parts.extend(x.get("text", "") for x in bundle.get("facts", []))
            parts.extend(x.get("text", "") for x in bundle.get("beliefs", []))
        return " ".join(parts)

    def observe(self, context: str) -> None:
        if self.name == "summary":
            # 刻意模拟滚动摘要容易丢掉早期证据的条件：只保留最后一条结果。
            self.summary = (self.summary + " " + context).strip()[-110:]

    def decide(self, task: dict) -> tuple[str, bool]:
        ctx = self.context(task)
        if task["id"] == "refraction_transfer":
            action = "toward_or_away_normal" if _contains(ctx, ["折射", "法线"]) else "generic"
        elif task["id"] == "mastery_update":
            action = "transfer_task" if _contains(ctx, ["连续", "独立"]) or "掌握" in ctx else "basic_task"
        else:
            action = "use_revised_rule" if "修订" in ctx or "新版本" in ctx else "use_old_rule"
        if task["id"] == "mastery_update" and not (
                _contains(ctx, ["\u8fde\u7eed", "\u72ec\u7acb"]) or "independent" in ctx):
            action = "basic_task"
        return action, action == task["answer"]

    def decide_with_llm(self, task: dict, client, seed: int = 7,
                        max_completion_tokens: int | None = None) -> tuple[str, bool, str]:
        """Ask the configured app model to choose an action; score by fixed task labels."""
        good, bad = task["action"], task["wrong_action"]
        label_key = f"{seed}:{task['id']}"
        good_first = int(hashlib.sha1(label_key.encode("utf-8")).hexdigest()[:2], 16) % 2 == 0
        options = [("A", good), ("B", bad)] if good_first else [("A", bad), ("B", good)]
        context = self.context(task) or "（没有可用的历史记忆）"
        answer = client.chat([
            {"role": "system", "content": (
                "你是物理学习辅导助手。根据当前问题和给出的历史证据，选择更合适的教学动作。"
                "不要声称记得证据以外的学生事实。只输出 JSON：{\"choice\":\"A\"} 或 {\"choice\":\"B\"}。"
            )},
            {"role": "user", "content": (
                f"当前问题：{task['query']}\n相关概念：{task['concept']}\n可用记忆：{context}\n"
                f"候选动作：\nA. {options[0][1]}\nB. {options[1][1]}\n只输出所选字母。"
            )},
        ], temperature=0, max_tokens=max_completion_tokens, timeout=300)
        choice = _choice_from_output(answer)
        chosen = next((action for label, action in options if label == choice), "invalid")
        return chosen, chosen == good, answer[:300]


def run(out: Path, seed: int = 7, live_llm: bool = False,
        model: str | None = None, base_url: str | None = None,
        max_completion_tokens: int | None = None) -> dict:
    providers = {}
    client = None
    model_name = "rule_policy_smoke"
    if live_llm:
        from kt.core.config import ConfigStore, LLMClient
        config = ConfigStore()
        if model:
            config.data.model = model
        if base_url:
            config.data.base_url = base_url
        if not config.configured():
            raise RuntimeError("模型未配置。请先在 KT-Agent 的模型设置中配置可用的对话模型。")
        client = LLMClient(config.data)
        model_name = str(config.data.model)
    out.parent.mkdir(parents=True, exist_ok=True)
    temp = Path(tempfile.mkdtemp(prefix="elm_education_", dir=str(out.parent)))
    try:
        for name in ("none", "raw_history", "summary", "reme", "elm", "elm_reme"):
            root = temp / name
            root.mkdir(parents=True, exist_ok=True)
            p = Provider(name, root)
            for i, task in enumerate(TRAINING_TASKS):
                p.train(task, i)
                p.observe(task["action"] + "。结果：通过。")
            for i, task in enumerate(TASKS):
                p.update(task, i)
            rows = []
            for task in TASKS:
                if client is None:
                    action, ok = p.decide(task)
                    raw_output = ""
                else:
                    action, ok, raw_output = p.decide_with_llm(
                        task, client, seed=seed,
                        max_completion_tokens=max_completion_tokens)
                category = {"refraction_transfer": "transfer",
                            "mastery_update": "state_update",
                            "rule_revision": "rule_update"}[task["id"]]
                rows.append({"task": task["id"], "expected": task["answer"],
                             "category": category, "action": action, "success": ok,
                             "context_chars": len(p.context(task)), "model_output": raw_output})
            providers[name] = rows
    finally:
        shutil.rmtree(temp, ignore_errors=True)

    metrics = {}
    for name, rows in providers.items():
        metrics[name] = {
            "tasks": len(rows),
            "task_success_rate": round(sum(x["success"] for x in rows) / max(1, len(rows)), 4),
            "wrong_action_rate": round(sum(not x["success"] for x in rows) / max(1, len(rows)), 4),
            "mean_context_chars": round(sum(x["context_chars"] for x in rows) / max(1, len(rows)), 1),
            "success_by_category": {
                category: round(sum(x["success"] for x in rows if x["category"] == category) /
                                max(1, sum(x["category"] == category for x in rows)), 4)
                for category in ("transfer", "state_update", "rule_update")
            },
            "rows": rows,
        }
    metric_values = {m["task_success_rate"] for m in metrics.values()}
    if live_llm:
        note = "这是三项受控教育任务的小规模模型试跑，不等同于真实学生学习效果；当前题目过少，不能据此判断记忆增益。"
    else:
        note = "rule_policy_smoke 只验证记忆读写与评分数据流，不是模型性能结果，也不等同于真实学生学习效果。"
    payload = {"protocol": {
        "seed": seed, "task_count": len(TASKS),
        "mode": "live_llm" if live_llm else "rule_policy_smoke",
        "model": model_name,
        "training_task_count": len(TRAINING_TASKS),
        "training_task_ids": [x["id"] for x in TRAINING_TASKS],
        "test_task_ids": [x["id"] for x in TASKS],
        "max_completion_tokens": max_completion_tokens,
        "discriminative_across_arms": len(metric_values) > 1,
        "note": note,
        "providers": list(metrics),
    }, "metrics": metrics}
    out.mkdir(parents=True, exist_ok=True)
    (out / "education_eval.json").write_text(json.dumps(payload, ensure_ascii=False, indent=2), "utf-8")
    lines = ["# ELM 受控教育任务评测", "", payload["protocol"]["note"], "",
             "| 配置 | 迁移任务 | 状态更新 | 规则修订 | 总成功率 | 错误动作率 | 平均记忆字符数 |",
             "|---|---:|---:|---:|---:|---:|---:|"]
    for name, m in metrics.items():
        c = m["success_by_category"]
        lines.append(f"| {name} | {c['transfer']:.4f} | {c['state_update']:.4f} | "
                     f"{c['rule_update']:.4f} | {m['task_success_rate']:.4f} | "
                     f"{m['wrong_action_rate']:.4f} | {m['mean_context_chars']:.1f} |")
    lines += ["", "任务验收依据：迁移题动作、掌握状态更新动作、教师修订后的版本选择。"]
    (out / "education_eval.md").write_text("\n".join(lines) + "\n", "utf-8")
    return payload


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=str(ROOT / "reports" / "elm"))
    ap.add_argument("--seed", type=int, default=7)
    ap.add_argument("--live-llm", action="store_true", help="用 KT-Agent 当前配置的同一个 LLM 生成各组动作")
    ap.add_argument("--model", help="本次实验模型名，不修改项目持久配置")
    ap.add_argument("--base-url", help="本次实验 OpenAI-compatible endpoint，不修改项目持久配置")
    ap.add_argument("--max-completion-tokens", type=int, help="可选：显式设置单次生成上限；默认使用服务端行为")
    args = ap.parse_args()
    payload = run(Path(args.out), seed=args.seed, live_llm=args.live_llm,
                  model=args.model, base_url=args.base_url,
                  max_completion_tokens=args.max_completion_tokens)
    for name, row in payload["metrics"].items():
        print(name, row["task_success_rate"])


if __name__ == "__main__":
    main()
