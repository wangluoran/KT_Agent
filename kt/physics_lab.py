"""71 个 PhET 物理实验的浏览器重实现注册表（public/physics-lab）。

这些实验是纯前端模块：静态页面由 FastAPI 的兜底静态路由直接从 public/ 提供，
本模块只负责把注册表（registry.json）读成 /api/experiments 需要的结构，
并给课件 simulation block 提供白名单校验。
"""
from __future__ import annotations

import json
import os
from pathlib import Path

from kt.paths import PROJECT_ROOT

LAB_ROOT = (Path(os.environ.get("KT_PHYSICS_LAB_ROOT") or PROJECT_ROOT / "public" / "physics-lab")).resolve()
REGISTRY = LAB_ROOT / "registry.json"

_cache: dict[str, object] = {"mtime": None, "rows": []}


def _load() -> list[dict]:
    try:
        mtime = REGISTRY.stat().st_mtime
    except OSError:
        return []
    if _cache["mtime"] == mtime:
        return _cache["rows"]  # type: ignore[return-value]
    try:
        data = json.loads(REGISTRY.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    rows = []
    for item in data.get("experiments", []):
        if not (LAB_ROOT / item["id"] / "index.html").is_file():
            continue
        status = item.get("status") or {}
        if status.get("browser") not in ("pass", "pending", None):
            continue
        rows.append({
            "id": item["id"],
            "title": item.get("title", item["id"]),
            "english_title": item.get("english_title", ""),
            "topics": item.get("topics", []),
            "task": item.get("task", ""),
            "category": item.get("category", "物理"),
            "url": item.get("url", f"/physics-lab/{item['id']}/index.html"),
            "source": "local",
            "language": "简体中文",
            "family": "physics-lab",
            "credit": item.get("credit", "PhET Interactive Simulations · University of Colorado Boulder · CC BY 4.0"),
            "license_url": "/physics-lab/NOTICE.md",
            "platform": (item.get("source") or {}).get("platform", ""),
            "status": status,
        })
    _cache["mtime"] = mtime
    _cache["rows"] = rows
    return rows


def lab_simulations() -> list[dict]:
    """全部已完成浏览器验收的实验（未通过的不会出现在实验台）。"""
    return [row for row in _load() if (row.get("status") or {}).get("browser") == "pass"]


def all_lab_simulations() -> list[dict]:
    """注册表里的全部实验，含验收状态，用于管理/统计。"""
    return list(_load())


def get_lab_simulation(sim_id: str) -> dict | None:
    return next((row for row in lab_simulations() if row["id"] == sim_id), None)


def summary() -> dict:
    rows = all_lab_simulations()
    statuses = [((row.get("status") or {}).get("browser") or "pending") for row in rows]
    return {
        "total": len(rows),
        "browser_pass": statuses.count("pass"),
        "browser_pending": len(statuses) - statuses.count("pass"),
        "registry": str(REGISTRY),
    }
