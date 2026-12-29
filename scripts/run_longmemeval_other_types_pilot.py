"""Run a small, sequential LongMemEval pilot on previously untested types."""
from __future__ import annotations

import json
import os
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

os.environ["KT_STORAGE_BACKEND"] = "file"

from kt.core.config import ConfigStore, LLMClient  # noqa: E402
from scripts.elm_public_memory_eval import _read_rows  # noqa: E402
import scripts.eval_longmemeval_qa as evaluator  # noqa: E402


DATA = ROOT / "data/benchmarks/longmemeval/longmemeval_s_cleaned.json"
OUT = ROOT / "reports/elm/longmemeval_other_types_pilot_20261218"
QUESTION_IDS = ("gpt4_4ef30696", "5a4f22c0", "1903aded")
ARMS = ("elm_recent5", "recent5", "bm25_recent5", "no_memory")


def main() -> None:
    rows_by_id = {str(row["question_id"]): row for row in _read_rows(DATA)}
    missing = [question_id for question_id in QUESTION_IDS if question_id not in rows_by_id]
    if missing:
        raise KeyError(f"Question IDs missing from dataset: {missing}")

    OUT.mkdir(parents=True, exist_ok=True)
    client = LLMClient(ConfigStore().data)
    evaluator.ARMS = ARMS
    (OUT / "manifest.json").write_text(json.dumps({
        "stage": "other_question_types_pilot",
        "source": str(DATA.relative_to(ROOT)),
        "model": client.cfg.model,
        "question_ids": list(QUESTION_IDS),
        "arms": list(ARMS),
        "answer_and_judge_serial": True,
        "note": "Three previously untested question types. Each question is processed sequentially."
    }, ensure_ascii=False, indent=2), encoding="utf-8")

    for index, question_id in enumerate(QUESTION_IDS, start=1):
        row = rows_by_id[question_id]
        print(f"[{index}/{len(QUESTION_IDS)}] {question_id} ({row['question_type']}) starting", flush=True)
        evaluator.evaluate(row, OUT, client)
        records = evaluator.records_on_disk(OUT)
        evaluator.save_metrics(OUT, records, len(QUESTION_IDS))
        evaluator.render(OUT / "index.html", records)
        print(f"[{index}/{len(QUESTION_IDS)}] {question_id} complete", flush=True)


if __name__ == "__main__":
    main()
