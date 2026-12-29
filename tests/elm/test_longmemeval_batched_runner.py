from scripts.eval_longmemeval_five_arms import _accumulate, _recent_messages, _retrieval_complete
from scripts.elm_public_memory_eval import _sessions


def test_only_successful_dense_and_reranked_rows_are_resumable():
    base = {"elm_error": None, "elm_retrieval": {
        "dense_status": "ok", "rerank_status": "ok"}}
    assert _retrieval_complete(base)
    assert not _retrieval_complete({**base, "elm_retrieval": {
        "dense_status": "failed_sparse_only", "rerank_status": "ok"}})
    assert not _retrieval_complete({**base, "elm_retrieval": {
        "dense_status": "ok", "rerank_status": "failed_rrf_fallback"}})


def test_resume_metrics_rebuild_from_completed_case_details():
    stats = {"elm_recent5": {
        "questions": 0, "answerable": 0, "recall@1": [], "recall@3": [],
        "recall@5": [], "retrieved_gold@5": []}}
    row = {"targets": ["gold"], "arms": {"elm_recent5": {
        "retrieved_ids": ["gold", "other"]}}}
    _accumulate(stats, row)
    assert stats["elm_recent5"] == {
        "questions": 1, "answerable": 1, "recall@1": [1.0],
        "recall@3": [1.0], "recall@5": [1.0], "retrieved_gold@5": [1]}


def test_recent_context_is_last_five_messages_across_sessions():
    docs = _sessions({
        "haystack_session_ids": ["old", "new"],
        "haystack_sessions": [
            [{"role": "user", "content": "old question"},
             {"role": "assistant", "content": "old answer"}],
            [{"role": "user", "content": "new question one"},
             {"role": "assistant", "content": "new answer one"},
             {"role": "user", "content": "new question two"}],
        ],
    })
    recent = _recent_messages(docs, 5)
    assert len(recent) == 5
    assert [message["parent_id"] for message in recent] == ["old", "old", "new", "new", "new"]
    assert [message["text"] for message in recent][-1] == "user: new question two"
