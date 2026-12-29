"""LongMemEval 公开跨会话记忆基准的检索适配器。

本脚本只评估证据检索，不调用 LLM 作答，因此输出的是 support-session
Recall@K 和 gold-answer exact-in-context，不是端到端 QA 准确率。

输入：LongMemEval 官方 JSON（如 longmemeval_s.json）。数据文件由使用者自行
从官方项目获取；本脚本不下载、不覆盖原始基准数据。

运行：
    python scripts/elm_public_memory_eval.py --data path/to/longmemeval_s.json
"""
from __future__ import annotations

import argparse
from datetime import datetime
import json
import math
import re
import sys
import tempfile
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from kt.elm.experience import ExperienceStore  # noqa: E402


_WORD_RE = re.compile(r"[\u4e00-\u9fff]|[A-Za-z0-9_]+")


def _read_rows(path: Path) -> list[dict]:
    raw = json.loads(path.read_text("utf-8"))
    if isinstance(raw, dict):
        for key in ("data", "examples", "questions"):
            if isinstance(raw.get(key), list):
                raw = raw[key]
                break
    if not isinstance(raw, list):
        raise ValueError("Expected a JSON list of LongMemEval examples")
    return [x for x in raw if isinstance(x, dict)]


def _turn_text(turn: Any) -> str:
    if isinstance(turn, str):
        return turn
    if isinstance(turn, dict):
        role = str(turn.get("role") or turn.get("speaker") or "")
        text = turn.get("content") or turn.get("text") or turn.get("utterance") or ""
        if isinstance(text, list):
            text = " ".join(str(x.get("text") or "") if isinstance(x, dict) else str(x) for x in text)
        return f"{role}: {text}".strip(": ")
    return str(turn)


def _sessions(row: dict) -> list[dict]:
    values = row.get("haystack_sessions") or row.get("sessions") or []
    ids = row.get("haystack_session_ids") or row.get("session_ids") or []
    dates = row.get("haystack_dates") or row.get("session_dates") or []
    out = []
    for i, item in enumerate(values):
        if isinstance(item, dict):
            turns = item.get("dialogue") or item.get("turns") or item.get("messages") or [item]
            sid = item.get("session_id") or item.get("id")
            date = item.get("date") or item.get("timestamp")
        else:
            turns, sid, date = item, None, None
        if not isinstance(turns, list):
            turns = [turns]
        sid = str(sid or (ids[i] if i < len(ids) else i))
        date = str(date or (dates[i] if i < len(dates) else ""))
        messages = [t for t in (_turn_text(x) for x in turns) if t.strip()]
        text = "\n".join(messages).strip()
        out.append({"id": sid, "date": date, "text": text, "messages": messages})
    return out


def _parse_date(value: str) -> datetime | None:
    value = str(value or "").strip()
    if not value:
        return None
    for fmt in ("%Y/%m/%d (%a) %H:%M", "%Y-%m-%dT%H:%M:%S",
                "%Y-%m-%d %H:%M:%S", "%Y-%m-%d"):
        try:
            return datetime.strptime(value, fmt)
        except ValueError:
            continue
    raise ValueError(f"Unrecognized LongMemEval date: {value!r}")


def _targets(row: dict) -> set[str]:
    raw = row.get("answer_session_ids") or row.get("support_session_ids") or []
    if isinstance(raw, str):
        raw = [raw]
    return {str(x) for x in raw if x is not None}


def _tokens(text: str) -> list[str]:
    return [x.lower() for x in _WORD_RE.findall(str(text or "")) if x.strip()]


def _bm25(query: str, docs: list[dict]) -> list[dict]:
    q = set(_tokens(query))
    if not docs:
        return []
    tokenized = [_tokens(d["text"]) for d in docs]
    avgdl = sum(map(len, tokenized)) / max(1, len(tokenized))
    df: dict[str, int] = {}
    for toks in tokenized:
        for tok in set(toks):
            df[tok] = df.get(tok, 0) + 1
    scored = []
    n = len(docs)
    for doc, toks in zip(docs, tokenized):
        tf: dict[str, int] = {}
        for tok in toks:
            tf[tok] = tf.get(tok, 0) + 1
        score = 0.0
        for term in q:
            freq = tf.get(term, 0)
            if not freq:
                continue
            idf = math.log(1 + (n - df.get(term, 0) + 0.5) / (df.get(term, 0) + 0.5))
            score += idf * freq * 2.2 / (freq + 1.2 * (0.25 + 0.75 * len(toks) / max(1.0, avgdl)))
        scored.append((score, doc))
    return [d for _, d in sorted(scored, key=lambda x: (-x[0], x[1]["id"]))]


def _experience_rank(store: ExperienceStore, sid: str, query: str, now: int) -> list[dict]:
    # ExperienceStore is the ELM ReMe-style experience layer; encode each source
    # session as a neutral observation so utility is held constant for this test.
    # This isolates retrieval rather than claiming experience learning from QA labels.
    return store.retrieve(sid, query, k=10_000, min_utility=0.0, now=now)


def _json_object(text: str) -> dict:
    try:
        value = json.loads(text)
        return value if isinstance(value, dict) else {}
    except json.JSONDecodeError:
        match = re.search(r"\{[^{}]*\}", text, re.S)
        if not match:
            return {}
        try:
            value = json.loads(match.group(0))
            return value if isinstance(value, dict) else {}
        except json.JSONDecodeError:
            return {}


def evaluate(path: Path, out_dir: Path, k_values: tuple[int, ...] = (1, 3, 5), *,
             live_llm: bool = False, limit: int | None = None,
             top_k: int = 5, context_chars: int = 0,
             model: str | None = None, base_url: str | None = None,
             max_completion_tokens: int | None = None,
             sample_per_type: int | None = None) -> dict:
    rows = _read_rows(path)
    if sample_per_type is not None:
        grouped: dict[str, list[dict]] = {}
        for row in rows:
            grouped.setdefault(str(row.get("question_type") or "unknown"), []).append(row)
        rows = [row for kind in sorted(grouped) for row in grouped[kind][:max(0, sample_per_type)]]
    elif limit is not None:
        rows = rows[:max(0, int(limit))]
    client = None
    model_name = ""
    if live_llm:
        if not ((limit is not None and limit > 0) or (sample_per_type is not None and sample_per_type > 0)):
            raise ValueError("--live-llm requires --limit or --sample-per-type to avoid an accidental full-benchmark API run")
        from kt.core.config import ConfigStore, LLMClient
        config = ConfigStore()
        if model:
            config.data.model = model
        if base_url:
            config.data.base_url = base_url
        if not config.configured():
            raise RuntimeError("模型未配置。请先在 KT-Agent 的模型设置中配置可用的对话模型。")
        client = LLMClient(config.data)
        model_name = str(config.data.model)
    results: dict[str, dict[str, Any]] = {}
    system_names = ("no_memory", "recency", "bm25", "experience_adapter")
    per_system = {name: {k: [] for k in k_values} for name in system_names}
    answer_hits = {name: [] for name in per_system}
    answer_scores = {name: [] for name in per_system}
    answerable_scores = {name: [] for name in per_system}
    unsupported_scores = {name: [] for name in per_system}
    answer_type_scores = {name: {} for name in per_system}
    context_sizes = {name: [] for name in per_system}
    retrieval_scored = 0
    qa_scored = 0
    skipped = 0

    with tempfile.TemporaryDirectory(prefix="elm_public_eval_") as temp:
        exp_store = ExperienceStore(Path(temp))
        for row_index, row in enumerate(rows):
            docs = _sessions(row)
            targets = _targets(row)
            question = str(row.get("question") or row.get("query") or "").strip()
            if not docs or not question:
                skipped += 1
                continue
            question_date = _parse_date(row.get("question_date", ""))
            if question_date:
                docs = [d for d in docs if not d["date"] or
                        (_parse_date(d["date"]) is not None and _parse_date(d["date"]) <= question_date)]
                docs.sort(key=lambda d: _parse_date(d["date"]) or datetime.min)
            targets &= {d["id"] for d in docs}
            if not docs:
                skipped += 1
                continue
            answerable = bool(targets)
            sid = f"q_{row.get('question_id') or row.get('id') or row_index}"
            answer = str(row.get("answer") or "").strip()

            for i, doc in enumerate(docs):
                # First user turn is the trigger; assistant response and remaining
                # session text form the action/outcome payload used by ELM retrieval.
                turns = [x for x in doc["text"].splitlines() if x.strip()]
                trigger = (turns[0] if turns else doc["text"])[:240] or f"session {i}"
                action = (turns[1] if len(turns) > 1 else doc["text"])[:240] or "session content"
                exp_store.learn(sid, trigger=trigger, action=action,
                                outcome=doc["text"][:300] or "session observation",
                                success=None, evidence=[doc["id"]], ts=i + 1,
                                source="public_benchmark_session", content=doc["text"],
                                source_key=doc["id"])

            recency = list(reversed(docs))
            lexical = _bm25(question, docs)
            exp_rank = _experience_rank(exp_store, sid, question, len(docs) + 1)
            id_to_doc = {d["id"]: d for d in docs}
            ranks = {
                "no_memory": [],
                "recency": recency,
                "bm25": lexical,
                "experience_adapter": [id_to_doc[evidence] for exp in exp_rank
                                       for evidence in (exp.get("provenance") or []) if evidence in id_to_doc],
            }
            # One question contributes to the metric only once, even if duplicate
            # provenance causes a source session to appear in multiple memories.
            for name, ranked in ranks.items():
                unique, seen = [], set()
                for doc in ranked:
                    if doc["id"] not in seen:
                        unique.append(doc)
                        seen.add(doc["id"])
                ranks[name] = unique
                if answerable:
                    answer_hits[name].append(any(answer and answer.casefold() in d["text"].casefold()
                                                 for d in unique[:5]))
                    for k in k_values:
                        retrieved = {d["id"] for d in unique[:k]}
                        per_system[name][k].append(len(retrieved & targets) / len(targets))
                context = "\n\n".join(
                    f"[session {d['id']} | {d['date']}]\n{d['text']}"
                    for d in unique[:max(0, int(top_k))]
                )
                if context_chars > 0:
                    context = context[:int(context_chars)]
                context_sizes[name].append(len(context))
                if client is not None:
                    response = client.chat([
                        {"role": "system", "content": (
                            "Answer the user's question using only the supplied conversation evidence. "
                            "If the evidence is insufficient, say so. Answer in one or two short sentences."
                        )},
                        {"role": "user", "content": f"Question: {question}\n\nConversation evidence:\n{context or '(no memory retrieved)'}"},
                    ], temperature=0, max_tokens=max_completion_tokens, timeout=300)
                    judge_raw = client.chat([
                        {"role": "system", "content": (
                            "Judge whether the proposed answer is supported and answers the question "
                            "according to the reference answer. Accept semantically equivalent answers. "
                            "Return only JSON: {\"correct\": true} or {\"correct\": false}."
                        )},
                        {"role": "user", "content": (
                            f"Question type: {row.get('question_type', 'unknown')}\n"
                            f"Question: {question}\nReference answer: {answer}\nProposed answer: {response}"
                        )},
                    ], temperature=0, max_tokens=max_completion_tokens, timeout=300)
                    judged = _json_object(judge_raw).get("correct") is True
                    answer_scores[name].append(judged)
                    (answerable_scores if answerable else unsupported_scores)[name].append(judged)
                    question_type = str(row.get("question_type") or "unknown")
                    answer_type_scores[name].setdefault(question_type, []).append(judged)
            if answerable:
                retrieval_scored += 1
            if client is not None:
                qa_scored += 1

    for name in per_system:
        results[name] = {
            f"support_recall@{k}": round(sum(per_system[name][k]) / max(1, len(per_system[name][k])), 4)
            for k in k_values if per_system[name][k]
        }
        results[name]["answerable_support_questions"] = len(answer_hits[name])
        results[name]["gold_answer_exact_in_top5"] = round(
            sum(answer_hits[name]) / max(1, len(answer_hits[name])), 4)
        results[name]["mean_context_chars"] = round(
            sum(context_sizes[name]) / max(1, len(context_sizes[name])), 1)
        if client is not None:
            results[name]["llm_judged_answer_accuracy"] = round(
                sum(answer_scores[name]) / max(1, len(answer_scores[name])), 4)
            results[name]["llm_judged_answerable_accuracy"] = round(
                sum(answerable_scores[name]) / max(1, len(answerable_scores[name])), 4)
            results[name]["llm_judged_no_support_abstention_accuracy"] = round(
                sum(unsupported_scores[name]) / max(1, len(unsupported_scores[name])), 4)
            results[name]["llm_judged_accuracy_by_type"] = {
                kind: round(sum(values) / len(values), 4)
                for kind, values in sorted(answer_type_scores[name].items()) if values
            }
    payload = {
        "benchmark": "LongMemEval",
        "evaluation_scope": "retrieval_and_qa" if live_llm else "retrieval_only",
        "questions_total": len(rows),
        "retrieval_questions_scored": retrieval_scored,
        "qa_questions_scored": qa_scored,
        "questions_skipped": skipped,
        "k_values": list(k_values),
        "answer_generation": "configured_llm" if live_llm else "disabled",
        "model": model_name,
        "max_completion_tokens": max_completion_tokens,
        "live_llm_calls": qa_scored * len(system_names) * 2 if live_llm else 0,
        "unanswerable_questions_without_support_labels": sum(not _targets(row) for row in rows),
        "answerable_questions": retrieval_scored,
        "systems_under_test": "generic retrieval/experience adapters; not the production ELM bundle retriever",
        "systems": results,
        "limitations": [
            "未启用 live-llm 时只测支持会话检索，不代表端到端 QA 准确率。",
            "gold-answer exact-in-context 是严格字符串检查，可能漏掉释义表达。",
            "实时问答和判定共用当前配置的同一个模型，存在裁判偏差；正式报告应人工抽查逐题结果。",
            "LongMemEval 的问题和支持会话标签由公开基准提供；本脚本不改变原始划分。",
        ],
    }
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "public_memory_eval.json").write_text(json.dumps(payload, ensure_ascii=False, indent=2), "utf-8")
    headers = ["系统", *(f"Recall@{k}" for k in k_values), "Gold 原文命中@5", "平均上下文字符数"]
    if client is not None:
        headers.append("LLM 判定准确率")
    lines = ["# LongMemEval 公开记忆基准适配结果", "",
             f"评测范围：{'跨会话检索与回答' if client is not None else '跨会话支持证据检索'}；"
             f"数据 {len(rows)} 题，可评分支持会话 {retrieval_scored} 题，模型问答 {qa_scored} 题，跳过 {skipped} 题。",
             "无 live-llm 时不报告端到端问答准确率。", "", "| " + " | ".join(headers) + " |",
             "|---|" + "---:|" * (len(headers) - 1)]
    for name, metrics in results.items():
        cells = [f"{metrics.get(f'support_recall@{k}', float('nan')):.4f}" for k in k_values]
        cells.append(f"{metrics['gold_answer_exact_in_top5']:.4f}")
        cells.append(f"{metrics['mean_context_chars']:.1f}")
        if client is not None:
            cells.append(f"{metrics['llm_judged_answer_accuracy']:.4f}")
        lines.append(f"| {name} | " + " | ".join(cells) + " |")
    (out_dir / "public_memory_eval.md").write_text("\n".join(lines) + "\n", "utf-8")
    return payload


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", required=True, help="Path to official LongMemEval JSON")
    ap.add_argument("--out", default=str(ROOT / "reports" / "elm"))
    ap.add_argument("--k", type=int, nargs="+", default=[1, 3, 5])
    ap.add_argument("--limit", type=int, help="Evaluate only the first N examples; required with --live-llm")
    ap.add_argument("--live-llm", action="store_true", help="Generate and judge answers with KT-Agent's configured model")
    ap.add_argument("--top-k", type=int, default=5, help="Maximum retrieved sessions in each answer context")
    ap.add_argument("--context-chars", type=int, default=0, help="Optional context character cap; 0 keeps retrieved sessions intact")
    ap.add_argument("--model", help="本次实验模型名，不修改项目持久配置")
    ap.add_argument("--base-url", help="本次实验 OpenAI-compatible endpoint，不修改项目持久配置")
    ap.add_argument("--max-completion-tokens", type=int, help="可选：显式设置生成上限；默认使用服务端行为")
    ap.add_argument("--sample-per-type", type=int, help="按 LongMemEval 题型各抽 N 题；适合控制实时模型试跑规模")
    args = ap.parse_args()
    result = evaluate(Path(args.data), Path(args.out), tuple(sorted(set(args.k))),
                      live_llm=args.live_llm, limit=args.limit,
                      top_k=args.top_k, context_chars=args.context_chars,
                      model=args.model, base_url=args.base_url,
                      max_completion_tokens=args.max_completion_tokens,
                      sample_per_type=args.sample_per_type)
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
