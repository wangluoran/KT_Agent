"""Generate one audited refraction candidate; never publish into the question bank."""
import json
import sys
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from kt.core.config import ConfigStore, LLMClient
from kt.question_gen import QuestionGenerator


def main():
    store = ConfigStore()
    agent = SimpleNamespace(store=store, _client=lambda: LLMClient(store.data),
                            bank=SimpleNamespace(list=lambda: []))
    gen = QuestionGenerator(agent)
    result = gen.review_batch({"concept": "光的折射", "module": "八上·光现象", "level": 1}, 1,
                              actor="quality-smoke")
    print(json.dumps({"harness_id": result["harness_id"], "accepted": result["accepted"],
                      "error": result["error"], "items": [{"id": q["id"], "status": q["status"],
                       "issues": (q.get("quality_review") or {}).get("issues", [])} for q in result["items"]]},
                     ensure_ascii=True), flush=True)
    if result["error"]:
        sys.exit(1)


if __name__ == "__main__":
    main()
