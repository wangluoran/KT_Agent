"""按知识点实时生成一节讲解课（内容驱动课堂的“生成器”）。

设计参考 OpenMAIC 的两阶段思路（需求 → 大纲 → 逐页内容），这里收敛为“单节”：
  知识点(concept) + 模块(module)  →  一节课（pages[].blocks[]）
产出的 block 类型严格限定为现有前端 renderBlock 已支持的：
  paragraph / callout / bullets / compare / steps / question
（不产出写死的 scene/figure，避免依赖固定情境）

缓存：data/content/generated/<slug>.json
  同知识点只生成一次，之后直接复用；文件里保留 concept/module 便于反查。

约定：本模块不直接依赖 FastAPI；由 CurriculumService 持有并调用。
"""
from __future__ import annotations

import hashlib
import json
import re
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from kt.storage import StatePath as Path
from kt.storage import StorageUnavailable
from typing import Callable, Optional

from kt.figure_skills import FigureSkillError, prompt_catalog as figure_skill_catalog
from kt.figure_skills import resolve as resolve_figure_skill
from kt.figures import render_svg
from kt.physics_kit import PhysicsKitError, prompt_catalog as physics_kit_catalog
from kt.physics_kit import render_scene as render_physics_scene
from kt.physics_kit import scene_for_figure
from kt.phet_simulations import clean_simulation_block, ensure_simulation, prompt_catalog as phet_prompt_catalog
from kt.paths import CONTENT_DIR

GENERATED_DIR = CONTENT_DIR / "generated"

# 生成一节课的页数与题目数上限（控制生成耗时与 token）
MAX_PAGES = 6
MAX_QUESTIONS = 3
MAX_PAGE_WORKERS = 3

_SYS_PROMPT = """把初中物理知识点转成结构化 JSON。
只输出一个 JSON 对象，顶层只含 title、summary、pages 三个键；不要输出"课题/教学目标/教学过程"等教案字段。
pages 是数组（5~6 项），每项形如 {"id":"p1","type":"explain","title":"页面标题","blocks":[...]}。
blocks 只允许这些类型：
{"type":"paragraph","text":"…"}
{"type":"callout","kind":"key|tip|warn","text":"…"}
{"type":"bullets","items":["…"]}
{"type":"compare","left":{"title":"…","lines":["…"],"note":"…"},"right":{"title":"…","lines":["…"],"note":"…"}}
{"type":"steps","items":[{"title":"…","text":"…"}]}
{"type":"question","id":"q1","stem":"…","options":[["A","…"],["B","…"],["C","…"],["D","…"]],"answer":"A","explain_ok":"…","explain_bad":"…"}
{"type":"diagram","caption":"…","object":"球","surface":"none|ground|water|table","object_state":"partial|submerged|bottom|none","forces":[{"label":"F浮 浮力","dir":"up|down|left|right","color":"g|n|p|gd|ng","len":1}]}
{"type":"activity","title":"…","object":"球","surface":"none|ground|water|table","object_state":"partial|submerged|bottom|none","hint":"…","forces":[{"id":"G","label":"重力","from":"地球","dir":"down","color":"g","len":1,"correct":true},{"id":"F","label":"浮力","from":"水","dir":"up","color":"n","len":1,"correct":true},{"id":"P","label":"水对球的压力","from":"水","dir":"down","color":"p","len":1,"correct":false}]}
{"type":"figure","skill":"pulley.fixed","caption":"定滑轮","params":{"mass_a":4}}
{"type":"illustration","title":"…","caption":"…","shapes":[{"s":"box","x":10,"y":38,"w":14,"h":22,"label":"音叉","note":"振动发声"},{"s":"wave","x1":28,"y1":49,"x2":72,"y2":49,"label":"声波"},{"s":"circle","x":84,"y":49,"r":6,"label":"人耳","note":"接收声波"},{"s":"arrow","x1":50,"y1":86,"x2":50,"y2":68,"label":"振动"},{"s":"ray","x1":8,"y1":10,"x2":60,"y2":60,"label":"光线"},{"s":"text","x":50,"y":10,"label":"真空不能传声"}]}
pages 需覆盖：概念讲解、示意图或受力图、易混对比(compare)、分步例题(steps)、练习(activity 或 2~3 道 question)、小结。
画图规则（重要）：
  只有“分析物体受力”的知识点（力/弹力/重力/摩擦力/浮力/压强/平衡/简单机械）才能用 diagram（受力图）和/或 activity（选力互动）。
  涉及斜面、滑轮组、定滑轮、动滑轮、绳子和重物的“场景图”必须用 figure，不要用 diagram 画方块代替。
  figure 优先使用 physics-kit 场景：如果上下文给出了“可用 physics-kit 场景”，优先输出
    {"type":"figure","scene_id":"fixed-pulley","caption":"定滑轮"}；
    需要改参数时加 "overrides":{"nodes":{"A":{"mass":4}}}。
  没有匹配场景时，再使用 skill + params；不要输出坐标，也不要输出 Typst 代码：
    {"type":"figure","skill":"incline.scene","caption":"30° 斜面上的物块 A","params":{"angle":30,"length":6,"mass":2,"force":true}}
    {"type":"figure","skill":"pulley.incline","caption":"斜面与滑轮组","params":{"angle":30,"length":7,"mass_a":4,"mass_b":4}}
    {"type":"figure","skill":"pulley.fixed","caption":"定滑轮","params":{"mass_a":2}}
    {"type":"figure","skill":"pulley.movable","caption":"动滑轮","params":{"mass":2}}
    {"type":"figure","skill":"incline.fbd","caption":"物块 A 的受力图","params":{"angle":30,"force":true}}
    {"type":"figure","skill":"optics.convex","caption":"凸透镜成像","params":{"focal":1.5,"distance":2.6}}
    {"type":"figure","skill":"circuit.series","caption":"串联电路","params":{"r1":10,"r2":20,"voltage":6}}
    {"type":"figure","skill":"circuit.parallel","caption":"并联电路","params":{"r1":10,"r2":20,"voltage":6}}
  简单机械/滑轮/斜面页至少有一张 figure；受力分析仍可另用 diagram/activity 补充。
  凸透镜成像页用 skill=optics.convex；串并联电路页用 skill=circuit.series / circuit.parallel。
  若可用 PhET 完整仿真与本页目标直接匹配，优先用 simulation block；不要把 PhET 仿真再画成图片。
  运动学（机械运动/参照物/运动状态/速度/路程与时间）不是受力分析：不要画受力箭头，也不要用 activity；用 illustration 画运动情境（物体、参照物、运动方向、小车/地面等），或用 compare 对比不同参照物下的判断。
  非力学（声/光/热/温度/物态变化/电/磁）用 illustration 画示意图（声波、光路、电路、物态变化、磁感线），严禁 diagram/activity。
  每个知识点至少有一个贴合主题的图：受力分析用 diagram/activity，简单机械场景用 figure，其余一律用 illustration。
  diagram 的 caption 只描述图中实际出现的物体和力，不要写图里没有的小车、人等。
color：g 重力(红)、n 支持力/浮力(蓝)、p 压力/拉力(绿)、gd 黄、ng 灰；dir 只能 up/down/left/right；surface 只能 none/ground/water/table。
object_state 只在水面场景使用：partial 部分浸入（漂浮）、submerged 完全浸没（悬浮）、bottom 沉底（下沉）、none 不涉及；同一组对比图必须用不同 object_state 和不同 len 体现状态差异。
len 是箭头相对长度（0.45~1.8，默认 1）：例如下沉时 F浮 的 len 取 0.7、G 的 len 取 1.3，漂浮/悬浮时二者 len 都为 1；不能只靠文字说明力的相对大小。
illustration 坐标 x,y 取值 0~100（左上为原点，y 向下）；s 只能是 box(需 x,y,w,h)/circle(需 x,y,r)/arrow|ray|wave(需 x1,y1,x2,y2)/text(需 x,y)；label 可省略，note 可选（点击显示）。
activity 至少 2 个 correct:true + 1 个 correct:false；question 必须有 A/B/C/D 四个选项与 answer/explain_ok/explain_bad。
内容限人教版初中物理，物理严谨，中文口语化。"""


# ── OpenMAIC 式两阶段：先大纲，再逐页生成 ──
_PLAN_SYS = """你是初中物理课程设计师。只输出一个 JSON 对象，不要输出教案、解释或代码围栏。
结构：
{"title":"≤20字课题","summary":"一句话课程概要","pages":[
  {"title":"页面标题","goal":"这一页要让学生学会什么","key_points":["具体要点1","具体要点2"],"blocks":["paragraph","illustration"]}
]}
硬性要求：
1. 5~6 页，按“情境导入 → 概念建立 → 图示/受力分析 → 例题或对比 → 当堂练习 → 小结”组织。
2. 每页 2~4 个 block 类型，只能从 paragraph/callout/bullets/compare/steps/question/diagram/activity/figure/illustration 中选。
3. 至少 1 页有图：受力分析类用 diagram 或 activity；斜面/滑轮/简单机械场景用 figure；运动学、声/光/热/电/磁用 illustration。非受力分析页严禁 diagram/activity。
4. 至少 1 页有 question 或 activity（练习页），第 1 页不要直接做题，最后 1 页必须小结。
5. key_points 2~4 条，必须写本节的具体内容，不要“理解概念”这类空话。
6. 每页标题要能看出教学作用（如“为什么会有浮力”“沉浮条件对比”），不要都叫“知识讲解”。
只输出 JSON。"""

_PAGE_SYS = """你现在只负责初中物理课件中的“一页”，不要生成整课。
只输出一个 JSON 对象：{"id":"p1","type":"explain","title":"页面标题","blocks":[...]}。
不要输出 title/summary/pages 外壳；这一页只讲大纲指定的内容，不要重复其他页。
blocks 数量控制在 2~4 个，只允许：
{"type":"paragraph","text":"…"}
{"type":"callout","kind":"key|tip|warn","text":"…"}
{"type":"bullets","items":["…"]}
{"type":"compare","left":{"title":"…","lines":["…"],"note":"…"},"right":{"title":"…","lines":["…"],"note":"…"}}
{"type":"steps","items":[{"title":"…","text":"…"}]}
{"type":"question","id":"q1","stem":"…","options":[["A","…"],["B","…"],["C","…"],["D","…"]],"answer":"A","explain_ok":"…","explain_bad":"…"}
{"type":"diagram","caption":"…","object":"球","surface":"none|ground|water|table","object_state":"partial|submerged|bottom|none","forces":[{"label":"F浮 浮力","dir":"up|down|left|right","color":"g|n|p|gd|ng","len":1}]}
{"type":"activity","title":"…","object":"球","surface":"none|ground|water|table","object_state":"partial|submerged|bottom|none","hint":"…","forces":[{"id":"G","label":"重力","from":"地球","dir":"down","color":"g","len":1,"correct":true}]}
{"type":"figure","skill":"pulley.fixed","caption":"定滑轮","params":{"mass_a":4}}
{"type":"illustration","title":"…","caption":"…","shapes":[{"s":"box","x":10,"y":38,"w":14,"h":22,"label":"音叉"},{"s":"wave","x1":28,"y1":49,"x2":72,"y2":49,"label":"声波"},{"s":"arrow","x1":50,"y1":86,"x2":50,"y2":68,"label":"振动"},{"s":"text","x":50,"y":10,"label":"说明"}]}
{"type":"simulation","sim_id":"masses-and-springs","title":"质量与弹簧","task":"改变悬挂质量，观察弹簧伸长变化"}
画图规则：
- 只有受力分析页能用 diagram/activity；斜面、滑轮、简单机械场景必须用 figure；凸透镜成像用 kind=optics 的 figure；串并联电路用 kind=circuit 的 figure；其余运动学、声/热/磁页用 illustration。
- figure 优先使用 skill + params；不要输出坐标，也不要输出 Typst 代码。
- 定滑轮用 skill=pulley.fixed；动滑轮用 skill=pulley.movable；斜面滑轮组用 skill=pulley.incline；斜面场景用 incline.scene；斜面受力图用 incline.fbd。
- 凸透镜成像用 optics.convex；串联用 circuit.series；并联用 circuit.parallel。
- diagram 的 caption 只描述图中实际出现的物体和力，不要写图里没有的小车、人等。
- illustration 坐标 x,y 取 0~100（左上为原点，y 向下）；s 只能是 box(需 x,y,w,h)/circle(需 x,y,r)/arrow|ray|wave(需 x1,y1,x2,y2)/text(需 x,y)。
- len 是箭头相对长度 0.45~1.8；surface 只能 none/ground/water/table。
- activity 至少 2 个 correct:true + 1 个 correct:false；question 必须有 A/B/C/D 四个选项与 answer/explain_ok/explain_bad。
物理必须严谨，中文口语化，文字简洁可扫读，不要写成教师逐字稿。"""

_FIGURE_SKILL_HELP = "\n\n" + figure_skill_catalog()
_PHET_SIMULATION_HELP = "\n\n" + phet_prompt_catalog()
_SYS_PROMPT += _FIGURE_SKILL_HELP
_PAGE_SYS += _FIGURE_SKILL_HELP
if _PHET_SIMULATION_HELP:
    _SYS_PROMPT += _PHET_SIMULATION_HELP
    _PAGE_SYS += _PHET_SIMULATION_HELP

_ALLOWED_BLOCKS = ("paragraph", "callout", "bullets", "compare", "steps",
                   "question", "diagram", "activity", "illustration", "figure", "simulation")
_FORCE_TOPIC_KEYS = ("力", "弹力", "重力", "摩擦力", "浮力", "压强", "平衡",
                     "简单机械", "杠杆", "滑轮", "压强")
_MOTION_TOPIC_KEYS = ("运动", "参照物", "速度", "路程", "时间", "机械运动")


def _topic_kind(concept: str, module: str = "") -> str:
    """把知识点粗分为 force / motion / other，决定能不能画受力图。"""
    text = f"{concept}{module}"
    if any(k in text for k in _FORCE_TOPIC_KEYS):
        return "force"
    if any(k in text for k in _MOTION_TOPIC_KEYS):
        return "motion"
    return "other"


def _figure_type(kind: str) -> str:
    return "diagram" if kind == "force" else "illustration"


def _dedupe(seq: list[str], limit: int = 4) -> list[str]:
    out: list[str] = []
    for x in seq:
        if x and x not in out:
            out.append(x)
    return out[:limit]


def _fallback_plan(concept: str, module: str, level: int) -> dict:
    """大纲模型失败时的保底页计划，保证逐页生成仍可继续。"""
    kind = _topic_kind(concept, module)
    fig = _figure_type(kind)
    return {
        "title": concept,
        "summary": f"{concept}的核心概念、图示与应用。",
        "pages": [
            {"title": f"从生活现象认识{concept}", "goal": "用熟悉情境引出问题",
             "key_points": ["观察到的现象", "本节要解决的问题"], "blocks": ["paragraph", "bullets"]},
            {"title": f"{concept}的核心概念", "goal": "建立概念和基本规律",
             "key_points": ["概念的定义", "成立条件", "常见误区"], "blocks": ["paragraph", "callout"]},
            {"title": f"用图看懂{concept}", "goal": "把抽象关系可视化",
             "key_points": ["图中各部分的含义", "变化时会发生什么"], "blocks": ["paragraph", fig]},
            {"title": "例题与对比", "goal": "在典型情境中应用",
             "key_points": ["第一步先判断什么", "易混点对比"], "blocks": ["steps", "compare"]},
            {"title": "当堂练习", "goal": "检查是否真正理解",
             "key_points": ["独立完成", "说清理由"], "blocks": ["question"]},
            {"title": "小结", "goal": "回到本节主线",
             "key_points": ["最重要的结论", "下次课的前置"], "blocks": ["bullets", "callout"]},
        ],
    }


def _sanitize_plan(raw, concept: str, module: str, level: int) -> Optional[dict]:
    """规整大纲：页数、block 类型、图示与练习页是否齐全。"""
    if not isinstance(raw, dict):
        return None
    pages_in = raw.get("pages")
    if not isinstance(pages_in, list) or not (3 <= len(pages_in) <= 8):
        return None
    kind = _topic_kind(concept, module)
    pages: list[dict] = []
    for p in pages_in[:6]:
        if not isinstance(p, dict):
            continue
        title = str(p.get("title") or "").strip()
        if not title:
            continue
        goal = str(p.get("goal") or "").strip()
        kps = [str(x).strip() for x in (p.get("key_points") or []) if str(x).strip()][:4]
        blocks = [str(x).strip() for x in (p.get("blocks") or [])
                  if str(x).strip() in _ALLOWED_BLOCKS]
        if kind != "force":
            blocks = ["illustration" if b in ("diagram", "activity") else b for b in blocks]
        if not blocks:
            blocks = ["paragraph"]
        pages.append({"title": title, "goal": goal, "key_points": kps,
                      "blocks": _dedupe(blocks)})
    if len(pages) < 3:
        return None

    fig_set = {"diagram", "activity"} if kind == "force" else {"illustration"}
    if not any(fig_set & set(p["blocks"]) for p in pages):
        idx = min(2, len(pages) - 1)
        pages[idx]["blocks"] = _dedupe(pages[idx]["blocks"] + [_figure_type(kind)])
    if not any({"question", "activity"} & set(p["blocks"]) for p in pages):
        idx = max(0, len(pages) - 2)
        pages[idx]["blocks"] = _dedupe(pages[idx]["blocks"] + ["question"])

    return {
        "title": str(raw.get("title") or "").strip() or concept,
        "summary": str(raw.get("summary") or "").strip(),
        "pages": pages,
    }


def _coerce_page(raw) -> Optional[dict]:
    """把模型输出收敛成单页对象（兼容外包一层 page/pages 的情况）。"""
    if not isinstance(raw, dict):
        return None
    page = raw
    if not isinstance(page.get("blocks"), list):
        for key in ("page", "data"):
            if isinstance(raw.get(key), dict) and isinstance(raw[key].get("blocks"), list):
                page = raw[key]
                break
        else:
            pages = raw.get("pages")
            if isinstance(pages, list) and pages and isinstance(pages[0], dict):
                page = pages[0]
    blocks = page.get("blocks")
    if not isinstance(blocks, list) or not blocks:
        return None
    valid_blocks = [b for b in blocks if isinstance(b, dict) and clean_block(b)]
    if not valid_blocks:
        return None
    return {
        "id": str(page.get("id") or "").strip() or "p",
        "type": str(page.get("type") or "explain").strip() or "explain",
        "title": str(page.get("title") or "").strip(),
        "blocks": valid_blocks,
    }


# 难度层级说明（L1 最易 → L4 最难），生成时注入提示词，并用于缓存区分
LEVEL_GUIDE = {
    1: "L1 概念辨认：以最基础的概念辨析和单一情境为主，题目直接套用定义，选项差异明显。",
    2: "L2 标准应用：常规情境下的套公式/判断，含简单计算（1~2 步），选项有常见误区。",
    3: "L3 变式迁移：多物体、多力或需要两步以上分析的情境，含干扰信息和易混条件。",
    4: "L4 综合开放：跨知识点的综合题、需要自己建立模型或讨论多种情况，含开放性追问。",
}


def slug_for(module: str, concept: str, level: int = 0, owner: str = "") -> str:
    key = f"{module}|{concept}|{int(level or 0)}"
    if owner:
        key += "|owner:" + owner
    h = hashlib.md5(key.encode("utf-8")).hexdigest()[:10]
    return f"gen-{h}"


def _extract_json(text: str) -> Optional[dict]:
    """从模型输出里稳健地取出第一个 JSON 对象。"""
    if not text:
        return None
    s = text.strip()
    # 去掉 ```json ... ``` 围栏
    s = re.sub(r"^```[a-zA-Z]*\s*", "", s)
    s = re.sub(r"\s*```$", "", s)
    decoder = json.JSONDecoder()
    for match in re.finditer(r"\{", s):
        try:
            value, _ = decoder.raw_decode(s, match.start())
        except json.JSONDecodeError:
            continue
        if isinstance(value, dict):
            return value
    return None


def _norm_options(opts) -> list[list[str]]:
    """规整选项为 [["A","文本"], ...]，最多 4 个。"""
    out: list[list[str]] = []
    letters = "ABCD"
    if isinstance(opts, dict):
        opts = [[k, v] for k, v in opts.items()]
    for i, o in enumerate(opts or []):
        if i >= 4:
            break
        if isinstance(o, (list, tuple)) and len(o) >= 2:
            out.append([letters[i], str(o[1]).strip()])
        else:
            out.append([letters[i], str(o).strip()])
    return out


_DIRS = ("up", "down", "left", "right")
_COLORS = ("g", "n", "p", "gd", "ng")
_SURFACES = ("none", "ground", "water", "table")
_OBJECT_STATES = ("partial", "submerged", "bottom", "none")


def _force_len(v) -> float:
    try:
        return round(max(0.45, min(1.8, float(v))), 2)
    except (TypeError, ValueError):
        return 1.0


def _clean_diagram(b: dict) -> Optional[dict]:
    forces = []
    for f in (b.get("forces") or []):
        if not isinstance(f, dict):
            continue
        label = str(f.get("label", "")).strip()
        if not label:
            continue
        forces.append({"label": label,
                       "dir": f.get("dir") if f.get("dir") in _DIRS else "down",
                       "color": f.get("color") if f.get("color") in _COLORS else "n",
                       "len": _force_len(f.get("len"))})
    if not forces:
        return None
    surface = b.get("surface") if b.get("surface") in _SURFACES else "none"
    state = b.get("object_state")
    if state not in _OBJECT_STATES:
        state = "partial" if surface == "water" else "none"
    return {"type": "diagram",
            "caption": str(b.get("caption", "")).strip(),
            "object": str(b.get("object", "")).strip() or "物体",
            "surface": surface,
            "object_state": state,
            "forces": forces}


def _clean_activity(b: dict) -> Optional[dict]:
    forces, seen = [], set()
    for i, f in enumerate(b.get("forces") or []):
        if not isinstance(f, dict):
            continue
        label = str(f.get("label", "")).strip()
        if not label:
            continue
        fid = str(f.get("id", "")).strip() or f"f{i+1}"
        while fid in seen:
            fid += "_"
        seen.add(fid)
        raw_correct = f.get("correct")
        correct = raw_correct is True or (
            isinstance(raw_correct, str)
            and raw_correct.strip().lower() in ("true", "1", "yes", "y")
        )
        forces.append({"id": fid, "label": label,
                       "from": str(f.get("from", "")).strip(),
                       "dir": f.get("dir") if f.get("dir") in _DIRS else "down",
                       "color": f.get("color") if f.get("color") in _COLORS else "n",
                       "len": _force_len(f.get("len")),
                       "correct": correct})
    if len(forces) < 2:
        return None
    if not any(f["correct"] for f in forces):
        forces[0]["correct"] = True
    surface = b.get("surface") if b.get("surface") in _SURFACES else "none"
    state = b.get("object_state")
    if state not in _OBJECT_STATES:
        state = "partial" if surface == "water" else "none"
    return {"type": "activity",
            "title": str(b.get("title", "")).strip(),
            "object": str(b.get("object", "")).strip() or "物体",
            "surface": surface,
            "object_state": state,
            "hint": str(b.get("hint", "")).strip(),
            "forces": forces}


_SHAPES = ("box", "circle", "arrow", "ray", "wave", "text")
_ICOLORS = _COLORS + ("ink", "accent", "muted")


def _num(v, lo: float = 0.0, hi: float = 100.0) -> Optional[float]:
    try:
        return round(max(lo, min(hi, float(v))), 2)
    except (TypeError, ValueError):
        return None


def _clean_illustration(b: dict) -> Optional[dict]:
    """非力学知识点的示意图：一组带坐标的图元，前端绘制并与点击互动。"""
    shapes = []
    for sh in (b.get("shapes") or []):
        if not isinstance(sh, dict):
            continue
        kind = str(sh.get("s") or sh.get("shape") or "").strip()
        if kind not in _SHAPES:
            continue
        out = {"s": kind,
               "label": str(sh.get("label", "")).strip(),
               "note": str(sh.get("note", "")).strip(),
               "color": sh.get("color") if sh.get("color") in _ICOLORS else ""}
        if kind == "box":
            vals = (_num(sh.get("x")), _num(sh.get("y")), _num(sh.get("w"), 2), _num(sh.get("h"), 2))
        elif kind == "circle":
            vals = (_num(sh.get("x", sh.get("cx"))), _num(sh.get("y", sh.get("cy"))), _num(sh.get("r"), 1, 40))
        elif kind in ("arrow", "ray", "wave"):
            vals = (_num(sh.get("x1")), _num(sh.get("y1")), _num(sh.get("x2")), _num(sh.get("y2")))
        else:  # text
            vals = (_num(sh.get("x")), _num(sh.get("y")))
            if not out["label"] or None in vals:
                continue
        if None in vals:
            continue
        keys = {"box": ("x", "y", "w", "h"), "circle": ("x", "y", "r"),
                "arrow": ("x1", "y1", "x2", "y2"), "ray": ("x1", "y1", "x2", "y2"),
                "wave": ("x1", "y1", "x2", "y2"), "text": ("x", "y")}[kind]
        out.update(dict(zip(keys, vals)))
        shapes.append(out)
    if not shapes:
        return None
    return {"type": "illustration",
            "title": str(b.get("title", "")).strip(),
            "caption": str(b.get("caption", "")).strip(),
            "shapes": shapes}


def _clean_figure(b: dict) -> Optional[dict]:
    """物理图：physics-kit 场景 > skill registry > 旧的 spec 写法。"""
    caption = str(b.get("caption", "")).strip()
    scene_id = str(b.get("scene_id") or "").strip()
    if not scene_id and isinstance(b.get("scene"), str):
        scene_id = b["scene"].strip()
    if scene_id:
        try:
            return scene_for_figure(scene_id, caption, b.get("overrides"))
        except PhysicsKitError:
            return None
    if isinstance(b.get("scene"), dict):
        try:
            svg = render_physics_scene(b["scene"])
        except PhysicsKitError:
            return None
        return {"type": "figure", "engine": "physics-kit",
                "caption": caption, "svg": svg}

    skill_id = str(b.get("skill") or "").strip()
    if skill_id:
        try:
            clean = resolve_figure_skill(skill_id, b.get("params") or b.get("spec") or {})
        except FigureSkillError:
            return None
    else:
        spec = b.get("spec")
        if not isinstance(spec, dict):
            return None
        kind = str(spec.get("kind") or "").strip().lower()
        if kind not in ("incline", "pulley", "optics", "circuit", "refraction"):
            return None
        clean: dict = {"kind": kind}
        if kind in ("incline", "pulley"):
            view = str(spec.get("view") or "scene").strip().lower()
            clean["view"] = view if view in ("scene", "fbd") else "scene"
        if kind == "incline":
            for key in ("angle", "length", "mass", "at", "size"):
                if spec.get(key) is not None:
                    clean[key] = spec.get(key)
            clean["force"] = bool(spec.get("force"))
            clean["friction"] = bool(spec.get("friction"))
        elif kind == "pulley":
            mode = str(spec.get("mode") or "incline").strip().lower()
            clean["mode"] = mode if mode in ("incline", "fixed", "movable") else "incline"
            for key in ("angle", "length", "mass", "mass_a", "mass_b", "at"):
                if spec.get(key) is not None:
                    clean[key] = spec.get(key)
            clean["friction"] = bool(spec.get("friction", True))
        elif kind == "refraction":
            clean["direction"] = spec.get("direction", "air_to_water")
            clean["angle"] = spec.get("angle", 40)
        elif kind == "optics":
            for key in ("focal", "distance", "height"):
                if spec.get(key) is not None:
                    clean[key] = spec.get(key)
        else:
            mode = str(spec.get("mode") or "series").strip().lower()
            clean["mode"] = mode if mode in ("series", "parallel") else "series"
            for key in ("r1", "r2", "voltage"):
                if spec.get(key) is not None:
                    clean[key] = spec.get(key)
    kind = clean["kind"]
    try:
        svg = render_svg(clean)
    except StorageUnavailable:
        raise
    except Exception:  # noqa: BLE001
        return None
    engine = "svg" if kind == "refraction" else ("cetz" if kind in ("optics", "circuit") else "typed-physics")
    return {"type": "figure", "engine": engine,
            "skill": skill_id, "caption": str(b.get("caption", "")).strip(),
            "spec": clean, "svg": svg}


def _question_key(b: dict, prefix: str = "") -> str:
    """题目内容指纹：题干/选项/答案任一变化，旧作答就不会再命中。"""
    payload = {
        "stem": str(b.get("stem", "")).strip(),
        "options": b.get("options") or [],
        "answer": str(b.get("answer", "")).strip().upper(),
        "explain_ok": str(b.get("explain_ok", "")).strip(),
        "explain_bad": str(b.get("explain_bad", "")).strip(),
    }
    raw = json.dumps(payload, ensure_ascii=False, sort_keys=True)
    return f"{prefix}q-{hashlib.sha1(raw.encode('utf-8')).hexdigest()[:12]}"


def clean_block(b: dict, qid: Optional[str] = None) -> Optional[dict]:
    """把单个模型 block 规整成前端可渲染结构；不合法返回 None。

    qid：题目 block 的稳定 id（整课清洗时按顺序生成；单块重做时沿用原 id）。
    """
    if not isinstance(b, dict):
        return None
    t = b.get("type")
    if t == "paragraph":
        txt = str(b.get("text", "")).strip()
        return {"type": "paragraph", "text": txt} if txt else None
    if t == "bullets":
        items = [str(x).strip() for x in (b.get("items") or []) if str(x).strip()]
        return {"type": "bullets", "items": items} if items else None
    if t == "callout":
        kind = b.get("kind") if b.get("kind") in ("key", "tip", "warn") else "key"
        txt = str(b.get("text", "")).strip()
        return {"type": "callout", "kind": kind, "text": txt} if txt else None
    if t == "steps":
        items = []
        for s in (b.get("items") or []):
            if isinstance(s, dict):
                items.append({"title": str(s.get("title", "")).strip(),
                              "text": str(s.get("text", "")).strip()})
            elif str(s).strip():
                items.append({"title": "", "text": str(s).strip()})
        return {"type": "steps", "items": items} if items else None
    if t == "compare":
        left, right = b.get("left") or {}, b.get("right") or {}
        if not isinstance(left, dict) or not isinstance(right, dict):
            return None
        return {"type": "compare",
                "left": {"title": str(left.get("title", "")).strip(),
                         "lines": [str(x).strip() for x in (left.get("lines") or []) if str(x).strip()],
                         "note": str(left.get("note", "")).strip()},
                "right": {"title": str(right.get("title", "")).strip(),
                          "lines": [str(x).strip() for x in (right.get("lines") or []) if str(x).strip()],
                          "note": str(right.get("note", "")).strip()}}
    if t == "question":
        opts = _norm_options(b.get("options"))
        if len(opts) < 2:
            return None
        ans = str(b.get("answer", "")).strip().upper()[:1]
        if ans not in [o[0] for o in opts]:
            return None
        return {"type": "question", "id": _question_key(b),
                "stem": str(b.get("stem", "")).strip(),
                "options": opts, "answer": ans,
                "explain_ok": str(b.get("explain_ok", "")).strip(),
                "explain_bad": str(b.get("explain_bad", "")).strip()}
    if t == "diagram":
        return _clean_diagram(b)
    if t == "activity":
        return _clean_activity(b)
    if t == "illustration":
        return _clean_illustration(b)
    if t == "figure":
        return _clean_figure(b)
    if t == "simulation":
        return clean_simulation_block(b)
    return None


def _clean_lesson(raw: dict, module: str, concept: str, slug: str) -> Optional[dict]:
    """把模型输出规整成与 lessons.json 同构、且前端可渲染的结构。"""
    if not isinstance(raw, dict):
        return None
    pages_in = raw.get("pages")
    if not isinstance(pages_in, list) or not pages_in:
        return None

    pages: list[dict] = []
    qseq = 0
    for pi, p in enumerate(pages_in[:MAX_PAGES]):
        if not isinstance(p, dict):
            continue
        blocks_in = p.get("blocks")
        if not isinstance(blocks_in, list):
            continue
        blocks: list[dict] = []
        for b in blocks_in:
            if not isinstance(b, dict):
                continue
            if b.get("type") == "question":
                qseq += 1
                blk = clean_block(b, qid=f"q{qseq}")
            else:
                blk = clean_block(b)
            if blk:
                blocks.append(blk)
        if blocks:
            pages.append({"id": f"p{pi+1}", "type": str(p.get("type", "explain")).strip() or "explain",
                          "title": str(p.get("title", "")).strip() or f"第 {pi+1} 页",
                          "blocks": blocks})

    if not pages:
        return None

    ensure_simulation(pages, concept)
    return {
        "id": slug,
        "title": str(raw.get("title", "")).strip() or concept,
        "summary": str(raw.get("summary", "")).strip(),
        "status": "published",
        "concept": concept,
        "module": module,
        "generated": True,
        "pages": pages,
    }


class LessonGenerator:
    """用 LLM 生成单节课，并落盘缓存。"""

    def __init__(self, agent):
        self.agent = agent
        GENERATED_DIR.mkdir(parents=True, exist_ok=True)

    def _path(self, slug: str) -> Path:
        return GENERATED_DIR / f"{slug}.json"

    def cached(self, slug: str) -> Optional[dict]:
        p = self._path(slug)
        if not p.exists():
            return None
        try:
            return json.loads(p.read_text("utf-8"))
        except StorageUnavailable:
            raise
        except Exception:  # noqa: BLE001
            return None

    def _save(self, slug: str, lesson: dict) -> None:
        self._path(slug).write_text(json.dumps({
            "version": 1,
            "concept": lesson.get("concept", ""),
            "module": lesson.get("module", ""),
            "level": int(lesson.get("level") or 0),
            "generated_at": int(time.time()),
            "lesson": lesson,
        }, ensure_ascii=False, indent=1), "utf-8")

    def plan(self, concept: str, module: str = "", level: int = 0,
             timeout: int = 60) -> dict:
        """第一阶段：只生成教学大纲（页标题、目标、要点、建议 block 类型）。"""
        client = self.agent._client() if hasattr(self.agent, "_client") else None
        if client is None:
            return _fallback_plan(concept, module, level)
        lv_hint = LEVEL_GUIDE.get(level, "")
        user = f"知识点：{concept}。模块：{module or '初中物理'}。"
        if lv_hint:
            user += f"难度要求：{lv_hint}"
        user += "请先输出这节课的教学大纲 JSON。"
        messages = [{"role": "system", "content": _PLAN_SYS},
                    {"role": "user", "content": user}]
        for attempt in range(2):
            try:
                out = client.chat(messages, temperature=[0.4, 0.2][attempt],
                                  max_tokens=1800, timeout=timeout,
                                  response_format={"type": "json_object"})
            except StorageUnavailable:
                raise
            except Exception:  # noqa: BLE001
                continue
            plan = _sanitize_plan(_extract_json(out or ""), concept, module, level)
            if plan:
                return plan
            messages += [
                {"role": "assistant", "content": (out or "")[:2000]},
                {"role": "user", "content": "大纲格式不对。只输出 {title, summary, pages}；"
                                            "pages 5~6 项，每项含 title/goal/key_points/blocks；"
                                            "blocks 只能从给定类型中选。请重新输出 JSON。"},
            ]
        return _fallback_plan(concept, module, level)

    def draft_page(self, plan: dict, page: dict, index: int, concept: str,
                   module: str = "", level: int = 0, timeout: int = 90) -> dict:
        """第二阶段：只生成大纲中的一页，失败时不拖垮整节课。"""
        client = self.agent._client() if hasattr(self.agent, "_client") else None
        if client is None:
            raise RuntimeError("未配置模型，暂时无法生成讲解")
        kind = _topic_kind(concept, module)
        outline = "\n".join(
            f"{i + 1}. {p.get('title', '')} — {p.get('goal', '')}"
            for i, p in enumerate(plan.get("pages") or [])
        )
        required = "、".join(page.get("blocks") or ["paragraph"])
        user = (
            f"课题：{plan.get('title') or concept}\n"
            f"课程概要：{plan.get('summary') or ''}\n"
            f"全课页面：\n{outline}\n\n"
            f"现在只生成第 {index + 1} 页：{page.get('title', '')}\n"
            f"本页目标：{page.get('goal', '')}\n"
            f"本页要点：{'；'.join(page.get('key_points') or [])}\n"
            f"建议块类型：{required}\n"
        )
        if kind != "force":
            user += ("注意：本节不是受力分析，禁止输出 diagram/activity；"
                     "需要图时只能用 illustration（画情境/光路/波形/电路等）。\n")
        else:
            user += ("注意：本节是受力分析，图示优先用 diagram 或 activity；"
                     "caption 只描述图里实际出现的物体和力。\n")
        scene_hint = physics_kit_catalog(
            f"{concept} {page.get('title', '')} {' '.join(page.get('key_points') or [])}",
            limit=6,
        )
        if scene_hint:
            user += "\n" + scene_hint + "\n"
        if "折射" in concept:
            user += ('\n本课折射光路必须用 figure + skill="optics.refraction"，'
                     'params={"direction":"air_to_water"或"water_to_air","angle":40}。'
                     '此专用模板优先于上面场景目录；不要用 reflection-refraction 场景或自行拼光路坐标。\n')
        user += "只输出这一页的 JSON，不要输出整课外壳。"
        messages = [{"role": "system", "content": _PAGE_SYS},
                    {"role": "user", "content": user}]
        last_error = None
        for attempt in range(2):
            try:
                out = client.chat(messages, temperature=[0.4, 0.2][attempt],
                                  max_tokens=2800, timeout=timeout,
                                  response_format={"type": "json_object"}, enable_thinking=False)
            except StorageUnavailable:
                raise
            except Exception as exc:  # noqa: BLE001
                last_error = exc
                if "LLM HTTP" in str(exc):
                    raise RuntimeError(f"第 {index + 1} 页模型请求失败：{exc}") from exc
                continue
            last_error = None
            page_raw = _coerce_page(_extract_json(out or ""))
            if page_raw:
                if not page_raw.get("title"):
                    page_raw["title"] = page.get("title") or f"第 {index + 1} 页"
                return page_raw
            messages += [
                {"role": "assistant", "content": (out or "")[:2000]},
                {"role": "user", "content": "格式不对。只输出 {id, type, title, blocks}，"
                                            "blocks 必须是数组且至少 1 项。请重新输出 JSON。"},
            ]
        if last_error is not None:
            raise RuntimeError(f"第 {index + 1} 页模型请求失败：{last_error}") from last_error
        raise RuntimeError(f"第 {index + 1} 页多次未按结构返回（需要包含有效 blocks 的完整 JSON 页面）")

    def draft(self, concept: str, module: str = "", level: int = 0, timeout: int = 150,
              on_progress: Optional[Callable[[str, str], None]] = None) -> dict:
        """生成一节课的草稿（不落盘）：先大纲，再逐页并发生成；失败回退整课生成。"""
        concept = (concept or "").strip()
        module = (module or "").strip()
        level = int(level or 0)
        if not concept:
            raise RuntimeError("缺少知识点")
        slug = slug_for(module, concept, level)

        def progress(phase: str, msg: str) -> None:
            if on_progress:
                try:
                    on_progress(phase, msg)
                except StorageUnavailable:
                    raise
                except Exception:  # noqa: BLE001
                    pass

        progress("plan", "先定教学大纲：页结构、每页要点、图示类型")
        try:
            plan = self.plan(concept, module, level, timeout=min(60, timeout))
        except StorageUnavailable:
            raise
        except Exception as e:  # noqa: BLE001
            progress("observe", f"大纲生成失败，回退整课生成：{str(e)[:80]}")
            return self._draft_oneshot(concept, module, level, timeout, progress)
        progress("plan", f"大纲完成：{plan.get('title')}（{len(plan.get('pages') or [])} 页）")

        pages_raw: list[Optional[dict]] = [None] * len(plan.get("pages") or [])
        page_timeout = min(90, timeout)
        workers = min(MAX_PAGE_WORKERS, max(1, len(pages_raw)))

        def work(i: int, p: dict) -> tuple[int, dict]:
            return i, self.draft_page(plan, p, i, concept, module, level,
                                      timeout=page_timeout)

        with ThreadPoolExecutor(max_workers=workers) as ex:
            futures = {ex.submit(work, i, p): i for i, p in enumerate(plan.get("pages") or [])}
            for fut in as_completed(futures):
                i = futures[fut]
                try:
                    idx, page = fut.result()
                    pages_raw[idx] = page
                    progress("act", f"第 {idx + 1} 页完成")
                except StorageUnavailable:
                    raise
                except Exception as e:  # noqa: BLE001
                    progress("observe", f"第 {i + 1} 页失败：{str(e)[:100]}")

        pages = [p for p in pages_raw if p]
        need = max(3, (len(pages_raw) + 1) // 2)
        if len(pages) < need:
            progress("observe", f"逐页生成只成功 {len(pages)}/{len(pages_raw)} 页，回退整课生成")
            return self._draft_oneshot(concept, module, level, timeout, progress)

        raw = {"title": plan.get("title") or concept,
               "summary": plan.get("summary") or "",
               "pages": pages}
        lesson = _clean_lesson(raw, module, concept, slug)
        if not lesson:
            progress("observe", "逐页结果清洗失败，回退整课生成")
            return self._draft_oneshot(concept, module, level, timeout, progress)
        lesson["level"] = level
        lesson["outline"] = plan
        return lesson

    def _draft_oneshot(self, concept: str, module: str, level: int, timeout: int = 150,
                       progress: Optional[Callable[[str, str], None]] = None) -> dict:
        """回退路径：一次生成整课（保留旧行为，保证可用性）。"""
        slug = slug_for(module, concept, level)
        client = self.agent._client() if hasattr(self.agent, "_client") else None
        if client is None:
            raise RuntimeError("未配置模型，暂时无法生成讲解")

        lv_hint = LEVEL_GUIDE.get(level, "")
        user = f"知识点：{concept}。模块：{module or '初中物理'}。"
        if lv_hint:
            user += f"难度要求：{lv_hint}"
        user += "请输出 JSON。"
        messages = [{"role": "system", "content": _SYS_PROMPT},
                    {"role": "user", "content": user}]
        lesson = None
        last = ""
        for attempt in range(3):
            out = client.chat(messages, temperature=[0.3, 0.2, 0.1][attempt],
                              max_tokens=6000, timeout=timeout,
                              response_format={"type": "json_object"})
            last = out or ""
            raw = _extract_json(last)
            lesson = _clean_lesson(raw or {}, module, concept, slug) if raw else None
            if lesson:
                lesson["level"] = level
                break
            messages = messages + [
                {"role": "assistant", "content": (last or "")[:4000]},
                {"role": "user", "content": "格式不对。顶层对象只能有 title、summary、pages 三个键，"
                                            "pages 必须是数组、每项含 blocks 数组；不要写课题、教学目标、教学过程等教案字段。"
                                            "请重新只输出符合该结构的 JSON。"},
            ]
        if not lesson:
            raise RuntimeError("模型多次未按结构返回，请重试")
        if progress:
            progress("act", f"整课草稿完成：{len(lesson.get('pages') or [])} 页")
        return lesson

    def generate(self, concept: str, module: str = "", level: int = 0, timeout: int = 150, owner: str = "") -> dict:
        """生成（或复用）一节课。返回 lesson dict（与 lessons.json 同构）。

        level：0 表示不分层；1~4 表示按难度梯度生成（同知识点不同层分别缓存）。
        失败时抛 RuntimeError，由上层转成友好提示；不写半成品文件。
        """
        concept = (concept or "").strip()
        module = (module or "").strip()
        level = int(level or 0)
        slug = slug_for(module, concept, level, owner=owner)

        cached = self.cached(slug)
        if cached and cached.get("lesson"):
            return cached["lesson"]

        lesson = self.draft(concept, module, level, timeout)
        lesson.update(id=slug,owner=owner)
        self._save(slug, lesson)
        return lesson
