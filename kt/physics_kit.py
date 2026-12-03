"""physics-kit 适配层：把语义场景渲染成 SVG。

physics-kit 本身是纯前端库：85 个组件、128 个场景、锚点和布局器。
这里不重写它的几何，只负责：
- 读取场景目录，给 LLM 提供可选场景；
- 无参数修改时直接复用预渲染 SVG；
- 有参数覆盖时调用 Node 渲染并缓存；
- 只接受 scene JSON，不接受任意 JS。
"""
from __future__ import annotations

import copy
import hashlib
import json
import re
import shutil
import subprocess
import tempfile
from functools import lru_cache
from pathlib import Path
from typing import Optional

from kt.paths import DATA, PROJECT_ROOT, PUB

KIT_DIR = PUB / "physics-kit"
KIT_JS = KIT_DIR / "physics-kit.js"
SCENES_DIR = KIT_DIR / "scenes"
RENDERED_DIR = KIT_DIR / "rendered-scenes"
INDEX_PATH = SCENES_DIR / "index.json"
RENDER_SCRIPT = PROJECT_ROOT / "scripts" / "render_physics_scene.js"
CACHE_DIR = DATA / "physics_kit_cache"


class PhysicsKitError(RuntimeError):
    pass


def _node_bin() -> str:
    found = shutil.which("node")
    if found:
        return found
    raise PhysicsKitError("未找到 node，无法渲染 physics-kit 场景")


@lru_cache(maxsize=1)
def _index() -> dict[str, dict]:
    if not INDEX_PATH.exists():
        return {}
    try:
        raw = json.loads(INDEX_PATH.read_text("utf-8"))
    except Exception as exc:  # noqa: BLE001
        raise PhysicsKitError("physics-kit 场景索引损坏") from exc
    return {str(x.get("id")): x for x in (raw.get("scenes") or []) if x.get("id")}


def list_scenes() -> list[dict]:
    return list(_index().values())


def get_scene(scene_id: str) -> dict:
    sid = str(scene_id or "").strip()
    meta = _index().get(sid)
    if not meta:
        raise PhysicsKitError(f"未知的 physics-kit 场景：{scene_id}")
    path = KIT_DIR / str(meta.get("file") or f"scenes/{sid}.json")
    if not path.exists():
        raise PhysicsKitError(f"场景文件不存在：{sid}")
    try:
        scene = json.loads(path.read_text("utf-8"))
    except Exception as exc:  # noqa: BLE001
        raise PhysicsKitError(f"场景 JSON 无法解析：{sid}") from exc
    if not isinstance(scene, dict):
        raise PhysicsKitError(f"场景 JSON 必须是对象：{sid}")
    return scene


def _score(text: str, scene: dict) -> int:
    q = str(text or "")
    if not q:
        return 0
    hay = " ".join([
        str(scene.get("id", "")),
        str(scene.get("title", "")),
        str(scene.get("description", "")),
        str(scene.get("category", "")),
    ])
    score = 0
    for token in re.split(r"[^\u4e00-\u9fffA-Za-z0-9]+", q):
        if len(token) >= 2 and token in hay:
            score += 4
    for n in (2, 3, 4):
        for i in range(0, max(0, len(q) - n + 1)):
            gram = q[i:i + n]
            if gram.strip() and gram in hay:
                score += 1
    return score


def match_scenes(text: str, limit: int = 6) -> list[dict]:
    scored = [(_score(text, meta), meta) for meta in _index().values()]
    scored = [x for x in scored if x[0] > 0]
    scored.sort(key=lambda x: (-x[0], x[1].get("title", "")))
    return [meta for _, meta in scored[:max(1, limit)]]


def prompt_catalog(text: str, limit: int = 6) -> str:
    """按当前知识点筛选可用场景，避免把 128 个场景全塞进 prompt。"""
    scenes = match_scenes(text, limit)
    if not scenes:
        return ""
    lines = [
        "可用 physics-kit 场景（优先用 scene_id；场景已含正确几何，不要输出坐标）：",
    ]
    for meta in scenes:
        lines.append(
            f"- {meta['id']}：{meta.get('title', '')}。{meta.get('description', '')}"
        )
    lines.append(
        '用法：{"type":"figure","scene_id":"fixed-pulley","caption":"定滑轮"}；'
        '如需改参数，加 "overrides":{"nodes":{"A":{"mass":4}}}。'
    )
    return "\n".join(lines)


def _apply_overrides(scene: dict, overrides: Optional[dict]) -> dict:
    if not isinstance(overrides, dict) or not overrides:
        return scene
    out = copy.deepcopy(scene)
    for key, value in overrides.items():
        if key == "nodes" and isinstance(value, dict):
            nodes = out.get("nodes") or []
            by_id = {str(n.get("id")): n for n in nodes if isinstance(n, dict)}
            for nid, patch in value.items():
                if nid in by_id and isinstance(patch, dict):
                    by_id[nid].update(copy.deepcopy(patch))
        else:
            out[key] = copy.deepcopy(value)
    return out


def render_scene(scene: dict, use_cache: bool = True) -> str:
    if not isinstance(scene, dict):
        raise PhysicsKitError("场景必须是 JSON 对象")
    raw = json.dumps(scene, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    key = hashlib.sha256(raw.encode("utf-8")).hexdigest()
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    cached = CACHE_DIR / f"{key}.svg"
    if use_cache and cached.exists():
        return cached.read_text("utf-8")
    if not KIT_JS.exists() or not RENDER_SCRIPT.exists():
        raise PhysicsKitError("physics-kit 文件不完整")
    with tempfile.TemporaryDirectory(prefix="kt-pk-") as td:
        scene_path = Path(td) / "scene.json"
        scene_path.write_text(raw, "utf-8")
        proc = subprocess.run(
            [_node_bin(), str(RENDER_SCRIPT), str(KIT_JS), str(scene_path)],
            capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=30,
        )
        if proc.returncode != 0:
            detail = (proc.stderr or proc.stdout or "").strip()
            raise PhysicsKitError(detail[:1200] or "physics-kit 渲染失败")
        svg = proc.stdout
    if not svg.lstrip().startswith("<svg"):
        raise PhysicsKitError("physics-kit 没有返回 SVG")
    if use_cache:
        cached.write_text(svg, "utf-8")
    return svg


def render_scene_id(scene_id: str, overrides: Optional[dict] = None,
                    use_cache: bool = True) -> str:
    sid = str(scene_id or "").strip()
    meta = _index().get(sid)
    if not meta:
        raise PhysicsKitError(f"未知的 physics-kit 场景：{scene_id}")
    # 无覆盖时直接使用预渲染 SVG，避免运行时启动 Node。
    if not overrides:
        svg_path = KIT_DIR / str(meta.get("svg") or f"rendered-scenes/{sid}.svg")
        if svg_path.exists():
            return svg_path.read_text("utf-8")
    scene = _apply_overrides(get_scene(sid), overrides)
    return render_scene(scene, use_cache=use_cache)


def scene_for_figure(scene_id: str, caption: str = "",
                     overrides: Optional[dict] = None) -> dict:
    svg = render_scene_id(scene_id, overrides)
    return {
        "type": "figure",
        "engine": "physics-kit",
        "scene_id": str(scene_id),
        "caption": str(caption or "").strip(),
        "overrides": overrides or {},
        "svg": svg,
    }
