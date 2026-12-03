"""知识库：上传的课本/习题 → 分块 → 入库，支持 BM25 + 可选向量 双路检索与文档管理。

- BM25（离线，中文按字切分）—— 始终可用。
- 向量召回（可插拔）：配置 embedder 后，每条分块入库时写入向量，查询时 BM25+余弦 融合。
- 文档管理：列出文档/分块、删除文档、按模式重分块。
- 高级入库：用 LLM 语义分块（调用 chat 让模型按语义切分并命名小节）。
"""
from __future__ import annotations

import json
import math
import re
import uuid
from kt.storage import StatePath as Path
from kt.storage import StorageUnavailable

from kt.paths import CONTENT_DIR

KB_DIR = CONTENT_DIR / "kb"
INDEX = KB_DIR / "index.json"
VINDEX = KB_DIR / "vectors.json"

_sent_split = re.compile(r"(?<=[。！？!?\n])\s*")


def _tokenize(s: str) -> list[str]:
    return re.findall(r"[a-z0-9]+|[一-鿿]", (s or "").lower())


def extract_text(path: Path) -> str:
    """从常见文本/网页文件抽取纯文本；PDF/docx 缺库时返回提示。"""
    suffix = path.suffix.lower()
    raw = path.read_bytes()
    if suffix in (".txt", ".md", ".markdown", ".text", ".csv"):
        return raw.decode("utf-8", errors="ignore")
    if suffix in (".html", ".htm"):
        txt = raw.decode("utf-8", errors="ignore")
        return re.sub(r"<[^>]+>", " ", txt)
    if suffix == ".pdf":
        try:
            import pypdf  # type: ignore
            return "\n".join(p.extract_text() or "" for p in pypdf.PdfReader(path).pages)
        except StorageUnavailable:
            raise
        except Exception:  # noqa: BLE001
            return "【PDF 文本抽取需要 pypdf，请 pip install pypdf 后重试】"
    if suffix == ".docx":
        try:
            from docx import Document  # type: ignore
            return "\n".join(p.text for p in Document(path).paragraphs)
        except StorageUnavailable:
            raise
        except Exception:  # noqa: BLE001
            return "【docx 抽取需要 python-docx，请 pip install python-docx 后重试】"
    return "【暂不支持该文件类型】"


class KnowledgeBase:
    def __init__(self, kb_dir: Path = KB_DIR):
        self.kb_dir = Path(kb_dir)
        self.kb_dir.mkdir(parents=True, exist_ok=True)
        self.index_path = self.kb_dir / "index.json"
        self.vindex_path = self.kb_dir / "vectors.json"
        self.chunks: list[dict] = []
        self.vectors: dict[str, list[float]] = {}   # chunk_id -> vec
        self.embedder = None
        self.llm = None                              # 用于高级分块的 chat 回调 (messages)->str
        self._tf: list[dict[str, int]] = []
        self._len: list[int] = []
        self._df: dict[str, int] = {}
        self._avg = 0.0
        self._loaded = False

    def set_embedder(self, emb):
        self.embedder = emb

    def set_llm(self, fn):
        """fn(messages)->str，用于高级分块。"""
        self.llm = fn

    def _load(self):
        if self._loaded:
            return
        if self.index_path.exists():
            self.chunks = json.loads(self.index_path.read_text("utf-8"))
        from kt.knowledge.vector_store import store_for_path
        remote=store_for_path(self.kb_dir)
        if remote:
            self.vectors=remote.vectors()
        elif self.vindex_path.exists():
            try:
                self.vectors = json.loads(self.vindex_path.read_text("utf-8"))
            except StorageUnavailable:
                raise
            except Exception:  # noqa: BLE001
                self.vectors = {}
        # 清理孤儿向量：chunk 已不在 index 的向量应丢弃（避免 stats 虚高/数据不一致）
        valid = {c["id"] for c in self.chunks}
        before = len(self.vectors)
        self.vectors = {k: v for k, v in self.vectors.items() if k in valid}
        if len(self.vectors) != before and before > 0:
            try:
                if remote:
                    if self.vectors:remote.replace(self.chunks,self.vectors)
                    else:remote.delete()
                else:self.vindex_path.write_text(json.dumps(self.vectors, ensure_ascii=False), "utf-8")
            except StorageUnavailable:
                raise
            except Exception:  # noqa: BLE001
                pass
        self._rebuild()
        self._loaded = True

    def _rebuild(self):
        self._tf, self._len, self._df = [], [], {}
        for c in self.chunks:
            toks = _tokenize(f"{c.get('heading','')} {c.get('text','')}")
            m: dict[str, int] = {}
            for t in toks:
                m[t] = m.get(t, 0) + 1
            for t in set(m):
                self._df[t] = self._df.get(t, 0) + 1
            self._tf.append(m)
            self._len.append(len(toks))
        n = max(len(self._len), 1)
        self._avg = sum(self._len) / n

    # ── 入库 ──
    def _next_id(self) -> str:
        while True:
            cid = "c_" + uuid.uuid4().hex[:10]
            if not any(c["id"] == cid for c in self.chunks):
                return cid

    def ingest(self, name: str, text: str, mode: str = "split") -> int:
        """入库文本。mode: split(普通按段落/长度) 或 llm(高级语义分块)。"""
        self._load()
        if mode == "llm" and self.llm:
            blocks = self._llm_chunk(name, text)
        else:
            blocks = self._split_blocks(text, name)
        added = 0
        for heading, body in blocks:
            for piece in self._slice_long(body):
                if len(piece.strip()) < 20:
                    continue
                c = {"id": self._next_id(), "source": name, "heading": heading, "text": piece.strip()}
                self.chunks.append(c)
                added += 1
        self.save(embed=bool(self.embedder and self.embedder.ready()))
        return added

    def _split_blocks(self, text: str, name: str = "") -> list[tuple[str, str]]:
        blocks: list[tuple[str, str]] = []
        heading = name
        for block in re.split(r"\n{2,}", text):
            stripped = block.strip()
            if not stripped:
                continue
            m = re.match(r"^#{1,3}\s+(.*)", stripped)
            if m:
                heading = m.group(1).strip()
                stripped = re.sub(r"^#{1,3}\s+", "", stripped)
            blocks.append((heading or name, stripped))
        return blocks

    def _slice_long(self, s: str, limit: int = 900) -> list[str]:
        return [s[i:i + limit] for i in range(0, len(s), limit)]

    def _llm_chunk(self, source: str, text: str) -> list[tuple[str, str]]:
        """LLM 语义分块：让模型把文本切成若干语义小节，每节 < ~800 字，输出 JSON 列表。"""
        prompt = [
            {"role": "system", "content":
             "你是文档结构化助手。把给定文本按语义切成若干语义连贯的小节（每节 200~700 字），"
             "输出 JSON 数组，每项 {heading: 小节标题, body: 小节内容}。只输出 JSON。"},
            {"role": "user", "content": f"文档《{source}》：\n{text[:6000]}"},
        ]
        try:
            raw = self.llm(prompt)
            items = json.loads(_strip_json(raw))
            out = []
            for it in items:
                h = str(it.get("heading", "")).strip() or source
                b = str(it.get("body", "")).strip()
                if b and len(b) >= 20:
                    out.append((h, b))
            if out:
                return out
        except StorageUnavailable:
            raise
        except Exception:  # noqa: BLE001
            pass
        return self._split_blocks(text)

    def ingest_file(self, file_name: str, raw_bytes: bytes, mode: str = "split") -> dict:
        path = self.kb_dir / f"_upload_{file_name}"
        path.write_bytes(raw_bytes)
        text = extract_text(path)
        # 解析完成后清理临时上传文件，避免在 data/kb 下堆积 _upload_* 残留
        try:
            path.unlink(missing_ok=True)
        except StorageUnavailable:
            raise
        except Exception:  # noqa: BLE001
            pass
        if text.startswith("【"):
            return {"ok": False, "msg": text}
        added = self.ingest(file_name, text, mode=mode)
        return {"ok": True, "added": added, "preview": text[:200], "mode": mode}

    def save(self, embed: bool = False):
        self.index_path.write_text(json.dumps(self.chunks, ensure_ascii=False), "utf-8")
        if embed and self.embedder:
            # 增量写向量：只给缺向量的分块计算
            need = [c["id"] for c in self.chunks if c["id"] not in self.vectors]
            if need:
                txts = [next(c["text"] for c in self.chunks if c["id"] == i) for i in need]
                try:
                    vecs = self.embedder.embed(txts)
                    for i, v in zip(need, vecs):
                        self.vectors[i] = v
                except StorageUnavailable:
                    raise
                except Exception:  # noqa: BLE001
                    pass
        from kt.knowledge.vector_store import store_for_path
        remote=store_for_path(self.kb_dir)
        if remote:
            if self.vectors:remote.replace(self.chunks,self.vectors)
            else:remote.delete()
        else:
            self.vindex_path.write_text(json.dumps(self.vectors, ensure_ascii=False), "utf-8")
        self._rebuild()

    # ── 文档管理（CRUD） ──
    def list_docs(self) -> list[dict]:
        self._load()
        docs: dict[str, int] = {}
        for c in self.chunks:
            docs[c.get("source", "")] = docs.get(c.get("source", ""), 0) + 1
        out = []
        for src, cnt in sorted(docs.items()):
            first = next((c["heading"] for c in self.chunks if c.get("source") == src), "")
            # “已向量化” = 该文档的所有分块都已有向量（向量按 chunk_id 存，非 source 名）
            src_chunks = [c for c in self.chunks if c.get("source") == src]
            vec = bool(src_chunks) and all(c["id"] in self.vectors for c in src_chunks)
            out.append({"source": src, "chunks": cnt, "heading": first, "vectorized": vec})
        return out

    def list_chunks(self, source: str | None = None) -> list[dict]:
        self._load()
        cs = self.chunks
        if source:
            cs = [c for c in cs if c.get("source") == source]
        return [dict(c) for c in cs]

    def delete_doc(self, source: str) -> dict:
        self._load()
        before = len(self.chunks)
        removed = [c["id"] for c in self.chunks if c.get("source") == source]
        self.chunks = [c for c in self.chunks if c.get("source") != source]
        for r in removed:
            self.vectors.pop(r, None)
        if len(self.chunks) == before:
            return {"ok": False, "msg": f"未找到文档 {source}"}
        self.save()
        return {"ok": True, "removed_chunks": len(removed)}

    def delete_chunk(self, cid: str) -> dict:
        self._load()
        before = len(self.chunks)
        self.chunks = [c for c in self.chunks if c["id"] != cid]
        self.vectors.pop(cid, None)
        if len(self.chunks) == before:
            return {"ok": False, "msg": "未找到分块"}
        self.save()
        return {"ok": True}

    def rechunk(self, source: str, mode: str = "split") -> dict:
        self._load()
        blocks = []
        for c in self.chunks:
            if c.get("source") == source:
                blocks.append("## " + c.get("heading", "") + "\n" + c.get("text", ""))
        if not blocks:
            return {"ok": False, "msg": f"未找到文档 {source}"}
        self.delete_doc(source)
        text = "\n\n".join(blocks)
        added = self.ingest(source, text, mode=mode)
        return {"ok": True, "rechunked": added, "mode": mode}

    # ── 检索 ──
    def _bm25_scores(self, query: str) -> list[float]:
        q = list(set(_tokenize(query)))
        n = len(self.chunks)
        scores = [0.0] * n
        for i, m in enumerate(self._tf):
            for t in q:
                f = m.get(t, 0)
                if f == 0:
                    continue
                df = self._df.get(t, 0)
                idf = math.log(1 + (n - df + 0.5) / (df + 0.5))
                scores[i] += idf * (f * 2.2) / (f + 1.2 * (0.25 + 0.75 * self._len[i] / max(self._avg, 1e-6)))
        return scores

    def _cosine_scores(self, query_vec) -> list[float]:
        import math as _m
        qn = _m.sqrt(sum(x * x for x in query_vec)) or 1.0
        out = []
        for i, c in enumerate(self.chunks):
            v = self.vectors.get(c["id"])
            if not v:
                out.append(0.0)
                continue
            vn = _m.sqrt(sum(x * x for x in v)) or 1.0
            dot = sum(a * b for a, b in zip(query_vec, v))
            out.append(dot / (qn * vn))
        return out

    def search(self, query: str, k: int = 6, hybrid: bool = True) -> list[dict]:
        self._load()
        if not self.chunks:
            return []
        bm = self._bm25_scores(query)
        scores = list(bm)
        payload = {"method": "bm25"}
        if hybrid and self.embedder and self.embedder.ready() and self.vectors:
            try:
                qv = self.embedder.embed_one(query)
                from kt.knowledge.vector_store import store_for_path
                remote=store_for_path(self.kb_dir)
                if remote:
                    hits=remote.search(qv,max(k*4,20))
                    values={h['id']:h['_score'] for h in hits}
                    cv=[values.get(c['id'],0) for c in self.chunks]
                else:cv = self._cosine_scores(qv)
                # 归一化融合：bm25 0~, 余弦 0~1
                mb = max(bm) if max(bm) > 0 else 1.0
                scores = [(0.5 * b / mb + 0.5 * c) for b, c in zip(bm, cv)]
                payload = {"method": "hybrid"}
            except StorageUnavailable:
                raise
            except Exception:  # noqa: BLE001
                pass
        order = sorted(range(len(scores)), key=lambda i: -scores[i])
        res = []
        for i in order:
            if scores[i] <= 0 and not payload.get("method") == "hybrid":
                continue
            res.append(dict(self.chunks[i]) | {"_score": round(scores[i], 4)})
            if len(res) >= k:
                break
        return res

    def stats(self) -> dict:
        self._load()
        return {"chunks": len(self.chunks), "docs": len({c["source"] for c in self.chunks}),
                "vectorized": len(self.vectors), "retrieval": "hybrid" if (self.embedder and self.vectors) else "bm25"}

    def context(self, query: str, k: int = 6) -> str:
        hits = self.search(query, k)
        return "\n\n".join(f"[{i+1}] {h['source']} — {h['heading']}\n{h['text']}" for i, h in enumerate(hits))


def _strip_json(s: str) -> str:
    s = s.strip()
    if s.startswith("```"):
        s = "\n".join(s.splitlines()[1:])
        if s.endswith("```"):
            s = s[:-3]
    i, j = s.find("["), s.rfind("]")
    if i < 0:
        i, j = s.find("{"), s.rfind("}")
    return s[i:j + 1] if i >= 0 and j >= i else s


if __name__ == "__main__":
    kb = KnowledgeBase()
    print("stats:", kb.stats())
    print("docs:", kb.list_docs())
