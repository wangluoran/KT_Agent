#!/usr/bin/env python3
"""MemoryAgentBench CR（单跳 6k）：真实 LLM QA 判分试点。

流程：455 条陈述 → ELM world_fact 层 / BM25 top-8 → 同一 OpenAI 兼容模型(Qwen)只读交付上下文作答
→ 规范化答案包含判定（gold 出现在预测中；否定/UNKNOWN 记为错）。随机抽题可复现。
"""
from __future__ import annotations
import argparse, json, os, random, re, sys, tempfile, time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT)); sys.path.insert(0, str(ROOT / "scripts"))
import pandas as pd  # noqa: E402
from dotenv import load_dotenv  # noqa: E402
from openai import OpenAI  # noqa: E402
from kt.elm.service import ELMService  # noqa: E402
from kt.elm.retrieve import render_bundle  # noqa: E402
from eval_memoryagentbench_cr_elm import parse_statements, split_relation, DATA, _bm25_rank  # noqa: E402

OUT = ROOT / "data" / "external" / "memory_agent_bench" / "qa_pilot_sh6k.json"


def norm(s: str) -> str:
    return re.sub(r"[^a-z0-9\u4e00-\u9fff]+", " ", str(s or "").lower()).strip()


def ask(client, model, system, user, max_tokens=64, retries=4):
    last = None
    for attempt in range(retries):
        try:
            r = client.chat.completions.create(
                model=model, temperature=0,
                messages=[{"role": "system", "content": system}, {"role": "user", "content": user}],
                max_tokens=max_tokens)
            return (r.choices[0].message.content or "").strip()
        except Exception as exc:  # noqa: BLE001
            last = exc
            msg = f"{type(exc).__name__}: {exc}"
            if "429" in msg or "RateLimit" in msg or "Timeout" in msg:
                time.sleep(8 * (attempt + 1) + random.random() * 3)
                continue
            raise
    raise last


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--limit", type=int, default=20)
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--workers", type=int, default=2)
    ap.add_argument("--provider", choices=["qwen", "deepseek"], default="qwen")
    ap.add_argument("--write-limit", type=int, default=455)
    a = ap.parse_args()
    load_dotenv(ROOT / ".env")
    if a.provider == "deepseek":
        model = os.getenv("MODEL") or "deepSeek-V4.1-Flash-1017"
        base = os.getenv("BASE_URL"); key = os.getenv("API_KEY")
    else:
        model = os.getenv("COACH_MODEL") or "Qwen/Qwen3-8B"
        base = os.getenv("SILICONFLOW_BASE_URL"); key = os.getenv("SILICONFLOW_API_KEY")
    if not base or not key:
        raise SystemExit("missing provider env keys")
    client = OpenAI(base_url=base, api_key=key, timeout=45, max_retries=0)

    df = pd.read_parquet(DATA)
    row = df[df.metadata.apply(lambda m: m.get("source") == "factconsolidation_sh_6k")].iloc[0]
    sts = parse_statements(row["context"])[: a.write_limit]
    root = tempfile.mkdtemp(prefix="elm_mab_qa_")
    svc = ELMService(root=root, enabled=True)
    sid = "mab_sh6k_qa"; now0 = 1_780_000_000
    for idx, text in sts:
        subj, obj = split_relation(text)
        svc.write(sid, "world_fact", {"concepts": ["世界事实"], "text": f"{idx}. {text}", "subject": subj,
                  "relation": subj, "object": obj, "version": idx}, session=f"chunk{idx // 50}",
                  scope="teacher", ts=now0 + idx * 60, idem=f"stmt-{idx}")
    svc.consolidate(sid, "qa_pilot", now=now0 + len(sts) * 60)
    qs = list(zip(row["questions"], row["answers"]))
    pick = sorted(random.Random(a.seed).sample(range(len(qs)), min(a.limit, len(qs))))
    evs = [{"payload": {"text": t, "concepts": ["世界事实"]}, "type": "teacher_note"} for _, t in sts]

    def build(i):
        q, ans = qs[i]; gold = str(ans[0]) if len(ans) else ""
        b = svc.bundle(sid, {"concepts": ["世界事实"], "query": q}, consumer="tutor", viewer="student",
                       now=now0 + len(sts) * 60 + i + 1)
        rendered = render_bundle(b)
        top = _bm25_rank(evs, q, 8)
        bm25 = "\n".join(sts[j][1] for j in top)
        return {"idx": i, "question": q, "gold": gold, "elm_ctx": rendered, "bm25_ctx": bm25}

    rows = [build(i) for i in pick]
    sys_prompt = ("You are a memory QA assistant. Answer the question using ONLY the provided memory context. "
                  "Give the shortest exact answer (a name/place/number/thing), no explanation. "
                  "If the context does not contain the answer, reply exactly: UNKNOWN")
    def answer(r, field):
        q = r["question"]; ctx = r[field]
        user = f"Memory context:\n{ctx}\n\nQuestion: {q}\nAnswer:"
        try:
            pred = ask(client, model, sys_prompt, user)
        except Exception as exc:  # noqa: BLE001
            return {"prediction": "", "error": f"{type(exc).__name__}: {exc}"}
        return {"prediction": pred}

    lock = {}
    with ThreadPoolExecutor(max_workers=a.workers) as ex:
        futs = {}
        for r in rows:
            for field in ("elm_ctx", "bm25_ctx"):
                futs[ex.submit(answer, r, field)] = (r["idx"], field)
        for f in as_completed(futs):
            idx, field = futs[f]; lock[(idx, field)] = f.result()
    for r in rows:
        gold_n = norm(r["gold"])
        for field, name in (("elm_ctx", "elm"), ("bm25_ctx", "bm25")):
            res = lock.get((r["idx"], field), {})
            pred = res.get("prediction", "")
            pn = norm(pred)
            r[f"{name}_prediction"] = pred
            r[f"{name}_correct"] = bool(gold_n) and gold_n in pn and "unknown" not in pn
            r[f"{name}_error"] = res.get("error", "")
    n = len(rows)
    out = {"dataset": "MemoryAgentBench Conflict_Resolution", "subset": "factconsolidation_sh_6k",
           "seed": a.seed, "n_questions": n, "model": model,
           "metrics": {"elm_qa_accuracy": round(sum(r["elm_correct"] for r in rows) / max(1, n), 3),
                       "bm25_qa_accuracy": round(sum(r["bm25_correct"] for r in rows) / max(1, n), 3),
                       "n_elm_errors": sum(bool(r["elm_error"]) for r in rows)},
           "cases": rows}
    OUT.write_text(json.dumps(out, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({k: v for k, v in out.items() if k != "cases"}, ensure_ascii=False, indent=2))
    for r in rows:
        print(r["idx"], "gold=", r["gold"], "| elm=", r["elm_correct"], repr(r["elm_prediction"])[:80], "| bm25=", r["bm25_correct"], repr(r["bm25_prediction"])[:80])


if __name__ == "__main__":
    main()