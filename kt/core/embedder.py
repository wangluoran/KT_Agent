"""嵌入模块：可插拔的 OpenAI 兼容 /embeddings 客户端（SiliconFlow BGE-M3 等）。

提供：
  - embed(texts) -> list[list[float]]          批量嵌入
  - embed_one(text) -> list[float]             单条
  - 向量缓存（data/emb_cache.json，按文本哈希）避免重复调用

key 由调用方（agent 持有 config）注入，本模块不落盘密钥。
"""
from __future__ import annotations

import hashlib
import json
import urllib.error
import urllib.request
from kt.storage import StatePath as Path
from kt.storage import StorageUnavailable

from kt.paths import DATA

CACHE = DATA / "emb_cache.json"


class Embedder:
    def __init__(self, base_url: str, model: str, api_key: str, cache_path: Path = CACHE):
        self.base_url = base_url.rstrip("/")
        self.model = model
        self.api_key = api_key or ""
        self.cache_path = Path(cache_path)
        self._cache: dict[str, list[float]] = {}
        self._load_cache()

    def _load_cache(self):
        if self.cache_path.exists():
            try:
                self._cache = json.loads(self.cache_path.read_text("utf-8"))
            except StorageUnavailable:
                raise
            except Exception:  # noqa: BLE001
                self._cache = {}

    def _save_cache(self):
        try:
            self.cache_path.parent.mkdir(parents=True, exist_ok=True)
            self.cache_path.write_text(json.dumps(self._cache, ensure_ascii=False), "utf-8")
        except StorageUnavailable:
            raise
        except Exception:  # noqa: BLE001
            pass

    def ready(self) -> bool:
        return bool(self.model) and (bool(self.api_key) or self.base_url != "https://api.siliconflow.cn/v1")

    @staticmethod
    def _key(text: str) -> str:
        return hashlib.md5(text.encode("utf-8", "ignore")).hexdigest()

    def embed_one(self, text: str) -> list[float]:
        k = self._key(text)
        if k in self._cache:
            return self._cache[k]
        vec = self.embed([text])[0]
        self._cache[k] = vec
        self._save_cache()
        return vec

    def embed(self, texts: list[str]) -> list[list[float]]:
        if not self.ready():
            raise RuntimeError("嵌入未配置：请先配置 embedding 端点/模型")
        out: list[list[float]] = []
        need: list[tuple[int, str]] = []
        for i, t in enumerate(texts):
            k = self._key(t)
            if k in self._cache:
                out.append(self._cache[k])
            else:
                out.append(None)  # type: ignore[list-item]
                need.append((i, t))
        if need:
            # 分块请求（每批 16 条），服务 SV 兼容
            batch = [t for _, t in need]
            for start in range(0, len(batch), 16):
                sub = batch[start:start + 16]
                vecs = self._raw(sub)
                for j, v in enumerate(vecs):
                    idx = need[start + j][0]
                    self._cache[self._key(need[start + j][1])] = v
                    out[idx] = v
            self._save_cache()
        return [v for v in out if v is not None]  # type: ignore[misc]

    def _raw(self, texts: list[str]) -> list[list[float]]:
        url = self.base_url + "/embeddings"
        payload = json.dumps({"model": self.model, "input": texts}).encode("utf-8")
        headers = {"Content-Type": "application/json"}
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"
        req = urllib.request.Request(url, data=payload, headers=headers, method="POST")
        try:
            with urllib.request.urlopen(req, timeout=120) as resp:
                data = json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as e:
            body = e.read().decode("utf-8", errors="ignore")
            raise RuntimeError(f"Embedding HTTP {e.code}: {body[:300]}") from e
        items = data.get("data", [])
        items.sort(key=lambda x: x.get("index", 0))
        return [it["embedding"] for it in items]


if __name__ == "__main__":
    # 冒烟测试
    e = Embedder("https://api.siliconflow.cn/v1", "BAAI/bge-m3", "")
    print("ready:", e.ready())
