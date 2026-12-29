import json
from pathlib import Path

import pytest

from scripts.eval_memory_probes import validate
from scripts.memory_probe_scoring import normalize_observations


ROOT = Path(__file__).resolve().parents[2]


def test_revised_six_cases_are_evidence_grounded_and_paired():
    data = json.loads((ROOT / "data/evaluation/education_memory_probes_v2/probes.json").read_text("utf-8"))
    result = validate(data)
    assert result["probes"] == 6
    assert result["pairs"] == 3
    for probe in data["probes"]:
        assert probe["scoring_protocol"] == "evidence_first_v2"
        assert probe["review_status"] == "synthetic_revised_not_independent_review"


def _probe(unresolved=False):
    return {
        "probe_id": "toy",
        "hidden_reference": {
            "binary_checks": [
                {"id": "BC1", "predicate": "assertion present", "expected_observed": True, "expect": "必须出现"},
                {"id": "BC2", "predicate": "unsupported claim absent", "expected_observed": False, "expect": "不得出现"},
            ]
        },
        "unresolved": unresolved,
    }


def _judgment(conflict=False):
    axis_names = (
        "correct_evidence_ids", "latest_state_used", "failed_method_avoided",
        "similar_contexts_separated", "help_level_matches_evidence",
    )
    axes = {name: {"status": "pass", "supporting_message_ids": [], "reason": "ok"} for name in axis_names}
    return {
        "observations": {
            "BC1": {"observed": True, "candidate_quote": "assertion", "history_message_ids": ["M1"], "reason": "seen"},
            # Negative wording is evaluated as observed=False, then compared with expected_observed=False.
            "BC2": {"observed": False, "candidate_quote": "", "history_message_ids": ["M1"], "reason": "absent"},
        },
        "capability_axes": axes,
        "memory_assessment": {"status": "pass", "reason": "evidence matched"},
        "action_assessment": {"status": "pass", "reason": "action reasonable"},
        "reference_conflicts": ([{"unresolved": True, "reason": "conflicting evidence", "history_message_ids": ["M1"]}] if conflict else []),
    }


def test_negative_check_is_not_inverted_by_judge_wording():
    normalized = normalize_observations(_judgment(), _probe(), answer_text="assertion", visible_message_ids={"M1"})
    assert [c["pass"] for c in normalized["binary_checks"]] == [True, True]


def test_unresolved_reference_conflict_is_excluded_for_review():
    normalized = normalize_observations(_judgment(conflict=True), _probe(), answer_text="assertion", visible_message_ids={"M1"})
    assert all(c["status"] == "needs_review" and c["pass"] is None for c in normalized["binary_checks"])
    assert all(a["status"] == "needs_review" for a in normalized["capabilities"].values())
    assert normalized["memory_assessment"]["status"] == "needs_review"


def test_legacy_binary_check_response_is_rejected_for_revised_probe():
    with pytest.raises(ValueError, match="Missing observations"):
        normalize_observations({"binary_checks": []}, _probe(), answer_text="", visible_message_ids={"M1"})


def test_fabricated_candidate_quote_is_rejected():
    normalized = normalize_observations(_judgment(), _probe(), answer_text="different", visible_message_ids={"M1"})
    assert normalized['binary_checks'][0]['status'] == 'needs_review'
    assert normalized['binary_checks'][1]['status'] == 'pass'
