"""题目校验：结构、答案、干扰项与禁用内容。"""
from __future__ import annotations

from kt.questions.model import norm_text, resolve_answer

BANNED_PHRASES = (
    "以上都", "以上均", "都不对", "都正确", "以上答案",
    "none of the above", "all of the above", "both a and b",
)


def validate_item(item: dict, *, require_options: int = 4) -> dict:
    """返回 {"ok": bool, "issues": [str]}；不改动原对象。"""
    issues: list[str] = []
    text = str(item.get("text") or "").strip()
    if not text:
        issues.append("text_empty")

    opts = [str(o).strip() for o in (item.get("options") or []) if str(o).strip()]
    if require_options and len(opts) != require_options:
        issues.append(f"options_count:{len(opts)}")
    if len(opts) >= 2:
        normalized = [norm_text(o) for o in opts]
        if len(set(normalized)) != len(normalized):
            issues.append("options_duplicate")

    if resolve_answer(item) is None:
        issues.append("answer_not_in_options")

    if any(p in text or any(p in o for o in opts) for p in BANNED_PHRASES):
        issues.append("banned_option")

    try:
        d = float(item.get("difficulty"))
        if not (0.0 <= d <= 1.0):
            issues.append("difficulty_range")
    except (TypeError, ValueError):
        issues.append("difficulty_invalid")

    concepts = item.get("concept_ids") or item.get("concepts") or []
    if isinstance(concepts, str):
        concepts = [concepts]
    if not [c for c in concepts if str(c).strip()]:
        issues.append("concepts_empty")

    if "答案是" in text or "正确答案" in text:
        issues.append("answer_leak")

    return {"ok": not issues, "issues": issues}
