from __future__ import annotations

import json

from kt.elm.experience import ExperienceStore
from kt.elm.service import ELMService
from scripts.elm_education_eval import run as run_education_eval
from scripts.elm_public_memory_eval import evaluate as run_public_eval


def test_experience_utility_updates_and_retrieval_is_reproducible(tmp_path):
    store = ExperienceStore(tmp_path)
    item = store.learn(
        "stu", trigger="光从空气进入水判断折射方向", action="先画法线并判断向法线偏折",
        outcome="学生正确完成迁移题", conditions=["介质变化"], success=True,
        evidence=["evt-1"], content="完整对话记录，包括首次失败和教师提示。" * 100,
        source_key="session-1", ts=100,
    )
    before = store.retrieve("stu", "光进入玻璃后折射光线如何判断法线", now=100, k=3)
    assert before and before[0]["id"] == item["id"]
    assert len(before[0]["content"]) > 300
    after = store.feedback("stu", item["id"], success=False, evidence=["evt-2"], ts=200)
    assert after["failures"] == 1
    assert after["utility"] < item["utility"]
    assert store.retrieve("stu", "光进入玻璃后折射光线如何判断法线", now=200, k=3)[0]["id"] == item["id"]


def test_teacher_revision_becomes_cited_elm_strategy(tmp_path):
    svc = ELMService(root=tmp_path, enabled=True)
    event = svc.write(
        "stu", "teacher_note",
        {"concept": "串联电路", "text": "教师修订：原说明已废止，使用新版本证据。"},
        session="revision", ts=1_700_000_000, source={"actor": "teacher"},
    )
    svc.consolidate("stu", now=1_700_000_010)
    facts = svc.facts("stu", now=1_700_000_020)
    assert any(f["kind"] == "strategy" and event["id"] in f["provenance"] for f in facts)


def test_public_benchmark_adapter_reports_retrieval_only_metrics(tmp_path):
    dataset = [
        {
            "question_id": "q1",
            "question": "What did Mira say about her telescope?",
            "answer": "blue telescope",
            "question_date": "2024-01-15",
            "haystack_session_ids": ["s1", "s2"],
            "answer_session_ids": ["s1"],
            "haystack_dates": ["2024-01-01", "2024-02-01"],
            "haystack_sessions": [
                [{"role": "user", "content": "Mira said her blue telescope was a gift."}],
                [{"role": "user", "content": "Mira went shopping for apples."}],
            ],
        }
    ]
    data = tmp_path / "longmemeval_sample.json"
    data.write_text(json.dumps(dataset), encoding="utf-8")
    result = run_public_eval(data, tmp_path / "out", (1, 3))
    assert result["evaluation_scope"] == "retrieval_only"
    assert result["retrieval_questions_scored"] == 1
    assert result["systems"]["recency"]["support_recall@1"] == 1.0
    assert result["systems"]["bm25"]["support_recall@1"] == 1.0
    assert (tmp_path / "out" / "public_memory_eval.md").exists()


def test_education_task_harness_outputs_comparable_configurations(tmp_path):
    result = run_education_eval(tmp_path / "out")
    assert result["protocol"]["task_count"] == 3
    assert result["protocol"]["mode"] == "rule_policy_smoke"
    assert set(result["protocol"]["training_task_ids"]).isdisjoint(result["protocol"]["test_task_ids"])
    assert result["metrics"]["none"]["task_success_rate"] == 0.0
    assert result["metrics"]["elm"]["tasks"] == 3
    assert (tmp_path / "out" / "education_eval.json").exists()
