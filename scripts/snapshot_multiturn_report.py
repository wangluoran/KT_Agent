"""Freeze a current experiment snapshot; compare only commonly scored probes."""
import argparse
from datetime import datetime
import json
from pathlib import Path

from summarize_multiturn_experiment import DIMENSIONS


def snapshot(directory):
    rows = json.loads((directory / "rows.json").read_text("utf-8"))
    manifest = json.loads((directory / "manifest.json").read_text("utf-8"))
    arms = manifest["arms"]
    valid = [r for r in rows if r.get("answer_schema_valid") and r.get("judge", {}).get("schema_valid")]
    coverage = {a: {r["checkpoint_id"] for r in valid if r["arm"] == a} for a in arms}
    common = set.intersection(*coverage.values())
    created = datetime.now().isoformat(timespec="seconds")
    freeze = directory / "snapshot_now"
    freeze.mkdir(exist_ok=True)
    (freeze / "rows.json").write_text(json.dumps(rows, ensure_ascii=False, indent=2), "utf-8")
    (freeze / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2), "utf-8")
    lines = ["# 多轮教育记忆实验报告（当前快照）", "",
        f"生成时间：{created}。已记录 {len(rows)}/{manifest['checkpoint_count'] * len(arms)} 组；各组共同完成 {len(common)} 个检查点。",
        "", "## 当前结论", "",
        "本轮已经能观察到阶段差异：ELM可利用后来的独立作答更新判断；BM25在状态更新检查点可能漏掉新证据。ELM对没有作答的早期交流召回较弱。现有结果没有证明ELM优于完整历史或滚动摘要。",
        "", "## 实验设置", "",
        "人工构造的v2开发集，光的折射与欧姆定律两条中等干扰轨迹；每条四个独立检查点。各组使用相同原始历史和结构化观察标注；生产ELM逐会话写入和巩固，检索bundle并回读其引用来源。检查点回答不写回历史，无未来信息。",
        "", "模型为qwen3.8-27b，使用用户提供端点。未关闭思考、未指定生成长度上限，也未对输入强行裁剪。BM25取前5会话，ELM保持生产预算；输入成本不同，不能宣称严格token配平。",
        "", "评分由相同模型在隐藏组名后进行，范围0—2，不是准确率；原始分数未按预期排名调整。",
        "", "## 共同已完成检查点的比较", "",
        "以下仅比较所有组都已完成的相同检查点，避免把不同进度直接平均。",
        "", "| 配置 | 共同检查点数 | 历史事实 | 状态更新 | 证据支持 | 教学动作 |", "|---|---:|---:|---:|---:|---:|"]
    for arm in arms:
        selected = [r for r in valid if r["arm"] == arm and r["checkpoint_id"] in common]
        values = [f"{sum(r['judge']['parsed'][d] for r in selected)/len(selected):.2f}" if selected else "—" for d in DIMENSIONS]
        lines.append(f"| {arm} | {len(selected)} | " + " | ".join(values) + " |")
    lines += ["", "## 关键案例", "",
        "1. **非作答信息缺失**：P1只有看过视频和未做题的自述。生产ELM概念bundle为空，无法复述这些交流；完整历史、检索和摘要能够保留。ELM仍能合理建议诊断，但这不等于历史召回成功。",
        "2. **状态更新有价值**：P3先有两次同类错误、一次提示后完成，再有三次无提示正确。完整历史识别了进步；BM25返回了较早记录，漏掉独立成功。ELM识别后续进步，未一直贴旧错因标签。",
        "3. **任务接续仍需检查**：P4包含一次新错误、学生自称全懂以及中间话题切换。给出合理提示与完整覆盖历史变化应分开评价；该阶段若尚未全部完成，不据此排名。",
        "", "## 评分与数据局限", "",
        "- 两条合成轨迹、8个相关检查点不足以进行统计显著性判断，不代表真实学生学习提升。",
        "- 回答与裁判共用同一模型；没有独立教师盲评。",
        "- 裁判可能把ELM派生掌握估计当作原文无证据的数值，需要对照bundle复核；本轮保留原扣分。",
        "- 摘要的消息缩写需作唯一定位检查；编号可定位不等于内容支持结论。",
        "- 完整历史仍较短，没有达到128K上下文压力边界。",
        "- 开发结果不能用于回改留出集；留出集尚未送入模型。",
        "", "## 下一步", "",
        "先完成当前剩余请求及逐条审计，再决定是否优化非作答交流记忆、未完成任务记忆及状态的对外表述。任何改进都保留原版作为对照，不能把本轮评分差异当成已证明的创新收益。",
        "", "当前快照的原始回复见同目录rows.json；完整执行记录在上级目录。旧v1数据已移除，旧报告已标记停用，不与本轮混用。"]
    (freeze / "report.md").write_text("\n".join(lines) + "\n", "utf-8")
    return {"report": str(freeze / "report.md"), "completed": len(rows), "common_checkpoints": sorted(common)}


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("directory", type=Path)
    print(json.dumps(snapshot(ap.parse_args().directory), ensure_ascii=False, indent=2))
