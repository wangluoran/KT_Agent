"""Question generation/review with independent solve, critique and bounded repair."""
from __future__ import annotations

import copy

from kt.harness import Action, Finish, Tool
from kt.questions import quality
from kt.questions.validate import validate_item
from kt.questions.model import norm_text
from kt.questions.dedupe import similarity


QUESTION_TOOLS = ("questions.generate", "questions.check", "questions.solve",
                  "questions.judge", "questions.repair")


class QuestionWorkflow:
    name, version = "questions.generate", "1"

    def next(self, task):
        results, inputs = task["results"], task["input"]
        if "draft" not in results:
            return Action("draft", "questions.generate", inputs)
        items = []
        for index, raw in enumerate(results["draft"]["items"]):
            item = copy.deepcopy(raw)
            for revision in range(2):
                prefix = f"q:{index}:r:{revision}"
                check_key = prefix + ":check"
                if check_key not in results:
                    return Action(check_key, "questions.check", {"item": item, "accepted": items})
                check = results[check_key]
                if check["ok"]:
                    solve_key, judge_key = prefix + ":solve", prefix + ":judge"
                    if solve_key not in results:
                        return Action(solve_key, "questions.solve", {"item": item}, continue_on_error=True)
                    solution = results[solve_key]
                    if solution.get("ok") is False:
                        item["quality_review"] = {"accepted": False, "issues": [solution["error"]]}
                        break
                    if judge_key not in results:
                        return Action(judge_key, "questions.judge", {"item": item, "solution": solution},
                                      continue_on_error=True)
                    report = results[judge_key]
                    item["quality_review"] = report
                    if report.get("accepted"):
                        item["status"] = "verified"
                        break
                    feedback = report.get("issues") or [report.get("error", "审核失败")]
                    if report.get("ok") is False:
                        break
                else:
                    feedback = check["issues"]
                    item["quality_review"] = {"accepted": False, "issues": feedback}
                if revision == 1:
                    break
                repair_key = prefix + ":repair"
                if repair_key not in results:
                    return Action(repair_key, "questions.repair", {"item": item, "issues": feedback},
                                  continue_on_error=True)
                repair = results[repair_key]
                if repair.get("ok") is False:
                    item["quality_review"] = {"accepted": False, "issues": [repair["error"]]}
                    break
                item = copy.deepcopy(repair)
            if not quality.approved(item):
                item["status"] = "candidate"
            items.append(item)
        return Finish({"items": items, "accepted": sum(quality.approved(q) for q in items)})


def register_questions(harness, generator):
    def generate(ctx, args):
        target = args["target"]
        items = generator._generate_raw(target["concept"], target.get("module", ""),
                                        target.get("level", 1), args["count"],
                                        timeout=args.get("timeout", 60), target=target)
        for item in items:
            item.update(target=target, status="candidate")
            if target.get("concept2"):
                item["concepts"] = [target["concept"], target["concept2"]]
        return {"items": items}

    def check(ctx, args):
        item = args["item"]
        issues = list(validate_item(item)["issues"])
        if not str(item.get("explanation") or item.get("explain_ok") or "").strip():
            issues.append("explanation_missing")
        text = item.get("text", "")
        if any(word in text for word in ("上图", "下图", "如图", "图中")) and not item.get("figures"):
            issues.append("referenced_figure_missing")
        bank = getattr(generator.agent, "bank", None)
        existing = (bank.list() if bank and hasattr(bank, "list") else []) + args["accepted"]
        existing += ctx.harness.store.get(ctx.run_id)["input"].get("existing", [])
        if any(norm_text(text) == norm_text(q.get("text", "")) or
               (similarity(text, q.get("text", "")) >= 0.94 and item.get("options") == q.get("options"))
               for q in existing):
            issues.append("duplicate_question")
        return {"ok": not issues, "issues": issues}

    def solve(ctx, args):
        return quality.solve(generator.agent._client(), args["item"])

    def judge(ctx, args):
        judgment = quality.judge(generator.agent._client(), args["item"], args["solution"])
        report = quality.evidence(args["item"], args["solution"], judgment)
        report.update(run_id=ctx.run_id, model=getattr(getattr(generator.agent, "store", None), "data", None).model
                      if getattr(getattr(generator.agent, "store", None), "data", None) else "configured")
        return report

    for tool in (Tool("questions.generate", "Generate unpublished candidates", generate),
                 Tool("questions.check", "Validate structure, references and duplicates", check),
                 Tool("questions.solve", "Solve without the proposed answer", solve),
                 Tool("questions.judge", "Check physics, uniqueness, explanation, figures and goal", judge),
                 Tool("questions.repair", "Revise a rejected candidate", lambda c, a: generator.repair(a["item"], a["issues"]))):
        harness.register_tool(tool)
    harness.register_workflow(QuestionWorkflow())
