from pathlib import Path

import pytest
from fastapi import HTTPException

from kt.classroom import Classroom
from kt.core.auth import Auth


def make_classroom(tmp_path):
    auth = Auth(tmp_path / "users.json", tmp_path / "classes.json",
                tmp_path / "sessions.json", tmp_path / "settings.json")
    auth.users_path.parent.mkdir(parents=True, exist_ok=True)
    assert auth.register("teacher1", "password1", "teacher")["ok"]
    assert auth.register("student1", "password1", "student")["ok"]
    assert auth.register("student2", "password1", "student")["ok"]
    assert auth.register("student3", "password1", "student")["ok"]
    c = auth.create_class("teacher1", "光学一班")["class"]
    auth.join_class("student1", c["id"])
    auth.join_class("student2", c["id"])
    service = Classroom(auth, tmp_path / "classroom")
    teacher = auth.get_user("teacher1")
    one = auth.get_user("student1")
    two = auth.get_user("student2")
    return auth, service, c, teacher, one, two, auth.get_user("student3")


def test_classroom_layout_validates_members_and_duplicate_seats(tmp_path):
    _, service, c, teacher, one, two, _ = make_classroom(tmp_path)
    saved = service.layout(teacher, c["id"],
                           {"rows": 2, "columns": 2, "seats": {"0": one["username"]}})
    assert saved["seats"] == {"0": "student1"}
    for seats in ({"0": "student1", "1": "student1"}, {"4": "student2"}, {"0": "outsider"}):
        with pytest.raises(HTTPException) as exc:
            service.layout(teacher, c["id"], {"rows": 2, "columns": 2, "seats": seats})
        assert exc.value.status_code == 422
    with pytest.raises(HTTPException) as exc:
        service.layout(one, c["id"], {"rows": 2, "columns": 2, "seats": {}})
    assert exc.value.status_code == 403


def test_shared_question_retrieval_respects_membership_publication_and_deletion(tmp_path,monkeypatch):
    from types import SimpleNamespace
    from kt.web.classroom_api import build_classroom_router
    from kt.knowledge.base import KnowledgeBase
    auth,old,c,teacher,one,two,outsider=make_classroom(tmp_path)
    monkeypatch.setattr('kt.web.classroom_api.configured_store',lambda did:None)
    _,service=build_classroom_router(auth,SimpleNamespace(kb=SimpleNamespace(embedder=None)),
        SimpleNamespace(),lambda token:one,old.root)
    did='refraction-book'
    base=KnowledgeBase(service.root/'documents'/did/'kb')
    base.ingest('折射教材','光的折射：光从空气斜射进入水中，折射角小于入射角。')
    service.state['documents'][did]={'id':did,'class_id':c['id'],'name':'折射教材','status':'draft'}
    assert not service.search_shared(one,'光的折射')
    service.state['documents'][did]['status']='published'
    hits=service.search_shared(one,'光的折射')
    assert hits and hits[0]['document_id']==did and hits[0]['class_id']==c['id']
    assert not service.search_shared(outsider,'光的折射')
    service.state['documents'][did]['status']='deleted'
    assert not service.search_shared(one,'光的折射')


def test_task_submission_revision_review_and_roster_snapshot(tmp_path):
    _, service, c, teacher, one, two, three = make_classroom(tmp_path)
    task = service.create_task(teacher, c["id"], {"title": "折射练习", "instructions": "画光路图",
                                                   "assignees": [one["username"], one["username"]]})
    assert task["assignees"] == [one["username"]]
    draft = service.submit(one, task["id"], {"answer": "先分析", "status": "draft"})
    submitted = service.submit(one, task["id"], {"answer": "最终答案", "status": "submitted"})
    assert submitted["revision"] == draft["revision"] + 1
    with pytest.raises(HTTPException) as exc:
        service.submit(three, task["id"], {"answer": "answer", "status": "submitted"})
    assert exc.value.status_code == 403
    reviewed = service.review(teacher, task["id"], one["username"], {"score": 90, "feedback": "光路正确"})
    assert reviewed["status"] == "reviewed"
    with pytest.raises(HTTPException) as exc:
        service.submit(one, task["id"], {"answer": "overwrite", "status": "submitted"})
    assert exc.value.status_code == 409
    # Snapshot remains stable when a later student joins.
    assert auth_student(service, task["id"]) == ["student1"]


def test_students_only_see_their_class_name_not_class_roster(tmp_path):
    _, service, c, _, one, _, _ = make_classroom(tmp_path)
    visible = service.classes(one)
    assert visible == [{"id": c["id"], "name": c["name"]}]
    with pytest.raises(HTTPException) as exc:
        service.create_task(one, c["id"], {"title": "x", "instructions": "y"})
    assert exc.value.status_code == 403


def test_task_recipient_must_be_in_the_class(tmp_path):
    _, service, c, teacher, _, _, _ = make_classroom(tmp_path)
    with pytest.raises(HTTPException) as exc:
        service.create_task(teacher, c["id"], {"title": "x", "instructions": "y",
                                                "assignees": ["outsider"]})
    assert exc.value.status_code == 422


def auth_student(service, tid):
    return service.state["tasks"][tid]["assignees"]


def test_class_and_model_acl_and_persisted_state(tmp_path):
    _, service, c, teacher, one, _, _ = make_classroom(tmp_path)
    with pytest.raises(HTTPException) as exc:
        service.access(one, "C_other")
    assert exc.value.status_code == 404
    service.state["models"] = [{"id": "fast", "label": "快速", "model": "small"}]
    assert service.models(one, "global")["models"][-1]["model"] == "small"
    service.select_model(one, "fast")
    assert service.model_name(one, "global") == "small"
    with pytest.raises(HTTPException) as exc:
        service.select_model(one, "arbitrary-model-name")
    assert exc.value.status_code == 422
    reloaded = Classroom(service.auth, tmp_path / "classroom")
    assert reloaded.state["preferences"]["student1"] == "fast"


def test_phone_registration_uses_separate_internal_id_and_hides_phone(tmp_path):
    auth, _, _, _, _, _, _ = make_classroom(tmp_path)
    created = auth.register_phone("+8613800138000", "王同学", "password123", "student")
    assert created["ok"]
    assert created["username"] != "+8613800138000"
    assert auth.get_phone_user("+8613800138000")["name"] == "王同学"
    persisted = (tmp_path / "users.json").read_text("utf-8")
    assert "+8613800138000" not in persisted
    assert auth.login_phone("+8613800138000", "password123")["ok"]
    assert auth.login_phone("13800138000", "password123")["ok"]
    assert not auth.login_phone("+8613800138000", "wrong-password")["ok"]


def test_phone_registration_prevents_duplicate_phone(tmp_path):
    auth, _, _, _, _, _, _ = make_classroom(tmp_path)
    assert auth.register_phone("+8613800000001", "张同学", "password123", "student")["ok"]
    result = auth.register_phone("13800000001", "李同学", "password123", "student")
    assert not result["ok"]


def test_phone_registration_allows_teacher_without_invitation(tmp_path):
    auth, _, _, _, _, _, _ = make_classroom(tmp_path)
    result = auth.register_phone("+8613800000002", "李老师", "password123", "teacher")
    assert result["ok"]
    assert auth.get_phone_user("+8613800000002")["role"] == "teacher"
