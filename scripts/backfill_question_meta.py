"""回填题目元数据：family_id / context_id / status / provenance / transfer_level。

默认 dry-run；--write 前会备份题库。只补字段，不改题干、选项、答案。
"""
from __future__ import annotations

import argparse
import json
import shutil
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BANK = ROOT / "data" / "content" / "bank" / "questions.json"
BACKUPS = ROOT / "backups"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--write", action="store_true")
    args = ap.parse_args()

    items = json.loads(BANK.read_text("utf-8"))
    changed = 0
    for q in items:
        concepts = [str(c).strip() for c in (q.get("concepts") or []) if str(c).strip()]
        before = json.dumps(q, ensure_ascii=False, sort_keys=True)
        if concepts and not q.get("family_id"):
            q["family_id"] = concepts[0]
        if not q.get("context_id"):
            q["context_id"] = str(q.get("id") or "")
        if not q.get("status"):
            q["status"] = "published"
        if not q.get("transfer_level"):
            q["transfer_level"] = "transfer" if len(concepts) >= 2 else "practice"
        if len(concepts) >= 2:
            q["cross_chapter"] = True
        prov = q.get("provenance")
        if not isinstance(prov, dict):
            prov = {}
        if "source" not in prov:
            prov["source"] = q.get("source") or "legacy"
        p = dict(prov)
        p.setdefault("backfilled_at", int(time.time()))
        q["provenance"] = p
        if json.dumps(q, ensure_ascii=False, sort_keys=True) != before:
            changed += 1

    print(f"items={len(items)} changed={changed} write={args.write}")
    if not args.write:
        return
    BACKUPS.mkdir(parents=True, exist_ok=True)
    stamp = time.strftime("%Y%m%d-%H%M%S")
    shutil.copy2(BANK, BACKUPS / f"questions_pre_meta_{stamp}.json")
    BANK.write_text(json.dumps(items, ensure_ascii=False, indent=1), "utf-8")
    print("backup:", BACKUPS / f"questions_pre_meta_{stamp}.json")


if __name__ == "__main__":
    main()
