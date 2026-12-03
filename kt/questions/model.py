"""题目规范化：答案统一为字母，保留原始文本。"""
from __future__ import annotations

import hashlib
import re

LETTERS = "ABCDEFGH"

_PREFIX = re.compile(r"^[A-Ha-h][\.、:：\s]+")
_PUNCT = re.compile(r"[\s，。！？、,.!?;；:：\"'“”‘’()（）\[\]【】—\-_/]+")


def norm_text(text: str) -> str:
    return _PUNCT.sub("", str(text or "")).lower()


def strip_prefix(text: str) -> str:
    return _PREFIX.sub("", str(text or "").strip())


def resolve_answer(item: dict) -> int | None:
    """返回 0-based 正确选项下标；无法解析返回 None。"""
    opts = [str(o) for o in (item.get("options") or [])]
    if not opts:
        return None
    ans = str(item.get("answer") or "").strip()
    if not ans:
        return None
    if len(ans) == 1 and ans.upper() in LETTERS[:len(opts)]:
        return LETTERS.index(ans.upper())
    plain = strip_prefix(ans)
    target = norm_text(plain)
    for i, opt in enumerate(opts):
        if norm_text(opt) == target:
            return i
    return None


def item_id(item: dict) -> str:
    if item.get("id"):
        return str(item["id"])
    material = f"{item.get('text','')}|{'|'.join(item.get('options') or [])}"
    return "q_" + hashlib.sha1(material.encode("utf-8")).hexdigest()[:12]


def normalize_item(item: dict, *, status: str | None = None) -> dict:
    """复制并规范化：答案字母、概念列表、族/情境/状态等默认值。"""
    opts = [strip_prefix(o) for o in (item.get("options") or []) if str(o).strip()]
    idx = resolve_answer(item)
    out = dict(item)
    out["id"] = item_id(item)
    out["text"] = str(item.get("text") or "").strip()
    out["options"] = opts
    out["answer"] = LETTERS[idx] if idx is not None else ""
    out["answer_text"] = opts[idx] if idx is not None else ""
    concepts = item.get("concept_ids") or item.get("concepts") or []
    if isinstance(concepts, str):
        concepts = [concepts]
    out["concept_ids"] = [str(c).strip() for c in concepts if str(c).strip()]
    out["family_id"] = str(item.get("family_id") or "")
    out["context_id"] = str(item.get("context_id") or "")
    out["status"] = status or item.get("status") or "candidate"
    out["transfer_level"] = str(item.get("transfer_level") or "practice")
    out["target_misconceptions"] = list(item.get("target_misconceptions") or [])
    try:
        out["difficulty"] = round(float(item.get("difficulty")), 3)
    except (TypeError, ValueError):
        out["difficulty"] = 0.5
    out["provenance"] = dict(item.get("provenance") or {})
    out["validation"] = dict(item.get("validation") or {})
    return out
