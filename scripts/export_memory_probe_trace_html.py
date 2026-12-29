"""Export one evidence-first probe's saved end-to-end artifacts as standalone HTML."""
from __future__ import annotations

import argparse
import html
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def read(path, default=None):
    try:
        return json.loads(Path(path).read_text(encoding="utf-8-sig"))
    except (OSError, json.JSONDecodeError):
        return default


def read_jsonl(path):
    try:
        return [json.loads(line) for line in Path(path).read_text(encoding="utf-8-sig").splitlines() if line.strip()]
    except (OSError, json.JSONDecodeError):
        return None


def pretty(value):
    if value is None:
        return "（没有保存）"
    return json.dumps(value, ensure_ascii=False, indent=2)


def card(title, value, opened=False):
    return (f"<details {'open' if opened else ''}><summary>{html.escape(title)}</summary>"
            f"<pre>{html.escape(pretty(value))}</pre></details>")


def export(data_path: Path, run_dir: Path, probe_id: str, output: Path):
    dataset = read(data_path, {})
    probe = next((p for p in dataset.get("probes", []) if p.get("probe_id") == probe_id), None)
    if probe is None:
        raise SystemExit(f"探针不存在：{probe_id}")
    trace = read(run_dir / "traces" / f"{probe_id}.json", {})
    rows = read(run_dir / "rows.json", []) or []
    rows = [r for r in rows if r.get("probe_id") == probe_id]
    calls_dir = run_dir / "calls"
    arms = ["recent_window", "summary_recent", "bm25_recent", "elm", "no_memory"]
    by_arm = {r.get("arm"): r for r in rows}
    session_html = []
    for session in probe.get("history", {}).get("sessions", []):
        session_html.append(f"<h3>{html.escape(session.get('session_id','会话'))} · {html.escape(session.get('timestamp',''))}</h3>")
        for msg in session.get("messages", []):
            session_html.append(
                f"<article class='msg {html.escape(msg.get('role',''))}'><b>{html.escape(msg.get('role',''))} "
                f"{html.escape(msg.get('message_id',''))}</b><p>{html.escape(msg.get('content',''))}</p></article>")
    strategy_html = []
    for arm in arms:
        row = by_arm.get(arm)
        answer_response = read(calls_dir / f"{probe_id}_{arm}_answer.response.json")
        judge_response = read(calls_dir / f"{probe_id}_{arm}_judge.response.json")
        answer_request = read(calls_dir / f"{probe_id}_{arm}_answer.request.json")
        judge_request = read(calls_dir / f"{probe_id}_{arm}_judge.request.json")
        status = "模型答复已保存" if answer_response else "未运行/未保存"
        err = row.get("error") if row else None
        body = [f"<section class='strategy'><h2>{html.escape(arm)} <small>{html.escape(status)}</small></h2>"]
        if err:
            body.append(f"<p class='error'>运行记录：{html.escape(err)}</p>")
        if answer_response:
            body.append(card("回答模型原始返回", answer_response, True))
        if row:
            body.append(card("本策略实际送入回答模型的上下文", row.get("context"), True))
        if answer_request:
            body.append(card("回答模型完整请求", answer_request))
        if judge_response:
            body.append(card("裁判原始返回", judge_response, True))
        if judge_request:
            body.append(card("裁判完整请求（含可见历史与判据）", judge_request))
        if not any((answer_response, row, answer_request, judge_response, judge_request)):
            body.append("<p class='muted'>该策略没有留下可展示的调用记录。</p>")
        body.append("</section>")
        strategy_html.extend(body)
    checks = probe.get("hidden_reference", {}).get("binary_checks", [])
    page = f'''<!doctype html><html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{html.escape(probe_id)} 完整轨迹</title><style>
body{{margin:0;background:#f4f1e9;color:#253044;font:16px/1.65 system-ui,"Microsoft YaHei",sans-serif}}main{{max-width:1100px;margin:auto;padding:28px}}h1,h2{{line-height:1.25}}.notice{{padding:14px 18px;background:#fff3cd;border-left:5px solid #e1a82b;border-radius:8px}}.panel,.strategy{{background:#fff;border:1px solid #e5e0d6;border-radius:12px;padding:18px;margin:18px 0;box-shadow:0 3px 12px #2020200a}}.msg{{padding:10px 14px;margin:9px 0;border-radius:8px;background:#f2f5f9}}.msg.teacher{{background:#eef5ff}}.msg.student{{background:#f6f1ff}}.msg p{{margin:4px 0;white-space:pre-wrap}}small,.muted{{color:#667085;font-weight:400}}details{{margin:10px 0;border:1px solid #e6e8ec;border-radius:8px;padding:10px 13px}}summary{{cursor:pointer;font-weight:650}}pre{{white-space:pre-wrap;overflow-wrap:anywhere;max-height:650px;overflow:auto;background:#f7f8fa;padding:14px;border-radius:7px;font:13px/1.5 ui-monospace,Consolas,monospace}}.error{{color:#a12b24;background:#fff1ef;padding:10px;border-radius:7px}}.strategy{{border-top:4px solid #6c84bd}}code{{background:#eee;padding:2px 5px;border-radius:4px}}
</style><main><h1>{html.escape(probe_id)} · 完整链路轨迹</h1><p class="muted">成对案例 {html.escape(probe.get('pair_id',''))} · 当前版本：逐条运行</p>
<div class="notice"><b>状态说明：</b>这是当前保存下来的真实调用轨迹。回答已保存的策略会展示请求、上下文和原始回答；裁判返回虽已保存，但旧评测器解析字段不兼容，因此不把它冒充为有效评分。当前运行记录中还缺少未完成策略的裁判结果。</div>
<section class="panel"><h2>当前任务</h2><p>{html.escape(probe.get('current_request',''))}</p><p>{html.escape(probe.get('current_problem',''))}</p>{card('探针判据与证据契约', probe.get('hidden_reference'), False)}</section>
<section class="panel"><h2>历史输入（原始消息）</h2>{''.join(session_html)}</section>
<section class="panel"><h2>ELM 写入、bundle 与检索</h2>{card('逐条写入事件', read_jsonl(run_dir / 'isolated_memory' / probe_id / 'elm' / 'events.jsonl') or read(run_dir / 'isolated_memory' / probe_id / 'elm' / 'events.json'), False)}{card('ELM bundle 和检索诊断', trace.get('bundle'), True)}{card('五种策略构造后的实际上下文', trace.get('contexts'), False)}</section>
{''.join(strategy_html)}
<section class="panel"><h2>机器可读总记录</h2>{card('此探针 rows.json 记录', rows, False)}{card('本次运行 manifest', read(run_dir / 'manifest.json'), False)}</section>
</main></html>'''
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(page, encoding="utf-8")
    print(output.resolve())
    print(f"saved_answer_arms={sum(bool(read(calls_dir / f'{probe_id}_{a}_answer.response.json')) for a in arms)}/{len(arms)}")
    print(f"saved_judge_arms={sum(bool(read(calls_dir / f'{probe_id}_{a}_judge.response.json')) for a in arms)}/{len(arms)}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", type=Path, default=ROOT / "data/evaluation/education_memory_probes_v2/probes.json")
    ap.add_argument("--run", type=Path, required=True)
    ap.add_argument("--probe", required=True)
    ap.add_argument("--out", type=Path)
    a = ap.parse_args()
    out = a.out or a.run / f"{a.probe}_full_trace.html"
    export(a.data, a.run, a.probe, out)
