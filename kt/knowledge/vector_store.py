"""Optional Qdrant HTTP adapter. No SDK or running service required by default."""
from __future__ import annotations

import json
import math
import os
import urllib.request
import uuid
import hashlib
from pathlib import Path
from typing import Protocol


class VectorStore(Protocol):
    def replace(self, chunks: list[dict], vectors: dict[str, list[float]]) -> None: ...
    def search(self, vector: list[float], limit: int) -> list[dict]: ...
    def delete(self) -> None: ...


class QdrantStore:
    def __init__(self, collection: str, url: str | None = None):
        from kt.storage import settings
        self.url = (url or os.environ.get("KT_QDRANT_URL") or settings().get('qdrant',{}).get('url','http://127.0.0.1:6333')).rstrip("/")
        self.collection = collection

    def _call(self, method, path, body=None):
        headers = {"Content-Type": "application/json"}
        from kt.storage import settings
        api_key=os.environ.get('KT_QDRANT_API_KEY') or settings().get('qdrant',{}).get('api_key')
        if api_key:headers['api-key']=api_key
        request = urllib.request.Request(self.url + path,
            data=json.dumps(body).encode() if body is not None else None, headers=headers, method=method)
        with urllib.request.urlopen(request, timeout=25) as response:
            return json.load(response).get("result")

    def replace(self, chunks, vectors):
        available = [c for c in chunks if c["id"] in vectors]
        if not available:
            raise ValueError("尚未生成向量，请配置嵌入模型后重新索引")
        dim = len(vectors[available[0]["id"]])
        if any(len(vectors[c["id"]]) != dim for c in available):
            raise ValueError("向量维度不一致，请重新嵌入")
        # Build a new physical collection, then atomically move a stable alias.
        # Readers keep the old index until the replacement has been fully written.
        physical=self.collection+'_'+uuid.uuid4().hex[:12]
        self._call("PUT", "/collections/" + physical,
                   {"vectors": {"size": dim, "distance": "Cosine"}})
        points=[
            {"id": str(uuid.uuid5(uuid.NAMESPACE_URL, c["id"])), "vector": vectors[c["id"]], "payload": c}
            for c in available]
        try:
            for offset in range(0,len(points),128):
                self._call('PUT',f'/collections/{physical}/points?wait=true',{'points':points[offset:offset+128]})
            aliases=self._call('GET','/aliases')['aliases']
            old=next((row['collection_name'] for row in aliases if row['alias_name']==self.collection),None)
            actions=([{'delete_alias':{'alias_name':self.collection}}] if old else [])
            actions.append({'create_alias':{'collection_name':physical,'alias_name':self.collection}})
            self._call('POST','/collections/aliases',{'actions':actions})
        except Exception:
            self._call('DELETE','/collections/'+physical)
            raise
        if old:
            self._call('DELETE','/collections/'+old)

    def vectors(self):
        from urllib.error import HTTPError
        out={};offset=None
        while True:
            body={'limit':256,'with_payload':True,'with_vector':True}
            if offset is not None:body['offset']=offset
            try:page=self._call('POST',f'/collections/{self.collection}/points/scroll',body)
            except HTTPError as exc:
                if exc.code==404:return {}
                raise
            for row in page['points']:
                out[row['payload']['id']]=row['vector']
            offset=page.get('next_page_offset')
            if offset is None:break
        return out

    def search(self, vector, limit):
        rows = self._call("POST", f"/collections/{self.collection}/points/search",
                          {"vector": vector, "limit": limit, "with_payload": True})
        return [dict(r["payload"], _score=r["score"]) for r in rows]

    def delete(self):
        from urllib.error import HTTPError
        try:
            aliases=self._call('GET','/aliases')['aliases']
            physical=next((r['collection_name'] for r in aliases if r['alias_name']==self.collection),None)
            if physical:
                self._call('POST','/collections/aliases',{'actions':[{'delete_alias':{'alias_name':self.collection}}]})
            self._call("DELETE", "/collections/" + (physical or self.collection))
        except HTTPError as exc:
            if exc.code != 404:
                raise


class InMemoryVectorStore:
    """Process-local cosine store with the same API as QdrantStore.

    Used for offline evaluation / tests when a Qdrant service is unavailable.
    Select with ELM_VECTOR_STORE=memory.
    """
    _collections: dict[str, dict] = {}

    def __init__(self, collection: str, url: str | None = None):
        self.url = url
        self.collection = collection
        self._points = InMemoryVectorStore._collections.setdefault(collection, {})

    def replace(self, chunks, vectors):
        available = [c for c in chunks if c["id"] in vectors]
        if not available:
            raise ValueError("尚未生成向量，请配置嵌入模型后重新索引")
        dim = len(vectors[available[0]["id"]])
        if any(len(vectors[c["id"]]) != dim for c in available):
            raise ValueError("向量维度不一致，请重新嵌入")
        points = {c["id"]: (list(map(float, vectors[c["id"]])), dict(c)) for c in available}
        InMemoryVectorStore._collections[self.collection] = points
        self._points = points

    def search(self, vector, limit):
        query = [float(x) for x in vector]
        q_norm = math.sqrt(sum(x * x for x in query)) or 1.0
        scored = []
        for point_id, (values, payload) in self._points.items():
            dot = sum(a * b for a, b in zip(query, values))
            v_norm = math.sqrt(sum(x * x for x in values)) or 1.0
            scored.append((dot / (q_norm * v_norm), point_id, payload))
        scored.sort(key=lambda item: (-item[0], item[1]))
        return [dict(payload, _score=score) for score, _pid, payload in scored[:limit]]

    def delete(self):
        self._points.clear()
        InMemoryVectorStore._collections.pop(self.collection, None)


def configured_store(document_id: str) -> VectorStore | None:
    if not enabled():
        return None
    return QdrantStore("kt_doc_" + uuid.UUID(document_id).hex)


def enabled():
    from kt.storage import settings
    if os.environ.get('KT_QDRANT_ENABLED')=='0':return False
    return bool(os.environ.get('KT_QDRANT_URL') or settings().get('qdrant',{}).get('enabled'))


def store_for_path(directory):
    if not enabled():return None
    from kt.storage import DATA_ROOT
    directory=Path(directory).resolve()
    try:relative=directory.relative_to(DATA_ROOT.resolve()).as_posix()
    except ValueError:return None
    parts=relative.split('/')
    if parts[0]=='classroom' and len(parts)>3 and parts[1]=='documents':
        return configured_store(parts[2])
    if relative=='content/kb':return QdrantStore('kt_global_kb')
    return QdrantStore('kt_kb_'+hashlib.sha256(relative.encode()).hexdigest()[:24])
