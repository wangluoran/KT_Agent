#!/usr/bin/env python3
"""修复 full_*.json 中因限流/超时导致 error 的样本：只重跑出错 case，workers 3 + 长退避。"""
from __future__ import annotations
import json, os, re, sys, time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
from dotenv import load_dotenv  # noqa: E402
from openai import OpenAI  # noqa: E402

def norm(s): return re.sub(r"[^a-z0-9\u4e00-\u9fff]+", " ", str(s or "").lower()).strip()

def main():
    src = sys.argv[1] if len(sys.argv) > 1 else "factconsolidation_sh_6k"
    p = ROOT / "data" / "external" / "memory_agent_bench" / f"full_{src}.json"
    d = json.loads(p.read_text(encoding="utf-8"))
    load_dotenv(ROOT / ".env")
    client = OpenAI(base_url=os.getenv("BASE_URL"), api_key=os.getenv("API_KEY"), timeout=60, max_retries=0)
    model = os.getenv("MODEL")
    sysp = ("You are a memory QA assistant. Answer the question using ONLY the provided memory context. "
            "Give the shortest exact answer, no explanation. If not found, reply exactly: UNKNOWN")
    todo = []
    for r in d["cases"]:
        for name, field in (("elm", "elm_ctx"), ("bm25", "bm25_ctx")):
            if r.get(f"{name}_error") or not r.get(f"{name}_prediction"):
                todo.append((r, name, field))
    print("todo", len(todo))
    def call(r, field):
        last = None
        for a in range(8):
            try:
                rr = client.chat.completions.create(model=model, temperature=0,
                    messages=[{"role": "system", "content": sysp},
                              {"role": "user", "content": f"Memory context:\n{r[field]}\n\nQuestion: {r['question']}\nAnswer:"}],
                    max_tokens=128)
                return (rr.choices[0].message.content or "").strip()
            except Exception as e:  # noqa: BLE001
                last = e; time.sleep(10 + 8 * a)
        return f"__ERROR__{type(last).__name__}:{last}"
    res = {}
    with ThreadPoolExecutor(max_workers=1) as ex:
        fut = {ex.submit(call, r, field): (r["idx"], name) for r, name, field in todo}
        for f in as_completed(fut):
            res[fut[f]] = f.result()
    for r in d["cases"]:
        gn = norm(r["gold"])
        for name in ("elm", "bm25"):
            if (r["idx"], name) in res:
                pred = res[(r["idx"], name)]
                r[f"{name}_prediction"] = pred
                r[f"{name}_error"] = pred[7:] if pred.startswith("__ERROR__") else ""
            pred = r.get(f"{name}_prediction", "")
            r[f"{name}_correct"] = bool(gn) and gn in norm(pred) and "unknown" not in pred.lower() and not pred.startswith("__ERROR__")
    d["metrics"] = {"elm_qa_accuracy": round(sum(r["elm_correct"] for r in d["cases"]) / len(d["cases"]), 4),
                    "bm25_qa_accuracy": round(sum(r["bm25_correct"] for r in d["cases"]) / len(d["cases"]), 4),
                    "elm_errors": sum(bool(r["elm_error"]) for r in d["cases"]),
                    "bm25_errors": sum(bool(r["bm25_error"]) for r in d["cases"])}
    p.write_text(json.dumps(d, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(d["metrics"], ensure_ascii=False))
if __name__ == "__main__":
    main()