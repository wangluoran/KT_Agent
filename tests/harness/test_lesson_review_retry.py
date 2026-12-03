from kt.harness import Action
from kt.workflows.lesson import LessonWorkflow


def assembled_task(report, retry_report=None):
    results = {
        "cache": {},
        "plan": {"pages": [{"id": "p1"}]},
        "page:0": {"id": "p1", "blocks": []},
        "assemble": {"id": "lesson", "title": "测试课", "pages": [{"id": "p1", "blocks": []}]},
        "check:0": report,
    }
    if retry_report is not None:
        results["check-retry:0"] = retry_report
    return {"input": {"force": True, "max_repair": 0,
                      "concept": "测试", "module": "物理", "level": "初中"},
            "results": results}


def test_temporary_review_failure_retries_review_without_rewriting_lesson():
    workflow = LessonWorkflow()
    action = workflow.next(assembled_task({"issues": [], "review_error": "模型未返回内容"}))
    assert isinstance(action, Action)
    assert action.key == "check-retry:0"
    assert action.tool == "lesson.evaluate"


def test_lesson_is_published_as_unreviewed_draft_when_review_still_unavailable():
    workflow = LessonWorkflow()
    report = {"issues": [], "review_error": "模型未返回内容"}
    action = workflow.next(assembled_task(report, report))
    assert isinstance(action, Action)
    assert action.key == "publish"
    assert action.arguments["report"]["review_error"] == "模型未返回内容"


def test_unreviewed_draft_keeps_rule_issues_for_teacher_attention():
    workflow = LessonWorkflow()
    issue = {"severity": "error", "page_index": 0, "block_index": 0, "code": "rule"}
    report = {"issues": [issue], "review_error": "模型响应超时"}
    action = workflow.next(assembled_task(report, report))
    assert action.key == "publish"
    assert action.arguments["report"]["issues"] == [issue]


def test_successful_retry_uses_second_review_report():
    workflow = LessonWorkflow()
    first = {"issues": [], "review_error": "模型未返回内容"}
    retry = {"issues": [], "review_error": ""}
    action = workflow.next(assembled_task(first, retry))
    assert isinstance(action, Action)
    assert action.key == "publish"
    assert action.arguments["report"] == retry
