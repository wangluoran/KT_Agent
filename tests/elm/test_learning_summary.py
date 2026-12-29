from kt.elm.extraction import build_event_kwargs, classify_note
from kt.elm.learning_summary import build_learning_overview, format_belief_line


def test_note_extraction_distinguishes_failure_assisted_and_independent():
    wrong = "巡视到小梁的座位时，老师看到他正在做「速度」练习。小梁用铅笔指着题目说：“平均速度取各段速度平均值。”老师让他圈出条件。"
    info = classify_note(wrong, "速度")
    assert info["event_type"] == "answer" and info["correct"] is False
    assert info["misconception_text"] == "平均速度取各段速度平均值"

    assisted = "老师给小梁一张分步提示卡。小梁顺着提示读完题后说：“应该是平均速度等于总路程除以总时间。”老师追问刚才为什么会想到“平均速度取各段速度平均值”。"
    info = classify_note(assisted, "速度")
    assert info["event_type"] == "answer" and info["correct"] is True
    assert info["hints_used"] == 1

    independent = "课堂抽查时，老师点名小梁回答「速度」第3题。小梁说：“平均速度等于总路程除以总时间。”"
    info = classify_note(independent, "速度")
    assert info["correct"] is True and info["hints_used"] == 0


def test_extraction_keeps_distractor_and_summary_neutral():
    spec = build_event_kwargs("同班小郑在「速度」练习中回答：“平均速度取各段速度平均值。”",
                              "速度", "小郑", doc_id="d1", kind="record", target_student="小梁")
    assert spec["type"] == "teacher_note"
    assert spec["payload"]["extraction_reason"] == "other_student_note"
    spec = build_event_kwargs("课堂纪要：小梁今天表现很好。", "课堂纪要", "小梁",
                              doc_id="s1", kind="summary", target_student="小梁")
    assert spec["type"] == "teacher_note"
    assert spec["payload"]["extraction_reason"] == "session_summary_not_attempt"


def test_overview_surfaces_conflict_and_early_failure_without_gold():
    events = []
    for session, correct, hints in [(1, False, 0), (2, True, 1), (3, True, 0), (4, True, 0)]:
        events.append({"id": f"e{session}", "type": "answer", "session": f"s{session:02d}",
                       "ts": 1000 + session, "scope": "class", "seq": session,
                       "payload": {"concept": "速度", "correct": correct, "hints_used": hints,
                                   "misconception_text": "平均速度取各段速度平均值" if not correct else ""}})
    events.append({"id": "e5", "type": "answer", "session": "s05", "ts": 1005, "scope": "class",
                   "seq": 5, "payload": {"concept": "浮力", "correct": False, "hints_used": 0,
                                         "misconception_text": "漂浮物体浮力小于重力"}})
    beliefs = {
        "concept::速度": {"kind": "concept", "subject": "速度", "status": "independent", "mu": 0.9,
                          "attempts": 4, "success": 2.5, "failure": 0.8, "independent": 3,
                          "consecutive_fail": 0, "consecutive_correct": 3, "consecutive_independent": 2,
                          "misconceptions": {"m": {"text": "平均速度取各段速度平均值", "count": 1,
                                                   "last_seen": 1001}},
                          "provenance": ["e3", "e4"], "updated": 1004},
        "concept::浮力": {"kind": "concept", "subject": "浮力", "status": "attempted", "mu": 0.2,
                          "attempts": 1, "success": 0.0, "failure": 0.8, "independent": 0,
                          "consecutive_fail": 1, "consecutive_correct": 0, "consecutive_independent": 0,
                          "misconceptions": {"b": {"text": "漂浮物体浮力小于重力", "count": 1,
                                                   "last_seen": 1005}},
                          "provenance": ["e5"], "updated": 1005},
    }
    weak = build_learning_overview(beliefs.values(), events, "现在最需要优先补的物理概念是什么", now=2000)
    assert weak["beliefs"][0]["subject"] == "浮力"
    progress = build_learning_overview(beliefs.values(), events, "哪个物理概念进步最明显", now=2000)
    speed = next(x for x in progress["beliefs"] if x["subject"] == "速度")
    assert speed["first_fail_session"] == 1
    assert speed["consecutive_independent"] == 2
    line = format_belief_line(speed)
    assert "首次出错=第1次课" in line and "连续独立正确=2" in line