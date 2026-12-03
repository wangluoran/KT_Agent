"""Allowlisted access to complete HTML PhET simulations supplied beside KT-Agent."""
from __future__ import annotations

import os
from pathlib import Path

from kt.paths import PROJECT_ROOT


PHET_ROOT = Path(os.environ.get("KT_PHET_ROOT") or PROJECT_ROOT.parent / "PhET").resolve()
HTML_ROOT = (PHET_ROOT / "simulations-html").resolve()

# This is a deliberately small list of simulations whose standalone HTML builds
# are present in the downloaded PhET trunk. Do not synthesize these IDs from LLM output.
SIMULATIONS = {
    "masses-and-springs": {
        "title": "质量与弹簧",
        "english_title": "Masses & Springs",
        "topics": ["弹力", "弹簧", "胡克定律", "弹性势能"],
        "task": "先预测，再依次悬挂不同质量的物体，等待静止，比较弹簧伸长量；保持弹簧相同，说明质量变化带来的影响。",
        "entry": "simulations/masses-and-springs/index.html",
        "license": "simulations/masses-and-springs/software-agreement.htm",
        "category": "力学",
        "credit": "PhET 互动仿真 · 科罗拉多大学博尔德分校",
    },
    "energy-skate-park": {
        "title": "滑板公园：能量变化",
        "english_title": "Energy Skate Park: Basics",
        "topics": ["动能", "势能", "机械能", "能量守恒", "摩擦"],
        "entry": "simulations/energy-skate-park/index.html",
        "required": ["simulations/energy-skate-park/js/config.js",
                     "simulations/energy-skate-park/js/main.js", "contrib/require-2.1.2.js"],
        "license": "simulations-common/software-agreement.htm",
        "category": "力学",
        "credit": "PhET 互动仿真 · 科罗拉多大学博尔德分校",
    },
    "build-an-atom": {
        "title": "搭建原子", "topics": ["原子结构", "质子", "中子", "电子"],
        "entry": "simulations/build-an-atom/build-an-atom.html",
        "required": ["simulations/build-an-atom/js/build-an-atom-config.js",
                     "simulations/build-an-atom/js/build-an-atom-main.js", "contrib/require-2.1.2.js"],
        "license": "common/phetcommon/software-agreement.htm", "category": "近代物理",
        "task": "将质子、中子和电子拖入原子，观察质量数、净电荷和元素名称的变化。",
        "credit": "PhET 互动仿真 · 科罗拉多大学博尔德分校",
    },
}


def available_simulations() -> list[dict]:
    out = []
    for sim_id, meta in SIMULATIONS.items():
        entry = (HTML_ROOT / meta["entry"]).resolve()
        required = [(HTML_ROOT / p).resolve() for p in meta.get("required", [])]
        if (entry.is_relative_to(HTML_ROOT) and entry.is_file()
                and all(p.is_relative_to(HTML_ROOT) and p.is_file() for p in required)):
            license_path = (HTML_ROOT / meta["license"]).resolve()
            out.append({"id": sim_id, **{k: v for k, v in meta.items() if k not in ("required", "entry", "license")},
                        "url": "/phet/" + meta["entry"] + "?locale=zh-cn",
                        "source": "local", "language": "简体中文",
                        "license_url": "/phet/" + meta["license"]
                        if license_path.is_relative_to(HTML_ROOT) and license_path.is_file() else ""})
    return out


def clean_simulation_block(block: dict) -> dict | None:
    sim_id = str(block.get("sim_id") or "").strip()
    sim = next((x for x in available_simulations() if x["id"] == sim_id), None)
    if sim is None:
        from kt import physics_lab
        sim = physics_lab.get_lab_simulation(sim_id)
    if sim is None:
        return None
    title = str(block.get("title") or sim["title"]).strip()[:120]
    task = str(block.get("task") or "").strip()[:500]
    return {"type": "simulation", "sim_id": sim_id, "title": title,
            "task": task, "credit": sim["credit"], "src": sim["url"],
            "license_url": sim["license_url"]}


def match_simulation(concept: str) -> dict | None:
    """Only match explicit lesson concepts to locally runnable experiments."""
    text = str(concept or "").lower()
    return next((sim for sim in available_simulations()
                 if any(topic.lower() in text for topic in sim["topics"])), None)


def ensure_simulation(pages: list[dict], concept: str) -> None:
    """Guarantee a relevant complete experiment even if the model omitted it."""
    sim = match_simulation(concept)
    if not sim or not pages:
        return
    if any(b.get("type") == "simulation" and b.get("sim_id") == sim["id"]
           for page in pages for b in page.get("blocks", [])):
        return
    target = next((p for p in pages if any(topic in p.get("title", "")
                                          for topic in sim["topics"])), pages[0])
    block = clean_simulation_block({"sim_id": sim["id"],
                                    "task": sim.get("task") or "改变一个实验条件，观察变化并记录结论。"})
    if block:
        target["blocks"].append(block)


def resolve_asset(relative_path: str) -> Path | None:
    """Resolve a static PhET asset without allowing traversal outside its HTML tree."""
    raw = str(relative_path or "").replace("\\", "/").lstrip("/")
    if not raw or "\x00" in raw:
        return None
    candidate = (HTML_ROOT / raw).resolve()
    if not candidate.is_relative_to(HTML_ROOT) or not candidate.is_file():
        return None
    return candidate


def prompt_catalog() -> str:
    sims = available_simulations()
    if not sims:
        return ""
    lines = ["可直接嵌入并交互的 PhET 完整实验（优先选主题匹配的现成实验，不要重画成 SVG）："]
    for sim in sims:
        lines.append(f"- {sim['id']}《{sim['title']}》：适用 {', '.join(sim['topics'])}；"
                     f'使用 {{"type":"simulation","sim_id":"{sim["id"]}",'
                     f'"title":"{sim["title"]}","task":"给学生的观察/操作任务"}}')
    lines.append("只有当现成实验与本页目标匹配时才嵌入；一次最多一个完整仿真。")
    return "\n".join(lines)
