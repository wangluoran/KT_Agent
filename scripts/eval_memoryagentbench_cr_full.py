#!/usr/bin/env python3
"""MemoryAgentBench Conflict_Resolution 全量单行 QA 评测：ELM world_fact vs BM25 top-8。
用法：python scripts/eval_memoryagentbench_cr_full.py --source factconsolidation_sh_6k --workers 6
结果写到 data/external/memory_agent_bench/full_<source>.json
"""
from __future__ import annotations
import argparse, json, math, os, re, sys, tempfile, time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT)); sys.path.insert(0, str(ROOT / "scripts"))
import pandas as pd  # noqa: E402
from dotenv import load_dotenv  # noqa: E402
from openai import OpenAI  # noqa: E402
from kt.elm.service import ELMService  # noqa: E402
from kt.elm.retrieve import render_bundle, bundle as retrieve_bundle  # noqa: E402
from eval_memoryagentbench_cr_elm import parse_statements, split_relation, DATA  # noqa: E402
from eval_management_probe_baselines import _tokens  # noqa: E402


def norm(s): return re.sub(r"[^a-z0-9\u4e00-\u9fff]+", " ", str(s or "").lower()).strip()


class BM25Index:
    def __init__(self, stmts):
        self.texts = [t for _, t in stmts]
        self.docs = [Counter(_tokens(t)) for t in self.texts]
        self.lens = [sum(d.values()) for d in self.docs]
        self.n = len(self.docs); self.avgdl = sum(self.lens) / max(1, self.n)
        self.df = Counter()
        for d in self.docs: self.df.update(d.keys())
    def top(self, query, k=8):
        q = _tokens(query); scored = []
        for i, tf in enumerate(self.docs):
            s = 0.0
            for term in q:
                f = tf.get(term)
                if not f: continue
                idf = math.log(1 + (self.n - self.df[term] + 0.5) / (self.df[term] + 0.5))
                s += idf * f * 2.5 / (f + 1.5 * (0.25 + 0.75 * self.lens[i] / max(self.avgdl, 1e-9)))
            scored.append((s, i))
        scored.sort(key=lambda x: (-x[0], -x[1]))
        return [self.texts[i] for _, i in scored[:k]]


def ask(client, model, system, user, retries=4):
    last = None
    for a in range(retries):
        try:
            r = client.chat.completions.create(model=model, temperature=0,
                messages=[{"role": "system", "content": system}, {"role": "user", "content": user}], max_tokens=128)
            return (r.choices[0].message.content or "").strip()
        except Exception as e:  # noqa: BLE001
            last = e; msg = f"{type(e).__name__}: {e}"
            if "429" in msg or "RateLimit" in msg or "Timeout" in msg:
                time.sleep(6 * (a + 1) + (os.getpid() % 5)); continue
            raise
    raise last


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--source", default="factconsolidation_sh_6k")
    ap.add_argument("--workers", type=int, default=1)
    ap.add_argument("--max-questions", type=int, default=0)
    a = ap.parse_args()
    load_dotenv(ROOT / ".env")
    model = os.getenv("MODEL"); base = os.getenv("BASE_URL"); key = os.getenv("API_KEY")
    client = OpenAI(base_url=base, api_key=key, timeout=45, max_retries=0)
    df = pd.read_parquet(DATA)
    row = df[df.metadata.apply(lambda m: m.get("source") == a.source)].iloc[0]
    sts = parse_statements(row["context"])
    t0 = time.time()
    svc = ELMService(root=tempfile.mkdtemp(prefix="elm_mab_full_"), enabled=True)
    sid = "mab_" + a.source; now0 = 1_780_000_000
    print(f"[stage] start write n={len(sts)}", flush=True)
    for idx, text in sts:
        subj, obj = split_relation(text)
        svc.write(sid, "world_fact", {"concepts": ["世界事实"], "text": f"{idx}. {text}", "subject": subj,
                  "relation": subj, "object": obj, "version": idx}, session=f"chunk{idx // 100}",
                  scope="teacher", ts=now0 + idx * 60, idem=f"stmt-{idx}")
    print(f"[stage] write done {round(time.time()-t0,1)}s", flush=True)
    svc.consolidate(sid, "full_pilot", now=now0 + len(sts) * 60)
    print(f"[stage] consolidate done {round(time.time()-t0,1)}s", flush=True)
    t_build = time.time() - t0
    qs = list(zip(row["questions"], row["answers"]))
    if a.max_questions: qs = qs[: a.max_questions]
    bm25 = BM25Index(sts)
    print(f"[stage] bm25 index done {round(time.time()-t0,1)}s", flush=True)
    rows = []
    for i, (q, ans) in enumerate(qs):
        gold = str(ans[0]) if len(ans) else ""
        now_q = now0 + len(sts) * 60 + i + 1
        # 直接调用 retrieve.bundle，绕过 service.bundle 中 procedure/再巩固等与开放事实无关的重计算
        b = retrieve_bundle(sid, {"concepts": ["世界事实"], "query": q}, consumer="tutor", viewer="student",
                            now=now_q, root=svc.root)
        rows.append({"idx": i, "question": q, "gold": gold, "elm_ctx": render_bundle(b),
                     "bm25_ctx": "\n".join(bm25.top(q, 8))})
        if (i + 1) % 10 == 0:
            print(f"[stage] contexts {i+1}/{len(qs)} {round(time.time()-t0,1)}s", flush=True)
    print(f"[stage] contexts done {round(time.time()-t0,1)}s, start llm", flush=True)
    sys_prompt = ("You are a memory QA assistant. Answer the question using ONLY the provided memory context. "
                  "Give the shortest exact answer, no explanation. If not found, reply exactly: UNKNOWN")
    def answer(r, field):
        try:
            return ask(client, model, sys_prompt, f"Memory context:\n{r[field]}\n\nQuestion: {r['question']}\nAnswer:")
        except Exception as e:  # noqa: BLE001
            return f"__ERROR__{type(e).__name__}:{e}"
    with ThreadPoolExecutor(max_workers=a.workers) as ex:
        futs = {}
        for r in rows:
            for field, name in (("elm_ctx", "elm"), ("bm25_ctx", "bm25")):
                futs[ex.submit(answer, r, field)] = (r["idx"], name)
        preds = {}; done_n = 0
        for f in as_completed(futs):
            preds[futs[f]] = f.result(); done_n += 1
            if done_n % 10 == 0:
                print(f"[stage] llm {done_n}/{len(futs)} {round(time.time()-t0,1)}s", flush=True)
    for r in rows:
        gn = norm(r["gold"])
        for name in ("elm", "bm25"):
            pred = preds.get((r["idx"], name), "")
            r[f"{name}_prediction"] = pred
            r[f"{name}_error"] = pred[7:] if pred.startswith("__ERROR__") else ""
            r[f"{name}_correct"] = bool(gn) and gn in norm(pred) and "unknown" not in pred.lower() and not pred.startswith("__ERROR__")
    out = {"dataset": "MemoryAgentBench Conflict_Resolution", "source": a.source, "n_statements": len(sts),
           "n_questions": len(rows), "model": model, "workers": a.workers, "build_seconds": round(t_build, 1),
           "metrics": {"elm_qa_accuracy": round(sum(r["elm_correct"] for r in rows) / max(1, len(rows)), 4),
                       "bm25_qa_accuracy": round(sum(r["bm25_correct"] for r in rows) / max(1, len(rows)), 4),
                       "elm_errors": sum(bool(r["elm_error"]) for r in rows),
                       "bm25_errors": sum(bool(r["bm25_error"]) for r in rows)},
           "cases": rows}
    OUT = ROOT / "data" / "external" / "memory_agent_bench" / f"full_{a.source}.json"
    OUT.write_text(json.dumps(out, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({k: v for k, v in out.items() if k != "cases"}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()