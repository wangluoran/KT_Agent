"""Backup, import, verify, and only then switch to MySQL + Qdrant."""
import hashlib
import json
from pathlib import Path
import sys
import time
import math
import zipfile

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from kt.storage import CONFIG,DATA_ROOT,MySQLDocuments,state_key
from kt.knowledge.vector_store import QdrantStore


def equivalent(a,b):
    if type(a) is not type(b):return False
    if isinstance(a,float):return math.isclose(a,b,rel_tol=1e-15,abs_tol=1e-12)
    if isinstance(a,dict):return a.keys()==b.keys() and all(equivalent(a[k],b[k]) for k in a)
    if isinstance(a,list):return len(a)==len(b) and all(equivalent(x,y) for x,y in zip(a,b))
    return a==b


def main():
    cfg=json.loads(CONFIG.read_text('utf-8'))
    store=MySQLDocuments(cfg['mysql']);store.initialize()
    name='json-to-mysql-qdrant-v1'
    with store.connect() as conn,conn.cursor() as cur:
        cur.execute('SELECT report FROM storage_migrations WHERE name=%s',(name,))
        done=cur.fetchone()
    if done:
        print('Migration already completed; not re-importing stale file backups.');return
    if cfg.get('backend')=='mysql':raise RuntimeError('Stop the app and use file backend before initial migration')
    candidates=[];vectors=[]
    for path in DATA_ROOT.rglob('*'):
        if not path.is_file() or any(part in {'mysql','qdrant','storage-integration'} for part in path.relative_to(DATA_ROOT).parts):continue
        key=state_key(path)
        if not key:continue
        if path.name=='vectors.json' and path.parent.name=='kb':
            vectors.append(path);continue
        value=([json.loads(line) for line in path.read_text('utf-8-sig').splitlines() if line.strip()]
               if path.suffix=='.jsonl' else json.loads(path.read_text('utf-8-sig')))
        candidates.append((path,key,value))
    stamp=time.strftime('%Y%m%d-%H%M%S')
    backup=ROOT/'backups'/('before-mysql-'+stamp+'.zip');backup.parent.mkdir(exist_ok=True)
    with zipfile.ZipFile(backup,'w',zipfile.ZIP_DEFLATED) as archive:
        for path,_,_ in candidates:archive.write(path,path.relative_to(ROOT).as_posix())
        for path in vectors:archive.write(path,path.relative_to(ROOT).as_posix())
    with zipfile.ZipFile(backup) as archive:
        if archive.testzip():raise RuntimeError('Backup CRC verification failed')
    print('Backup verified; importing',len(candidates),'state documents.',flush=True)
    for index,(path,key,value) in enumerate(candidates):
        existing=store.get(key)
        if existing and not equivalent(existing[0],value):
            raise RuntimeError('MySQL already contains a different document: '+key)
        store.put(key,value)
        if store.get(key)[0]!=value:raise RuntimeError('Import verification failed: '+key)
        if index%50==0:print('Verified documents:',index+1,flush=True)
    indexed=0;point_count=0
    for path in vectors:
        values=json.loads(path.read_text('utf-8'))
        chunks=json.loads((path.parent/'index.json').read_text('utf-8'))
        if not values:continue
        relative=path.parent.relative_to(DATA_ROOT).as_posix()
        parts=relative.split('/')
        collection=('kt_global_kb' if relative=='content/kb' else 'kt_doc_'+__import__('uuid').UUID(parts[2]).hex
            if parts[:2]==['classroom','documents'] else 'kt_kb_'+hashlib.sha256(relative.encode()).hexdigest()[:24])
        q=QdrantStore(collection,url=cfg['qdrant']['url'])
        q.replace(chunks,values)
        restored=q.vectors()
        expected={c['id']:values[c['id']] for c in chunks if c['id'] in values}
        if set(restored)!=set(expected):raise RuntimeError('Qdrant point count mismatch: '+relative)
        for cid,vector in expected.items():
            norm=sum(float(x)**2 for x in vector)**.5 or 1.0
            if len(vector)!=len(restored[cid]) or any(abs(float(a)/norm-float(b))>1e-5 for a,b in zip(vector,restored[cid])):
                raise RuntimeError('Qdrant vector mismatch: '+relative)
        indexed+=1;point_count+=len(expected)
    report={'documents':len(candidates),'vector_collections':indexed,'vector_points':point_count,
            'backup':str(backup.relative_to(ROOT)),'verified':True}
    with store.connect() as conn,conn.cursor() as cur:
        cur.execute('INSERT INTO storage_migrations(name,report) VALUES(%s,%s)',(name,json.dumps(report)))
    cfg['backend']='mysql';cfg['qdrant']['enabled']=True
    temp=CONFIG.with_suffix('.tmp');temp.write_text(json.dumps(cfg,indent=2),'utf-8');temp.replace(CONFIG)
    (ROOT/'reports/storage-migration.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),'utf-8')
    print(json.dumps(report,ensure_ascii=True),flush=True)


if __name__=='__main__':main()
