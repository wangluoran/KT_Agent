"""LongMemEval retrieval comparison with the five requested memory arms.

Retrieval-only by default. The five arms share the same question and cutoff:
ELM+recent5, recent5, summary+recent5, BM25+recent5, and no_memory.
This script reports support-session recall; it does not claim end-to-end QA.
"""
from __future__ import annotations
import argparse, hashlib, json, math, re, sys, shutil
from collections import Counter
from datetime import datetime
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from scripts.elm_public_memory_eval import _read_rows,_sessions,_targets,_parse_date,_bm25
from kt.elm.service import ELMService
from kt.elm.hybrid import configured_retriever
from kt.knowledge.vector_store import QdrantStore

ALL_ARMS=('elm_recent5','recent5','summary_recent5','bm25_recent5','no_memory')

def tokens(text): return [x.lower() for x in re.findall(r'[\u4e00-\u9fff]|[A-Za-z0-9_]+',str(text or ''))]

def extractive_summary(docs, max_sentences=5):
    """Query-independent compact history summary with source-session provenance."""
    candidates=[]
    term_counts=Counter(t for d in docs for t in tokens(d['text']) if len(t)>1)
    for doc in docs:
        parts=[x.strip() for x in re.split(r'(?<=[.!?。！？])\s*|\n+',doc['text']) if len(x.strip())>=24]
        for pos,part in enumerate(parts):
            ts=[t for t in tokens(part) if len(t)>1]
            if not ts: continue
            # Generic salience: informative terms, with a mild preference for concrete longer sentences.
            score=sum(math.log1p(term_counts[t]) for t in set(ts))/math.sqrt(len(ts))
            candidates.append((score,doc['id'],pos,part))
    chosen=sorted(candidates,key=lambda x:(-x[0],x[1],x[2]))[:max_sentences]
    chosen.sort(key=lambda x:(x[1],x[2]))
    return [{'id':sid,'text':text,'_summary':True} for _,sid,_,text in chosen]

def _retrieval_complete(row):
    retrieval = row.get('elm_retrieval') or {}
    return (row.get('elm_error') is None
            and retrieval.get('dense_status') == 'ok'
            and retrieval.get('rerank_status') in ('ok', 'not_configured'))

def _accumulate(stats, row):
    targets = set(map(str, row.get('targets') or []))
    for arm, values in stats.items():
        arm_row = (row.get('arms') or {}).get(arm) or {}
        ids = list(map(str, arm_row.get('retrieved_source_ids') or arm_row.get('retrieved_ids') or []))
        values['questions'] += 1
        values['answerable'] += bool(targets)
        if targets:
            for k in (1, 3, 5):
                values[f'recall@{k}'].append(len(set(ids[:k]) & targets) / len(targets))
            values['retrieved_gold@5'].append(len(set(ids[:5]) & targets))

def _recent_messages(docs, count=5):
    messages=[]
    for doc in docs:
        turns=doc.get('messages') or [doc.get('text','')]
        for index,text in enumerate(turns):
            text=str(text or '').strip()
            if text:
                messages.append({'id':f"{doc['id']}::message_{index+1}",
                    'parent_id':doc['id'],'text':text,'date':doc.get('date',''),
                    'role':'message'})
    return messages[-count:]

def run(path:Path,out:Path,limit=None,top_k=5,arms=None,offset=0,batch_size=10,resume=False):
    arms=tuple(arms or ALL_ARMS)
    rows=_read_rows(path)
    rows=rows[offset:offset+limit if limit is not None else None]
    stats={a:{'questions':0,'answerable':0,'recall@1':[],'recall@3':[],'recall@5':[],'retrieved_gold@5':[]} for a in arms}
    details=[]
    out.mkdir(parents=True, exist_ok=True)
    progress_path=out/'progress.jsonl'
    prior={}
    if resume and progress_path.exists():
        for line in progress_path.read_text('utf8').splitlines():
            try:
                item=json.loads(line)
                prior[str(item.get('question_id'))]=item
            except (json.JSONDecodeError, TypeError):
                continue
    selected_ids={str(row.get('question_id', offset+i)) for i,row in enumerate(rows)}
    completed={qid:item for qid,item in prior.items()
               if qid in selected_ids and _retrieval_complete(item)}
    if completed:
        for row in rows:
            item=completed.get(str(row.get('question_id')))
            if item:
                details.append(item)
                _accumulate(stats,item)
    processed_now=0
    total=len(rows)
    for idx,row in enumerate(rows):
        qid=str(row.get('question_id',offset+idx))
        if qid in completed:
            continue
        docs=_sessions(row); q=str(row.get('question') or row.get('query') or '').strip(); targets=_targets(row)
        qdate=_parse_date(row.get('question_date',''))
        if qdate: docs=[d for d in docs if not d['date'] or (_parse_date(d['date']) and _parse_date(d['date'])<=qdate)]
        docs.sort(key=lambda d:_parse_date(d['date']) or datetime.min)
        targets &= {d['id'] for d in docs}
        if not docs or not q: continue
        # Recent context means the latest five dialogue turns, not five whole sessions.
        recent=_recent_messages(docs,5)
        lexical=_bm25(q,docs)
        summary=extractive_summary(docs[:-5],max_sentences=top_k)
        # Use the actual production ELM write/consolidate/bundle path. Each
        # benchmark question gets an isolated learner root.
        elm_rank=[]; row_detail_error=None; retrieval_info={'dense_status':'not_started'}; collection_name=None
        try:
            root=out/'isolated_memory'/str(row.get('question_id',idx))
            retriever=configured_retriever(root)
            if retriever is None: raise RuntimeError('configured ELM hybrid retriever is unavailable')
            svc=ELMService(root=root,enabled=True,hybrid_retriever=retriever)
            sid='longmemeval_'+str(row.get('question_id',idx)); source={}
            for n,d in enumerate(docs):
                ev=svc.write(sid,'tutor_turn',{'role':'record','text':d['text']},session=d['id'],ts=n+1,source={'message_id':d['id']})
                source[ev['id']]=d['id']
            bundle=svc.bundle(sid,{'query':q},consumer='tutor',viewer='student',now=len(docs)+1)
            retrieval_info=bundle.get('retrieval',{})
            collection_name=retrieval_info.get('collection')
            elm_rank=[next((d for d in docs if d['id']==source.get(e.get('event_id'))),None) for e in bundle.get('retrieved_evidence',[])]
            elm_rank=[d for d in elm_rank if d]
        except Exception as exc:
            row_detail_error=type(exc).__name__+': '+str(exc)
        finally:
            if collection_name:
                try: QdrantStore(collection_name).delete()
                except Exception as exc:
                    row_detail_error=(row_detail_error+'; ' if row_detail_error else '')+'collection_cleanup: '+type(exc).__name__+': '+str(exc)
        ranks={
          'elm_recent5': elm_rank+recent,
          'recent5': recent,
          'summary_recent5': summary+recent,
          'bm25_recent5': lexical[:top_k]+recent,
          'no_memory': [],
        }
        row_detail={'question_id':row.get('question_id',idx),'question_type':row.get('question_type'),
          'question':q,'answerable':bool(targets),'targets':sorted(targets),'arms':{},'elm_error':row_detail_error,
          'elm_retrieval':retrieval_info,'history_sessions':len(docs),'history_chars':sum(len(d['text']) for d in docs),
          'summary_type':'query_independent_extractive_top_sentences','summary_snippets':summary}
        for arm in arms:
            ranked=ranks[arm]
            unique=[]; seen=set()
            for d in ranked:
                if d['id'] not in seen: unique.append(d);seen.add(d['id'])
            source_ids=[str(x.get('parent_id') or x['id']) for x in unique]
            for k in (1,3,5):
                if targets: stats[arm][f'recall@{k}'].append(len(set(source_ids[:k])&targets)/len(targets))
            if targets:
                stats[arm]['retrieved_gold@5'].append(len(set(source_ids[:5])&targets))
            stats[arm]['questions']+=1; stats[arm]['answerable']+=bool(targets)
            row_detail['arms'][arm]={'retrieved_ids':[x['id'] for x in unique[:top_k]],
              'retrieved_source_ids':source_ids[:top_k],
              'gold_in_top5':sorted(set(source_ids[:5])&targets),
              'answer_exact_in_context':bool(row.get('answer') and any(str(row.get('answer')).casefold() in str(x.get('text','')).casefold() for x in unique[:top_k]))}
        details.append(row_detail)
        with progress_path.open('a', encoding='utf-8') as progress:
            progress.write(json.dumps(row_detail, ensure_ascii=False) + '\n')
        print(f"[{idx+1}/{len(rows)}] {row_detail['question_id']} sessions={len(docs)} "
              f"dense={retrieval_info.get('dense_status')} "
              f"rerank={retrieval_info.get('rerank_model')}:{retrieval_info.get('rerank_status')} "
              f"error={row_detail_error or retrieval_info.get('dense_error_type') or retrieval_info.get('rerank_error_type') or 'none'}",
              flush=True)
        processed_now+=1
        if _retrieval_complete(row_detail):
            # Completed rows are already captured in progress.jsonl; their exact
            # vectors live in the per-question Qdrant collection and local cache.
            # The collection is deleted above; remove the redundant JSON cache too.
            cache_dir=out/'isolated_memory'/qid/'_embedding_cache'
            shutil.rmtree(cache_dir,ignore_errors=True)
        if batch_size > 0 and (processed_now % batch_size == 0 or idx == total-1):
            checkpoint={'source_sha256':hashlib.sha256(path.read_bytes()).hexdigest(),
                'offset':offset,'selected_rows':total,'batch_size':batch_size,
                'processed_in_run':processed_now,'completed_selected':len(details),
                'last_question_id':row_detail['question_id'],
                'completed_at':__import__('datetime').datetime.now().isoformat(timespec='seconds')}
            (out/'checkpoint.json').write_text(json.dumps(checkpoint,ensure_ascii=False,indent=2),'utf8')
            print(f"[CHECKPOINT] completed {len(details)}/{total} selected questions",flush=True)
    result={'benchmark':'LongMemEval','protocol':'batched_retrieval_only_smoke_recent5_messages','source_sha256':hashlib.sha256(path.read_bytes()).hexdigest(),'rows':len(details),'arms':stats,'details':details,
      'note':'Retrieval-only smoke test. Recent context is the last five dialogue messages; relevance is scored by their parent session IDs. ELM uses production ELMService with dense/BM25/keyword fusion and configured reranker. summary_recent5 is a query-independent extractive top-sentence summary, not the separate rolling-summary evaluation.'}
    for arm,v in stats.items():
        for k in ('recall@1','recall@3','recall@5'):
            v[k]=round(sum(v[k])/max(1,len(v[k])),4)
    out.mkdir(parents=True,exist_ok=True); (out/'result.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),'utf8')
    (out/'result.md').write_text('# LongMemEval 五策略检索评测\n\n'+json.dumps({a:{k:v for k,v in s.items() if k!='retrieved_gold@5'} for a,s in stats.items()},ensure_ascii=False,indent=2),'utf8')
    return result

if __name__=='__main__':
    ap=argparse.ArgumentParser(); ap.add_argument('--data',type=Path,required=True); ap.add_argument('--out',type=Path,required=True); ap.add_argument('--limit',type=int); ap.add_argument('--offset',type=int,default=0); ap.add_argument('--batch-size',type=int,default=10,help='checkpoint every N newly completed questions'); ap.add_argument('--resume',action='store_true'); ap.add_argument('--top-k',type=int,default=5); ap.add_argument('--arms',nargs='+',choices=ALL_ARMS,default=list(ALL_ARMS)); args=ap.parse_args(); print(json.dumps(run(args.data,args.out,args.limit,args.top_k,args.arms,args.offset,args.batch_size,args.resume),ensure_ascii=False,indent=2))
