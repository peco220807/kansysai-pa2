import os
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

sys.path.insert(0, str(Path(__file__).parent.parent))
# Tests recreate all tables, so they use their own database, never DATABASE_URL.
os.environ["DATABASE_URL"] = os.getenv("TEST_DATABASE_URL", "sqlite:///./test.db")

from fastapi.testclient import TestClient  # noqa: E402

from app.db import Base, engine  # noqa: E402
from app.main import app  # noqa: E402

API = "/api/v1"


@pytest.fixture
def client():
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    with TestClient(app) as c:
        yield c


@pytest.fixture
def world(client):
    """A project with a manager and two members, plus one user without access."""
    def user(name, email):
        r = client.post(f"{API}/auth/register", json={"email": email, "password": "correct-horse", "full_name": name})
        token = client.post(f"{API}/auth/login", json={"email": email, "password": "correct-horse"}).json()["access_token"]
        return SimpleNamespace(id=r.json()["id"], h={"Authorization": f"Bearer {token}"})

    manager, ali = user("Айдар Касымов", "aidar@example.com"), user("Али Сейтов", "ali@example.com")
    dana, outsider = user("Данияр Омаров", "daniyar@example.com"), user("Outside User", "out@example.com")
    ws = client.post(f"{API}/workspaces", json={"name": "Team"}, headers=manager.h).json()
    project = client.post(f"{API}/workspaces/{ws['id']}/projects", json={"name": "App"}, headers=manager.h).json()
    for u in (ali, dana):
        client.post(f"{API}/projects/{project['id']}/members", json={"user_id": u.id}, headers=manager.h)

    def tasks():
        board = client.get(f"{API}/projects/{project['id']}/board", headers=manager.h).json()
        return [t for c in board["columns"] for t in c["tasks"]]

    def command(text, who=manager):
        return client.post(f"{API}/projects/{project['id']}/ai-commands/text", json={"text": text}, headers=who.h)

    def confirm(cmd, accept=None, who=manager):
        ids = [a["id"] for a in cmd["actions"]]
        accept = ids if accept is None else accept
        return client.post(f"{API}/ai-commands/{cmd['id']}/confirm", headers=who.h,
                           json={"accept": accept, "reject": [i for i in ids if i not in accept]})

    return SimpleNamespace(c=client, manager=manager, ali=ali, daniyar=dana, outsider=outsider, ws=ws,
                           project=project, tasks=tasks, command=command, confirm=confirm)
