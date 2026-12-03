"""迁移脚本测试：旧 interactions → 事件，幂等且可巩固。"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts.migrate_elm import migrate_student  # noqa: E402
from kt.elm.service import ELMService  # noqa: E402

TS = 1_700_000_000


def test_migrate_is_idempotent(tmp_path):
    sid = "stu_migrate"
    d = tmp_path / sid
    d.mkdir(parents=True)
    rows = [
        {"problem_id": "q1", "label": 1, "timestamp": TS, "concepts": ["力的平衡"]},
        {"problem_id": "q2", "label": 0, "timestamp": TS + 60, "concepts": ["力的平衡"]},
        {"problem_id": "q3", "label": 1, "timestamp": TS + 120, "concepts": ["力的平衡"]},
    ]
    (d / "interactions.jsonl").write_text(
        "\n".join(json.dumps(r, ensure_ascii=False) for r in rows) + "\n", "utf-8")
    (d / "profile.json").write_text(json.dumps({"knowledge_state": {}}), "utf-8")

    first = migrate_student(sid, tmp_path)
    assert first["events"] == 4  # 3 条作答 + 1 条 system 快照
    second = migrate_student(sid, tmp_path)
    assert second["skipped"] is True

    svc = ELMService(root=tmp_path, enabled=True)
    s = svc.summary(sid, now=TS + 3600)
    assert s["events"] == 4
    assert s["beliefs"] == 1
    assert s["episodes"] >= 1
