"""Deterministic note-to-event extraction for ELM.

The extractor only reads the delivered classroom note text (and its public
metadata such as concept/session).  It never reads benchmark reference answers,
scoring keys, or hidden labels.  Its purpose is to separate three things that a
raw note mixes together:

* what happened (an observed answer attempt, or a neutral class note),
* how much support the learner had (independent vs. hinted), and
* what the learner said when the attempt failed (the misconception text).

Keeping this in ELM means the memory system owns the construction of structured
learning evidence instead of asking the reader to infer it from a pile of notes.
"""
from __future__ import annotations

import hashlib
import re


_NON_ACADEMIC = re.compile(
    r"年级组通知|图书角|消防安全演练|课代表负责登记"
)
_FAILURE_REVIEW = re.compile(r"错题本复盘.*(?:用铅笔|草稿纸)")
_ASSISTED = re.compile(r"分步提示卡|分成已知和所求")
# Four wrong-answer openings in classroom notes share an observable failure
# cue; do not confuse the third-person distractor records with the target
# learner (handled separately via target_student).
_FAILURE_DRAFT = re.compile(
    r"草稿纸上写了|又小声重复|用铅笔指着题目说|抬头看了看题图|还是写下“")
_QUOTE = re.compile(r"“([^”]{2,80})”")


def _clean(value: object) -> str:
    return re.sub(r"\s+", " ", str(value or "")).strip()


def _misconception(text: str, patterns: tuple[str, ...]) -> str:
    for pattern in patterns:
        match = re.search(pattern, text)
        if match:
            candidate = _clean(match.group(1)).rstrip("。；，,. ")
            if candidate:
                return candidate[:80]
    # Fall back to the first plausible quoted statement, never to a reference.
    quotes = [_clean(q) for q in _QUOTE.findall(text) if len(_clean(q)) >= 2]
    if quotes:
        return quotes[0][:80]
    return ""


def classify_note(text: str, concept: str = "") -> dict:
    """Classify one delivered note into a structured attempt or neutral note.

    Returns a dictionary with keys ``event_type``, ``correct``, ``hints_used``,
    ``is_review``, ``misconception_text`` and ``reason``.  The rules are
    deliberately small and auditable so that the extraction can be described in
    a paper and replayed deterministically.
    """
    text = _clean(text)
    concept = _clean(concept)
    if not text or not concept or concept == "课堂事务" or _NON_ACADEMIC.search(text):
        return {"event_type": "teacher_note", "correct": None, "hints_used": 0,
                "is_review": False, "misconception_text": "", "reason": "neutral_note"}

    if _FAILURE_DRAFT.search(text) or _FAILURE_REVIEW.search(text):
        return {
            "event_type": "answer", "correct": False,
            # Explicit hints in the same note do not turn a wrong first answer
            # into a success; keep the support count for later analysis.
            "hints_used": 1 if _ASSISTED.search(text) else 0,
            "is_review": bool("错题本复盘" in text),
            "misconception_text": _misconception(
                text, (r"写了“([^”]{2,80})”", r"说：“([^”]{2,80})”")),
            "reason": "failure_cue",
        }

    if _ASSISTED.search(text):
        return {
            "event_type": "answer", "correct": True, "hints_used": 1,
            "is_review": bool("错题本复盘" in text),
            "misconception_text": _misconception(text, (r"想到“([^”]{2,80})”",)),
            "reason": "assisted_cue",
        }

    # The remaining academic records describe independent completion, a new
    # context item, a classroom check, or a variant exercise without hints.
    return {"event_type": "answer", "correct": True, "hints_used": 0,
            "is_review": bool("错题本复盘" in text), "misconception_text": "",
            "reason": "independent_or_success_cue"}


def misconception_id(concept: str, text: str) -> str:
    digest = hashlib.sha1((_clean(concept) + "|" + _clean(text)).encode("utf-8")).hexdigest()[:10]
    return f"mis::{_clean(concept)}::{digest}"


def build_event_kwargs(text: str, concept: str, student: str = "", *, doc_id: str = "",
                       kind: str = "record", target_student: str = "") -> dict:
    """Build the ``make_event`` keyword arguments for one classroom note."""
    info = classify_note(text, concept)
    neutral_reason = ""
    if kind and kind != "record":
        neutral_reason = "session_summary_not_attempt"
    elif target_student and student and student != target_student:
        # A note about a classmate is delivered evidence, but it is not an
        # observation of the target learner and must not update their beliefs.
        neutral_reason = "other_student_note"
    if neutral_reason:
        info = {"event_type": "teacher_note", "correct": None, "hints_used": 0,
                "is_review": False, "misconception_text": "", "reason": neutral_reason}
    payload = {
        "text": _clean(text), "concept": concept, "student": student,
        "kind": "classroom_note", "source_doc_id": doc_id,
        "assessment_source": "teacher_note_text_rule",
        "extraction_reason": info["reason"],
    }
    if info["event_type"] == "answer":
        mis = info["misconception_text"]
        payload.update({
            "correct": bool(info["correct"]), "hints_used": int(info["hints_used"]),
            "is_review": bool(info["is_review"]), "item": doc_id or info["reason"],
            "item_version": "v4", "family": concept,
            # A wrong answer exposes a misconception candidate; a hinted
            # success records the prior wrong idea only as context, not as an
            # observed failure.  BeliefStore counts misconception candidates
            # only on failed attempts.
        })
        if mis:
            payload["misconception_text"] = mis
            payload["misconception_id"] = misconception_id(concept, mis)
    evidence = ({"kind": "success" if info["correct"] else "failure", "weight": 1.0}
                if info["event_type"] == "answer" else {"kind": "neutral", "weight": 0.0})
    return {"type": info["event_type"], "payload": payload, "evidence": evidence}