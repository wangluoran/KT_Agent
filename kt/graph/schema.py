"""概念图谱 v1：节点/边 schema 与内容哈希。"""
from __future__ import annotations

import hashlib
import json

GRAPH_VERSION = "kg-v1"
REL_PREREQ = "prereq_of"
REL_ASSESSES = "assesses"
REL_RELATED = "related_to"
REL_PRACTICED = "practiced_in"

SOURCE_COURSE = "course"
SOURCE_BANK = "bank"


def concept_id(name: str) -> str:
    return f"concept:{str(name).strip()}"


def question_id(qid: str) -> str:
    return f"question:{str(qid).strip()}"


def canonical(obj) -> str:
    return json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def content_hash(nodes: list[dict], edges: list[dict]) -> str:
    return hashlib.sha1(canonical({"nodes": nodes, "edges": edges}).encode("utf-8")).hexdigest()


def node(kind: str, key: str, label: str, **extra) -> dict:
    return {"id": f"{kind}:{key}", "type": kind, "label": label, **extra}


def edge(source: str, target: str, rel: str, weight: float = 1.0, **extra) -> dict:
    return {"source": source, "target": target, "rel": rel, "weight": round(float(weight), 3), **extra}
