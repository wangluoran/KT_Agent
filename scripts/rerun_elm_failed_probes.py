"""Rerun only previously failing ELM teaching-decision probes and export HTML traces."""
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
from scripts.eval_education_memory import cached_chat, save
from scripts.eval_education_memory_v3 import flatten, ingest, parse, recall, build_contexts
from scripts.eval_memory_probes import answer_messages, judge_messages, AXES

SOURCE = ROOT / "data/evaluation/education_memory_v3/elm_memory_discrimination_probes.json"
PREVIOUS = ROOT / "reports/elm/education_memory_probes_binary_recent5/rows.json"
OUT = ROOT / "reports/elm/elm_failed_probes_clean_elm_only"


def make_html(rows, source_hash):
    payload = json.dumps(rows, ensure_ascii=False).replace("<", "\\u003c").replace("\u2028", "\\u2028").replace("\u2029", "\\u2029")
    title = "ELM 失败探针重跑：完整历史轨迹"
    page = r'''<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>ELM失败探针重跑</title><style>
:root{font-family:system-ui,"Microsoft YaHei",sans-serif;color:#202b38;background:#f4f6f8}*{box-sizing:border-box}body{margin:0}.top{background:#17324d;color:white;padding:24px max(20px,calc((100vw - 1320px)/2))}.top h1{margin:0 0 8px;font-size:24px}.meta{opacity:.82;font-size:13px}.layout{max-width:1320px;margin:20px auto;padding:0 16px;display:grid;grid-template-columns:230px 1fr;gap:18px}.nav,.panel{background:white;border:1px solid #e2e7ec;border-radius:12px;box-shadow:0 3px 12px #1223330a}.nav{padding:12px;height:max-content;position:sticky;top:12px}.nav button{width:100%;text-align:left;background:white;border:0;border-radius:8px;padding:11px 10px;margin:2px 0;cursor:pointer;color:#27384b}.nav button:hover,.nav button.active{background:#eaf2f8}.nav small{display:block;color:#68798a;margin-top:3px}.main{min-width:0}.panel{padding:18px;margin-bottom:14px}.panel h2{font-size:17px;margin:0 0 12px}.panel h3{font-size:14px;margin:14px 0 6px;color:#304d68}.status{display:inline-block;border-radius:20px;padding:4px 10px;font-size:12px;font-weight:650}.pass{background:#e1f4e9;color:#17633a}.fail{background:#fde9e6;color:#9e3326}.neutral{background:#edf0f3;color:#526273}.row{border-left:3px solid #8da6bc;padding:8px 12px;margin:8px 0;background:#f8fafb;border-radius:0 7px 7px 0}.row.teacher{border-color:#537fa6}.row.student{border-color:#d1a14b}.row .tag{font-size:11px;color:#718092;margin-bottom:4px}.row p{white-space:pre-wrap;margin:0;line-height:1.55}.evidence{border-left-color:#70a17c}.answer{background:#f3f7fb;border:1px solid #dce6ef;border-radius:8px;padding:12px;white-space:pre-wrap;line-height:1.65}.muted{color:#657485;font-size:13px}.grid{display:grid;grid-template-columns:1fr 1fr;gap:12px}.metric{border:1px solid #e4e9ed;padding:10px;border-radius:8px}.metric strong{display:block;font-size:13px;margin-bottom:4px}details{border-top:1px solid #edf0f2;padding:10px 0}summary{cursor:pointer;font-weight:600;color:#34516c}pre{white-space:pre-wrap;overflow-wrap:anywhere;background:#f5f7f9;padding:12px;border-radius:8px;font-size:12px;max-height:600px;overflow:auto}.toolbar{display:flex;gap:8px;flex-wrap:wrap}.toolbar button{border:1px solid #ccd6df;border-radius:7px;background:white;padding:7px 10px;cursor:pointer}@media(max-width:760px){.layout{grid-template-columns:1fr}.nav{position:static;display:flex;overflow:auto}.nav button{min-width:150px}.grid{grid-template-columns:1fr}}
</style></head><body><header class="top"><h1>ELM 失败探针重跑：完整历史轨迹</h1><div class="meta">仅重跑之前“帮助程度匹配”失败的 ELM 样例；原始结果保留为对照。所有历史消息先进入该探针独立的 ELM 账本。源数据 SHA-256：__HASH__</div></header>
<div class="layout"><nav class="nav" id="nav"></nav><main class="main" id="main"></main></div>
<script type="application/json" id="data">__DATA__</script><script>
const rows=JSON.parse(document.getElementById('data').textContent), nav=document.getElementById('nav'), main=document.getElementById('main');
const esc=s=>String(s??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const pretty=o=>esc(JSON.stringify(o,null,2));
function render(i){const r=rows[i];document.querySelectorAll('.nav button').forEach((b,j)=>b.classList.toggle('active',i===j));
const old=r.previous?.answer?.action||'（无旧回答）', now=r.answer?.action||r.error||'（尚无回答）', status=r.judge?.capabilities?.help_level_matches_evidence?.status||'未完成';
let history=r.full_history.map((m,j)=>`<div class="row ${esc(m.role)}"><div class="tag">${j+1}. ${esc(m.role==='student'?'学生':'教师')} · ${esc(m.message_id)} · ${esc(m.session_id)} · ${esc(m.timestamp)}</div><p>${esc(m.content)}</p></div>`).join('');
let ev=(r.retrieved_evidence||[]).map(e=>`<div class="row evidence"><div class="tag">${esc(e.role)} · 原消息 ${esc(e.message_id)} · ${esc(e.context_link||'直接召回')} · RRF ${Number(e.rrf_score||0).toFixed(5)} · dense ${esc(e.dense_rank??'—')} / sparse ${esc(e.sparse_rank??'—')}</div><p>${esc(e.text)}</p></div>`).join('')||'<p class="muted">没有召回到原始消息片段</p>';
let axes=Object.entries(r.judge?.capabilities||{}).map(([k,v])=>`<div class="metric"><strong>${esc(k)} <span class="status ${v.status==='pass'?'pass':v.status==='fail'?'fail':'neutral'}">${esc(v.status)}</span></strong><div>${esc(v.reason)}</div><small>${esc((v.supporting_message_ids||[]).join(', '))}</small></div>`).join('');
main.innerHTML=`<section class="panel"><h2>${esc(r.probe_id)} · ${esc(r.pair_id)} · ${esc(r.axis)} <span class="status ${status==='pass'?'pass':status==='fail'?'fail':'neutral'}">新结果：${esc(status)}</span></h2><div class="muted">当前问题：${esc(r.probe_request)}</div><div class="toolbar" style="margin-top:12px"><button onclick="document.getElementById('history').scrollIntoView()">完整历史</button><button onclick="document.getElementById('retrieval').scrollIntoView()">实际召回</button><button onclick="document.getElementById('prompts').scrollIntoView()">完整模型链路</button></div></section>
<section class="panel" id="history"><h2>完整历史（按会话和时间顺序）</h2>${history}</section>
<section class="panel" id="retrieval"><h2>ELM 召回链路</h2><p class="muted">模式：${esc(r.retrieval?.mode)} · 向量状态：${esc(r.retrieval?.dense_status)} · 本次候选 ${esc(r.retrieval?.eligible_chunks)} 条 · 最终上下文 ${esc(r.retrieval?.selected_chunks)} 条 / ${esc(r.retrieval?.selected_chars)} 字</p>${ev}<details><summary>展开生产 Bundle 全量内容（含状态/约束）</summary><pre>${pretty(r.bundle)}</pre></details><details><summary>展开送入回答模型的完整上下文</summary><pre>${pretty(r.answer_request?.[1]?.content)}</pre></details></section>
<section class="panel"><h2>回答前后对比</h2><div class="grid"><div><h3>旧回答（改动前）</h3><div class="answer">${esc(old)}</div><p class="muted">旧裁判：${esc(r.previous?.judge?.capabilities?.help_level_matches_evidence?.reason||'')}</p></div><div><h3>新回答（改动后）</h3><div class="answer">${esc(now)}</div><p class="muted">模型引用：${esc((r.answer?.evidence_ids||[]).join(', '))}</p></div></div></section>
<section class="panel"><h2>新回答的能力级判定</h2><div class="grid">${axes}</div><details><summary>逐项二值检查与裁判问题、原始返回</summary><pre>${pretty(r.judge)}</pre></details></section>
<section class="panel" id="prompts"><h2>完整模型输入与输出</h2><details open><summary>回答模型请求</summary><pre>${pretty(r.answer_request)}</pre></details><details open><summary>回答模型原始返回</summary><pre>${esc(r.answer_raw)}</pre></details><details><summary>裁判模型请求（含隐藏参考，未提供给答题模型）</summary><pre>${pretty(r.judge_request)}</pre></details><details><summary>裁判模型原始返回</summary><pre>${esc(r.judge_raw)}</pre></details></section>
<section class="panel"><h2>完整机器可读轨迹</h2><details><summary>展开本条完整 trace JSON</summary><pre>${pretty(r)}</pre></details></section>`}
rows.forEach((r,i)=>{const b=document.createElement('button');b.innerHTML=`${esc(r.probe_id)}<small>旧：${esc(r.previous?.judge?.capabilities?.help_level_matches_evidence?.status||'—')} → 新：${esc(r.judge?.capabilities?.help_level_matches_evidence?.status||'运行中')}</small>`;b.onclick=()=>render(i);nav.appendChild(b)}); if(rows.length)render(0);
</script></body></html>'''
    page = page.replace("__HASH__", html.escape(source_hash)).replace("__DATA__", payload)
    (OUT / "index.html").write_text(page, encoding="utf-8")


def main():
    dataset = json.loads(SOURCE.read_text(encoding="utf-8-sig"))
    old_rows = json.loads(PREVIOUS.read_text(encoding="utf-8"))
    failures = {r["probe_id"]: r for r in old_rows if r.get("arm") == "elm" and
                (r.get("judge") or {}).get("capabilities", {}).get("help_level_matches_evidence", {}).get("status") == "fail"}
    probes = [p for p in dataset["probes"] if p["probe_id"] in failures]
    if not probes:
        raise RuntimeError("没有找到旧 ELM 失败样例")
    OUT.mkdir(parents=True, exist_ok=True)
    source_hash = hashlib.sha256(SOURCE.read_bytes()).hexdigest()
    client = LLMClient(ModelConfig(model="qwen3.8-27b", base_url="http://172.16.41.254:30199/v1", api_key=""))
    rows, lock = [], threading.Lock()
    implementation_files = ["kt/elm/belief.py", "kt/elm/hybrid.py", "kt/elm/procedure.py",
        "kt/elm/retrieve.py", "kt/elm/service.py", "kt/tutor_learning.py", "scripts/eval_memory_probes.py"]
    manifest = {"protocol": "rerun_prior_elm_help_level_failures_clean_elm_only_v3", "model": "qwen3.8-27b",
        "base_url": "http://172.16.41.254:30199/v1", "thinking": "server_default", "output_token_cap": None,
        "probes": [p["probe_id"] for p in probes], "source_sha256": source_hash,
        "retrieval": "current production ELM hybrid dense+BM25+RRF; fresh isolated ledger/Qdrant collection per case",
        "prompt_policy": "shared evidence-driven tutoring policy from current probe evaluator",
        "comparison_protocol": "ELM context uses only the production bundle and ELM-retrieved source excerpts; no unconditional last-five-message append",
        "implementation_sha256": {name: hashlib.sha256((ROOT/name).read_bytes()).hexdigest()
                                   for name in implementation_files}}
    save(OUT / "manifest.json", manifest)

    def model_call(messages, name):
        save(OUT / "calls" / f"{name}.request.json", messages)
        raw, elapsed, cached = cached_chat(client, messages, OUT / "cache")
        save(OUT / "calls" / f"{name}.response.json", {"raw": raw, "elapsed_seconds": elapsed, "cached": cached})
        return raw

    def run(probe):
        pid = probe["probe_id"]
        full_history = flatten({"sessions": probe["history"]["sessions"]})
        root = OUT / "isolated_memory"
        retriever = configured_retriever(root)
        if retriever is None:
            raise RuntimeError("ELM 向量召回配置未就绪")
        service = ELMService(root=root, enabled=True, hybrid_retriever=retriever)
        source_map = {}
        sid = "rerun_" + pid
        ingest(service, sid, full_history, source_map)
        query = probe["current_request"] + " " + probe.get("current_problem", "")
        context, bundle = recall(service, sid, query, full_history, source_map)
        contexts = build_contexts(full_history, query, 5, 5, "", context)
        elm_context = contexts["elm"]
        answer_prompt = answer_messages(probe, elm_context)
        answer_raw = model_call(answer_prompt, pid + "_answer")
        answer = parse(answer_raw)
        judge_prompt = judge_messages(probe, answer, full_history)
        judge_raw = model_call(judge_prompt, pid + "_judge")
        judged = parse(judge_raw)
        if "capabilities" not in judged:
            judged["capabilities"] = judged.get("capability_axes", {})
        raw_checks = judged.get("binary_checks", {})
        if isinstance(raw_checks, dict):
            expected = {x["id"]: x.get("expect") for x in probe["hidden_reference"]["binary_checks"]}
            judged["binary_checks"] = [{"id": k, **v, "expect": expected.get(k)} for k, v in raw_checks.items()]
        inverse = {v: k for k, v in source_map.items()}
        events = service.store.effective_events(sid)
        ingested = [{"event_id": e["id"], "message_id": inverse.get(e["id"]), "seq": e["seq"],
                     "session": e.get("session"), "role": (e.get("payload") or {}).get("role"),
                     "text": (e.get("payload") or {}).get("text")} for e in events]
        row = {"probe_id": pid, "pair_id": probe["pair_id"], "axis": probe["axis"],
            "probe_request": query, "full_history": full_history, "ingested_events": ingested,
            "ingest_count": len(ingested), "retrieval": bundle.get("retrieval", {}),
            "retrieved_evidence": context.get("evidence_excerpts", []), "bundle": bundle,
            "answer_context": elm_context, "answer_request": answer_prompt,
            "answer_raw": answer_raw, "answer": answer,
            "judge_request": judge_prompt, "judge_raw": judge_raw, "judge": judged,
            "previous": failures[pid]}
        return row

    make_html([], source_hash)
    with ThreadPoolExecutor(max_workers=3) as pool:
        futures = {pool.submit(run, p): p for p in probes}
        for future in as_completed(futures):
            probe = futures[future]
            try:
                row = future.result()
            except Exception as exc:
                row = {"probe_id": probe["probe_id"], "pair_id": probe["pair_id"],
                       "axis": probe["axis"], "probe_request": probe["current_request"],
                       "full_history": flatten({"sessions": probe["history"]["sessions"]}),
                       "previous": failures[probe["probe_id"]], "error": f"{type(exc).__name__}: {exc}"}
            with lock:
                rows.append(row)
                rows.sort(key=lambda r: r["probe_id"])
                save(OUT / "traces.json", rows)
                make_html(rows, source_hash)
            print(f"{probe['probe_id']}: {row.get('judge',{}).get('capabilities',{}).get('help_level_matches_evidence',{}).get('status',row.get('error','done'))}", flush=True)
    print(f"HTML={OUT / 'index.html'}", flush=True)


if __name__ == "__main__":
    main()
