"""v2 fixed-history checkpoint experiment. Development only by default.

Structured annotations and raw history are available equally across memory arms.
ELM consumes the actual service write/consolidate/bundle APIs. No system mutation.
Scores are same-model rubric judgments, never presented as expert ground truth.
"""
from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
from pathlib import Path
import re
import sys
import threading
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from kt.core.config import LLMClient, ModelConfig
from kt.elm.service import ELMService
from scripts.eval_education_memory import cached_chat, save
from scripts.elm_public_memory_eval import _bm25, _json_object
from scripts.validate_education_memory_multiturn import read, validate

ARMS = ("full_history", "bm25", "rolling_summary", "elm", "no_memory")
DIMENSIONS = ("historical_fact_accuracy", "state_update", "evidence_support", "action_appropriateness")


def session_document(session, annotations):
    events = [e for e in annotations if e["session_id"] == session["id"]]
    return {"id": session["id"], "text": json.dumps({"session": session, "observations": events}, ensure_ascii=False)}


def ingest(svc, trajectory, session, annotations, source_map):
    """Replay only this visible session. No checkpoint reference labels are read."""
    sid = trajectory["student_id"]
    now = 1_780_000_000 + session["day"] * 86400
    for i, message in enumerate(session["messages"]):
        event = svc.write(sid, "tutor_turn", {"role": message["role"], "text": message["content"]},
                          session=session["id"], ts=now + i,
                          source={"app": "v2_eval", "message_id": message["id"]})
        source_map[event["id"]] = [message["id"]]
    for i, event in enumerate(e for e in annotations if e["session_id"] == session["id"]):
        payload = {k: v for k, v in event.items() if k not in
                   ("id", "type", "session_id", "day", "source_message_ids", "annotation_source", "concept")}
        payload.update(concepts=[event["concept"]], concept=event["concept"])
        if event.get("misconception_text"):
            payload["misconception_id"] = "err_" + hashlib.sha256(event["misconception_text"].encode()).hexdigest()[:10]
        if event.get("item"):
            payload["item_version"] = "authored-v2"
        result = svc.write(sid, event["type"], payload, session=session["id"],
                           ts=now + len(session["messages"]) + i,
                           source={"app": "v2_eval", "annotation_id": event["id"]})
        source_map[result["id"]] = event["source_message_ids"]
    svc.consolidate(sid, now=now + 100)


def elm_memory(svc, t, checkpoint, source_map):
    # Current course is known UI context, disclosed equally to every arm.
    day = t["sessions"][checkpoint["session_count"] - 1]["day"]
    bundle = svc.bundle(t["student_id"], {"concepts": [t["concept"]]}, consumer="tutor",
                        now=1_780_000_000 + day * 86400 + 120)
    visible = {m["id"]: m for s in t["sessions"][:checkpoint["session_count"]] for m in s["messages"]}
    mapped = []
    mids = set()
    for key in ("beliefs", "facts", "episodes"):
        for row in bundle[key]:
            sources = list(dict.fromkeys(mid for eid in row.get("provenance", []) for mid in source_map.get(eid, [])))
            assert set(sources) <= set(visible), "ELM provenance points to future messages"
            item = dict(row)
            item["message_evidence_ids"] = sources
            mapped.append(item)
            mids.update(sources)
    # Explicit evidence dereferencing: same source history as other arms, and only
    # messages cited by the production bundle. Not gold-based or BM25 fallback.
    context = {"memory_bundle": mapped, "source_messages": [visible[m] for m in visible if m in mids]}
    return json.dumps(context, ensure_ascii=False), bundle


def response_messages(concept, request, context):
    return [{"role": "system", "content": (
        "你是物理学习辅导助手。根据给出的既往记录回应当前学生请求。允许选择合理的教学路线，"
        "不要假定历史错误永远不变，也不要把辅助完成、独立成功和自称掌握混为一谈。"
        "不编造记录；证据不足时说明缺少什么。不要把整段参考讲解强加给只要一个提示的学生。"
        "输出JSON：{\"response\":\"给学生的回复\",\"memory_claims\":[{\"claim\":\"关于历史或状态的判断\","
        "\"evidence_ids\":[\"原消息编号\"]}]}。memory_claims只引用可见消息编号。")},
        {"role": "user", "content": json.dumps({"current_course": concept, "student_request": request,
                                                  "available_memory": context}, ensure_ascii=False)}]


def grade(client, cache, reference, request, answer, visible):
    # Judge sees the complete visible source transcript for independent entailment
    # checking, but does not see the arm's name or its retrieval strategy.
    messages = [{"role": "system", "content": (
        "你是教学对话评测员。根据固定可见历史和参考规则评价候选回复。参考动作不是唯一答案，"
        "等价且有根据的追问、类比、提示也可接受。不可要求沿固定措辞或路线。"
        "每个维度取0、1、2：0错误/缺失，1部分正确，2充分正确。"
        "historical_fact_accuracy检查被问及的关键历史是否覆盖且正确；"
        "state_update检查状态变化、自述与证据及不确定性；"
        "evidence_support检查编号和内容是否支持历史主张，无相关主张但任务要求历史也不能满分；"
        "action_appropriateness检查动作回应当前请求且物理上合理。"
        "输出JSON且只用以下字段：historical_fact_accuracy,state_update,evidence_support,"
        "action_appropriateness,prohibited_claims_present(布尔),reason(各维度解释)。"
        "不要因回复流畅或礼貌而替代证据检查。")},
        {"role": "user", "content": json.dumps({"visible_history": visible, "current_request": request,
            "reference_rubric": reference, "candidate": answer}, ensure_ascii=False)}]
    output, elapsed, cached = cached_chat(client, messages, cache)
    parsed = _json_object(output)
    valid = all(type(parsed.get(k)) is int and parsed[k] in (0, 1, 2) for k in DIMENSIONS)
    valid = valid and type(parsed.get("prohibited_claims_present")) is bool and "reason" in parsed
    return {"raw": output, "parsed": parsed, "schema_valid": valid,
            "elapsed_seconds": elapsed, "cached": cached}


def report(out, rows, manifest):
    metrics = {}
    for arm in manifest["arms"]:
        samples = [r for r in rows if r["arm"] == arm]
        scored = [r for r in samples if r.get("judge", {}).get("schema_valid") and r.get("answer_schema_valid")]
        metrics[arm] = {"attempted": len(samples), "scored": len(scored),
            "execution_errors": sum("execution_error" in r for r in samples),
            "invalid_answer_schema": sum(r.get("answer_schema_valid") is False for r in samples),
            "invalid_judge_schema": sum(r.get("judge", {}).get("schema_valid") is False for r in samples),
            "mean_input_chars": round(sum(r["context_chars"] for r in samples) / max(1, len(samples)), 1)}
        if scored:
            metrics[arm].update({d: round(sum(r["judge"]["parsed"][d] for r in scored) / len(scored), 3) for d in DIMENSIONS})
            metrics[arm]["prohibited_claim_rate"] = sum(r["judge"]["parsed"]["prohibited_claims_present"] for r in scored) / len(scored)
    save(out / "metrics.json", {"protocol": manifest, "metrics": metrics})
    lines = ["# v2 多轮教育记忆开发实验", "", "人工构造数据；同一模型回答和裁判；未经独立专家审核。分数是探索性模型评分，不是学习增益或客观正确率。", "",
             "每个维度范围0—2；执行失败与格式失败单独报告。模型保持默认思考及输出设置。", "",
             "| 组别 | 已评分/已尝试 | 历史事实 | 状态更新 | 证据支持 | 教学动作 | 输入字符均值 |", "|---|---:|---:|---:|---:|---:|---:|"]
    for arm, m in metrics.items():
        lines.append(f"| {arm} | {m['scored']}/{m['attempted']} | " + " | ".join(str(m.get(d, '—')) for d in DIMENSIONS) + f" | {m['mean_input_chars']} |")
    lines += ["", "生产ELM使用自身800预算的bundle，不扩大其原生检索预算；允许回读bundle所引用的源消息。其他组读取相同原始记录及标注，当前课程信息也对所有组公开。",
              "本轮只选开发集中等干扰、第一种错因次序的两条轨迹，共8个检查点。结果不能外推到完整数据集或128K上下文边界。",
              "逐条数据见rows.json；运行哈希和配置见manifest.json；源bundle见traces/。"]
    (out / "report.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    return metrics


def run(args):
    validate(args.data)
    trajectories = [t for t in read(args.data / f"{args.split}.trajectories.jsonl")
                    if t["difficulty"] == args.difficulty and t["variant"] == args.variant]
    refs = {r["checkpoint_id"]: r for r in read(args.data / f"{args.split}.references.jsonl")}
    annotations = {r["trajectory_id"]: r["events"] for r in read(args.data / f"{args.split}.event_annotations.jsonl")}
    client = LLMClient(ModelConfig(model=args.model, base_url=args.base_url, api_key="")) if args.live else None
    args.out.mkdir(parents=True, exist_ok=True)
    manifest = {"protocol": "fixed-history-multicheckpoint-v2.1", "split": args.split,
        "trajectory_ids": [t["id"] for t in trajectories], "checkpoint_count": sum(len(t["checkpoints"]) for t in trajectories),
        "arms": args.arms, "difficulty": args.difficulty, "variant": args.variant,
        "model": args.model, "base_url": args.base_url, "thinking": "server_default", "output_token_cap": None,
        "input_char_cap": None, "bm25_top_k_sessions": args.top_k, "temperature": 0,
        "mode": "live" if args.live else "trace_only", "judge": "same_model_blind_to_arm",
        "current_course_disclosed_to_all_arms": True, "evidence_condition": "authored_annotations_equal_access",
        "elm_source_dereference": "only messages cited by production bundle", "independent_review": False,
        "summary_policy": "update only at checkpoints with all newly visible sessions; no test questions or references",
        "data_hashes": json.loads((args.data / "manifest.json").read_text("utf-8"))["sha256"],
        "code_hashes": {str(p.relative_to(ROOT)): hashlib.sha256(p.read_bytes()).hexdigest()
                        for p in [Path(__file__).resolve(), *(ROOT / "kt/elm").glob("*.py")]}}
    save(args.out / "manifest.json", manifest)
    rows, lock = [], threading.Lock()
    def work(t):
        svc = ELMService(root=args.out / "memory", enabled=True)
        event_map, summary, cursor = {}, "", 0
        obs = annotations[t["id"]]
        for p in t["checkpoints"]:
            delta = t["sessions"][cursor:p["session_count"]]
            for s in delta:
                ingest(svc, t, s, obs, event_map)
            docs = [session_document(s, obs) for s in t["sessions"][:p["session_count"]]]
            delta_text = "\n".join(session_document(s, obs)["text"] for s in delta)
            cursor = p["session_count"]
            elm_text, bundle = elm_memory(svc, t, p, event_map)
            save(args.out / "traces" / f"{p['id']}.json", {"event_message_map": event_map, "bundle": bundle})
            summary_error = None
            if client and "rolling_summary" in args.arms:
                try:
                    summary, _, _ = cached_chat(client, [
                        {"role": "system", "content": "将原学习摘要与新增记录合并为持续学习摘要。保留具体表现、时间变化、提示与独立作答区别、未完成任务、学生请求及消息编号。不猜测缺失事实，不把旧错误固定成当前标签。只根据提供的记录整理，不回答后续测试问题。"},
                        {"role": "user", "content": f"原摘要：{summary}\n新增记录：{delta_text}"}], args.out / "cache")
                except Exception as exc:
                    summary_error = f"{type(exc).__name__}: {exc}"
            for arm in args.arms:
                context = {"full_history": "\n".join(d["text"] for d in docs),
                           "bm25": "\n".join(d["text"] for d in _bm25(t["concept"] + " " + p["query"], docs)[:args.top_k]),
                           "elm": elm_text, "rolling_summary": summary if client else "[trace mode: summary not generated]",
                           "no_memory": ""}[arm]
                row = {"trajectory_id": t["id"], "checkpoint_id": p["id"], "arm": arm,
                       "context": context, "context_chars": len(context), "request": p["query"],
                       "stage": refs[p["id"]]["stage"]}
                if client:
                    try:
                        if arm == "rolling_summary" and summary_error:
                            raise RuntimeError(summary_error)
                        answer, elapsed, cached = cached_chat(client, response_messages(t["concept"], p["query"], context), args.out / "cache")
                        parsed = _json_object(answer)
                        claims = parsed.get("memory_claims")
                        valid = isinstance(parsed.get("response"), str) and isinstance(claims, list)
                        valid = valid and all(isinstance(c, dict) and isinstance(c.get("claim"), str) and isinstance(c.get("evidence_ids"), list) for c in claims or [])
                        row.update(answer=answer, parsed_answer=parsed, answer_schema_valid=valid,
                                   elapsed_seconds=elapsed, cached=cached)
                        row["judge"] = grade(client, args.out / "cache", refs[p["id"]], p["query"], answer,
                                             t["sessions"][:p["session_count"]])
                        # Structural citation validity is separate from model entailment judgment.
                        visible_ids = {m["id"] for s in t["sessions"][:p["session_count"]] for m in s["messages"]}
                        used = {str(i) for c in claims or [] if isinstance(c, dict) for i in c.get("evidence_ids", [])}
                        row["invisible_citation_ids"] = sorted(used - visible_ids)
                    except Exception as exc:
                        row["execution_error"] = {"type": type(exc).__name__, "message": str(exc)[:400]}
                with lock:
                    rows.append(row)
                    save(args.out / "rows.json", sorted(rows, key=lambda r: (r["checkpoint_id"], r["arm"])))
                print(f"{p['id']} {arm}: " + ("error" if "execution_error" in row else "done"), flush=True)
    with ThreadPoolExecutor(max_workers=args.workers) as executor:
        list(executor.map(work, trajectories))
    return report(args.out, rows, manifest)


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--data", type=Path, default=ROOT / "data/evaluation/education_memory_v2")
    ap.add_argument("--out", type=Path, default=ROOT / "reports/elm/multiturn_v2_dev_medium")
    ap.add_argument("--split", choices=("dev", "test"), default="dev")
    ap.add_argument("--difficulty", choices=("short", "medium", "long"), default="medium")
    ap.add_argument("--variant", type=int, choices=(1, 2), default=1)
    ap.add_argument("--top-k", type=int, default=5)
    ap.add_argument("--arms", nargs="+", choices=ARMS, default=list(ARMS))
    ap.add_argument("--workers", type=int, choices=(1, 2), default=2)
    ap.add_argument("--live", action="store_true")
    ap.add_argument("--model", default="qwen3.8-27b")
    ap.add_argument("--base-url", default="http://172.16.41.254:30199/v1")
    print(json.dumps(run(ap.parse_args()), ensure_ascii=False, indent=2))
