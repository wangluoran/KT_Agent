"""Exercise actual course endpoint bodies without loading production AI models."""
import ast
import json
from pathlib import Path
from types import SimpleNamespace
from typing import Literal

import fastapi
import pytest
from fastapi.testclient import TestClient
from pydantic import BaseModel, Field

from kt.curriculum import CurriculumService
from kt.lesson_gen import slug_for


@pytest.fixture
def isolated_api(tmp_path,monkeypatch):
    import kt.curriculum as module
    import kt.lesson_access as access
    monkeypatch.setattr(module,'GENERATED_DIR',tmp_path/'generated')
    monkeypatch.setattr(module,'LESSONS_PATH',tmp_path/'builtin.json')
    monkeypatch.setattr(access,'DATA',tmp_path)
    (tmp_path/'generated').mkdir()
    service=CurriculumService()
    alice={'username':'alice','role':'student'}
    bob={'username':'bob','role':'student'}
    teacher={'username':'teacher','role':'teacher'}
    records={}
    def save(owner,concept='光的折射'):
        lid=slug_for('光学',concept,1,owner=owner)
        lesson={'id':lid,'owner':owner,'title':concept,'concept':concept,'module':'光学',
                'level':1,'pages':[{'blocks':[{'type':'paragraph','text':'内容'}]}]}
        data={'owner':owner,'lesson':lesson,'revision':1}
        (tmp_path/'generated'/f'{lid}.json').write_text(json.dumps(data),encoding='utf-8')
        return lid
    first,second=save('alice'),save('bob')
    shared=save('teacher')
    records['a-task']={'id':'a-task','actor':'alice','lesson_id':first}
    classroom=SimpleNamespace(state={'tasks':{} })
    auth=SimpleNamespace(classes=[{'id':'c','teacher':'teacher','students':['bob']}])
    app=fastapi.FastAPI()
    users={u['username']:u for u in (alice,bob,teacher)}
    def user(token):
        if token not in users:raise fastapi.HTTPException(401)
        return users[token]
    runtime=SimpleNamespace(get=lambda tid:records.get(tid),latest=lambda n:list(records.values()),
                            accept=lambda tid:pytest.fail('Cross-account mutation'))
    namespace={'app':app,'fastapi':fastapi,'curriculum':service,'classroom':classroom,'auth':auth,
               'runtime':runtime,'_user':user,'_student_of':lambda u:u['username'],
               'BaseModel':BaseModel,'Field':Field,'Literal':Literal}
    wanted={'_lesson_access','_owned_runtime_task','curriculum_lesson','curriculum_by_concept',
            'curriculum_managed','curriculum_delete','runtime_task','runtime_tasks','runtime_accept',
            'lesson_progress','lesson_progress_save','lesson_answer','curriculum_redo',
            'curriculum_redo_block','runtime_redo'}
    source=Path('kt/web/server.py').read_text('utf-8')
    tree=ast.parse(source)
    models={'RedoBlockReq','LessonProgressReq','LessonAnswerReq'}
    definitions=[node for node in tree.body if isinstance(node,ast.ClassDef) and node.name in models]
    definitions += [node for node in tree.body if isinstance(node,ast.FunctionDef) and node.name in wanted]
    exec(compile(ast.Module(body=definitions,type_ignores=[]),'course-endpoints','exec'),namespace)
    return TestClient(app),service,first,second,shared,classroom,tmp_path


def test_same_topic_has_private_ids_lists_and_cache(isolated_api):
    client,service,alice_id,bob_id,*_=isolated_api
    assert alice_id!=bob_id
    for user,lid,other in [('alice',alice_id,bob_id),('bob',bob_id,alice_id)]:
        headers={'X-Token':user}
        listed=client.get('/api/curriculum/managed',headers=headers).json()['lessons']
        assert [row['id'] for row in listed]==[lid]
        assert client.get('/api/curriculum/lessons/'+lid,headers=headers).status_code==200
        assert client.get('/api/curriculum/lessons/'+other,headers=headers).status_code==404
        cached=client.get('/api/curriculum/by-concept',params={'concept':'光的折射','module':'光学','level':1},headers=headers)
        assert cached.json()['lesson']['id']==lid
        assert client.delete('/api/curriculum/lessons/'+other,headers=headers).status_code==404
        assert client.get('/api/learning/lesson/'+other+'/progress',headers=headers).status_code==404
        assert client.post('/api/learning/lesson/'+other+'/progress',headers=headers,json={'page_index':1}).status_code==404
        assert client.post('/api/learning/lesson/'+other+'/answer',headers=headers,json={'question_id':'q1','answer':'A'}).status_code==404
        assert client.post('/api/curriculum/lessons/'+other+'/redo',headers=headers).status_code==404
        assert client.post('/api/curriculum/lessons/'+other+'/redo-block',headers=headers,
                           json={'page_index':0,'block_index':0}).status_code==404


def test_generation_task_details_and_accept_are_owner_only(isolated_api):
    client,*_=isolated_api
    assert client.get('/api/runtime/tasks/a-task',headers={'X-Token':'alice'}).status_code==200
    for user in ('bob','teacher'):
        headers={'X-Token':user}
        assert client.get('/api/runtime/tasks',headers=headers).json()['tasks']==[]
        assert client.get('/api/runtime/tasks/a-task',headers=headers).status_code==404
        assert client.post('/api/runtime/tasks/a-task/accept',headers=headers).status_code==404
        assert client.post('/api/runtime/tasks/a-task/redo',headers=headers,
                           json={'page_index':0,'block_index':0}).status_code==404


def test_teacher_task_grants_read_only_access_to_current_assignees(isolated_api):
    client,_,alice_id,_,shared,classroom,_=isolated_api
    headers={'X-Token':'bob'}
    assert client.get('/api/curriculum/lessons/'+shared,headers=headers).status_code==404
    classroom.state['tasks']['t']={'class_id':'c','lesson_id':shared,'assignees':['bob']}
    assert client.get('/api/curriculum/lessons/'+shared,headers=headers).status_code==200
    assert client.delete('/api/curriculum/lessons/'+shared,headers=headers).status_code==404
    classroom.state['tasks']['t']['lesson_id']=alice_id
    assert client.get('/api/curriculum/lessons/'+alice_id,headers=headers).status_code==404


def test_unattributed_legacy_lesson_is_not_globally_visible(isolated_api):
    client,_,_,_,_,_,root=isolated_api
    lid=slug_for('光学','旧课程',1)
    (root/'generated'/f'{lid}.json').write_text(json.dumps({'lesson':{'id':lid,'pages':[]}}))
    for user in ('alice','bob'):
        headers={'X-Token':user}
        assert client.get('/api/curriculum/lessons/'+lid,headers=headers).status_code==404
        assert lid not in [row['id'] for row in client.get('/api/curriculum/managed',headers=headers).json()['lessons']]
