"""Evaluate production ELM against history/BM25/LLM-summary on authored cases.

Default mode validates data and produces actual retrieval traces without claiming
LLM performance. --live runs only the selected split. Test is never the default.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
import time
import threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from kt.elm.service import ELMService
from scripts.elm_public_memory_eval import _bm25, _json_object

DATA = ROOT / "data/evaluation/education_memory_v1"
ARMS = ("full_history", "bm25", "rolling_summary", "elm", "no_memory")


def read(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def save(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def validate(data: Path) -> dict:
    all_ids, concepts = set(), {}
    for split in ("dev", "test"):
        cases = read(data / f"{split}.cases.json")
        refs = {r["id"]: r for r in read(data / f"{split}.references.json")}
        concepts[split] = {c["concept"] for c in cases}
        assert len(refs) == len(cases)
        for c in cases:
            assert c["id"] not in all_ids
            all_ids.add(c["id"])
            assert c["split"] == split
            assert "gold" not in c and "diagnosis" not in c
            events = c["events"]
            event_ids = {e["ref"] for e in events}
            assert len(event_ids) == len(events)
            assert all(e["ts"] < c["query_ts"] for e in events)
            for e in events:
                if e["type"] == "evidence_retract":
                    assert e["payload"]["event_ref"] in event_ids
            ref = refs[c["id"]]
            assert ref["diagnosis"] in c["interpretations"]
            assert ref["action"] in c["actions"]
            for group in ref["required_evidence_groups"]:
                assert group and set(group) <= event_ids
            assert set(ref["allowed_evidence"]) <= event_ids
    assert concepts["dev"].isdisjoint(concepts["test"])
    return {"valid": True, "cases": len(all_ids), "disjoint_concepts": True,
            "independently_reviewed": read(data / "manifest.json")["independently_reviewed"]}


def replay(c: dict, root: Path) -> tuple[ELMService, dict]:
    svc = ELMService(root=root, enabled=True)
    id_map, prior_session = {}, None
    for row in c["events"]:
        if prior_session is not None and row["session"] != prior_session:
            svc.consolidate(c["student_id"], now=row["ts"] - 1)
        payload = dict(row["payload"])
        if row["type"] == "evidence_retract":
            payload["event_id"] = id_map[payload.pop("event_ref")]
        event = svc.write(c["student_id"], row["type"], payload,
                          session=row["session"], ts=row["ts"], source=row["source"])
        id_map[row["ref"]] = event["id"]
        prior_session = row["session"]
    svc.consolidate(c["student_id"], now=c["query_ts"])
    return svc, id_map


def event_docs(c):
    return [{"id": e["ref"], "date": e["ts"], "session": e["session"],
             "text": json.dumps({"evidence_id": e["ref"], "type": e["type"],
                                  "session": e["session"], "timestamp": e["ts"],
                                  "payload": e["payload"]}, ensure_ascii=False)}
            for e in c["events"]]


def elm_context(c, svc, ids):
    """Use the actual production bundle. Only replace internal IDs with fixture IDs."""
    bundle = svc.bundle(c["student_id"], {"concepts": [c["concept"]]},
                        consumer="tutor", now=c["query_ts"])
    inverse = {v: k for k, v in ids.items()}
    items = []
    for key in ("beliefs", "facts", "episodes"):
        for item in bundle[key]:
            items.append({"type": key, "text": item["text"],
                          "evidence_ids": [inverse[p] for p in item.get("provenance", []) if p in inverse]})
    return json.dumps(items, ensure_ascii=False), bundle


def cached_chat(client, messages, cache_dir):
    key = hashlib.sha256(json.dumps({"model": client.cfg.model, "url": client.cfg.base_url,
        "messages": messages, "temperature": 0, "thinking": "server_default", "output_limit": None},
        ensure_ascii=False, sort_keys=True).encode()).hexdigest()
    path = cache_dir / f"{key}.json"
    if path.exists():
        value = read(path)
        return value["response"], value["elapsed_seconds"], True
    started = time.perf_counter()
    # Do not override thinking or output length. The service enforces its context window.
    answer = client.chat(messages, temperature=0, timeout=300)
    elapsed = round(time.perf_counter() - started, 3)
    save(path, {"response": answer, "elapsed_seconds": elapsed})
    return answer, elapsed, False


def summary_context(c, client, cache):
    summary = ""
    sessions = list(dict.fromkeys(e["session"] for e in c["events"]))
    for session in sessions:
        docs = [d["text"] for d in event_docs(c) if d["session"] == session]
        summary, _, _ = cached_chat(client, [
            {"role": "system", "content": (
                "整理学习记录为可跨会话使用的摘要。保留知识点、具体错误、独立成功和提示情况、"
                "时间先后、撤销的证据及证据编号。不得推测不存在的状态；被更正的信息要注明历史有效性。"
                "不要回答任何后续测试问题。")},
            {"role": "user", "content": f"之前摘要：{summary}\n本次会话记录：\n" + "\n".join(docs)},
        ], cache)
    return summary


def prompt(c, context):
    # Deliberately whitelist input fields: no category, split, reference labels or rationale.
    return [
        {"role": "system", "content": (
            "你是物理学习辅导助手。只根据提供的学习记录判断该学生的当前情况，"
            "历史错误不自动等于当前错误；已撤销的记录不能继续作为有效错误证据。"
            "区分学生自述、教师记录、独立作答和阅读行为，证据不足时明确选择证据不足。"
            "输出一个JSON对象，字段 diagnosis、action、evidence_ids、reason。"
            "diagnosis和action必须来自用户列出的选项，evidence_ids只写支持判断的事件编号。")},
        {"role": "user", "content": json.dumps({
            "question": c["query"], "diagnosis_options": c["interpretations"],
            "action_options": c["actions"], "memory": context}, ensure_ascii=False)},
    ]


def score(pred, ref, visible_ids):
    citations = pred.get("evidence_ids")
    citations = {str(x) for x in citations} if isinstance(citations, list) else set()
    groups = [set(g) for g in ref["required_evidence_groups"]]
    # This is agreement with authored reference evidence, not an LLM judgment of entailment.
    coverage = sum(bool(g & citations) for g in groups) / len(groups) if groups else None
    return {
        "diagnosis_correct": pred.get("diagnosis") == ref["diagnosis"],
        "action_correct": pred.get("action") == ref["action"],
        "joint_correct": pred.get("diagnosis") == ref["diagnosis"] and pred.get("action") == ref["action"],
        "reference_evidence_coverage": coverage,
        "citation_id_validity": len(citations & visible_ids) / len(citations) if citations else None,
        "unsupported_specific_diagnosis": ref["diagnosis"] == "insufficient_evidence" and
            pred.get("diagnosis") in ("pattern_a", "pattern_b", "recent_independent_success"),
        "repeats_outdated_diagnosis": ref["diagnosis"] in ("recent_independent_success", "insufficient_evidence")
            and pred.get("diagnosis") in ("pattern_a", "pattern_b"),
    }


def write_report(out: Path, manifest: dict, metrics: dict, rows: list[dict]) -> None:
    lines = ["# 教育记忆开发实验记录", "",
             "这些结果仅表示与未经独立审核的人工构造参考标注的一致性。不得作为已验证的教学效果或系统优越性结论。",
             "", f"集合：{manifest['split']}；模型：{manifest['model']}；模式：{manifest['mode']}。",
             "使用真实 ELM 写入、巩固、撤销和 bundle 检索；未关闭模型思考，未指定生成上限。",
             "", "| 组别 | 完成数 | 执行错误 | 格式错误 | 判断一致率 | 动作一致率 | 联合一致率 |",
             "|---|---:|---:|---:|---:|---:|---:|"]
    def percent(value):
        return "—" if value is None else f"{100 * value:.1f}%"
    for arm, metric in metrics.items():
        lines.append(f"| {arm} | {metric['completed']}/{metric['attempted']} | {metric['execution_errors']} | "
                     f"{metric['invalid_schema']} | {percent(metric.get('diagnosis_correct'))} | "
                     f"{percent(metric.get('action_correct'))} | {percent(metric.get('joint_correct'))} |")
    lines += ["", "## 情境分组（联合一致率）", "",
              "同一知识点有多个相关情境，不能将它们当作相互独立的学生样本。", "",
              "| 情境 | " + " | ".join(metrics) + " |",
              "|---|" + "---:|" * len(metrics)]
    for category in sorted({r["category"] for r in rows}):
        cells = []
        for arm in metrics:
            sample = [r for r in rows if r["category"] == category and r["arm"] == arm and "scores" in r]
            cells.append(percent(sum(r["scores"]["joint_correct"] for r in sample) / len(sample)) if sample else "—")
        lines.append(f"| {category} | " + " | ".join(cells) + " |")
    lines += ["", "## 必须人工复核的问题", "",
              "- 历史重复错误是否只支持‘优先核查该错因’，还是足以支持‘当前仍有该错误’？当前案例的提问与参考标签在此存在解释空间。",
              "- 后续独立成功是否足以支持迁移验证，而不等同于永久掌握？",
              "- 引用编号真实不等于内容确实支持结论。需按原始事件审查自然语言理由。",
              "- 三条或数条短历史下，完整历史与 BM25 可能读取相同证据；这批案例尚不评价长对话压缩优势。",
              "- 不根据本次分数修改留出集。独立复核后若需改变标签规范，记录新版本与原因。",
              "", "逐条输入和输出见 rows.json；生产 ELM 返回见 traces/；运行配置与数据/代码哈希见 manifest.json。"]
    (out / "report.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


def run(args):
    validation = validate(args.data)
    cases = read(args.data / f"{args.split}.cases.json")
    references = {r["id"]: r for r in read(args.data / f"{args.split}.references.json")}
    client = None
    if args.live:
        from kt.core.config import LLMClient, ModelConfig
        client = LLMClient(ModelConfig(model=args.model, base_url=args.base_url, api_key=""))
    args.out.mkdir(parents=True, exist_ok=True)
    manifest = {"validation": validation, "split": args.split, "arms": args.arms,
                "mode": "live" if client else "trace_only", "model": args.model,
                "base_url": args.base_url, "temperature": 0,
                "thinking": "server_default", "max_completion_tokens": None,
                "context_char_cap": args.context_chars, "workers": args.workers,
                "bm25_top_k": args.top_k,
                "production_elm_sha256": {str(p.relative_to(ROOT)): hashlib.sha256(p.read_bytes()).hexdigest()
                    for p in sorted((ROOT / "kt/elm").glob("*.py"))},
                "dataset_sha256": {p.name: hashlib.sha256(p.read_bytes()).hexdigest()
                    for p in sorted(args.data.glob("*.json"))},
                "limitations": ["人工构造案例，尚未独立审核", "char上限不是精确token上限",
                                 "指标为与人工构造参考标签的一致性，不是真实学生学习增益",
                                 "显式输入错因标注，不测试自然语言错因抽取"]}
    save(args.out / "manifest.json", manifest)
    rows = []
    row_lock = threading.Lock()

    def evaluate_case(idx, c):
        svc, ids = replay(c, args.out / "isolated_memory")
        docs = event_docs(c)
        bundle_text, bundle = elm_context(c, svc, ids)
        save(args.out / "traces" / f"{c['id']}.json", {"event_map": ids, "bundle": bundle})
        for arm in args.arms:
            if arm == "full_history":
                context = "\n".join(d["text"] for d in docs)
            elif arm == "bm25":
                context = "\n".join(d["text"] for d in _bm25(c["query"], docs)[:args.top_k])
            elif arm == "elm":
                context = bundle_text
            elif arm == "rolling_summary":
                try:
                    context = summary_context(c, client, args.out / "cache") if client else "[摘要需调用模型，trace模式未生成]"
                except Exception as exc:
                    row = {"case_id": c["id"], "category": c["category"], "arm": arm,
                           "execution_error": {"phase": "summarization", "type": type(exc).__name__,
                                               "message": str(exc)[:300]}}
                    with row_lock:
                        rows.append(row)
                        save(args.out / "rows.json", sorted(rows, key=lambda r: (r["case_id"], r["arm"])))
                    print(f"[{idx + 1}/{len(cases)}] {c['id']} {arm}: summarization_error", flush=True)
                    continue
            else:
                context = ""
            original_len = len(context)
            if args.context_chars:
                context = context[:args.context_chars]
            visible = {e["ref"] for e in c["events"] if e['ref'] in context}
            row = {"case_id": c["id"], "category": c["category"], "arm": arm,
                   "context_chars": len(context), "context_truncated": original_len > len(context),
                   "context": context}
            if client:
                try:
                    response, elapsed, cached = cached_chat(client, prompt(c, context), args.out / "cache")
                    pred = _json_object(response)
                    valid = (pred.get("diagnosis") in c["interpretations"] and
                             pred.get("action") in c["actions"] and isinstance(pred.get("evidence_ids"), list))
                    row.update(response=response, prediction=pred, schema_valid=valid,
                               elapsed_seconds=elapsed, cached=cached,
                               scores=score(pred, references[c["id"]], visible))
                except Exception as exc:
                    row["execution_error"] = {"type": type(exc).__name__, "message": str(exc)[:300]}
            with row_lock:
                rows.append(row)
                save(args.out / "rows.json", sorted(rows, key=lambda r: (r["case_id"], r["arm"])))
            print(f"[{idx + 1}/{len(cases)}] {c['id']} {arm}: " +
                  (str(row.get('scores', {}).get('joint_correct')) if client else 'trace'), flush=True)

    with ThreadPoolExecutor(max_workers=args.workers) as executor:
        list(executor.map(lambda pair: evaluate_case(*pair), enumerate(cases)))
    metrics = {}
    for arm in args.arms:
        arm_rows = [r for r in rows if r["arm"] == arm]
        completed = [r for r in arm_rows if "scores" in r]
        metric = {"attempted": len(arm_rows), "completed": len(completed),
                  "execution_errors": sum("execution_error" in r for r in arm_rows),
                  "invalid_schema": sum(not r["schema_valid"] for r in completed)}
        if completed:
            for key in completed[0]["scores"]:
                values = [r["scores"][key] for r in completed if r["scores"][key] is not None]
                metric[key] = sum(values) / len(values) if values else None
        metrics[arm] = metric
    save(args.out / "metrics.json", {"manifest": manifest, "metrics": metrics})
    write_report(args.out, manifest, metrics, rows)
    return metrics


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=DATA)
    parser.add_argument("--split", choices=("dev", "test"), default="dev")
    parser.add_argument("--out", type=Path, default=ROOT / "reports/elm/education_memory_v1_dev")
    parser.add_argument("--arms", nargs="+", choices=ARMS, default=list(ARMS))
    parser.add_argument("--live", action="store_true")
    parser.add_argument("--workers", type=int, choices=(1, 2, 3), default=1)
    parser.add_argument("--context-chars", type=int, default=12000)
    parser.add_argument("--top-k", type=int, default=5, help="BM25 event retrieval count")
    parser.add_argument("--model", default="qwen3.8-27b")
    parser.add_argument("--base-url", default="http://172.16.41.254:30199/v1")
    parsed = parser.parse_args()
    if parsed.context_chars < 0:
        parser.error("--context-chars must be nonnegative; 0 means no harness cap")
    print(json.dumps(run(parsed), ensure_ascii=False, indent=2))
