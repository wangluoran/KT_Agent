"""Real MySQL/Qdrant integration check using isolated, disposable namespaces."""
import json
from pathlib import Path
import sys
import uuid

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from kt.storage import MySQLDocuments,StatePath,DATA_ROOT,settings
from kt.knowledge.vector_store import QdrantStore


def main():
    cfg=settings();store=MySQLDocuments(cfg['mysql'])
    ident=uuid.uuid4().hex
    prefix='storage-integration/'+ident+'/'
    collection=QdrantStore('kt_test_'+ident,url=cfg['qdrant']['url'])
    try:
        store.put(prefix+'alice.json',{'owner':'alice','text':'中文与公式 F=ma'})
        store.put(prefix+'bob.json',{'owner':'bob','text':'独立数据'})
        assert store.get(prefix+'alice.json')[0]['owner']=='alice'
        assert store.get(prefix+'bob.json')[0]['owner']=='bob'
        store.append(prefix+'events.jsonl',{'seq':1})
        store.append(prefix+'events.jsonl',{'seq':2})
        assert store.get(prefix+'events.jsonl')[0]==[{'seq':1},{'seq':2}]
        chunks=[{'id':'a','text':'光的折射'},{'id':'b','text':'欧姆定律'}]
        collection.replace(chunks,{'a':[1.,0.,0.],'b':[0.,1.,0.]})
        assert collection.search([1.,0.,0.],1)[0]['id']=='a'
        collection.replace([chunks[1]],{'b':[0.,1.,0.]})
        assert set(collection.vectors())=={'b'}
        if cfg.get('backend')=='mysql':
            path=StatePath(DATA_ROOT/(prefix+'path.json'))
            path.write_text(json.dumps({'user':'alice'}),'utf-8')
            assert json.loads(path.read_text())=={'user':'alice'}
            assert path.exists() and not Path(str(path)).exists()
            assert path in list(path.parent.glob('*.json'))
            path.unlink();assert not path.exists()
        print('MYSQL_AND_QDRANT_INTEGRATION_OK',flush=True)
    finally:
        collection.delete()
        with store.connect() as conn,conn.cursor() as cur:
            cur.execute('DELETE FROM app_documents WHERE path LIKE %s',(prefix+'%',))


if __name__=='__main__':main()
