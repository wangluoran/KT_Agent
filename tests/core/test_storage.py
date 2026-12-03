import io
import json
from pathlib import Path

import pytest

from kt import storage


@pytest.fixture
def fake_store(tmp_path,monkeypatch):
    records={}
    root=tmp_path/'data';root.mkdir()
    monkeypatch.setattr(storage,'DATA_ROOT',root)
    monkeypatch.setattr(storage,'settings',lambda:{'backend':'mysql'})
    class Fake:
        def get(self,key):return (records[key],1,123.) if key in records else None
        def put(self,key,value,only_missing=False):records[key]=value
        def keys(self,prefix=''):return [key for key in records if key.startswith(prefix)]
        def delete(self,key):records.pop(key,None)
        def append(self,key,value):records.setdefault(key,[]).append(value)
    monkeypatch.setattr(storage,'MySQLDocuments',Fake)
    return root,records


def test_mysql_document_is_primary_and_retained_json_is_not_resurrected(fake_store):
    root,records=fake_store
    physical=root/'users.json';physical.write_text('[{"username":"old"}]')
    p=storage.StatePath(physical)
    assert not p.exists()
    p.write_text('[{"username":"new"}]','utf-8')
    assert json.loads(p.read_text('utf-8'))==[{'username':'new'}]
    assert json.loads(physical.read_text())==[{'username':'old'}]
    assert list(storage.StatePath(root).glob('users.json'))==[p]
    p.unlink()
    assert not p.exists() and list(storage.StatePath(root).glob('users.json'))==[]


def test_state_streams_append_and_atomic_replace(fake_store):
    root,records=fake_store
    p=storage.StatePath(root/'students/alice/history.jsonl')
    with p.open('a',encoding='utf-8') as stream:stream.write('{"seq":1}\n')
    with p.open('a',encoding='utf-8') as stream:stream.write('{"seq":2}\n')
    assert [json.loads(line)['seq'] for line in p.read_text().splitlines()]==[1,2]
    target=storage.StatePath(root/'settings.json')
    temp=target.with_suffix('.tmp');temp.write_text('{"allow_register":false}')
    temp.replace(target)
    assert records['settings.json']=={'allow_register':False} and not temp.exists()


def test_path_namespaces_separate_accounts_and_exclude_assets(fake_store):
    root,_=fake_store
    alice=storage.StatePath(root/'students/alice/mastery.json')
    bob=storage.StatePath(root/'students/bob/mastery.json')
    alice.write_text('{"score":1}')
    assert not bob.exists()
    assert storage.state_key(root/'question_context.json') is None
    assert storage.state_key(root/'students/alice/photo.png') is None
    assert storage.state_key(root.parent/'outside.json') is None
    assert [p.name for p in storage.StatePath(root/'students').glob('*')]==['alice']
