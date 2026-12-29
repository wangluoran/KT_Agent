"""Retry only two API-failed arms from the other-question pilot, sequentially."""
from __future__ import annotations

import html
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


OUT = ROOT / "reports/elm/longmemeval_other_types_pilot_20261218"
DATA = ROOT / "data/benchmarks/longmemeval/longmemeval_s_cleaned.json"
RETRIES = (("5a4f22c0", "elm_recent5"), ("1903aded", "bm25_recent5"))


def main() -> None:
    rows = {str(row["question_id"]): row for row in _read_rows(DATA)}
    attempts = OUT / "attempts"
    attempts.mkdir(parents=True, exist_ok=True)
    client = LLMClient(ConfigStore().data)
    report_rows = []

    for index, (question_id, arm) in enumerate(RETRIES, start=1):
        case_path = OUT / "cases" / f"{question_id}.json"
        html_path = case_path.with_suffix(".html")
        original = json.loads(case_path.read_text(encoding="utf-8"))
        before_json = attempts / f"{question_id}_{arm}_before_retry.json"
        before_html = attempts / f"{question_id}_{arm}_before_retry.html"
        before_json.write_text(json.dumps(original, ensure_ascii=False, indent=2), encoding="utf-8")
        if html_path.exists():
            before_html.write_text(html_path.read_text(encoding="utf-8"), encoding="utf-8")
        previous = original.get("arms", {}).get(arm, {})

        print(f"[{index}/{len(RETRIES)}] {question_id} {arm} retry starting", flush=True)
        record = evaluator.evaluate(rows[question_id], OUT, client, retry_arm=arm)
        current = record.get("arms", {}).get(arm, {})
        report_rows.append({
            "id": question_id,
            "arm": arm,
            "previous_error": previous.get("error"),
            "retry_error": current.get("error"),
            "retry_answer": (current.get("answer") or {}).get("raw", ""),
            "retry_verdict": (current.get("judge") or {}).get("correct"),
            "before_json": before_json.name,
        })
        evaluator.save_metrics(OUT, evaluator.records_on_disk(OUT), 3)
        evaluator.render(OUT / "index.html", evaluator.records_on_disk(OUT))
        print(f"[{index}/{len(RETRIES)}] {question_id} {arm}: "
              f"{current.get('error', (current.get('judge') or {}).get('correct'))}", flush=True)

    (attempts / "retry_summary.json").write_text(
        json.dumps(report_rows, ensure_ascii=False, indent=2), encoding="utf-8")
    rows_html = []
    for item in report_rows:
        rows_html.append(
            ("<article><h2>{} · {}</h2><p><b>首次错误：</b>{}</p>"
             "<p><b>重试错误：</b>{}</p><p><b>重试判定：</b>{}</p>"
             '<pre>{}</pre><p><a href="{}">首次完整轨迹</a></p></article>').format(
                html.escape(item["id"]), html.escape(item["arm"]),
                html.escape(str(item["previous_error"] or "无")),
                html.escape(str(item["retry_error"] or "无")),
                html.escape(str(item["retry_verdict"])),
                html.escape(item["retry_answer"]), html.escape(item["before_json"])))
    page = ("<!doctype html><html lang='zh-CN'><meta charset='utf-8'>"
            "<title>LongMemEval 缺失组顺序重试</title>"
            "<style>body{max-width:1000px;margin:2rem auto;font:16px/1.6 system-ui;color:#243043}"
            "article{margin:1rem 0;padding:1rem 1.4rem;background:#f5f7fa;border-radius:8px}"
            "pre{white-space:pre-wrap}</style><h1>缺失组顺序重试</h1>"
            "<p>每次只重试一个失败策略；原始失败轨迹保存在 attempts 子目录。</p>"
            + "".join(rows_html) + "</html>")
    (OUT / "retry_report.html").write_text(page, encoding="utf-8")


if __name__ == "__main__":
    main()
