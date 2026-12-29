"""v4 完整评测：统一答题模型调用 + 连续评分 + 置信区间。

输入是 v4_memory_harness.py 输出的 contexts JSON（含每个系统每个查询的 delivered_text）。
所有系统使用同一答题模型、同一 system prompt、同一温度与 max_tokens；逐条追加到
answers JSONL 以便断点续跑。最后调用 score_kt_agent_physics_long_teaching_v4 的同一评分器。
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
from dotenv import load_dotenv  # noqa: E402
from openai import OpenAI  # noqa: E402
from score_kt_agent_physics_long_teaching_v4 import (  # noqa: E402
    cluster_bootstrap_ci,
    score_query,
)

DATA = ROOT / "data" / "evaluation" / "kt_agent_physics_long_teaching_v4" / "dataset.json"
SYSTEM_PROMPT = (
    "你是初中物理教学助手。请仅依据提供的记忆上下文回答教师的问题；"
    "上下文不足时明确说明不能确定，不要编造。回答要具体、可核查："
    "涉及学生表现时，写明物理概念、错误表现或判断依据、具体课次和可执行教学建议；"
    "优先使用上下文中的原文措辞，控制在400字以内。"
)
_LOCK = threading.Lock()
_PRINT_LOCK = threading.Lock()


def make_client(timeout: int = 90, provider: str = "main", model_override: str = ""):
    load_dotenv(ROOT / ".env")
    if provider == "siliconflow":
        base = os.getenv("SILICONFLOW_BASE_URL")
        key = os.getenv("SILICONFLOW_API_KEY")
        model = model_override or os.getenv("COACH_MODEL")
    else:
        base = os.getenv("BASE_URL")
        key = os.getenv("API_KEY")
        model = model_override or os.getenv("MODEL")
    if not (base and key and model):
        raise RuntimeError(f"缺少 {provider} 的 base/key/model 配置")
    return OpenAI(base_url=base, api_key=key, timeout=timeout, max_retries=0), model


def ask(client, model: str, context: str, question: str, max_tokens: int,
        retries: int = 5, extra_body: dict | None = None) -> str:
    user = f"记忆上下文：\n{context}\n\n教师问题：{question}\n\n回答："
    last = None
    for attempt in range(retries):
        try:
            kwargs = dict(
                model=model,
                temperature=0,
                max_tokens=max_tokens,
                messages=[
                    {"role": "system", "content": SYSTEM_PROMPT},
                    {"role": "user", "content": user},
                ],
            )
            if extra_body:
                kwargs["extra_body"] = extra_body
            resp = client.chat.completions.create(**kwargs)
            content = (resp.choices[0].message.content or "").strip()
            if not content:
                last = RuntimeError(f"empty content finish_reason={resp.choices[0].finish_reason}")
                if attempt < retries - 1:
                    time.sleep(2 * (attempt + 1))
                    continue
                raise last
            return content
        except Exception as exc:  # noqa: BLE001
            last = exc
            msg = f"{type(exc).__name__}: {exc}"
            wait = 5 * (attempt + 1)
            if "429" in msg or "RateLimit" in msg or "rate" in msg.lower() or "timeout" in msg.lower():
                time.sleep(wait)
                continue
            if attempt < retries - 1:
                time.sleep(2 * (attempt + 1))
                continue
            raise
    raise RuntimeError(f"API 调用失败: {last}")


def load_done(path: Path) -> dict[str, dict]:
    done: dict[str, dict] = {}
    if not path.exists():
        return done
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        try:
            row = json.loads(line)
        except ValueError:
            continue
        if row.get("answer") and not row.get("error"):
            done[f"{row['system']}::{row['query_id']}"] = row
    return done


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--contexts", default=str(ROOT / "reports/v4_memory_protocol/full_20cases_contexts.json"))
    ap.add_argument("--out-dir", default=str(ROOT / "reports/v4_memory_protocol"))
    ap.add_argument("--systems", default="bm25,recent,elm_offline,reme_native,grepmem_grep")
    ap.add_argument("--workers", type=int, default=6)
    ap.add_argument("--max-tokens", type=int, default=2048)
    ap.add_argument("--provider", choices=["main", "siliconflow"], default="main")
    ap.add_argument("--model", default="", help="覆盖模型名；为空则用 provider 对应的环境变量")
    ap.add_argument("--limit", type=int, default=0, help="仅用于 smoke test：每个系统只跑前 N 条")
    ap.add_argument("--fresh", action="store_true", help="忽略已有 answers JSONL")
    ap.add_argument("--no-think", action="store_true",
                    help="对 SiliconFlow Qwen3 等模型关闭 thinking（extra_body.enable_thinking=false）")
    args = ap.parse_args()

    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    contexts = json.loads(Path(args.contexts).read_text(encoding="utf-8"))
    dataset = json.loads(DATA.read_text(encoding="utf-8"))
    qmap = {}
    case_of = {}
    for case in dataset["cases"]:
        for q in case["queries"]:
            qmap[q["id"]] = q
            case_of[q["id"]] = case["id"]

    systems = [s.strip() for s in args.systems.split(",") if s.strip()]
    jobs = []
    for s in systems:
        rows = contexts["rows"].get(s, [])
        if args.limit > 0:
            rows = rows[: args.limit]
        for r in rows:
            jobs.append((s, r))

    ans_path = out_dir / ("answers_v4_smoke.jsonl" if args.limit > 0 else "answers_v4.jsonl")
    if args.fresh and ans_path.exists():
        ans_path.unlink()
    done = load_done(ans_path)
    pending = [(s, r) for s, r in jobs if f"{s}::{r['query_id']}" not in done]
    client, model = make_client(provider=args.provider, model_override=args.model)
    extra_body = {"enable_thinking": False} if args.no_think else None
    print(json.dumps({"provider": args.provider, "model": model, "systems": systems, "total_jobs": len(jobs),
                      "already_done": len(jobs) - len(pending), "pending": len(pending),
                      "workers": args.workers}, ensure_ascii=False), flush=True)

    t0 = time.time()
    if pending:
        ans_path.parent.mkdir(parents=True, exist_ok=True)
        fh = ans_path.open("a", encoding="utf-8")

        def work(system: str, row: dict) -> dict:
            qid = row["query_id"]
            q = qmap[qid]
            t = time.time()
            rec = {"system": system, "query_id": qid, "case_id": case_of[qid],
                   "category": row.get("category", q.get("category")), "model": model}
            try:
                ans = ask(client, model, row.get("delivered_text", ""), q["query"], args.max_tokens,
                          extra_body=extra_body)
                rec["answer"] = ans
                rec["error"] = ""
            except Exception as exc:  # noqa: BLE001
                rec["answer"] = ""
                rec["error"] = f"{type(exc).__name__}: {exc}"
            rec["latency"] = round(time.time() - t, 2)
            with _LOCK:
                fh.write(json.dumps(rec, ensure_ascii=False) + "\n")
                fh.flush()
                os.fsync(fh.fileno())
            return rec

        with ThreadPoolExecutor(max_workers=max(1, args.workers)) as ex:
            futs = [ex.submit(work, s, r) for s, r in pending]
            completed = 0
            errors = 0
            for fut in as_completed(futs):
                rec = fut.result()
                completed += 1
                if rec.get("error"):
                    errors += 1
                if completed % 10 == 0 or completed == len(futs):
                    print(json.dumps({"progress": completed, "pending_total": len(futs),
                                      "errors": errors, "elapsed_s": round(time.time() - t0, 1)},
                                     ensure_ascii=False), flush=True)
        fh.close()

    # 重新读取全部结果并评分
    done = load_done(ans_path)
    all_predictions = {s: {} for s in systems}
    for s, r in jobs:
        rec = done.get(f"{s}::{r['query_id']}")
        if rec:
            all_predictions[s][r["query_id"]] = rec["answer"]
    score_report = {"model": model, "n_systems": len(systems), "systems": {}}
    for s in systems:
        preds = all_predictions[s]
        (out_dir / f"predictions_{s}.json").write_text(
            json.dumps({"model": model, "answers": preds}, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
        wanted_qids = {r["query_id"] for sys_name, r in jobs if sys_name == s}
        rows, case_scores = [], {}
        for case in dataset["cases"]:
            for q in case["queries"]:
                qid = q["id"]
                if qid not in wanted_qids:
                    continue
                ans = preds.get(qid, "")
                r = score_query(q, ans)
                rows.append({"query_id": qid, "case_id": case["id"], "category": q["category"],
                             "score": round(r["score"], 2), "answer": ans, "detail": r["detail"]})
                case_scores.setdefault(case["id"], []).append(r["score"])
        if not rows:
            continue
        overall = sum(x["score"] for x in rows) / len(rows)
        by_cat = {}
        for cat in sorted({x["category"] for x in rows}):
            sub = [x["score"] for x in rows if x["category"] == cat]
            by_cat[cat] = {"n": len(sub), "score": round(sum(sub) / len(sub), 2)}
        case_means = {cid: round(sum(v) / len(v), 2) for cid, v in case_scores.items()}
        score_report["systems"][s] = {
            "n_queries": len(rows),
            "answered": sum(1 for x in rows if x["answer"]),
            "overall_score": round(overall, 2),
            "ci95": cluster_bootstrap_ci(case_scores),
            "by_category": by_cat,
            "case_means": case_means,
            "prediction_file": str(out_dir / f"predictions_{s}.json"),
            "rows": rows,
        }
    (out_dir / ("full_20cases_scores_smoke.json" if args.limit > 0 else "full_20cases_scores.json")).write_text(
        json.dumps(score_report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    summary = {
        "model": model,
        "systems": {s: {k: v for k, v in d.items() if k not in ("rows", "case_means", "prediction_file")}
                    for s, d in score_report["systems"].items()},
    }
    print(json.dumps(summary, ensure_ascii=False, indent=2), flush=True)


if __name__ == "__main__":
    main()