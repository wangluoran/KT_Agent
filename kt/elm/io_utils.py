"""ELM 记忆系统：文件读写与并发保护。

所有 JSON 落盘走临时文件 + os.replace；JSONL 只追加。
单进程内用路径级 RLock 串行化；跨进程写入依赖操作系统 O_APPEND 的原子性，
当前部署是单 uvicorn 进程，故不做跨进程文件锁（如需多进程，迁移 SQLite）。
"""
from __future__ import annotations

import json
import os
import tempfile
import threading
from kt.storage import StatePath as Path
from kt.storage import StorageUnavailable
from typing import Any

_LOCKS: dict[str, threading.RLock] = {}
_GUARD = threading.Lock()


def lock_for(path: str | Path) -> threading.RLock:
    key = os.path.abspath(str(path)).lower()
    with _GUARD:
        lk = _LOCKS.get(key)
        if lk is None:
            lk = threading.RLock()
            _LOCKS[key] = lk
        return lk


def read_json(path: str | Path, default: Any = None) -> Any:
    p = Path(path)
    if not p.exists():
        return default
    try:
        return json.loads(p.read_text("utf-8"))
    except (OSError, ValueError):
        return default


def write_json_atomic(path: str | Path, obj: Any, indent: int = 1) -> None:
    p = Path(path)
    from kt.storage import mysql_enabled
    if mysql_enabled(p):
        p.write_text(json.dumps(obj,ensure_ascii=False,allow_nan=False),'utf-8')
        return
    p.parent.mkdir(parents=True, exist_ok=True)
    data = json.dumps(obj, ensure_ascii=False, indent=indent)
    with lock_for(p):
        fd, tmp = tempfile.mkstemp(dir=str(p.parent), prefix=p.name + ".", suffix=".tmp")
        try:
            with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as f:
                f.write(data)
                f.flush()
                os.fsync(f.fileno())
            os.replace(tmp, p)
        except BaseException:
            try:
                os.unlink(tmp)
            except OSError:
                pass
            raise


def append_jsonl(path: str | Path, obj: Any) -> None:
    p = Path(path)
    from kt.storage import mysql_enabled, MySQLDocuments, state_key
    if mysql_enabled(p):
        MySQLDocuments().append(state_key(p),obj)
        return
    p.parent.mkdir(parents=True, exist_ok=True)
    line = json.dumps(obj, ensure_ascii=False, separators=(",", ":"))
    with lock_for(p):
        with p.open("a", encoding="utf-8", newline="\n") as f:
            f.write(line + "\n")
            f.flush()
            os.fsync(f.fileno())


def append_jsonl_many(path: str | Path, objs: list[Any]) -> None:
    """批量追加 JSONL：一次打开、一次 fsync，语义与逐条 append_jsonl 相同。"""
    if not objs:
        return
    p = Path(path)
    from kt.storage import mysql_enabled, MySQLDocuments, state_key
    if mysql_enabled(p):
        for obj in objs:
            MySQLDocuments().append(state_key(p), obj)
        return
    p.parent.mkdir(parents=True, exist_ok=True)
    lines = "".join(json.dumps(obj, ensure_ascii=False, separators=(",", ":")) + "\n" for obj in objs)
    with lock_for(p):
        with p.open("a", encoding="utf-8", newline="\n") as f:
            f.write(lines)
            f.flush()
            os.fsync(f.fileno())


def read_jsonl(path: str | Path, limit: int | None = None) -> list[dict]:
    p = Path(path)
    if not p.exists():
        return []
    rows: list[dict] = []
    with p.open("r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                rows.append(json.loads(line))
            except ValueError:
                # 容忍坏行（进程中断可能留下半行），由 verify_chain 报告
                continue
    if limit is not None and len(rows) > limit:
        return rows[-limit:]
    return rows


def remove_tree(path: str | Path) -> None:
    import shutil

    p = Path(path)
    from kt.storage import delete_state_tree
    delete_state_tree(p)
    if p.exists():
        shutil.rmtree(p)
