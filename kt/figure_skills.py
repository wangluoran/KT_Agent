"""物理图形 skill registry。

一个 skill = 一个“知识点画图技巧”：
- when：什么时候用；
- params：LLM 可填的物理参数（不是坐标）；
- kind/mode/view：交给 kt.figures 的固定几何模板；
- checks：生成后应满足的几何/物理检查点。

LLM 只选择 skill 并填 params；坐标、绳子绕法、箭头位置都由模板负责。
"""
from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path

from kt.paths import PROJECT_ROOT

SKILLS_DIR = PROJECT_ROOT / "skills" / "figures"


class FigureSkillError(ValueError):
    pass


def _coerce(spec: dict, value):
    typ = str(spec.get("type") or "number")
    default = spec.get("default")
    if typ == "number":
        try:
            x = float(value)
        except (TypeError, ValueError):
            return default
        lo = float(spec.get("min", -1e12))
        hi = float(spec.get("max", 1e12))
        return max(lo, min(hi, x))
    if typ == "boolean":
        if isinstance(value, str):
            return value.strip().lower() in ("1", "true", "yes", "y", "on")
        return bool(value)
    if typ == "enum":
        values = spec.get("values") or []
        return value if value in values else default
    return value if value is not None else default


@lru_cache(maxsize=1)
def _load() -> dict[str, dict]:
    if not SKILLS_DIR.exists():
        return {}
    out: dict[str, dict] = {}
    for path in sorted(SKILLS_DIR.glob("*.json")):
        try:
            data = json.loads(path.read_text("utf-8"))
        except Exception as exc:  # noqa: BLE001
            raise FigureSkillError(f"skill 文件无法解析：{path.name}") from exc
        sid = str(data.get("id") or "").strip()
        if not sid:
            raise FigureSkillError(f"skill 缺少 id：{path.name}")
        if sid in out:
            raise FigureSkillError(f"skill id 重复：{sid}")
        if not data.get("kind"):
            raise FigureSkillError(f"skill 缺少 kind：{sid}")
        out[sid] = data
    return out


def list_skills() -> list[dict]:
    return list(_load().values())


def get_skill(skill_id: str) -> dict:
    skill = _load().get(str(skill_id or "").strip())
    if not skill:
        raise FigureSkillError(f"未知的图形 skill：{skill_id}")
    return skill


def match_skills(text: str, limit: int = 4) -> list[dict]:
    """按关键词粗匹配，供未来自动选 skill；生成阶段仍建议显式输出 skill。"""
    q = str(text or "")
    scored = []
    for skill in _load().values():
        score = sum(1 for k in (skill.get("keywords") or []) if k and k in q)
        if score:
            scored.append((score, skill))
    scored.sort(key=lambda x: (-x[0], x[1].get("id", "")))
    return [s for _, s in scored[:max(1, limit)]]


def resolve(skill_id: str, params: dict | None = None) -> dict:
    """把 skill + 参数解析成 kt.figures 可渲染的 spec。"""
    skill = get_skill(skill_id)
    params = params if isinstance(params, dict) else {}
    spec: dict = {"kind": skill["kind"]}
    for key in ("mode", "view"):
        if skill.get(key):
            spec[key] = skill[key]
    for key, pspec in (skill.get("params") or {}).items():
        spec[key] = _coerce(pspec, params.get(key, pspec.get("default")))
    return spec


def prompt_catalog() -> str:
    """给 LLM 的 skill 目录；只暴露语义参数，不暴露坐标。"""
    lines = [
        "可用 figure skill（优先使用 skill + params；不要输出坐标、不要输出 Typst 代码）：",
    ]
    for skill in list_skills():
        params = skill.get("params") or {}
        ptext = "、".join(
            f"{k}={v.get('default')}" for k, v in params.items() if v.get("default") is not None
        )
        lines.append(
            f"- {skill['id']}（{skill.get('label', '')}）：{skill.get('when', '')} "
            f"参数：{ptext or '无'}"
        )
    lines.append(
        '输出示例：{"type":"figure","skill":"pulley.fixed","caption":"定滑轮","params":{"mass_a":4}}'
    )
    return "\n".join(lines)
