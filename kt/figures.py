"""Typst 物理图形渲染：只接受受控语义 JSON，生成确定性 SVG。

设计原则：
- LLM 只给物理参数，不给坐标；
- 每个 figure kind 是一个固定几何模板，绳子/切点/箭头由模板计算；
- 生成阶段预编译并缓存，前端只显示 SVG；
- 模板失败返回 FigureError，由课件层决定回退，不把半成品写进课件。
"""
from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
import tempfile
from pathlib import Path

from kt.paths import DATA, PROJECT_ROOT

CACHE_DIR = DATA / "figures_cache"

# 统一的视觉语言：细线、低饱和填充、深色文字，适合课件纸张背景。
INK = "#1f2430"
MUTED = "#7b7488"
LINE = "#3f4350"
GRID = "#c9c5d2"
BLUE = "#2f6f9f"
RED = "#c74b3a"
GREEN = "#2c7a58"
PURPLE = "#5b3b8c"
FILL = "#eef0fb"
PAPER = "#ffffff"

class FigureError(RuntimeError):
    pass


def _typst_bin() -> str:
    env = (os.environ.get("TYPST_BIN") or "").strip()
    if env and Path(env).exists():
        return env
    found = shutil.which("typst")
    if found:
        return found
    roots = [PROJECT_ROOT.parent / "typst", PROJECT_ROOT / "tools" / "typst"]
    for root in roots:
        if root.exists():
            hit = next(root.rglob("typst.exe"), None) or next(root.rglob("typst"), None)
            if hit:
                return str(hit)
    raise FigureError("未找到 typst 可执行文件，请设置 TYPST_BIN")


def _num(value, default: float, low: float, high: float) -> float:
    try:
        x = float(value)
    except (TypeError, ValueError):
        x = default
    return max(low, min(high, x))


def _pct(value) -> str:
    return f"{_num(value, 50, 5, 95):.1f}%"


def _cetz_head() -> str:
    return f'''#import "@preview/cetz:0.5.2": canvas, draw
#set page(width: auto, height: auto, margin: 8pt)
#set text(font: "Microsoft YaHei", size: 10pt, lang: "zh")
'''


def _incline_source(spec: dict) -> str:
    angle = _num(spec.get("angle"), 30, 1, 80)
    length = _num(spec.get("length"), 6, 1, 20)
    mass = _num(spec.get("mass"), 2, 0.1, 1000)
    at = _pct(spec.get("at", 50))
    size = _num(spec.get("size"), 1, 0.2, 4)
    view = str(spec.get("view") or "scene")
    friction = bool(spec.get("friction"))
    force = bool(spec.get("force"))
    mu = ", mu: (s: 0.30, k: 0.22)" if friction else ""
    load = (f'  force(on: "A", magnitude: $F$, angle: {angle:.2f}deg, label: $F$),\n'
            if force else "")
    scene = ('#scene(s, labels: "both", angles: "value", frictions: true)'
             if friction else '#scene(s, labels: "both", angles: "value")')
    draw = '#fbd(s, "A", axes: true, solve: false)' if view == "fbd" else scene
    return f'''#import "@preview/typed-physics:0.3.0": *
#set page(width: auto, height: auto, margin: 10pt)
#set text(font: ("Microsoft YaHei", "Noto Sans CJK SC", "DejaVu Sans"), size: 11pt, lang: "zh")
#let s = situation(
  ramp("incline", angle: {angle:.2f}deg, length: {length:.2f}),
  block("A", mass: {mass:.2f}, on: "incline", at: {at}, size: {size:.2f}{mu}),
{load})
{draw}
'''


def _fixed_source(spec: dict) -> str:
    mass = _num(spec.get("mass_a", spec.get("mass")), 4, 0.1, 1000)
    return _cetz_head() + f'''#canvas({{
  import draw: *

  let cy = 1.0
  let px = 1.8
  let py = 0.0
  let r = 0.45
  let lx = px - r
  let rx = px + r

  // 天花板 + 斜线阴影
  line((0, cy), (3.6, cy), stroke: 2pt)
  for i in range(0, 12) {{
    line((i * 0.3, cy), (i * 0.3 + 0.16, cy + 0.16), stroke: 0.6pt)
  }}

  // 固定支架
  line((px - 0.2, cy), (px + 0.2, cy), stroke: 2.5pt)
  line((px, cy), (px, py + r), stroke: 2pt)

  // 滑轮
  circle((px, py), radius: r, stroke: 1.2pt + rgb("{MUTED}"))
  circle((px, py), radius: 0.05, fill: black)
  content((px + 0.62, py + 0.12), [定滑轮], anchor: "west")

  // 绳子：左段 -> 上半圈 -> 右段
  let top-arc = range(0, 33).map(i => {{
    let a = calc.pi - i * calc.pi / 32
    (px + r * calc.cos(a), py + r * calc.sin(a))
  }})
  let rope = ((lx, -1.35), (lx, py)) + top-arc + ((rx, -1.95),)
  line(..rope, stroke: 1.7pt, mark: (end: "stealth", fill: black))

  // 重物 A
  rect((lx - 0.28, -1.8), (lx + 0.28, -1.35), stroke: 1.2pt, fill: rgb("{FILL}"))
  content((lx, -1.57), [A])
  content((lx, -1.98), text(size: 8pt, fill: rgb("{MUTED}"))[$m_A = {mass:g}" kg"$])

  // 自由端
  content((rx + 0.14, -1.55), [F], anchor: "west")
}})
'''


def _movable_source(spec: dict) -> str:
    mass = _num(spec.get("mass", spec.get("mass_a")), 2, 0.1, 1000)
    return _cetz_head() + f'''#canvas({{
  import draw: *

  let cy = 0.8
  let px = 2.1
  let py = -1.4
  let r = 0.5
  let fx = px - r
  let rx = px + r

  // 天花板
  line((0, cy), (2.4, cy), stroke: 2pt)
  for i in range(0, 9) {{
    line((i * 0.3, cy), (i * 0.3 + 0.16, cy + 0.16), stroke: 0.6pt)
  }}

  // 固定端
  circle((fx, cy), radius: 0.06, fill: black)
  content((fx - 0.05, cy + 0.28), [固定端], anchor: "south")

  // 动滑轮
  circle((px, py), radius: r, stroke: 1.2pt + rgb("{MUTED}"))
  circle((px, py), radius: 0.05, fill: black)
  content((px - 0.72, py + 0.05), [动滑轮], anchor: "east")

  // 绳子：固定端 -> 左侧切点 -> 下半圈 -> 右侧切点 -> 自由端
  let bottom-arc = range(0, 33).map(i => {{
    let a = calc.pi + i * calc.pi / 32
    (px + r * calc.cos(a), py + r * calc.sin(a))
  }})
  let rope = ((fx, cy), (fx, py)) + bottom-arc + ((rx, 1.55),)
  line(..rope, stroke: 1.7pt, mark: (end: "stealth", fill: black))
  content((rx + 0.14, 1.18), [F], anchor: "west")

  // 挂钩 + 重物
  line((px, py - r), (px, py - r - 0.45), stroke: 1.2pt)
  rect((px - 0.28, py - r - 0.95), (px + 0.28, py - r - 0.45), stroke: 1.2pt, fill: rgb("{FILL}"))
  content((px, py - r - 0.7), [A])
  content((px + 0.36, py - r - 0.7), text(size: 8pt, fill: rgb("{MUTED}"))[$m_A = {mass:g}" kg"$], anchor: "west")

  // 重力
  line((px, py - r - 1.0), (px, py - r - 1.75), stroke: 1.4pt, mark: (end: "stealth", fill: black))
  content((px + 0.14, py - r - 1.35), [G], anchor: "west")
}})
'''


def _optics_source(spec: dict) -> str:
    f = _num(spec.get("focal"), 1.5, 0.6, 4)
    do = _num(spec.get("distance"), 2.6, f * 1.08, 6)
    h = _num(spec.get("height"), 0.9, 0.2, 1.6)
    ax = 4.0
    return _cetz_head() + f'''#canvas({{
  import draw: *

  let ax = {ax:.2f}
  let f = {f:.2f}
  let do = {do:.2f}
  let h = {h:.2f}
  let ox = ax - do
  let di = do * f / (do - f)
  let ix = ax + di
  let ih = -h * di / do
  let ylens = -h * f / (do - f)
  let xmax = calc.max(8.2, ix + 0.8)

  // 主光轴
  line((0, 0), (xmax, 0), stroke: 0.8pt + rgb("{MUTED}"))
  content((xmax - 0.1, 0.22), [主光轴], anchor: "east")

  // 凸透镜
  line((ax, 1.55), (ax, -1.55), stroke: 1.8pt)
  line((ax, 1.55), (ax + 0.3, 0.8), (ax + 0.3, -0.8), (ax, -1.55), stroke: 1.8pt)
  line((ax, 1.55), (ax - 0.3, 0.8), (ax - 0.3, -0.8), (ax, -1.55), stroke: 1.8pt)
  content((ax, 1.83), [凸透镜], anchor: "south")

  // 焦点
  circle((ax - f, 0), radius: 0.05, fill: black)
  circle((ax + f, 0), radius: 0.05, fill: black)
  content((ax - f, -0.26), [$F$], anchor: "north")
  content((ax + f, -0.26), [$F'$], anchor: "north")

  // 物体
  line((ox, 0), (ox, h), stroke: 1.4pt, mark: (end: "stealth", fill: black))
  content((ox - 0.12, h / 2), [物], anchor: "east")

  // 三条特殊光线：平行光过焦点、过光心不偏折、过焦点后平行
  line((ox, h), (ax, h), (ix, ih), stroke: 1.1pt + rgb("{RED}"))
  line((ox, h), (ax, 0), (ix, ih), stroke: 1.1pt + rgb("{BLUE}"))
  line((ox, h), (ax - f, 0), (ax, ylens), (ix, ylens), stroke: 1.1pt + rgb("{GREEN}"))

  // 像
  line((ix, 0), (ix, ih), stroke: 1.2pt + rgb("{PURPLE}"), mark: (end: "stealth", fill: rgb("{PURPLE}")))
  content((ix + 0.12, ih / 2), [像], anchor: "west")
}})
'''


def _circuit_source(spec: dict) -> str:
    mode = str(spec.get("mode") or "series").strip().lower()
    if mode not in ("series", "parallel"):
        mode = "series"
    r1 = _num(spec.get("r1"), 10, 1, 10000)
    r2 = _num(spec.get("r2"), 20, 1, 10000)
    u = _num(spec.get("voltage"), 6, 0.5, 220)
    if mode == "series":
        body = f'''  // 外框
  line((0.8, 3.2), (5.6, 3.2), (5.6, 1.0), (0.8, 1.0), (0.8, 3.2), stroke: 1.6pt)

  // 电源
  line((0.8, 2.35), (0.8, 2.0), stroke: 1.6pt)
  line((0.55, 2.0), (1.05, 2.0), stroke: 2.2pt)
  line((0.8, 1.75), (0.8, 1.0), stroke: 1.6pt)
  line((0.62, 1.75), (0.98, 1.75), stroke: 1.2pt)
  content((0.45, 2.0), [$U = {u:g}" V"$], anchor: "east")

  // R1 / R2
  zigzag(2.0, 3.2, 0.9)
  zigzag(4.2, 3.2, 0.9)
  content((2.0, 3.62), [$R_1 = {r1:g}" Ω"$], anchor: "south")
  content((4.2, 3.62), [$R_2 = {r2:g}" Ω"$], anchor: "south")'''
    else:
        body = f'''  // 外框与并联节点
  line((0.8, 3.2), (2.2, 3.2), stroke: 1.6pt)
  line((0.8, 1.0), (2.2, 1.0), stroke: 1.6pt)
  line((2.2, 3.2), (5.6, 3.2), (5.6, 1.0), (2.2, 1.0), stroke: 1.6pt)
  circle((2.2, 3.2), radius: 0.035, fill: black)
  circle((2.2, 1.0), radius: 0.035, fill: black)

  // 电源
  line((0.8, 2.35), (0.8, 2.0), stroke: 1.6pt)
  line((0.55, 2.0), (1.05, 2.0), stroke: 2.2pt)
  line((0.8, 1.75), (0.8, 1.0), stroke: 1.6pt)
  line((0.62, 1.75), (0.98, 1.75), stroke: 1.2pt)
  content((0.45, 2.0), [$U = {u:g}" V"$], anchor: "east")

  // 两条并联支路
  line((3.2, 3.2), (3.2, 1.0), stroke: 1.6pt)
  line((4.6, 3.2), (4.6, 1.0), stroke: 1.6pt)
  zigzag(3.2, 2.15, 0.55, vertical: true)
  zigzag(4.6, 2.15, 0.55, vertical: true)
  content((3.2 - 0.18, 2.15), [$R_1 = {r1:g}" Ω"$], anchor: "east")
  content((4.6 + 0.18, 2.15), [$R_2 = {r2:g}" Ω"$], anchor: "west")'''
    return _cetz_head() + f'''#canvas({{
  import draw: *

  let zigzag(x, y, w, vertical: false) = {{
    if vertical {{
      let pts = ((x, y - w), (x + 0.16, y - w / 2), (x - 0.16, y), (x + 0.16, y + w / 2), (x, y + w))
      line(..pts, stroke: 1.6pt)
    }} else {{
      let pts = ((x - w, y), (x - w / 2, y + 0.16), (x, y - 0.16), (x + w / 2, y + 0.16), (x + w, y))
      line(..pts, stroke: 1.6pt)
    }}
  }}

{body}
}})
'''


def _pulley_source(spec: dict) -> str:
    mode = str(spec.get("mode") or "incline").strip().lower()
    if mode == "fixed":
        return _fixed_source(spec)
    if mode == "movable":
        return _movable_source(spec)

    angle = _num(spec.get("angle"), 30, 1, 80)
    length = _num(spec.get("length"), 7, 1, 20)
    mass_a = _num(spec.get("mass_a", spec.get("mass")), 4, 0.1, 1000)
    mass_b = _num(spec.get("mass_b"), 4, 0.1, 1000)
    at = _pct(spec.get("at", 55))
    friction = bool(spec.get("friction", True))
    mu = ", mu: (s: 0.30, k: 0.22)" if friction else ""
    view = str(spec.get("view") or "scene")
    body = f'''  ramp("incline", angle: {angle:.2f}deg, length: {length:.2f}),
  pulley("P", at: "incline.apex", radius: 0.5),
  block("A", mass: {mass_a:.2f}, on: "incline", at: {at}, size: 1{mu}),
  block("B", mass: {mass_b:.2f}, hanging: "P.right", drop: 2, size: 1),
  rope("cord", from: "A.uphill", to: "B.top", over: "P"),'''
    draw = ('#fbd(s, "A", axes: true, solve: false)' if view == "fbd"
            else '#scene(s, labels: "both", frictions: true)')
    return f'''#import "@preview/typed-physics:0.3.0": *
#set page(width: auto, height: auto, margin: 10pt)
#set text(font: ("Microsoft YaHei", "Noto Sans CJK SC", "DejaVu Sans"), size: 11pt, lang: "zh")
#let s = situation(
{body}
)
{draw}
'''


def build_typst(spec: dict) -> str:
    kind = str((spec or {}).get("kind") or "").strip().lower()
    if kind == "incline":
        return _incline_source(spec)
    if kind == "pulley":
        return _pulley_source(spec)
    if kind == "optics":
        return _optics_source(spec)
    if kind == "circuit":
        return _circuit_source(spec)
    raise FigureError("不支持的物理图类型，目前支持 incline / pulley / optics / circuit")


def render_svg(spec: dict, use_cache: bool = True) -> str:
    if spec.get("kind") == "refraction":
        from kt.refraction import render
        return render(spec)
    source = build_typst(spec)
    key = hashlib.sha256(source.encode("utf-8")).hexdigest()
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    cached = CACHE_DIR / f"{key}.svg"
    if use_cache and cached.exists():
        return cached.read_text("utf-8")
    with tempfile.TemporaryDirectory(prefix="kt-typst-") as td:
        typ = Path(td) / "figure.typ"
        out = Path(td) / "figure.svg"
        typ.write_text(source, "utf-8")
        proc = subprocess.run(
            [_typst_bin(), "compile", "--root", td, str(typ), str(out)],
            capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=45,
        )
        if proc.returncode != 0:
            detail = (proc.stderr or proc.stdout or "").strip()
            raise FigureError(detail[:1200] or "Typst 编译失败")
        svg = out.read_text("utf-8")
    if not svg.lstrip().startswith("<svg"):
        raise FigureError("Typst 没有返回 SVG")
    if use_cache:
        cached.write_text(svg, "utf-8")
    return svg


def render_json(spec_json: str, use_cache: bool = True) -> str:
    try:
        spec = json.loads(spec_json)
    except ValueError as e:
        raise FigureError("图形 JSON 格式错误") from e
    if not isinstance(spec, dict):
        raise FigureError("图形 JSON 必须是对象")
    return render_svg(spec, use_cache=use_cache)



