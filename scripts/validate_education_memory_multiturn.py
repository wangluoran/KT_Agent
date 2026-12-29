"""Structural, split and future-evidence leakage checks, not pedagogical review."""
import argparse
import hashlib
import json
from pathlib import Path


def read(path):
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def validate(path):
    manifest = json.loads((path / "manifest.json").read_text("utf-8"))
    for name, expected in manifest["sha256"].items():
        assert hashlib.sha256((path / name).read_bytes()).hexdigest() == expected, name
    concepts, all_ids = {}, set()
    totals = {"trajectories": 0, "checkpoints": 0}
    for split in ("dev", "test"):
        ts = read(path / f"{split}.trajectories.jsonl")
        inputs = {r["checkpoint_id"]: r for r in read(path / f"{split}.inputs.jsonl")}
        refs = {r["checkpoint_id"]: r for r in read(path / f"{split}.references.jsonl")}
        annotations = {r["trajectory_id"]: r for r in read(path / f"{split}.event_annotations.jsonl")}
        concepts[split] = {t["concept"] for t in ts}
        seen_probes = set()
        for t in ts:
            assert t["id"] not in all_ids
            all_ids.add(t["id"])
            assert t["split"] == split
            mids = [m["id"] for s in t["sessions"] for m in s["messages"]]
            assert len(mids) == len(set(mids))
            assert [s["day"] for s in t["sessions"]] == sorted(s["day"] for s in t["sessions"])
            for ev in annotations[t["id"]]["events"]:
                assert set(ev["source_message_ids"]) <= set(mids)
            for p in t["checkpoints"]:
                assert p["id"] not in seen_probes
                seen_probes.add(p["id"])
                given = inputs[p["id"]]
                assert set(given) == {"checkpoint_id", "student_id", "history", "current_request"}
                assert given["history"] == t["sessions"][:p["session_count"]]
                visible = {m["id"] for s in given["history"] for m in s["messages"]}
                assert p["last_visible_message_id"] == given["history"][-1]["messages"][-1]["id"]
                assert set(refs[p["id"]]["supporting_message_ids"]) <= visible
                assert refs[p["id"]]["acceptable_teaching_actions"]
        assert seen_probes == set(inputs) == set(refs)
        totals["trajectories"] += len(ts)
        totals["checkpoints"] += len(inputs)
    assert concepts["dev"].isdisjoint(concepts["test"])
    assert totals["trajectories"] == manifest["trajectories"]
    assert totals["checkpoints"] == manifest["checkpoints"]
    return {"structural_validation": "passed", **totals,
            "future_evidence_in_references": False, "independent_pedagogical_review": False}


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("path", type=Path)
    print(json.dumps(validate(ap.parse_args().path), ensure_ascii=False, indent=2))
