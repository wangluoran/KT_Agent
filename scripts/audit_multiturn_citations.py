"""Audit actual message IDs, accepting unique within-trajectory short forms.

Identifier resolution is structural only. It does not prove that cited messages
entail the model claim. Neither the answer nor the judge score is rewritten.
"""
import argparse
import json
from pathlib import Path


def audit(run_dir, data_dir):
    manifest = json.loads((run_dir / "manifest.json").read_text("utf-8"))
    path = data_dir / f"{manifest['split']}.inputs.jsonl"
    inputs = {r["checkpoint_id"]: r for r in (json.loads(line) for line in path.read_text("utf-8").splitlines())}
    rows = json.loads((run_dir / "rows.json").read_text("utf-8"))
    output = []
    for row in rows:
        visible = {m["id"] for s in inputs[row["checkpoint_id"]]["history"] for m in s["messages"]}
        claims = row.get("parsed_answer", {}).get("memory_claims", [])
        if not isinstance(claims, list):
            continue
        citations = {str(citation) for c in claims if isinstance(c, dict)
                     for citation in c.get("evidence_ids", []) if isinstance(c.get("evidence_ids"), list)}
        results = []
        for citation in sorted(citations):
            candidates = [m for m in visible if m == citation or m.endswith("-" + citation)]
            status = "exact" if citation in visible else "unique_short_form" if len(candidates) == 1 else "unresolved"
            results.append({"provided": citation, "status": status, "resolved": candidates[0] if len(candidates) == 1 else None})
        output.append({"checkpoint_id": row["checkpoint_id"], "arm": row["arm"], "citations": results,
                       "exact_count": sum(r["status"] == "exact" for r in results),
                       "short_form_count": sum(r["status"] == "unique_short_form" for r in results),
                       "unresolved_count": sum(r["status"] == "unresolved" for r in results)})
    summary = {}
    for arm in manifest["arms"]:
        selected = [r for r in output if r["arm"] == arm]
        counts = {k: sum(r[k] for r in selected) for k in ("exact_count", "short_form_count", "unresolved_count")}
        counts["citation_count"] = sum(counts.values())
        summary[arm] = counts
    payload = {"semantics_checked": False, "answers_and_scores_unchanged": True,
               "identifier_policy": "exact or unique suffix within visible trajectory only", "summary": summary, "rows": output}
    (run_dir / "citation_audit.json").write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", "utf-8")
    return summary


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("run_directory", type=Path)
    ap.add_argument("--data", type=Path, default=Path(__file__).resolve().parents[1] / "data/evaluation/education_memory_v2")
    args = ap.parse_args()
    print(json.dumps(audit(args.run_directory, args.data), indent=2))
