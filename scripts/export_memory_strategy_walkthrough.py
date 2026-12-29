"""Export actual recorded five-arm contexts, prompts and responses; no LLM calls."""
from __future__ import annotations

import hashlib
import html
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from scripts.validate_education_memory_multiturn import read
from scripts.eval_education_memory_multiturn import session_document, response_messages
from scripts.elm_public_memory_eval import _bm25

RUN = ROOT / "reports/elm/multiturn_v2_dev_medium_qwen"
DATA = ROOT / "data/evaluation/education_memory_v2"
OUT = RUN / "strategy_walkthrough"
PID = "L01V1M-P3"
NAMES = {"full_history": "完整历史", "bm25": "BM25 检索", "rolling_summary": "滚动摘要", "elm": "ELM", "no_memory": "无记忆"}


def pretty(x):
    return json.dumps(x, ensure_ascii=False, indent=2)


def cache_response(messages, manifest):
    material = {"model": manifest["model"], "url": manifest["base_url"], "messages": messages,
                "temperature": 0, "thinking": "server_default", "output_limit": None}
    key = hashlib.sha256(json.dumps(material, ensure_ascii=False, sort_keys=True).encode()).hexdigest()
    path = RUN / "cache" / f"{key}.json"
    if not path.exists():
        raise RuntimeError(f"Recorded cache missing: {path.name}")
    return json.loads(path.read_text("utf-8"))


def build():
    OUT.mkdir(exist_ok=True)
    manifest = json.loads((RUN / "manifest.json").read_text("utf-8"))
    t = next(t for t in read(DATA / "dev.trajectories.jsonl") if t["id"] == "L01V1M")
    cp = next(p for p in t["checkpoints"] if p["id"] == PID)
    obs = next(a["events"] for a in read(DATA / "dev.event_annotations.jsonl") if a["trajectory_id"] == t["id"])
    rows = {r["arm"]: r for r in json.loads((RUN / "rows.json").read_text("utf-8")) if r["checkpoint_id"] == PID}
    assert set(rows) == set(NAMES)
    visible = t["sessions"][:cp["session_count"]]
    docs = [session_document(s, obs) for s in visible]
    ranking = _bm25(t["concept"] + " " + cp["query"], docs)
    assert rows["bm25"]["context"] == "\n".join(d["text"] for d in ranking[:5])
    assert rows["full_history"]["context"] == "\n".join(d["text"] for d in docs)
    # Recover actual summaries by matching exactly the same cache keys as the run.
    summary, cursor, summaries = "", 0, []
    for p in t["checkpoints"]:
        if p["session_count"] > cp["session_count"]:
            break
        delta = t["sessions"][cursor:p["session_count"]]
        delta_text = "\n".join(session_document(s, obs)["text"] for s in delta)
        messages = [
            {"role": "system", "content": "将原学习摘要与新增记录合并为持续学习摘要。保留具体表现、时间变化、提示与独立作答区别、未完成任务、学生请求及消息编号。不猜测缺失事实，不把旧错误固定成当前标签。只根据提供的记录整理，不回答后续测试问题。"},
            {"role": "user", "content": f"原摘要：{summary}\n新增记录：{delta_text}"}]
        cached = cache_response(messages, manifest)
        summary = cached["response"]
        summaries.append({"checkpoint": p["id"], "new_session_ids": [s["id"] for s in delta],
                          "request": messages, "summary": summary, "elapsed_seconds": cached["elapsed_seconds"]})
        cursor = p["session_count"]
    assert summary == rows["rolling_summary"]["context"]
    bundle = json.loads((RUN / "traces" / f"{PID}.json").read_text("utf-8"))
    elm_context = json.loads(rows["elm"]["context"])
    for arm, row in rows.items():
        messages = response_messages(t["concept"], cp["query"], row["context"])
        assert cache_response(messages, manifest)["response"] == row["answer"]
    ref = next(r for r in read(DATA / "dev.references.jsonl") if r["checkpoint_id"] == PID)
    evidence = {"checkpoint": cp, "visible_sessions": visible,
                "structured_annotations": [o for o in obs if o["session_id"] in {s["id"] for s in visible}],
                "bm25_query": t["concept"] + " " + cp["query"],
                "bm25_ranked_session_ids": [d["id"] for d in ranking],
                "summary_updates": summaries, "elm_trace": bundle,
                "rows": rows, "reference_for_judge_only": ref,
                "verification": "All five response prompts/answers match recorded cache; full history, BM25, summary contexts match reconstruction."}
    (OUT / "evidence.json").write_text(pretty(evidence), "utf-8")
    (OUT / "prompts.json").write_text(pretty({a: response_messages(t["concept"], cp["query"], r["context"])
                                            for a, r in rows.items()}), "utf-8")
    # Generate Markdown and self-contained HTML from the same ordered sections.
    sections = []
    def add(title, text, raw=None):
        sections.append((title, text, raw))
    add("先看这个例子", f"检查点：{PID}。当前请求：{cp['query']}\n\n"
        "两次把折射角量成光线与界面的夹角 → 教师提示后答对一次 → 中间穿插其他物理话题 → 三次无提示独立正确。"
        "所有策略在同一个时刻回答，后续对话和参考标签均不进入答题提示词。"
        "原始材料为人工构造开发数据，评分为同模型裁判，不是专家结论。")
    add("五条实际数据流", "完整历史：可见会话＋结构化观察 → 按时间拼接全文 → 回答模型。\n\n"
        "BM25：同一批会话文档 → 用课程名＋当前请求检索 → 前5个会话，按相关度顺序拼接 → 回答模型。\n\n"
        "滚动摘要：上一检查点摘要＋新出现的会话及观察 → 同一模型更新摘要 → 把摘要给回答模型。\n\n"
        "ELM：原文写入tutor_turn＋观察写入answer/hint等事件 → 每会话巩固 → 信念/事实/情节及图谱 → 按当前课程取bundle → 回读bundle引用的原消息 → 回答模型。\n\n"
        "无记忆：课程名＋当前请求，available_memory为空 → 回答模型。\n\n"
        "五组共用同一个回答提示词、模型和温度；不关闭思考，不设生成上限。参考答案只进入后面的裁判。")
    add("共同原始历史（全部可见消息）", "以下逐条显示，编号可与各组引用对照。", visible)
    add("共同结构化观察（实验额外提供）", "这些正确性、错因及提示标注由案例作者构造，不是模型从对话自动识别。四个有记忆组均可访问，不能据此宣称自然语言抽取能力。", evidence["structured_annotations"])
    for arm in NAMES:
        r = rows[arm]
        if arm == "full_history":
            desc = f"读取全部{len(visible)}个会话，不做摘要或排序。记忆字符串为{r['context_chars']}字符（不是token）。"
        elif arm == "bm25":
            desc = "文档单位是整段会话。查询：" + evidence["bm25_query"] + "\n\n"
            desc += "前5项：" + "、".join(d["id"] for d in ranking[:5]) + "。\n\n"
            success_sessions = [s["id"] for s in visible if any("独立完成" in m["content"] for m in s["messages"])]
            desc += "包含独立成功的会话：" + "、".join(success_sessions) + "；本次前5项遗漏的有：" + "、".join(s for s in success_sessions if s not in {d["id"] for d in ranking[:5]}) + "。"
        elif arm == "rolling_summary":
            desc = "在P1、P2、P3共更新三次，不是每句话更新一次。每次输入旧摘要和新增会话；本报告从运行缓存恢复了每次真实请求与摘要。"
            add("滚动摘要的三次演变", desc, summaries)
        elif arm == "elm":
            b = bundle["bundle"]
            desc = (f"本次bundle包含{len(b['beliefs'])}条信念、{len(b['facts'])}条事实、{len(b['episodes'])}条情节；"
                    f"候选数{b.get('candidate_count')}，内部token_estimate={b.get('token_estimate')}。该估算实际按字符数计，不是真实分词。\n\n"
                    "重要：课程名用于检索，当前请求原文并未进入ELM的bundle查询。原文回读是本次评测适配层显式添加的，不应视为所有线上调用已有此步骤。"
                    "回读后的总输入超过bundle内置预算，不能把800称为完整模型输入上限。")
            add("ELM：实际派生记忆及分数组成", "provenance 是事件编号，message_evidence_ids 是适配层映射出的原消息编号。score_parts 是检索打分项。", elm_context["memory_bundle"])
            add("ELM：实际回读的原始证据", "只回读bundle引用到的消息，未根据参考答案补充。", elm_context["source_messages"])
        else:
            desc = "不接收历史。可正常追问，但没有机会知道学生先前在哪些题上进步。"
        add(f"{NAMES[arm]}：处理流程", desc)
        try:
            context = json.loads(r["context"])
        except (ValueError, TypeError):
            context = r["context"]
        add(f"{NAMES[arm]}：实际传入的完整记忆", "完整保留，包括所有被检索/摘要/回读的内容。", context)
        add(f"{NAMES[arm]}：实际模型回复", r.get("parsed_answer", {}).get("response", ""), r.get("parsed_answer"))
        add(f"{NAMES[arm]}：原裁判结果", "原分数和理由不作修正。派生掌握估计的扣分存在评价口径问题，应与bundle对照。", r.get("judge", {}).get("parsed"))
    add("共同回答提示词（含ELM示例输入）", "此处呈现实际发送给模型的system和user消息；所有组完整提示词另存prompts.json。", response_messages(t["concept"], cp["query"], rows["elm"]["context"]))
    add("评分链路", "模型先完成回答 → 裁判读取完整可见历史＋当前请求＋参考规则＋候选回答 → 输出四个0—2评分。裁判不知道策略组名，但与回答使用同一模型。这个阶段没有修改学生历史。", ref)
    add("这个例子可以怎么分析", "1. BM25是不是因为同类错误关键词更显著而优先选了旧会话？看看五个会话中是否有最新独立作答。\n\n"
        "2. 摘要有没有真正压缩？本例摘要字符数可超过原历史，不应默认把它称为低成本基线。\n\n"
        "3. ELM是否保留了旧错因但同时更新了信念？查看事实status、信念mu及情节。\n\n"
        "4. ELM回复中的约0.55来自bundle的mu，而不是学生原话。裁判不认识该估计来源，可能误判；但该数值能否解释‘掌握度’也需另外验证。\n\n"
        "5. 这些是当前评测链路，不等同于所有线上调用。没有检索步骤的无记忆组、提供结构化标签的所有组、ELM的源文回读，都已明确标出。")
    md = ["# 五种记忆策略：同一案例完整链路", ""]
    body = []
    for i, (title, text, raw) in enumerate(sections):
        md += [f"## {title}", "", text, ""]
        body.append(f'<section id="s{i}"><h2>{html.escape(title)}</h2><p>{html.escape(text).replace(chr(10), "<br>")}</p>')
        if raw is not None:
            rawtext = raw if isinstance(raw, str) else pretty(raw)
            md += ["```json" if not isinstance(raw, str) else "```text", rawtext, "```", ""]
            body.append(f'<details><summary>展开完整记录</summary><pre>{html.escape(rawtext)}</pre></details>')
        body.append('</section>')
    (OUT / "walkthrough.md").write_text("\n".join(md), "utf-8")
    nav = ''.join(f'<a href="#s{i}">{html.escape(title)}</a>' for i,(title,_,_) in enumerate(sections))
    page = '<!doctype html><html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>五种记忆策略完整链路</title><style>body{margin:0;background:#f5f1e7;color:#27352d;font:16px/1.8 system-ui}nav{width:260px;position:fixed;inset:0 auto 0 0;overflow:auto;padding:20px;box-sizing:border-box;background:#e7e7d9}nav a{display:block;font-size:13px;color:#31574c;padding:5px}main{max-width:1000px;margin:24px 30px 70px 295px}section{background:#fffdf6;border:1px solid #ddd9ca;border-radius:10px;padding:20px;margin:18px 0}h1{font-size:26px}h2{font-size:19px}pre{white-space:pre-wrap;overflow-wrap:anywhere;font:13px/1.7 Consolas,monospace;background:#eeeee5;padding:14px}summary{cursor:pointer;color:#285d4d}p{white-space:normal}@media(max-width:850px){nav{position:static;width:auto;max-height:220px}main{margin:16px}}</style><nav>'+nav+'</nav><main><h1>五种记忆策略：同一案例完整链路</h1><p>全部来自已保存的运行记录，无新增模型调用。点击各段“展开完整记录”，查看实际输入输出。</p>'+''.join(body)+'</main></html>'
    (OUT / "walkthrough.html").write_text(page, "utf-8")
    return {"output": str(OUT), "checkpoint": PID, "sessions": len(visible),
            "messages": sum(len(s['messages']) for s in visible),
            "contexts": {a: r['context_chars'] for a, r in rows.items()}, "verified": True}


if __name__ == "__main__":
    print(pretty(build()))
