"""图谱文件加载：读 latest.json 指向的版本，带 mtime 缓存。"""
from __future__ import annotations

from kt.storage import StatePath as Path
from kt.storage import StorageUnavailable

from kt.elm import io_utils
from kt.paths import CONTENT_DIR

GRAPH_DIR = CONTENT_DIR / "graph"
EMPTY = {"version": "", "hash": "", "nodes": [], "edges": [], "layout": {"nodes": {}}, "stats": {}}


class GraphStore:
    def __init__(self, directory: str | Path | None = None):
        self.dir = Path(directory) if directory is not None else GRAPH_DIR
        self._cache: tuple[tuple[float, int], dict] | None = None

    def _file(self) -> Path | None:
        latest = io_utils.read_json(self.dir / "latest.json", None)
        if latest and latest.get("file"):
            p = self.dir / latest["file"]
            if p.exists():
                return p
        files = sorted(self.dir.glob("kg-*.json"))
        return files[-1] if files else None

    def load(self) -> dict:
        p = self._file()
        if p is None:
            return dict(EMPTY)
        stat = p.stat()
        key = (stat.st_mtime, stat.st_size)
        if self._cache and self._cache[0] == key:
            return self._cache[1]
        graph = io_utils.read_json(p, None)
        if not graph:
            return dict(EMPTY)
        graph.setdefault("layout", {"nodes": {}})
        self._cache = (key, graph)
        return graph

    def version(self) -> str:
        return str(self.load().get("version") or "")

    def hash(self) -> str:
        return str(self.load().get("hash") or "")
