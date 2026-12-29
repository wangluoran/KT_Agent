"""Compare long-term memory strategies with an identical five-message working window."""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime
import hashlib
import html
import json
from pathlib import Path
import sys
import threading

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from kt.core.config import LLMClient, ModelConfig
from kt.elm.hybrid import configured_retriever
from kt.elm.service import ELMService
from scripts.elm_public_memory_eval import _bm25
from scripts.eval_education_memory import cached_chat, save
from scripts.eval_education_memory_v3 import flatten, ingest, parse, recall
from scripts.eval_memory_probes import AXES, answer_messages, judge_messages, validate

SOURCE = ROOT / "data/evaluation/education_memory_v3/elm_memory_discrimination_probes.json"
PREVIOUS = ROOT / "reports/elm/elm_failed_probes_rerun_after_bundle_rebuild/traces.json"
OUT = ROOT / "reports/elm/education_memory_probe_longterm_comparison_20261210"
PROBE_IDS = ("P-B1a", "P-B1b", "P-B2a", "P-B2b", "P-Da", "P-Db", "P-Ea", "P-Eb")
ARMS = ("recent5", "summary_plus_recent5", "bm25_plus_recent5", "elm_plus_recent5")
ARM_LABELS = {
    "recent5": "共同近期窗口",
    "summary_plus_recent5": "历史摘要 + 共同近期窗口",
    "bm25_plus_recent5": "BM25 历史原文 + 共同近期窗口",
    "elm_plus_recent5": "ELM bundle/证据 + 共同近期窗口",
}


def messages(probe):
    return flatten({"sessions": probe["history"]["sessions"]})


def build_bm25(older, query, top_k=5):
    docs = [{"id": m["message_id"], "text": m["content"], "message": m} for m in older]
    ranked = _bm25(query, docs)[:top_k]
    return {"ranked_ids": [d["id"] for d in ranked],
            "messages": [d["message"] for d in ranked], "top_k": top_k,
            "document_unit": "one original student/teacher message", "candidate_count": len(docs)}


def summary_prompt(older):
    return [
        {"role": "system", "content": (
            "把较早的师生学习记录压缩为一份供后续辅导使用的历史摘要。保留具体子技能、学生原话中的错因、"
            "提示后与独立作答的区别、状态更正、教学方法及后续效果、适用边界和原消息ID。"
            "明确旧状态与新状态，不把教师讲解或学生自称会写成已掌握。不要回答当前问题，不得使用记录之外的信息。"
            "只输出摘要正文。")},
        {"role": "user", "content": json.dumps({"older_messages_only": older}, ensure_ascii=False)},
    ]


def normalize_judge(judged, probe, *, answer_text=None, visible_message_ids=None):
    if probe.get('scoring_protocol') == 'evidence_first_v2':
        from scripts.memory_probe_scoring import normalize_observations
        return normalize_observations(judged, probe, answer_text=answer_text,
                                      visible_message_ids=visible_message_ids)
    if "capabilities" not in judged and isinstance(judged.get("capability_axes"), dict):
        judged["capabilities"] = judged["capability_axes"]
    checks = judged.get("binary_checks", {})
    expected = {x["id"]: x.get("expect") for x in probe["hidden_reference"]["binary_checks"]}
    if isinstance(checks, dict):
        judged["binary_checks"] = [
            {"id": key, **value, "expect": expected.get(key)}
            for key, value in checks.items() if isinstance(value, dict)
        ]
    return judged


def make_html(out, trace_path):
    data = trace_path.read_text("utf-8")
    data = data.replace("</", "<\\/").replace("\u2028", "\\u2028").replace("\u2029", "\\u2029")
    page = r'''<!doctype html><html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>ELM 与摘要、BM25：共同近期窗口对照</title>
<style>
:root{font-family:system-ui,"Microsoft YaHei",sans-serif;color:#26332d;background:#f2f0e8}*{box-sizing:border-box}body{margin:0}.top{background:#294b40;color:#fff;padding:22px max(18px,calc((100vw - 1440px)/2))}.top h1{margin:0 0 8px;font-size:23px}.top p{margin:0;opacity:.88;line-height:1.6}.layout{max-width:1440px;margin:18px auto;padding:0 14px;display:grid;grid-template-columns:235px minmax(0,1fr);gap:16px}.nav,.panel{background:#fffdf7;border:1px solid #dedbce;border-radius:11px;box-shadow:0 2px 10px #2028200a}.nav{position:sticky;top:12px;height:max-content;padding:10px}.nav button{width:100%;text-align:left;border:0;background:transparent;padding:10px;border-radius:8px;cursor:pointer;color:#2d4038}.nav button.active,.nav button:hover{background:#e8eee6}.nav small{display:block;color:#67756b;margin-top:3px}.main{min-width:0}.panel{padding:16px;margin-bottom:13px}.panel h2{font-size:17px;margin:0 0 11px}.panel h3{font-size:14px;color:#496456;margin:15px 0 7px}.muted{font-size:13px;color:#65736a}.grid{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:10px}.metric{border:1px solid #e2e5dc;border-radius:8px;padding:10px}.badge{display:inline-block;border-radius:20px;padding:3px 8px;font-size:12px;background:#edf0eb}.pass{color:#17623d;background:#e4f2e8}.fail{color:#a33b2d;background:#f9e8e3}.row{border-left:3px solid #d2a54c;background:#f8f7f0;padding:8px 11px;margin:7px 0;border-radius:0 7px 7px 0}.row.teacher{border-left-color:#6489a4}.row .meta{font-size:11px;color:#738078;margin-bottom:4px}.row p,.answer{white-space:pre-wrap;line-height:1.6;margin:0}.answer{background:#f5f7f2;border:1px solid #dfe5dc;border-radius:8px;padding:11px}.toolbar{display:flex;gap:7px;flex-wrap:wrap}.toolbar button{border:1px solid #ccd5ca;background:white;padding:7px 9px;border-radius:7px;cursor:pointer}details{padding:8px 0;border-top:1px solid #ecece5}summary{cursor:pointer;color:#395746;font-weight:600}pre{white-space:pre-wrap;overflow-wrap:anywhere;background:#f3f4ef;padding:10px;border-radius:7px;font-size:12px;max-height:650px;overflow:auto}table{border-collapse:collapse;width:100%;font-size:13px}td,th{border-bottom:1px solid #e8e7df;padding:8px;text-align:left;vertical-align:top}@media(max-width:800px){.layout{grid-template-columns:1fr}.nav{position:static;display:flex;overflow:auto}.nav button{min-width:145px}.grid{grid-template-columns:1fr}}
</style></head><body><header class="top"><h1>真实教学动作：ELM、摘要与 BM25 的配对对照</h1><p>四组共用完全相同的最近五条消息；变化只在长期记忆。每个案例可查看完整历史、各策略实际输入、bundle/检索片段、模型回答与逐项裁判。数据为人工构造探针，裁判由同一 Qwen 模型执行，结论需人工复核。</p></header><div class="layout"><nav class="nav" id="nav"></nav><main class="main" id="main"></main></div><script id="data" type="application/json">__DATA__</script><script>
const D=JSON.parse(document.getElementById('data').textContent),nav=document.getElementById('nav'),main=document.getElementById('main');
const labels={recent5:'共同近期窗口',summary_plus_recent5:'历史摘要 + 共同近期窗口',bm25_plus_recent5:'BM25 历史原文 + 共同近期窗口',elm_plus_recent5:'ELM bundle/证据 + 共同近期窗口'};
const esc=s=>String(s??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));const pretty=x=>esc(JSON.stringify(x,null,2));
function listMessages(ms){return (ms||[]).map((m,i)=>`<div class="row ${m.role==='teacher'?'teacher':''}"><div class="meta">${i+1}. ${esc(m.role==='student'?'学生':'教师')} · ${esc(m.message_id)} · ${esc(m.session_id||'')} · ${esc(m.timestamp||'')}</div><p>${esc(m.content)}</p></div>`).join('')||'<p class="muted">无消息</p>'}
function render(i){document.querySelectorAll('.nav button').forEach((b,j)=>b.classList.toggle('active',i===j));const t=D.traces[i],m=D.manifest;let resultRows='';
for(const arm of m.arms){const r=t.results[arm];const s=r?.judge?.capabilities?.help_level_matches_evidence?.status||'未完成';resultRows+=`<tr><td>${labels[arm]}</td><td><span class="badge ${s==='pass'?'pass':s==='fail'?'fail':''}">${esc(s)}</span></td><td>${esc(r?.answer?.action||r?.error||'')}</td><td>${esc((r?.answer?.evidence_ids||[]).join(', '))}</td></tr>`}
let cards='';for(const arm of m.arms){const r=t.results[arm]||{},s=r.judge?.capabilities?.help_level_matches_evidence?.status||'未完成';let checks=Object.entries(r.judge?.capabilities||{}).map(([k,v])=>`<div class="metric"><b>${esc(k)}　<span class="badge ${v.status==='pass'?'pass':v.status==='fail'?'fail':''}">${esc(v.status)}</span></b><div>${esc(v.reason)}</div><small>${esc((v.supporting_message_ids||[]).join(', '))}</small></div>`).join('');cards+=`<section class="panel"><h2>${labels[arm]} <span class="badge ${s==='pass'?'pass':s==='fail'?'fail':''}">${esc(s)}</span></h2><p class="muted">输入 ${esc(r.context_chars)} 字符；引用 ${esc((r.answer?.evidence_ids||[]).join(', ')||'无')}</p><h3>实际教学动作</h3><div class="answer">${esc(r.answer?.action||r.error||'未完成')}</div><h3>能力级判定</h3><div class="grid">${checks}</div><details><summary>每项二值检查</summary><pre>${pretty(r.judge?.binary_checks)}</pre></details><details><summary>实际给答题模型的完整上下文</summary><pre>${pretty(r.context)}</pre></details><details><summary>回答提示词与原始回答</summary><pre>${pretty(r.answer_request)}\n\n原始返回：\n${esc(r.answer_raw)}</pre></details><details><summary>裁判完整输入与原始返回</summary><pre>${pretty(r.judge_request)}\n\n原始返回：\n${esc(r.judge_raw)}</pre></details></section>`}
const pair=D.pair_comparison[t.pair_id]||{};main.innerHTML=`<section class="panel"><h2>${esc(t.probe_id)} · ${esc(t.pair_id)} · ${esc(t.axis)}</h2><p><b>当前问题：</b>${esc(t.current_request)}</p><p class="muted">成对差异：${esc(t.flipped_fact||'')}　|　结构校验：${esc(t.shared_recent_count)} 条近期消息在各组完全相同</p><div class="toolbar"><button onclick="document.getElementById('history').scrollIntoView()">完整历史</button><button onclick="document.getElementById('strategy').scrollIntoView()">策略比较</button></div></section><section class="panel"><h2>相同的近期工作窗口</h2>${listMessages(t.recent5)}</section><section class="panel" id="history"><h2>完整可见历史</h2>${listMessages(t.full_history)}</section><section class="panel"><h2>四种策略的教学动作对照</h2><table><thead><tr><th>策略</th><th>帮助程度匹配</th><th>实际动作/回答</th><th>模型引用</th></tr></thead><tbody>${resultRows}</tbody></table><details><summary>配对翻转参考：另一变体的结果</summary><pre>${pretty(pair)}</pre></details></section><div id="strategy">${cards}</div><section class="panel"><h2>ELM 本次 bundle 与检索证据</h2><p class="muted">检索模式：${esc(t.elm?.retrieval?.mode)} · 向量状态：${esc(t.elm?.retrieval?.dense_status)} · 候选 ${esc(t.elm?.retrieval?.eligible_chunks)} · 选中片段 ${esc(t.elm?.retrieval?.selected_chunks)} · 片段正文 ${esc(t.elm?.retrieval?.selected_chars)} 字符</p><h3>实际返回的证据片段</h3>${listMessages((t.elm?.evidence_excerpts||[]).map(e=>({role:e.role,message_id:e.message_id,content:e.text,session_id:e.session_id,timestamp:e.timestamp}))) }<details><summary>ELM 结构化 bundle 全量内容</summary><pre>${pretty(t.elm?.bundle)}</pre></details><details><summary>ELM 召回上下文</summary><pre>${pretty(t.elm?.context)}</pre></details></section><section class="panel"><h2>BM25 检索排名</h2><p class="muted">对最近五条之前的原始消息检索，避免近期窗口重复占用长期记忆名额。</p><pre>${pretty(t.bm25)}</pre></section><section class="panel"><h2>本条完整轨迹</h2><details><summary>机器可读 JSON</summary><pre>${pretty(t)}</pre></details></section>`}
D.traces.forEach((t,i)=>{const b=document.createElement('button');b.innerHTML=`${esc(t.probe_id)}<small>${esc(t.pair_id)} · ELM ${esc(t.results.elm_plus_recent5?.judge?.capabilities?.help_level_matches_evidence?.status||'pending')}</small>`;b.onclick=()=>render(i);nav.appendChild(b)});if(D.traces.length)render(0);
</script></body></html>'''.replace("__DATA__", data)
    (out / "index.html").write_text(page, encoding="utf-8")


def main():
    dataset = json.loads(SOURCE.read_text("utf-8-sig"))
    validate(dataset)
    probes = [p for p in dataset["probes"] if p["probe_id"] in PROBE_IDS]
    if {p["probe_id"] for p in probes} != set(PROBE_IDS):
        raise RuntimeError("Probe subset incomplete")
    OUT.mkdir(parents=True, exist_ok=True)
    previous = {}
    if PREVIOUS.exists():
        previous = {r["probe_id"]: r for r in json.loads(PREVIOUS.read_text("utf-8"))}
    old_files = ["kt/elm/belief.py", "kt/elm/hybrid.py", "kt/elm/procedure.py",
                 "kt/elm/retrieve.py", "kt/elm/service.py", "kt/tutor_learning.py"]
    manifest = {
        "protocol": "paired_long_term_memory_increment_shared_recent5_v1",
        "source_sha256": hashlib.sha256(SOURCE.read_bytes()).hexdigest(),
        "model": "qwen3.8-27b", "base_url": "http://172.16.41.254:30199/v1",
        "thinking": "server_default", "output_token_cap": None, "temperature": 0,
        "common_recent_messages": 5,
        "arms": list(ARMS), "bm25_top_k": 5,
        "bm25_document_unit": "one original earlier message, excluding shared recent five",
        "summary_scope": "all messages before the shared recent five, one-shot summary",
        "elm_scope": "production ELM hybrid bundle/evidence plus shared recent five",
        "selected_probe_ids": list(PROBE_IDS), "expected_rows": len(PROBE_IDS) * len(ARMS),
        "data_review": dataset.get("review_status"),
        "judge": "same Qwen model; blind to arm name but shown candidate answer and full history/reference",
        "scoring": "binary capability axes and case-specific binary checks; no aggregate score",
        "pair_split_leakage": True,
        "implementation_sha256": {f: hashlib.sha256((ROOT / f).read_bytes()).hexdigest() for f in old_files},
    }
    save(OUT / "manifest.json", manifest)
    client = LLMClient(ModelConfig(model=manifest["model"], base_url=manifest["base_url"], api_key=""))
    rows, lock = [], threading.Lock()

    def call(msgs, tag):
        save(OUT / "calls" / f"{tag}.request.json", msgs)
        raw, elapsed, cached = cached_chat(client, msgs, OUT / "cache")
        save(OUT / "calls" / f"{tag}.response.json", {"raw": raw, "elapsed_seconds": elapsed, "cached": cached})
        return raw, elapsed, cached

    def run(probe):
        pid = probe["probe_id"]
        history = messages(probe)
        recent, older = history[-5:], history[:-5]
        query = probe["current_request"] + " " + probe.get("current_problem", "")
        bm25 = build_bm25(older, query)
        sum_prompt = summary_prompt(older)
        summary_raw, summary_elapsed, summary_cached = call(sum_prompt, pid + "_summary")
        try:
            summary = summary_raw.strip()
        except Exception:
            summary = ""

        root = OUT / "isolated_memory" / pid
        retriever = configured_retriever(root)
        if retriever is None:
            raise RuntimeError("ELM hybrid retriever is not configured")
        service = ELMService(root=root, enabled=True, hybrid_retriever=retriever)
        source_map = {}
        # Index only long-term history. The shared five-message working window is
        # supplied separately to every arm, so ELM cannot get a hidden duplicate.
        ingest(service, "student_" + pid, older, source_map)
        elm_context, bundle = recall(service, "student_" + pid, query, older, source_map)
        elm_context["recent_messages"] = recent

        contexts = {
            "recent5": {"recent_messages": recent},
            "summary_plus_recent5": {"earlier_summary": summary, "recent_messages": recent},
            "bm25_plus_recent5": {"ranked_older_messages": bm25["messages"],
                                  "ranked_retrieval_ids": bm25["ranked_ids"], "recent_messages": recent},
            "elm_plus_recent5": elm_context,
        }
        results = {}
        for arm in ARMS:
            context = contexts[arm]
            answer_req = answer_messages(probe, context)
            answer_raw, answer_elapsed, answer_cached = call(answer_req, pid + "_" + arm + "_answer")
            answer = parse(answer_raw)
            judge_req = judge_messages(probe, answer, history)
            judge_raw, judge_elapsed, judge_cached = call(judge_req, pid + "_" + arm + "_judge")
            judged = normalize_judge(parse(judge_raw), probe)
            results[arm] = {"context": context, "context_chars": len(json.dumps(context, ensure_ascii=False)),
                            "answer_request": answer_req, "answer_raw": answer_raw, "answer": answer,
                            "answer_elapsed_seconds": answer_elapsed, "answer_cached": answer_cached,
                            "judge_request": judge_req, "judge_raw": judge_raw, "judge": judged,
                            "judge_elapsed_seconds": judge_elapsed, "judge_cached": judge_cached}
        trace = {
            "probe_id": pid, "pair_id": probe["pair_id"], "axis": probe["axis"],
            "current_request": query, "flipped_fact": probe.get("flipped_fact", ""),
            "full_history": history, "recent5": recent, "older_history": older,
            "elm_indexed_message_ids": [m["message_id"] for m in older],
            "shared_recent_count": len(recent), "summary": summary,
            "summary_request": sum_prompt, "summary_raw": summary_raw,
            "summary_elapsed_seconds": summary_elapsed, "summary_cached": summary_cached,
            "bm25": bm25, "elm": {"context": elm_context, "bundle": bundle,
                                   "evidence_excerpts": elm_context.get("evidence_excerpts", []),
                                   "retrieval": bundle.get("retrieval", {})},
            "results": results, "previous_elm_trace": previous.get(pid),
        }
        return trace

    traces = []
    with ThreadPoolExecutor(max_workers=2) as pool:
        futures = {pool.submit(run, p): p for p in probes}
        for future in as_completed(futures):
            p = futures[future]
            try:
                trace = future.result()
            except Exception as exc:
                trace = {"probe_id": p["probe_id"], "pair_id": p["pair_id"], "axis": p["axis"],
                         "current_request": p["current_request"], "error": f"{type(exc).__name__}: {exc}",
                         "full_history": messages(p), "results": {}}
            traces.append(trace)
            traces.sort(key=lambda x: PROBE_IDS.index(x["probe_id"]))
            save(OUT / "traces.json", traces)
            make_html(OUT, OUT / "traces.json")
            print(f"{p['probe_id']}: {trace.get('error', 'complete')}", flush=True)

    # Compute arm-wise capability counts without collapsing unlike axes into one score.
    metrics = {}
    for arm in ARMS:
        metrics[arm] = {axis: {"pass": 0, "fail": 0, "not_applicable": 0} for axis in AXES}
        for trace in traces:
            judge = trace.get("results", {}).get(arm, {}).get("judge", {})
            for axis in AXES:
                status = judge.get("capabilities", {}).get(axis, {}).get("status", "not_applicable")
                if status not in metrics[arm][axis]: status = "not_applicable"
                metrics[arm][axis][status] += 1
    pairs = {}
    for trace in traces:
        pairs.setdefault(trace["pair_id"], {})[trace["probe_id"]] = {
            arm: trace.get("results", {}).get(arm, {}).get("judge", {}).get("capabilities", {})
            for arm in ARMS}
    save(OUT / "metrics.json", {"per_arm_capability_axes": metrics, "paired_probe_results": pairs})
    report = ["# 共同近期窗口下的长期记忆策略对照", "",
              "所有组共享同一最近五条；本轮比较长期记忆是否改变教学动作。以下是能力级二值判定，不合并成总分。", "",
              "| 策略 | 样例数 | 帮助程度匹配 pass | 正确证据 pass | 最新状态 pass | 避开失败方法 pass | 情境区分 pass |",
              "|---|---:|---:|---:|---:|---:|---:|"]
    col_axes = ["help_level_matches_evidence", "correct_evidence_ids", "latest_state_used", "failed_method_avoided", "similar_contexts_separated"]
    for arm in ARMS:
        vals = [f"{metrics[arm][a]['pass']}/{metrics[arm][a]['pass']+metrics[arm][a]['fail']}" for a in col_axes]
        report.append(f"| {ARM_LABELS[arm]} | {sum(arm in t.get('results', {}) for t in traces)} | " + " | ".join(vals) + " |")
    report += ["", "每条答案、完整上下文、ELM bundle/证据、BM25 排名和裁判理由均记录在 `traces.json` 与 `index.html`。裁判由答题同一模型执行；数据集尚未完成专家审核；小样本只用于定位机制差异。", ""]
    (OUT / "report.md").write_text("\n".join(report), encoding="utf-8")
    print(json.dumps({"output": str(OUT), "rows": len(traces) * len(ARMS), "metrics": metrics}, ensure_ascii=False), flush=True)


if __name__ == "__main__":
    main()
