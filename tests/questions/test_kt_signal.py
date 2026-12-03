"""KT 特征：只读预测，只返回目标概念的题。"""
from __future__ import annotations

from kt.questions.kt_signal import predict_for_targets


class P:
    history_length = 40

    def bank_index_for(self, pid):
        return 1 if pid == "q1" else None

    def predict_with_history(self, hist, idx):
        return {"prob_correct": 0.7}


class M:
    def recent_interactions(self, n):
        return [{"item": 1, "label": 1, "timestamp": 1}]


class A:
    predictor = P()

    def _mem(self, sid):
        return M()


def test_predict_for_targets_filters_and_returns_probability():
    items = [
        {"id": "q1", "concepts": ["A"]},
        {"id": "q2", "concepts": ["B"]},
    ]
    out = predict_for_targets(A(), "s", items, [{"concept": "A"}])
    assert out == {"q1": 0.7}
