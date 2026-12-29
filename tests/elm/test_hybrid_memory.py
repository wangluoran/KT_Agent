import time

from kt.elm.hybrid import HybridMemoryRetriever, add_outcome_neighbors, fuse, sparse_rank
from kt.elm.service import ELMService


class SemanticEmbedder:
    model = 'deterministic-semantic-fixture-not-a-real-model'
    base_url = 'test://local'
    def embed_one(self, text):
        return [1., 0.] if any(w in text for w in ('垂直', '法线', 'normal')) else [0., 1.]
    def embed(self, texts):
        return [self.embed_one(t) for t in texts]


class Store:
    rows = {}
    def __init__(self, collection):
        self.collection = collection
    def replace(self, chunks, vectors):
        self.rows[self.collection] = (chunks, vectors)
    def search(self, vector, limit):
        chunks, vectors = self.rows[self.collection]
        return sorted([{**c, '_score': sum(a*b for a,b in zip(vector, vectors[c['id']]))}
                       for c in chunks], key=lambda c: -c['_score'])[:limit]


def test_dense_can_recall_without_query_word_overlap_and_scope_isolated(tmp_path):
    Store.rows = {}
    r = HybridMemoryRetriever(tmp_path, SemanticEmbedder(), store_factory=Store)
    svc = ELMService(root=tmp_path, enabled=True, hybrid_retriever=r)
    now = int(time.time())
    target = svc.write('s1', 'tutor_turn', {'role':'student', 'text':'这条辅助线需要垂直界面。'}, session='a', ts=now-5)
    svc.write('s1', 'tutor_turn', {'role':'teacher','text':'声音需要介质'}, session='b', ts=now-4)
    svc.write('s2', 'tutor_turn', {'role':'student','text':'法线相关的另一名学生的隐私'}, ts=now-3)
    svc.write('s1', 'tutor_turn', {'text':'法线未来记录'}, ts=now+10)
    hits, info = r.search('s1', 'normal', now=now)
    assert info['dense_status'] == 'ok'
    assert [h['event_id'] for h in hits] == [target['id']]
    teacher, _ = r.search('s1', 'normal', viewer='teacher', now=now)
    assert not teacher


def test_retracted_evidence_and_stale_payload_never_return(tmp_path):
    Store.rows = {}
    r = HybridMemoryRetriever(tmp_path, SemanticEmbedder(), store_factory=Store)
    svc = ELMService(root=tmp_path, enabled=True, hybrid_retriever=r)
    now = int(time.time())
    event = svc.write('s', 'tutor_turn', {'role':'student','text':'法线要垂直界面'}, ts=now-3)
    assert r.search('s','法线',now=now)[0]
    svc.write('s', 'evidence_retract', {'event_id':event['id'],'reason':'question_corrected'}, ts=now-1)
    assert not r.search('s','法线',now=now)[0]


def test_vector_outage_is_visible_and_fallback_is_bounded(tmp_path):
    class Broken(Store):
        def replace(self, chunks, vectors):
            raise ConnectionError('fixture outage')
    r = HybridMemoryRetriever(tmp_path, SemanticEmbedder(), store_factory=Broken, max_chunks=2, max_chars=700)
    svc = ELMService(root=tmp_path, enabled=True, hybrid_retriever=r)
    now = int(time.time())
    for i in range(5):
        svc.write('s', 'tutor_turn', {'role':'teacher', 'text':('法线需要垂直界面。'+str(i))*80}, session=str(i), ts=now-10+i)
    bundle = svc.bundle('s', {'query':'法线垂直'}, now=now)
    assert bundle['retrieval']['dense_status'] == 'failed_sparse_only'
    hits = bundle['retrieved_evidence']
    assert 0 < len(hits) <= 2 and sum(len(h['text']) for h in hits) <= 700
    assert not sparse_rank('不存在的英文term', [{'id':'x','text':'法线'}])


def test_rrf_rewards_agreement_not_incomparable_raw_scores():
    rows = fuse([{'id':'a','_score':0.9},{'id':'b','_score':0.8}],
                [{'id':'b','_score':1000.},{'id':'c','_score':900.}])
    assert rows[0]['id'] == 'b'
    assert rows[0]['dense_rank'] == 2 and rows[0]['sparse_rank'] == 1


def test_rerank_recovers_bounded_parent_without_expanding_the_session(tmp_path):
    class Reranker:
        model = "test-reranker"

        def score(self, query, documents):
            assert query == "normal"
            return [float("selected evidence" in text) for text in documents]

    now = int(time.time())
    retriever = HybridMemoryRetriever(tmp_path, SemanticEmbedder(), store_factory=Store,
                                     reranker=Reranker(), max_chunks=1, max_chars=720)
    service = ELMService(root=tmp_path, enabled=True, hybrid_retriever=retriever)
    service.write("s", "tutor_turn", {"text": "normal distractor"}, session="a", ts=now-3)
    parent = "normal selected evidence " + "a" * 148 + " normal " + "b" * 540
    target = service.write("s", "tutor_turn", {"role": "student", "text": parent},
                           session="a", ts=now-2)
    hits, info = retriever.search("s", "normal", now=now)

    assert info["rerank_status"] == "ok"
    assert info["keyword_candidates"] > 0
    assert len(hits) == 1 and hits[0]["event_id"] == target["id"]
    hit = hits[0]
    assert hit["rerank_rank"] == 1 and hit["parent_expanded"]
    assert hit["text"] == parent[hit["char_start"]:hit["char_end"]]
    assert hit["char_start"] <= hit["child_char_start"] < hit["child_char_end"] <= hit["char_end"]
    assert 420 < len(hit["text"]) <= 720


def test_retrieval_keeps_adjacent_failed_outcome_with_a_recalled_method(tmp_path):
    Store.rows = {}
    class MethodEmbedder(SemanticEmbedder):
        def embed_one(self, text):
            return [1., 0.] if ('method_query' in text or '把入射光线延长' in text) else [0., 1.]

    now = int(time.time())
    svc = ELMService(root=tmp_path, enabled=True)
    method = svc.write('s', 'tutor_turn', {'role':'teacher',
        'text':'把入射光线延长，再比较折射方向。'}, session='refraction', ts=now-3)
    outcome = svc.write('s', 'tutor_turn', {'role':'student',
        'text':'我照这个做更乱了，还是靠感觉。'}, session='refraction', ts=now-2)
    svc.write('s', 'tutor_turn', {'role':'teacher',
        'text':'声音由振动产生。'}, session='neutral', ts=now-1)
    r = HybridMemoryRetriever(tmp_path, MethodEmbedder(), store_factory=Store)
    hits, _ = r.search('s', 'method_query', now=now)
    by_event = {hit['event_id']: hit for hit in hits}
    assert method['id'] in by_event
    assert outcome['id'] in by_event
    assert by_event[outcome['id']]['context_link'] == 'adjacent_outcome_or_correction'


def test_outcome_neighbors_only_link_within_same_session():
    ranked = [{'id':'a','event_id':'method','session':'refraction','seq':1,
               'text':'试试这个方法。','rrf_score':0.03}]
    chunks = ranked + [
        {'id':'b','event_id':'result','session':'refraction','seq':2,
         'text':'我试了以后还是失败，越弄越乱。','rrf_score':0},
        {'id':'c','event_id':'other','session':'other-topic','seq':2,
         'text':'我试了以后成功了。','rrf_score':0},
    ]
    linked = add_outcome_neighbors(ranked, chunks)
    assert {x['id'] for x in linked} == {'a','b'}


def test_hybrid_bundle_does_not_expand_a_hit_to_its_whole_episode(tmp_path):
    Store.rows = {}
    now = int(time.time())
    retriever = HybridMemoryRetriever(tmp_path, SemanticEmbedder(), store_factory=Store)
    svc = ELMService(root=tmp_path, enabled=True, hybrid_retriever=retriever)
    svc.write('s', 'tutor_turn', {'role':'student', 'text':'声音由振动产生。'},
              session='physics', ts=now-5)
    target = svc.write('s', 'tutor_turn', {'role':'student', 'text':'法线要垂直于界面。'},
                       session='physics', ts=now-4)
    svc.consolidate('s', now=now-1)

    bundle = svc.bundle('s', {'query':'法线方向'}, now=now)

    assert any(row['event_id'] == target['id'] for row in bundle['retrieved_evidence'])
    assert bundle['episodes'] == []
    assert bundle['retrieval']['episode_expansion']['legacy_episode_candidates_dropped'] >= 1
    assert bundle['learning_state']['status'] == 'insufficient_structured_evidence'
    from kt.elm.retrieve import render_bundle
    rendered = render_bundle(bundle)
    assert '法线要垂直于界面' in rendered
    assert '声音由振动产生' not in rendered


def test_learning_state_exposes_only_scored_state_with_provenance(tmp_path):
    now = int(time.time())
    svc = ELMService(root=tmp_path, enabled=True)
    event = svc.write('s', 'answer', {'concepts':['光的折射'], 'correct':False,
        'item':'refraction-1', 'item_version':'v1', 'assessment_source':'teacher',
        'item_reviewed':True}, session='lesson-1', ts=now-2)
    bundle = svc.bundle('s', {'concepts':['光的折射'], 'query':'折射方向'}, now=now)
    assert bundle['learning_state']['status'] == 'evidence_backed_estimate'
    assert bundle['learning_state']['beliefs'][0]['subject'] == '光的折射'
    assert event['id'] in bundle['learning_state']['beliefs'][0]['provenance']


def test_subskill_states_are_separate_and_query_selects_only_the_requested_skill(tmp_path):
    now = int(time.time())
    svc = ELMService(root=tmp_path, enabled=True)
    first = svc.write('s', 'answer', {'concepts':['光的折射'], 'subskills':['量折射角'],
        'correct':True, 'item':'angle-1', 'item_version':'v1', 'assessment_source':'teacher',
        'item_reviewed':True}, session='a', ts=now-3)
    svc.write('s', 'answer', {'concepts':['光的折射'], 'subskills':['判断偏折方向'],
        'correct':False, 'item':'direction-1', 'item_version':'v1', 'assessment_source':'teacher',
        'item_reviewed':True}, session='b', ts=now-2)

    bundle = svc.bundle('s', {'concepts':['光的折射'], 'subskills':['量折射角']}, now=now)

    assert {b['subject'] for b in bundle['beliefs']} == {'光的折射', '量折射角'}
    skill_state = next(b for b in bundle['learning_state']['beliefs'] if b['subject'] == '量折射角')
    assert first['id'] in skill_state['provenance']
    assert all(b['subject'] != '判断偏折方向' for b in bundle['learning_state']['beliefs'])


def test_legacy_episode_recall_returns_only_relevant_source_excerpts(tmp_path):
    now = int(time.time())
    svc = ELMService(root=tmp_path, enabled=True)
    unrelated = svc.write('s', 'tutor_turn', {'role':'student','text':'声音由振动产生。'},
        session='mixed-session', ts=now-8)
    target = svc.write('s', 'tutor_turn', {'role':'student','text':'折射角要和法线比较。'},
        session='mixed-session', ts=now-7)
    svc.write('s', 'tutor_turn', {'role':'teacher','text':'声音传播需要介质。'},
        session='mixed-session', ts=now-6)
    svc.consolidate('s', now=now-1)

    bundle = svc.bundle('s', {'query':'折射角 法线'}, now=now)

    episode = bundle['episodes'][0]
    assert target['id'] in episode['provenance']
    assert unrelated['id'] not in episode['provenance']
    assert episode['excerpt_count'] <= 2
    assert '折射角要和法线比较' in episode['text']
    assert '声音由振动产生' not in episode['text']
