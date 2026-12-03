"""Lesson policy: cache → outline → pages → assemble → evaluate ↔ repair → publish.

Every page and repair is a separate durable tool call. Only publication mutates
the content library; its ambiguous failures require reconciliation.
"""
from __future__ import annotations

import copy

from kt.harness import Action, Finish, Tool
from kt.lesson_gen import _clean_lesson, slug_for


class LessonWorkflow:
    name = "lesson.generate"
    version = "1"

    def next(self, task: dict) -> Action | Finish:
        inputs, results = task["input"], task["results"]
        if "cache" not in results:
            return Action("cache", "lesson.cache", inputs)
        cached = results["cache"]
        if cached.get("lesson") and not inputs["force"]:
            review = cached.get("review") or {}
            return Finish({"lesson_id": cached["lesson"]["id"], "revision": cached.get("revision", 0),
                           "issues": review.get("issues", []),
                           "review_error": review.get("error", ""),
                           "status": "needs_review" if review.get("status") in
                           ("unreviewed", "needs_review") else "done", "cached": True})
        args = {k: inputs[k] for k in ("concept", "module", "level")}
        owner = task.get('owner') or ''
        if "plan" not in results:
            return Action("plan", "lesson.plan", args)
        plan = results["plan"]
        for index, page in enumerate(plan["pages"]):
            key = f"page:{index}"
            if key not in results:
                return Action(key, "lesson.page", {**args, "plan": plan, "page": page, "index": index})
        if "assemble" not in results:
            return Action("assemble", "lesson.assemble", {**args, "plan": plan,
                          "owner": owner,
                          "pages": [results[f"page:{i}"] for i in range(len(plan["pages"]))]})
        lesson = copy.deepcopy(results["assemble"])
        redos = []
        for round_index in range(inputs["max_repair"] + 1):
            key = f"check:{round_index}"
            if key not in results:
                return Action(key, "lesson.evaluate", {"lesson": lesson})
            report = results[key]
            if report.get("review_error"):
                # Transport/empty-response failures are not evidence that the lesson
                # content is wrong. Retry evaluation once before touching any block.
                retry_key = f"check-retry:{round_index}"
                if retry_key not in results:
                    return Action(retry_key, "lesson.evaluate", {"lesson": lesson})
                report = results[retry_key]
                if report.get("review_error"):
                    # Rules have already checked the lesson. Preserve and expose
                    # the generated lesson as an explicitly unreviewed draft.
                    # Never claim LLM approval when the reviewer timed out.
                    if "publish" not in results:
                        return Action("publish", "lesson.publish", {
                            "lesson": lesson, "report": report, "redos": redos})
                    return Finish(results["publish"])
            errors = [i for i in report["issues"] if i.get("severity") == "error"]
            targets = sorted({(i["page_index"], i["block_index"]) for i in errors
                              if i["page_index"] >= 0 and i["block_index"] >= 0})[:8]
            if not targets or round_index == inputs["max_repair"]:
                if any(i.get("code") == "question_quality" for i in errors):
                    raise RuntimeError("课内题审核未通过，草稿已保留；请修订题目后重新生成")
                if "publish" not in results:
                    return Action("publish", "lesson.publish", {"lesson": lesson,
                                  "report": report, "redos": redos})
                return Finish(results["publish"])
            for pi, bi in targets:
                repair_key = f"repair:{round_index}:{pi}:{bi}"
                if repair_key not in results:
                    issues = [i for i in errors if (i["page_index"], i["block_index"]) == (pi, bi)]
                    return Action(repair_key, "lesson.repair", {
                        "lesson": lesson, "page_index": pi, "block_index": bi, "issues": issues})
                output = results[repair_key]
                lesson["pages"][pi]["blocks"][bi] = output["block"]
                redos.append(output["redo"])
        raise AssertionError("Unreachable lesson state")


def register_lesson(harness, runtime) -> None:
    # Import at registration time to keep the harness independent of the domain.
    from kt.runtime import check_lesson

    def plan(context, args):
        result = runtime.generator.plan(**args)
        if not isinstance(result, dict) or not 1 <= len(result.get("pages", [])) <= 12:
            raise ValueError("Lesson outline must contain 1–12 pages")
        return result

    def page(context, args):
        context.emit(f"正在生成第 {args['index'] + 1} 页")
        return runtime.generator.draft_page(**args)

    def assemble(context, args):
        raw = {"title": args["plan"].get("title"), "summary": args["plan"].get("summary"),
               "pages": args["pages"]}
        lesson = _clean_lesson(raw, args["module"], args["concept"],
                               slug_for(args["module"], args["concept"], args["level"], owner=args.get('owner','')))
        if not lesson:
            raise ValueError("Generated lesson is invalid")
        lesson.update(level=args["level"], outline=args["plan"], owner=args.get('owner',''))
        return lesson

    def evaluate(context, args):
        if runtime.review_mode == 'off':
            context.emit('课件结构已组装，直接保存')
            return {'issues': [], 'review_error': ''}
        import time
        import json
        from kt.runtime import _compact_lesson
        lesson = args["lesson"]
        issues, review_error = check_lesson(lesson), ""
        if runtime.review_mode != "rules":
            started = time.monotonic()
            context.emit('正在审核课件文字与图形源码（不是图片识别）',
                         request_chars=len(json.dumps(_compact_lesson(lesson),ensure_ascii=False)),
                         svg_chars=sum(len(b.get('svg') or '') for p in lesson.get('pages',[]) for b in p.get('blocks',[])))
            llm_issues, review_error = runtime._llm_review(lesson)
            context.emit('课件教研审核调用结束',elapsed_seconds=round(time.monotonic()-started,1),
                         review_error=review_error)
            issues = runtime._merge_issues(issues, llm_issues)
            if review_error:
                context.emit("教研审核暂时不可用，将重试审核；暂不重写课件内容",
                             review_error=review_error)
                return {"issues": issues, "review_error": review_error}
            from kt.questions import quality
            for pi, page in enumerate(lesson.get("pages") or []):
                figures = [b for b in page.get("blocks", []) if b.get("type") in
                           ("figure", "illustration", "diagram")]
                for bi, block in enumerate(page.get("blocks") or []):
                    if block.get("type") != "question":
                        continue
                    item = {"text": block.get("stem", ""), "options": [o[1] for o in block.get("options", [])],
                            "answer": block.get("answer", ""), "explanation": block.get("explain_ok", ""),
                            "explain_bad": block.get("explain_bad", ""), "figures": figures,
                            "concepts": [lesson.get("concept", "")], "difficulty": 0.5,
                            "level": lesson.get("level", 1)}
                    try:
                        context.emit(f'正在独立核对第 {pi+1} 页第 {bi+1} 块题目答案',page_index=pi,block_index=bi)
                        client = runtime.agent._client()
                        last_error = None
                        report = None
                        for attempt in range(2):
                            try:
                                solution = quality.solve(client, item)
                                judgment = quality.judge(client, item, solution)
                                report = quality.evidence(item, solution, judgment)
                                break
                            except Exception as exc:  # noqa: BLE001
                                last_error = exc
                                if attempt == 0:
                                    context.emit("课内题审核没有得到有效响应，重试一次",
                                                 page_index=pi, block_index=bi)
                        if report is None:
                            review_error = "课内题审核模型暂时不可用：" + str(last_error)[:150]
                            context.emit("课内题审核暂时不可用，将重试整页审核；不改写题目",
                                         page_index=pi, block_index=bi, review_error=review_error)
                            return {"issues": issues, "review_error": review_error}
                        context.emit("课内题独立解答与核对完成", page_index=pi, block_index=bi, review=report)
                        reason = "；".join(report["issues"])
                    except Exception as exc:  # noqa: BLE001
                        review_error = "课内题审核模型暂时不可用：" + str(exc)[:150]
                        return {"issues": issues, "review_error": review_error}
                    if reason:
                        issues.append({"severity": "error", "code": "question_quality", "page_index": pi,
                                       "block_index": bi, "page_id": page.get("id", ""),
                                       "block_type": "question", "reason": reason,
                                       "suggestion": "修正条件、答案、解析或配图后重新独立解答审核"})
        return {"issues": issues, "review_error": review_error}

    def repair(context, args):
        lesson, pi, bi = args["lesson"], args["page_index"], args["block_index"]
        page = lesson["pages"][pi]
        block = runtime._redo_block(lesson, page, bi, page["blocks"][bi], args["issues"])
        return {"block": block, "redo": {"page_index": pi, "block_index": bi,
                "type": block.get("type"), "reason": args["issues"][0].get("reason", "")}}

    def publish(context, args):
        report = args["report"]
        rev = runtime._publish(args["lesson"], report["issues"], args["redos"], report["review_error"])
        return {"lesson_id": args["lesson"]["id"], "revision": rev, "issues": report["issues"],
                "status": "needs_review" if (report["review_error"] or any(
                    i["severity"] == "error" for i in report["issues"])) else "done",
                "review_error": report["review_error"]}

    def cache(context,args):
        cached=runtime.generator.cached(args['lesson_id']) or {}
        if context.owner and cached:
            from kt.lesson_access import owner_of
            if owner_of(cached)!=context.owner:
                return {}
        return cached

    tools = [
        Tool("lesson.cache", "Read an existing lesson", cache),
        Tool("lesson.plan", "Plan a lesson outline", plan),
        Tool("lesson.page", "Generate one page", page),
        Tool("lesson.assemble", "Validate and assemble page artifacts", assemble),
        Tool("lesson.evaluate", "Run rules, LLM review and independent question checks", evaluate, version="2"),
        Tool("lesson.repair", "Repair a block using evaluator feedback", repair),
        Tool("lesson.publish", "Publish content and retain the previous revision", publish, replay_safe=False),
    ]
    for tool in tools:
        harness.register_tool(tool)
    harness.register_workflow(LessonWorkflow())


LESSON_TOOLS = ("lesson.cache", "lesson.plan", "lesson.page", "lesson.assemble",
                "lesson.evaluate", "lesson.repair", "lesson.publish")
