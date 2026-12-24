"""Acceptance tests of the thin slice. IDs refer to the test table in the Assignment 2 report."""
import re
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta

import jwt
import pytest

from app.db import SessionLocal, engine
from app.models import AICommand, TaskHistory, User, utcnow
from app.services import ai_commands

from .conftest import API

TWO = "Али должен закончить frontend до среды, а Данияр проверить API до четверга"


def test_AT01_login_and_wrong_password(world):
    assert world.c.get(f"{API}/users/me", headers=world.ali.h).json()["full_name"] == "Али Сейтов"
    bad = world.c.post(f"{API}/auth/login", json={"email": "ali@example.com", "password": "wrong"})
    unknown = world.c.post(f"{API}/auth/login", json={"email": "nobody@example.com", "password": "wrong"})
    assert bad.status_code == 401 and bad.json()["error"]["code"] == "unauthorized"
    assert unknown.json() == bad.json()


def test_AT01_password_is_hashed_and_token_is_short(world):
    with SessionLocal() as db:
        assert db.get(User, world.ali.id).password_hash.startswith("$argon2")
    claims = jwt.decode(world.ali.h["Authorization"].removeprefix("Bearer "), options={"verify_signature": False})
    assert claims["exp"] - time.time() <= 15 * 60


def test_AT02_every_protected_endpoint_needs_a_token(world):
    paths = world.c.get("/openapi.json").json()["paths"]
    checked = 0
    for path, methods in paths.items():
        if path.startswith(API) and path not in (f"{API}/auth/login", f"{API}/auth/register"):
            for method in methods:
                assert world.c.request(method, re.sub(r"{\w+}", "x", path)).status_code == 401, (method, path)
                checked += 1
    assert checked >= 13


def test_AT03_project_is_listed_only_for_members(world):
    url = f"{API}/workspaces/{world.ws['id']}/projects"
    assert len(world.c.get(url, headers=world.ali.h).json()) == 1
    assert world.c.get(url, headers=world.outsider.h).json() == []


def test_AT04_manual_task_and_empty_title(world):
    url = f"{API}/projects/{world.project['id']}/tasks"
    assert world.c.post(url, json={"title": "Write tests"}, headers=world.ali.h).status_code == 201
    assert world.c.post(url, json={"title": "  "}, headers=world.ali.h).status_code == 400
    assert [t["title"] for t in world.tasks()] == ["Write tests"]


def test_AT05_moved_task_stays_in_its_column(world):
    task = world.c.post(f"{API}/projects/{world.project['id']}/tasks", json={"title": "Move me"}, headers=world.ali.h).json()
    board = world.c.get(f"{API}/projects/{world.project['id']}/board", headers=world.ali.h).json()
    done = board["columns"][2]["id"]
    assert world.c.post(f"{API}/tasks/{task['id']}/move", json={"column_id": done}, headers=world.ali.h).status_code == 200
    assert world.tasks()[0]["column_id"] == done


def test_AT08_no_task_before_confirmation(world):
    cmd = world.command(TWO).json()
    assert cmd["status"] == "proposed" and world.tasks() == []
    world.confirm(cmd)
    assert len(world.tasks()) == 2 and {t["created_via"] for t in world.tasks()} == {"ai"}


def test_AT16_history_records_author_and_source(world):
    cmd = world.command(TWO).json()
    world.confirm(cmd)
    with SessionLocal() as db:
        rows = db.query(TaskHistory).all()
    assert len(rows) == 2
    assert {(h.changed_by, h.source, h.ai_command_id) for h in rows} == {(world.manager.id, "ai", cmd["id"])}


def test_AT09_two_tasks_reviewed_separately(world):
    cmd = world.command(TWO).json()
    first, second = cmd["actions"]
    assert first["resolved"]["assignee_id"] == world.ali.id
    assert second["resolved"]["assignee_id"] == world.daniyar.id
    world.confirm(cmd, accept=[second["id"]])
    assert [t["title"] for t in world.tasks()] == ["Проверить API"]


def test_AT10_missing_details_are_asked_not_invented(world):
    cmd = world.command("На следующей неделе нужно провести тестирование").json()
    action = cmd["actions"][0]
    assert cmd["status"] == "needs_clarification"
    assert action["resolved"]["assignee_id"] is None and action["resolved"]["deadline"] is None
    assert world.confirm(cmd).status_code == 422 and world.tasks() == []
    url = f"{API}/ai-commands/{cmd['id']}/actions/{action['id']}"
    fixed = world.c.patch(url, json={"assignee_id": world.ali.id, "deadline": None}, headers=world.manager.h).json()
    assert fixed["status"] == "proposed"
    assert world.confirm(fixed).status_code == 200 and world.tasks()[0]["assignee_id"] == world.ali.id


def test_AT10_person_who_is_not_a_member(world):
    action = world.command("Поручи Марату обновить README до завтра").json()["actions"][0]
    assert action["params"]["assignee_mention"] == "Марату"
    assert action["resolved"]["assignee_id"] is None and action["missing_fields"] == ["assignee"]


def test_AT11_unrelated_message_changes_nothing(world):
    cmd = world.command("What is the weather tomorrow?").json()
    assert cmd["actions"] == [] and cmd["status"] == "rejected" and world.tasks() == []


def test_AT12_outsider_cannot_read_or_write(world):
    pid, h = world.project["id"], world.outsider.h
    assert world.c.get(f"{API}/projects/{pid}/board", headers=h).status_code == 404
    assert world.c.post(f"{API}/projects/{pid}/tasks", json={"title": "x"}, headers=h).status_code == 404
    assert world.command(TWO, who=world.outsider).status_code == 404
    cmd = world.command(TWO).json()
    assert world.confirm(cmd, who=world.outsider).status_code == 404
    assert world.confirm(cmd, who=world.ali).status_code == 404  # a member, but not the author
    assert world.tasks() == []


def test_AT12_viewer_cannot_write(world):
    pid = world.project["id"]
    world.c.post(f"{API}/projects/{pid}/members", json={"user_id": world.outsider.id, "role": "viewer"}, headers=world.manager.h)
    assert world.c.get(f"{API}/projects/{pid}/board", headers=world.outsider.h).status_code == 200
    assert world.command(TWO, who=world.outsider).status_code == 403


def test_AT13_repeated_confirmation_creates_no_duplicates(world):
    cmd = world.command(TWO).json()
    first, again = world.confirm(cmd), world.confirm(cmd)
    assert first.status_code == again.status_code == 200 and first.json() == again.json()
    assert len(world.tasks()) == 2


def test_AT13_parallel_confirmation(world):
    if engine.dialect.name == "sqlite":
        pytest.skip("needs PostgreSQL row locks")
    cmd = world.command(TWO).json()
    with ThreadPoolExecutor(8) as pool:
        codes = [r.status_code for r in pool.map(lambda _: world.confirm(cmd), range(8))]
    assert codes == [200] * 8 and len(world.tasks()) == 2


def test_AT14_parser_failure_is_reported(world, monkeypatch):
    class Broken:
        def parse(self, *_):
            raise TimeoutError

    monkeypatch.setattr(ai_commands, "parser", Broken())
    r = world.command(TWO)
    assert r.status_code == 503 and r.json()["error"]["code"] == "ai_unavailable" and world.tasks() == []
    manual = world.c.post(f"{API}/projects/{world.project['id']}/tasks", json={"title": "By hand"}, headers=world.ali.h)
    assert manual.status_code == 201


def test_AT15_rejected_command_saves_nothing(world):
    cmd = world.command(TWO).json()
    assert world.c.post(f"{API}/ai-commands/{cmd['id']}/reject", headers=world.manager.h).status_code == 200
    assert world.confirm(cmd).status_code == 409 and world.tasks() == []


def test_AT15_expired_command_cannot_be_confirmed(world):
    cmd = world.command(TWO).json()
    with SessionLocal() as db:
        db.get(AICommand, cmd["id"]).expires_at = utcnow() - timedelta(minutes=1)
        db.commit()
    r = world.confirm(cmd)
    assert r.status_code == 409 and r.json()["error"]["code"] == "command_expired" and world.tasks() == []
