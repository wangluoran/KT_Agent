"""Ownership of generated lessons. Unattributed legacy files are private by default."""
import json
import time
import threading
from kt.storage import StatePath as Path
from kt.storage import StorageUnavailable

from kt.paths import DATA

_OWNERS_CACHE = {}
_OWNERS_CACHE_AT = 0.0
_OWNERS_CACHE_ROOT = None
_OWNERS_LOCK = threading.RLock()


def legacy_owner(lesson_id: str) -> str:
    global _OWNERS_CACHE_AT,_OWNERS_CACHE_ROOT,_OWNERS_CACHE
    # Legacy attribution is immutable for existing lessons. New lessons store
    # ownership explicitly; batch the lookup instead of rescanning MySQL for
    # each course in the same response.
    with _OWNERS_LOCK:
        if _OWNERS_CACHE_ROOT != str(DATA) or time.monotonic()-_OWNERS_CACHE_AT>3600:
            grouped={}
            for path in (DATA/'runtime/tasks').glob('*.json'):
                try:task=json.loads(path.read_text('utf-8'))
                except (OSError,ValueError):continue
                if task.get('lesson_id') and task.get('actor'):
                    grouped.setdefault(task['lesson_id'],set()).add(task['actor'])
            _OWNERS_CACHE={lid:next(iter(owners)) if len(owners)==1 else '' for lid,owners in grouped.items()}
            _OWNERS_CACHE_AT=time.monotonic();_OWNERS_CACHE_ROOT=str(DATA)
        return _OWNERS_CACHE.get(lesson_id,'')


def owner_of(meta: dict) -> str:
    lesson=meta.get('lesson') or {}
    owner=meta.get('owner') or lesson.get('owner')
    return str(owner) if owner else legacy_owner(str(lesson.get('id') or ''))
