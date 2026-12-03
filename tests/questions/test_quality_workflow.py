from __future__ import annotations

import copy
import json
from types import SimpleNamespace

import pytest

from kt.harness import Harness, RunStore
from kt.question_gen import QuestionGenerator
from kt.questions import quality
from kt.questions.pipeline import publish, verify
from kt.questions.model import normalize_item


def question(**kwargs):
    return {"id": "draft-1", "text": "物体做匀速直线运动时所受合力是多少？",
            "options": ["零", "重力", "摩擦力", "支持力"], "answer": "A",
            "explain_ok": "匀速直线运动时运动状态不变，合力为零。",
            "explain_bad": "单个力不等于物体所受合力。", "concepts": ["二力平衡"],
            "difficulty": 0.25, "level": 1, "module": "力学", "generated": True, **kwargs}


def solution(**kwargs):
    return {"answer": "A", "unique": True, "sufficient": True,
            "reasoning": "由牛顿第一定律，匀速直线运动时合力为零。", **kwargs}


def judgment(**kwargs):
    return {"correct": True, "explanation_consistent": True, "diagram_consistent": True,
            "goal_aligned": True, "level_appropriate": True, "concepts_used": ["二力平衡"],
            "issues": [], **kwargs}


def setup(tmp_path, monkeypatch, responses, items=None):
    import kt.question_gen as module
    monkeypatch.setattr(module, "QGEN_DIR", tmp_path / "pool")
    monkeypatch.setattr(module, "CAND_DIR", tmp_path / "candidates")
    calls = []
    queue = iter(responses)
    class Client:
        def chat(self, messages, **kwargs):
            calls.append(messages)
            response = next(queue)
            if isinstance(response, Exception):
                raise response
            return json.dumps(response, ensure_ascii=False)
    bank = SimpleNamespace(list=lambda: [], import_batch=lambda qs: {"added": len(qs)})
    agent = SimpleNamespace(_client=lambda: Client(), bank=bank)
    generator = QuestionGenerator(agent)
    generator.bind_harness(Harness(RunStore(tmp_path / "runs")))
    generator._generate_raw = lambda *a, **k: copy.deepcopy(items or [question()])
    return generator, calls


def batch(gen):
    return gen.review_batch({"concept": "二力平衡", "module": "力学", "level": 1}, 1)


def test_end_to_end_review_publish_and_pool_metadata(tmp_path, monkeypatch):
    gen, calls = setup(tmp_path, monkeypatch, [solution(), judgment()])
    result = batch(gen)
    assert result["accepted"] == 1
    item = result["items"][0]
    assert quality.approved(item)
    assert item["quality_review"]["kind"] == "ai_review"
    assert gen.list_candidates()[0]["id"] == item["id"]
    assert gen.publish_candidate(item["id"], actor="teacher-1")["added"] == 1
    # Independent solver must not see the proposed answer/explanations.
    solver_input = json.loads(calls[0][1]["content"])
    assert set(solver_input) == {"text", "options", "figures"}
    assert "answer" not in solver_input
    assert "explain_ok" not in solver_input
    assert quality.approved(normalize_item(item))
    run = gen.harness.store.get(result["harness_id"])
    assert [s["tool"] for s in run["steps"]] == [
        "questions.generate", "questions.check", "questions.solve", "questions.judge"]


def test_wrong_answer_is_repaired_then_solved_again(tmp_path, monkeypatch):
    gen, _ = setup(tmp_path, monkeypatch, [solution(), judgment(), solution(), judgment()],
                   items=[question(answer="B")])
    gen.repair = lambda item, issues: question(target=item["target"], status="candidate")
    result = batch(gen)
    assert result["accepted"] == 1
    assert result["items"][0]["answer"] == "A"
    run = gen.harness.store.get(result["harness_id"])
    assert sum(s["tool"] == "questions.solve" for s in run["steps"]) == 2
    assert any(s["tool"] == "questions.repair" for s in run["steps"])


@pytest.mark.parametrize("response", [solution(unique=False), solution(sufficient=False), solution(answer="B")])
def test_bad_physics_stays_candidate_after_repair(tmp_path, monkeypatch, response):
    gen, _ = setup(tmp_path, monkeypatch, [response, judgment(), response, judgment()])
    gen.repair = lambda item, issues: copy.deepcopy(item)
    result = batch(gen)
    assert result["accepted"] == 0
    item = result["items"][0]
    assert item["status"] == "candidate"
    assert gen.publish_candidate(item["id"])["ok"] is False


@pytest.mark.parametrize("field", ["text", "answer", "explain_ok", "options", "figures", "difficulty"])
def test_content_changes_invalidate_approval(field):
    item = question()
    item["quality_review"] = quality.evidence(item, solution(), judgment())
    assert quality.approved(item)
    item[field] = {"text": "修改后的问题", "answer": "B", "explain_ok": "修改后的解析",
                   "options": ["甲", "乙", "丙", "丁"], "figures": [{"svg": "changed"}], "difficulty": 0.8}[field]
    assert not quality.approved(item)
    assert verify(item)["status"] == "candidate"
    assert publish(item)["status"] == "candidate"


def test_missing_figure_and_duplicate_are_rejected_before_solver(tmp_path, monkeypatch):
    gen, calls = setup(tmp_path, monkeypatch, [], items=[question(text="如图所示，物体受力如何？")])
    gen.repair = lambda item, issues: copy.deepcopy(item)
    result = batch(gen)
    assert result["accepted"] == 0
    assert "referenced_figure_missing" in result["items"][0]["quality_review"]["issues"]
    assert calls == []
    gen._generate_raw = lambda *a, **k: [question()]
    gen.agent.bank.list = lambda: [question()]
    result = batch(gen)
    assert "duplicate_question" in result["items"][0]["quality_review"]["issues"]


def test_review_outage_or_malformed_result_never_passes(tmp_path, monkeypatch):
    gen, _ = setup(tmp_path, monkeypatch, [RuntimeError("offline"), RuntimeError("offline")])
    result = batch(gen)
    assert result["accepted"] == 0
    assert result["items"][0]["status"] == "candidate"
    assert gen.list_candidates()


def test_cross_concepts_must_be_used_not_just_labeled(tmp_path, monkeypatch):
    gen, _ = setup(tmp_path, monkeypatch, [solution(), judgment(), solution(), judgment()])
    gen.repair = lambda item, issues: copy.deepcopy(item)
    result = gen.review_batch({"concept": "二力平衡", "concept2": "光的折射", "level": 3}, 1)
    assert result["accepted"] == 0
    assert "概念标签" in "".join(result["items"][0]["quality_review"]["issues"])


def test_top_up_cannot_cache_unreviewed_items(tmp_path, monkeypatch):
    gen, _ = setup(tmp_path, monkeypatch, [])
    gen.generate = lambda *a, **k: [question()]
    assert gen.top_up("二力平衡", "力学", 1) == 0
    assert gen.pool_all("二力平衡", "力学") == []


def test_unreviewed_legacy_pool_is_not_served(tmp_path, monkeypatch):
    from kt.question_gen import qslug
    gen, _ = setup(tmp_path, monkeypatch, [])
    gen._save(qslug("力学", "二力平衡", 1), "二力平衡", "力学", 1, [question()])
    assert gen.pool("二力平衡", "力学", 1) == []


def test_bank_edit_invalidates_previous_ai_review(tmp_path):
    from kt.knowledge.bank import QuestionBank
    item = question()
    item["quality_review"] = quality.evidence(item, solution(), judgment())
    item["status"] = "published"
    bank = QuestionBank(tmp_path / "bank.json")
    bank.import_batch([item])
    assert quality.approved(bank.get(item["id"]))
    bank.update(item["id"], {"text": "改了题干"})
    updated = bank.get(item["id"])
    assert updated["status"] == "candidate"
    assert not quality.approved(updated)


def test_boolean_strings_cannot_pass_judgment():
    with pytest.raises(ValueError):
        quality.Judgment.model_validate(judgment(correct="false"))


def test_invalid_lesson_answer_is_not_defaulted_to_a():
    from kt.lesson_gen import clean_block
    assert clean_block({"type": "question", "stem": "题干", "options": ["甲", "乙", "丙", "丁"],
                        "answer": "invalid"}) is None


def test_bank_persistence_preserves_content_bound_review(tmp_path):
    from kt.knowledge.bank import QuestionBank
    item = question(difficulty=0.0)
    item["quality_review"] = quality.evidence(item, solution(), judgment())
    item = publish(item, reviewer="ai-review")
    bank = QuestionBank(tmp_path / "bank.json")
    assert bank.import_batch([item])["added"] == 1
    reloaded = QuestionBank(tmp_path / "bank.json").get(item["id"])
    assert quality.approved(reloaded)
    bank.update(item["id"], {"answer": "B"})
    assert not quality.approved(bank.get(item["id"]))


def test_old_full_pool_does_not_block_reviewed_top_up(tmp_path, monkeypatch):
    from kt.question_gen import qslug, MAX_POOL
    gen, _ = setup(tmp_path, monkeypatch, [])
    slug = qslug("力学", "二力平衡", 1)
    gen._save(slug, "二力平衡", "力学", 1,
              [question(id=f"gq-{slug}-{i}", text=f"未审核题{i}") for i in range(MAX_POOL)])
    reviewed = question()
    reviewed["quality_review"] = quality.evidence(reviewed, solution(), judgment())
    gen.generate = lambda *a, **k: [reviewed]
    assert gen.top_up("二力平衡", "力学", 1) == 1
    assert len(gen.pool_all("二力平衡", "力学")) == 1
    assert len(gen._load(slug)["questions"]) == MAX_POOL + 1


def test_lesson_with_failed_independent_solution_is_not_published(tmp_path):
    from kt.runtime import GenerationRuntime
    from kt.workflows.lesson import register_lesson, LESSON_TOOLS
    from kt.harness import Policy
    class Generator:
        def cached(self, slug):
            return None
        def plan(self, **kwargs):
            return {"title": "二力平衡", "summary": "判断合力", "pages": [{"title": "练习"}]}
        def draft_page(self, **kwargs):
            return {"title": "练习", "blocks": [{"type": "question", "stem": question()["text"],
                    "options": [[letter, value] for letter, value in zip("ABCD", question()["options"])],
                    "answer": "A", "explain_ok": question()["explain_ok"], "explain_bad": "比较单个力与合力。"}]}
    responses = iter([solution(answer="B"), judgment()])
    client = SimpleNamespace(chat=lambda *a, **k: json.dumps(next(responses), ensure_ascii=False))
    runtime = GenerationRuntime.__new__(GenerationRuntime)
    runtime.generator = Generator()
    runtime.agent = SimpleNamespace(_client=lambda: client)
    runtime.review_mode = "llm"
    runtime._llm_review = lambda lesson: ([], "")
    published = []
    runtime._publish = lambda *a: published.append(a) or 1
    h = Harness(RunStore(tmp_path / "lesson-runs"))
    register_lesson(h, runtime)
    task = h.create("lesson.generate", {"concept": "二力平衡", "module": "力学", "level": 1,
                      "lesson_id": "test", "force": True, "max_repair": 0},
                      owner="test", policy=Policy(LESSON_TOOLS))
    result = h.run(task["id"])
    assert result["status"] == "failed"
    assert "课内题审核未通过" in result["error"]
    assert not published
    assert result["results"]["check:0"]["issues"][-1]["code"] == "question_quality"
