"""Retrieve evidence children, rerank candidates, and recover bounded parent context.

Inspired by waterway_digital_human's dense/sparse/RRF path; uses this project's
BGE embedding client and Qdrant adapter. Derived indexes never authorize evidence:
effective ledger, forget rules, time and viewer scope are checked BEFORE indexing.
"""
from __future__ import annotations
from collections import Counter, defaultdict
import hashlib
import math
import os
from pathlib import Path
import re
import time

from kt.elm import governance, io_utils, teaching
from kt.elm.episode import _episode_id
from kt.elm.schema import safe_sid
from kt.elm.store import EventStore
from kt.knowledge.vector_store import QdrantStore


def tokens(text):
    text = text.lower()
    out = re.findall(r'[a-z0-9]+', text)
    for span in re.findall(r'[\u4e00-\u9fff]+', text):
        out.extend(span[i:i+n] for n in (1, 2, 3) for i in range(len(span)-n+1))
    return out


_EN_FILLERS = frozenset("a an the i my me you your we our is are was were do did does have has how what when where which of to for in on from and or some please can could should need many".split())
_ZH_FILLERS = re.compile(r"老师|请问|帮我|能不能|可以|什么是|怎么|如何")


_EARLY_QUERY = re.compile(r"最开始|第一次|最早|最初|早期|一开始|刚开始")
_RECENT_QUERY = re.compile(r"最需要|最薄弱|薄弱|优先|下一节|接下来|考试|最近|当前|现在|反复|进步|错得最多|失分|风险|时间有限|纠正")


def recency_policy(query):
    """Time preference is a property of the teaching question.

    Early-evidence questions prefer the earliest recorded session; diagnosis,
    exam-risk and next-step questions prefer recent observations. General
    questions keep the unpolluted RRF ordering.
    """
    text = str(query or "")
    if _EARLY_QUERY.search(text):
        return "early"
    if _RECENT_QUERY.search(text):
        return "recent"
    return None


def query_keywords(query):
    normalized = _ZH_FILLERS.sub(" ", query.lower())
    english = re.findall(r"[a-z0-9]+", normalized)
    phrases = [f"{left} {right}" for left, right in zip(english, english[1:])
               if left not in _EN_FILLERS and right not in _EN_FILLERS]
    phrases += re.findall(r"[\u4e00-\u9fff]{2,12}", normalized)
    return list(dict.fromkeys(phrases + [word for word in english if word not in _EN_FILLERS]))[:32]


def keyword_rank(keywords, chunks, limit):
    terms = [(term, re.compile(r"(?<![a-z0-9])" + re.escape(term) + r"(?![a-z0-9])")
              if term.isascii() else re.compile(re.escape(term))) for term in keywords]
    ranked = []
    for chunk in chunks:
        normalized = " ".join(chunk["text"].lower().split())
        matched = [term for term, pattern in terms if pattern.search(normalized)]
        if matched:
            ranked.append({**chunk, "_score": sum(len(term) for term in matched),
                           "matched_keywords": matched})
    return sorted(ranked, key=lambda item: (-item["_score"], item["id"]))[:limit]


def sparse_rank(query, chunks, k=20):
    docs = [Counter(tokens(c['text'])) for c in chunks]
    lengths = [sum(d.values()) for d in docs]
    avg = sum(lengths)/max(1, len(lengths))
    df = Counter(term for d in docs for term in d)
    scores = []
    query_terms = set(tokens(query)) - _EN_FILLERS
    for chunk, doc, length in zip(chunks, docs, lengths):
        score = 0.0
        for term in query_terms:
            tf = doc[term]
            if tf:
                idf = math.log(1+(len(docs)-df[term]+0.5)/(df[term]+0.5))
                score += idf*tf*2.2/(tf+1.2*(0.25+0.75*length/max(1, avg)))
        if score > 0:
            scores.append({**chunk, '_score': score})
    return sorted(scores, key=lambda x: (-x['_score'], x['id']))[:k]


def fuse(dense, sparse, constant=60, *, keywords=()):
    merged = {}
    for name, rows in (('dense', dense), ('sparse', sparse), ('keyword', keywords)):
        for rank, row in enumerate(rows, 1):
            item = merged.setdefault(row['id'], {**row, 'rrf_score': 0.0})
            item[name+'_rank'] = rank
            item[name+'_score'] = row['_score']
            if name == 'keyword':
                item['matched_keywords'] = row['matched_keywords']
            item['rrf_score'] += (0.5 if name == 'keyword' else 1.0)/(constant+rank)
    return sorted(merged.values(), key=lambda x: (-x['rrf_score'], x['id']))


def rerank_pool(fused, limit=30):
    leaders = list(fused[:limit // 4])
    for channel, slots in (("dense", limit // 3), ("sparse", limit // 4), ("keyword", limit // 6)):
        rank = channel + "_rank"
        leaders.extend(sorted((row for row in fused if rank in row), key=lambda row: row[rank])[:slots])
    unique = {}
    per_event = Counter()
    for row in [*leaders, *fused]:
        event = row["event_id"]
        if row["id"] in unique or per_event[event] >= 2:
            continue
        unique[row["id"]] = row
        per_event[event] += 1
        if len(unique) == limit:
            break
    return list(unique.values())


def parent_texts(children):
    parts = defaultdict(list)
    for child in children:
        parts[child["event_id"]].append(child)
    parents = {}
    for event, rows in parts.items():
        text = ""
        for row in rows:  # _chunks emits spans in source order.
            overlap = max(0, len(text) - row["char_start"])
            text += row["text"][overlap:]
        parents[event] = text
    return parents


def expand_parent(row, parent, budget, cap=None):
    """Return the matched event text up to `cap` characters (default: whole event) within budget."""
    limit = len(parent) if cap is None else min(cap, len(parent))
    size = min(limit, budget)
    start, end = row["char_start"], row["char_end"]
    if size <= end - start:
        return row
    left = max(0, min(start - (size - (end - start)) // 2, len(parent) - size))
    return {**row, "child_id": row["id"], "child_char_start": start, "child_char_end": end,
            "char_start": left, "char_end": left + size, "text": parent[left:left + size],
            "parent_expanded": True}


_OUTCOME_CUE = re.compile(
    r"做对|答对|正确|有效|有用|清楚多了|成功|还是错|仍然错|没用|无效|失败|"
    r"不行|弄乱|乱了|记反|更正|作废|说错|错了|不对|继续用|别再|"
    r"独立完成|自己做对|又错|反复错"
)


def add_outcome_neighbors(ranked, chunks, *, max_parents=8):
    """Carry an adjacent outcome/correction with a recalled teaching event.

    Education-specific temporal edges preserve the difference between a method
    being suggested and later succeeding or failing. Neighbor text remains a
    source excerpt and never becomes a verified fact by itself.
    """
    by_event = {}
    for chunk in chunks:
        current = by_event.get(chunk['event_id'])
        if current is None or int(chunk.get('char_start', 0)) < int(current.get('char_start', 0)):
            by_event[chunk['event_id']] = chunk
    by_session = {}
    for chunk in by_event.values():
        by_session.setdefault(chunk.get('session', ''), []).append(chunk)
    positions = {}
    for session_rows in by_session.values():
        session_rows.sort(key=lambda c: (int(c.get('seq', 0)), c['id']))
        for i, chunk in enumerate(session_rows):
            positions[chunk['event_id']] = (session_rows, i)

    selected = {row['id']: dict(row) for row in ranked}
    for parent in ranked[:max_parents]:
        found = positions.get(parent['event_id'])
        if not found:
            continue
        session_rows, index = found
        for neighbor_index in (index-1, index+1):
            if not 0 <= neighbor_index < len(session_rows):
                continue
            neighbor = session_rows[neighbor_index]
            if not _OUTCOME_CUE.search(neighbor['text']):
                continue
            if neighbor['id'] in selected:
                selected[neighbor['id']]['linked_to'] = parent['event_id']
                continue
            selected[neighbor['id']] = {
                **neighbor,
                'rrf_score': parent.get('rrf_score', 0.0) * 0.92,
                    'selection_score': parent.get('selection_score', parent.get('rrf_score', 0.0)) * 0.92,
                'context_link': 'adjacent_outcome_or_correction',
                'linked_to': parent['event_id'],
            }
    return sorted(selected.values(), key=lambda x: (-x.get('selection_score', x.get('rrf_score', 0.0)), x['id']))


class HybridMemoryRetriever:
    def __init__(self, root, embedder, *, store_factory=QdrantStore, min_dense_score=0.35,
                 max_chunks=12, max_chars=6000, candidate_k=20, reranker=None,
                 parent_max_chars=None, rerank_pool_limit=40):
        self.root = Path(root)
        self.embedder = embedder
        self.store_factory = store_factory
        self.reranker = reranker
        self.min_dense_score = min_dense_score
        self.max_chunks, self.max_chars, self.candidate_k = max_chunks, max_chars, candidate_k
        self.parent_max_chars, self.rerank_pool_limit = parent_max_chars, rerank_pool_limit
        self.model_signature = hashlib.sha256((str(getattr(embedder, 'base_url', ''))+'|'+
            str(getattr(embedder, 'model', type(embedder).__name__))).encode()).hexdigest()[:16]

    def _chunks(self, sid, viewer, now):
        allowed = {'student': {'private', 'teacher', 'class'}, 'teacher': {'teacher', 'class'},
                   'system': {'private', 'teacher', 'class'}}.get(viewer, set())
        forgotten = set(governance.load_tombstones(sid, self.root)['episodes'])
        chunks = []
        for event in EventStore(self.root).effective_events(sid):
            if event['ts'] > now or event.get('scope', 'private') not in allowed:
                continue
            eid = _episode_id(event.get('session', ''), time.strftime('%Y%m%d', time.localtime(event['ts'])))
            if eid in forgotten or event['type'] not in ('tutor_turn', 'self_report', 'teacher_note', 'help', 'answer', 'review'):
                continue
            text = teaching.text_of(event)
            if not text:
                continue
            # Overlapping windows preserve long teacher explanations without whole-session expansion.
            for start in range(0, len(text), 360):
                excerpt = text[start:start+420]
                if not excerpt:
                    break
                digest = hashlib.sha256(excerpt.encode()).hexdigest()[:12]
                chunks.append({'id': f"{event['id']}:{start}:{digest}", 'text': excerpt,
                    'event_id': event['id'], 'provenance': [event['id']], 'session': event.get('session', ''),
                    'seq': int(event.get('seq', 0)),
                    'role': event['payload'].get('role', 'record'), 'ts': event['ts'],
                    'scope': event.get('scope', 'private'), 'char_start': start, 'char_end': start+len(excerpt)})
                if start+420 >= len(text):
                    break
        return chunks

    def search(self, sid, query, *, viewer='student', now=None):
        now = int(time.time() if now is None else now)
        namespace = hashlib.sha256((str(self.root.resolve())+'|'+safe_sid(sid)+'|'+viewer+'|'+self.model_signature).encode()).hexdigest()[:28]
        state_path = self.root/safe_sid(sid)/'elm'/f'hybrid_{viewer}.json'
        with io_utils.lock_for(state_path):
            chunks = self._chunks(sid, viewer, now)
            info = {'mode': 'dense_bm25_rrf', 'dense_status': 'not_attempted',
                'embedding_model': getattr(self.embedder, 'model', ''), 'collection': 'kt_elm_'+namespace,
                'eligible_chunks': len(chunks), 'max_chunks': self.max_chunks, 'max_chars': self.max_chars,
                'parent_max_chars': self.parent_max_chars}
            if not chunks or not query.strip():
                return [], info
            keywords = query_keywords(query)
            sparse = sparse_rank(_ZH_FILLERS.sub(" ", query), chunks, self.candidate_k)
            exact = keyword_rank(keywords, chunks, self.candidate_k)
            current = {c['id']: c for c in chunks}
            fingerprint = hashlib.sha256(('|'.join(current)+'|'+self.model_signature).encode()).hexdigest()
            dense = []
            try:
                store = self.store_factory(info['collection'])
                state = io_utils.read_json(state_path, {})
                if state.get('fingerprint') != fingerprint:
                    vectors = self.embedder.embed([c['text'] for c in chunks])
                    if len(vectors) != len(chunks) or not vectors or not vectors[0]:
                        raise ValueError('Embedding result count/dimensions invalid')
                    dim = len(vectors[0])
                    if any(len(v) != dim or any(not math.isfinite(x) for x in v) or not any(v) for v in vectors):
                        raise ValueError('Non-finite, zero or inconsistent embeddings')
                    store.replace(chunks, {c['id']: v for c, v in zip(chunks, vectors)})
                    io_utils.write_json_atomic(state_path, {'fingerprint': fingerprint, 'collection': info['collection']})
                # Keep the original question as an independent dense recall route.
                # Keyword extraction only changes the lexical routes.
                query_vector = self.embedder.embed_one(query)
                hits = store.search(query_vector, self.candidate_k)
                # A stale or compromised payload can never substitute ledger content.
                dense = [{**current[h['id']], '_score': h['_score']} for h in hits
                         if h.get('id') in current and h['_score'] >= self.min_dense_score]
                info['dense_status'] = 'ok'
            except Exception as exc:
                # Expose degradation, never claim vector search ran successfully.
                info['dense_status'] = 'failed_sparse_only'
                info['dense_error_type'] = type(exc).__name__
                info['mode'] = 'bm25_rrf_degraded'
            fused = fuse(dense, sparse, keywords=exact)
            ranked = fused
            info.update(dense_query=query, query_keywords=keywords, rerank_status="not_configured",
                        rerank_model=getattr(self.reranker, "model", None),
                        candidate_lists={name: [row["id"] for row in rows]
                                         for name, rows in (("dense", dense), ("bm25", sparse),
                                                            ("keyword", exact), ("fused", fused))})
            if self.reranker is not None and fused:
                pool = rerank_pool(fused, self.rerank_pool_limit)
                info["rerank_input_ids"] = [row["id"] for row in pool]
                try:
                    passages = [f"Speaker: {row['role']}\n{row['text']}" for row in pool]
                    scores = self.reranker.score(query, passages)
                    ranked = sorted(
                        ({**row, "rerank_score": score} for row, score in zip(pool, scores, strict=True)),
                        key=lambda row: (-row["rerank_score"], -row["rrf_score"], row["id"]),
                    )
                    ranked = [{**row, "rerank_rank": i, "selection_score": 1 / (60 + i)}
                              for i, row in enumerate(ranked, 1)]
                    info.update(rerank_status="ok", rerank_scores=[
                        {"id": row["id"], "score": row["rerank_score"]} for row in ranked])
                except Exception as exc:
                    info.update(rerank_status="failed_rrf_fallback", rerank_error_type=type(exc).__name__)
                    if hasattr(exc, "code"):
                        info["rerank_http_status"] = exc.code
            # Query-conditioned temporal prior. It is applied only to the
            # offline/reranker-free ordering so a learned reranker remains the
            # final authority when configured. The bonus is small relative to
            # fused ranks, acting as a preference among relevant candidates.
            if self.reranker is None and ranked:
                policy = recency_policy(query)
                if policy:
                    stamps = [int(c.get('ts') or 0) for c in chunks]
                    lo, hi = min(stamps), max(stamps)
                    span = max(1, hi - lo)
                    adjusted = []
                    for row in ranked:
                        progress = (int(row.get('ts') or lo) - lo) / span
                        pref = (1.0 - progress) if policy == 'early' else progress
                        score = float(row.get('rrf_score', 0.0)) + 0.006 * pref
                        adjusted.append({**row, 'recency_policy': policy,
                                         'recency_preference': round(pref, 4),
                                         'selection_score': round(score, 6),
                                         'rrf_score': round(score, 6)})
                    ranked = sorted(adjusted, key=lambda row: (-row['selection_score'], row['id']))
                    info['recency_policy'] = policy
            ranked = add_outcome_neighbors(ranked, chunks)
            selected, used, events = [], 0, set()
            for row in ranked:
                if row['event_id'] in events:
                    continue
                if len(selected) >= self.max_chunks or used+len(row['text']) > self.max_chars:
                    continue
                selected.append(row)
                events.add(row['event_id'])
                used += len(row['text'])
            parents = parent_texts([chunk for chunk in chunks if chunk["event_id"] in events])
            for index, row in enumerate(selected):
                expanded = expand_parent(row, parents[row["event_id"]], self.max_chars - used + len(row["text"]),
                                         cap=self.parent_max_chars)
                used += len(expanded["text"]) - len(row["text"])
                selected[index] = expanded
            info.update(dense_candidates=len(dense), sparse_candidates=len(sparse), selected_chunks=len(selected), selected_chars=used)
            info.update(keyword_candidates=len(exact), parent_expanded_count=sum(bool(row.get("parent_expanded")) for row in selected))
            return selected, info


def configured_retriever(root):
    if os.environ.get('ELM_HYBRID_ENABLED', '1') == '0':
        return None
    from kt.core.config import ConfigStore
    from kt.core.embedder import Embedder
    from kt.core.reranker import Reranker
    config = ConfigStore()
    if not config.emb_ready():
        return None
    # Model/endpoint-scoped cache avoids cross-model vector reuse. Isolated roots stay isolated.
    signature = hashlib.sha256((config.data.emb_base_url+'|'+config.data.emb_model).encode()).hexdigest()[:16]
    embedder = Embedder(config.data.emb_base_url, config.data.emb_model, config.data.emb_api_key,
                        Path(root)/'_embedding_cache'/f'{signature}.json')
    cfg = config.data
    reranker = Reranker(cfg.rerank_url, cfg.rerank_model, cfg.rerank_api_key) if cfg.rerank_url else None
    # Optional experiment overrides; unset keeps the production defaults unchanged.
    def _env_int(name, default):
        raw = os.environ.get(name, '').strip()
        return int(raw) if raw else default

    parent_cap = _env_int('ELM_PARENT_MAX_CHARS', 0)
    store_factory = QdrantStore
    if os.environ.get('ELM_VECTOR_STORE', '').lower() == 'memory':
        from kt.knowledge.vector_store import InMemoryVectorStore
        store_factory = InMemoryVectorStore
    return HybridMemoryRetriever(
        root, embedder, store_factory=store_factory, reranker=reranker,
        max_chunks=_env_int('ELM_MAX_CHUNKS', 12),
        max_chars=_env_int('ELM_MAX_CHARS', 6000),
        parent_max_chars=parent_cap or None,
        rerank_pool_limit=_env_int('ELM_RERANK_POOL', 40),
    )
