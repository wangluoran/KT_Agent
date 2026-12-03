"""题目候选流水线（Q4）：candidate → 校验 → verified → published。

生成器只产出 candidate；学生端只抽 verified/published。历史题库按 published 处理。
"""
from __future__ import annotations

import time

from kt.questions.model import normalize_item
from kt.questions.validate import validate_item
from kt.questions.quality import approved

VISIBLE = {"verified", "published"}


def ensure_metadata(item: dict, *, default_status: str = "candidate") -> dict:
    out = normalize_item(item, status=str(item.get("status") or default_status))
    concepts = out.get("concept_ids") or []
    if not out.get("family_id"):
        out["family_id"] = concepts[0] if concepts else out["id"]
    if not out.get("context_id"):
        out["context_id"] = out["id"]
    out.setdefault("transfer_level", "practice")
    return out


def make_candidate(raw: dict, *, generator: str = "qgen", model: str = "",
                   prompt_version: str = "", created_by: str = "system") -> dict:
    out = ensure_metadata(raw, default_status="candidate")
    out["status"] = "candidate"
    out["provenance"] = {
        "generator": generator, "model": model,
        "prompt_version": prompt_version, "created_at": int(time.time()),
        "created_by": created_by,
    }
    out["validation"] = validate_item(out)
    return out


def verify(candidate: dict) -> dict:
    """校验通过才置 verified；失败保持 candidate 并带 issues。"""
    out = dict(candidate)
    res = validate_item(out)
    out["validation"] = res
    if res["ok"] and approved(out):
        out["status"] = "verified"
    else:
        out["status"] = "candidate"
        if res["ok"]:
            out["validation"] = {"ok": False, "issues": ["quality_review_required_or_stale"]}
    return out


def publish(item: dict, *, reviewer: str = "teacher") -> dict:
    out = verify(item)
    if out["status"] != "verified":
        return out
    out["status"] = "published"
    prov = dict(out.get("provenance") or {})
    prov.update({"reviewed_by": reviewer, "reviewed_at": int(time.time())})
    out["provenance"] = prov
    return out


def is_visible(item: dict) -> bool:
    if item.get("generated") or item.get("quality_review") or item.get("status") == "verified":
        return str(item.get("status") or "published") in VISIBLE and approved(item)
    return str(item.get("status") or "published") in VISIBLE
