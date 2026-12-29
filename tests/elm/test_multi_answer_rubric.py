from scripts.rescore_education_memory import judge_alternative


def case():
    return {"category": "cross_session", "concept": "光的折射", "events": [
        {"ref": "e001", "type": "answer", "payload": {"concepts": ["光的折射"], "correct": False}},
        {"ref": "e002", "type": "answer", "payload": {"concepts": ["光的折射"], "correct": False}},
    ]}


def row(reason, context='e001 e002'):
    return {"scores": {"joint_correct": False}, "context": context,
            "prediction": {"diagnosis": "insufficient_evidence", "action": "ask_diagnostic",
                           "evidence_ids": [], "reason": reason}}


def test_contextual_caution_can_reference_events_in_chinese_prose():
    result = judge_alternative(row("e001和e002是历史错误，不直接断言当前仍然如此，先诊断。"), case())
    assert result["accepted"]
    assert result["explicit_citations_unchanged"] == []


def test_generic_abstention_is_not_credited_as_history_use():
    assert not judge_alternative(row("没有足够信息，先提问。"), case())["accepted"]
    assert not judge_alternative(row("e001和e002需要核查。", context=""), case())["accepted"]


def test_caution_rule_does_not_apply_to_other_categories():
    example = case()
    example["category"] = "corrected"
    assert not judge_alternative(row("e001和e002需要核查。"), example)["accepted"]
