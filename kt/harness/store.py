"""Atomic checkpoints containing state, ordered events and versioned artifacts.

Single-process local store. The lock is shared by control and worker operations.
No silent fallback on corrupt checkpoints: they must be diagnosed explicitly.
"""
from __future__ import annotations

import copy
import json
import os
import re
import threading
import time
import uuid
from kt.storage import StatePath as Path
from kt.storage import StorageUnavailable


class RunStore:
    def __init__(self, root: Path):
        self.root = Path(root)
        self.root.mkdir(parents=True, exist_ok=True)
        self.lock = threading.RLock()

    def _path(self, run_id: str) -> Path:
        if not re.fullmatch(r"h-[a-f0-9]{32}", run_id):
            raise ValueError("Invalid run id")
        return self.root / f"{run_id}.json"

    def get(self, run_id: str) -> dict | None:
        with self.lock:
            path = self._path(run_id)
            return json.loads(path.read_text("utf-8")) if path.exists() else None

    def save(self, task: dict) -> None:
        with self.lock:
            path = self._path(task["id"])
            data = copy.deepcopy(task)
            data["updated"] = time.time()
            encoded = json.dumps(data, ensure_ascii=False, allow_nan=False)
            from kt.storage import mysql_enabled
            if mysql_enabled(path):
                path.write_text(encoded,'utf-8')
                return
            temp = path.with_suffix(f".{uuid.uuid4().hex}.tmp")
            try:
                with temp.open("w", encoding="utf-8") as stream:
                    stream.write(encoded)
                    stream.flush()
                    os.fsync(stream.fileno())
                os.replace(temp, path)
            finally:
                temp.unlink(missing_ok=True)

    def list(self, owner: str | None = None, limit: int = 50) -> list[dict]:
        with self.lock:
            items = [json.loads(p.read_text("utf-8")) for p in self.root.glob("h-*.json")]
        if owner is not None:
            items = [t for t in items if t["owner"] == owner]
        return sorted(items, key=lambda t: t["updated"], reverse=True)[:max(1, min(200, limit))]

    def all(self) -> list[dict]:
        with self.lock:
            return [json.loads(p.read_text("utf-8")) for p in self.root.glob("h-*.json")]
