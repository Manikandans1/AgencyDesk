"""Seeded ids: Northwind project 1, tasks 1 (visible) and 2 (internal). Bluepeak project 2, task 3."""
from concurrent.futures import ThreadPoolExecutor

import pytest
from fastapi.testclient import TestClient

from app.db import transaction
from app.main import app
from seed import seed

api = TestClient(app)


@pytest.fixture(autouse=True)
def fresh_db():
    seed()


def login(email, portal="agency"):
    r = api.post("/auth/login", json={"email": email, "password": "password123", "portal": portal}).json()
    return {"Authorization": f"Bearer {r['token']}", "X-Membership-Id": str(r["workspaces"][0]["id"])}


def test_cross_tenant_ids_are_not_found():
    h = login("admin@north.test")
    for path in ("/projects/2/tasks", "/projects/2/dashboard", "/tasks/3/comments", "/tasks/3/files"):
        assert api.get(path, headers=h).status_code == 404, path
    assert api.patch("/tasks/3", headers=h, json={"status": "done"}).status_code == 404
    assert api.post("/projects", headers=h, json={"name": "x", "client_id": 2}).status_code == 409


def test_row_level_security_without_a_where_clause():
    with transaction() as db:
        db.execute("SET LOCAL ROLE agencydesk_app")
        db.execute("SELECT set_config('app.agency_id', '1', true)")
        assert {r["agency_id"] for r in db.execute("SELECT agency_id FROM tasks")} == {1}


def test_client_never_sees_internal_content():
    staff, client = login("admin@north.test"), login("sam@client.test", "client")
    api.post("/tasks/1/comments", headers=staff, json={"body": "secret"})
    file_id = api.post("/tasks/1/files", headers=staff, files={"file": ("cost.txt", b"x")}).json()["id"]
    assert [t["id"] for t in api.get("/projects/1/tasks", headers=client).json()] == [1]
    assert api.get("/projects/1/tasks?q=margin", headers=client).json() == []
    assert api.get("/tasks/2/comments", headers=client).status_code == 404
    assert api.get("/tasks/1/comments", headers=client).json() == []
    assert api.get("/tasks/1/files", headers=client).json() == []
    assert api.get(f"/files/{file_id}", headers=client).status_code == 404
    assert api.get("/projects/1/dashboard", headers=client).json() == {"counts": {"in_progress": 1}, "hours": 1.0}
    assert api.patch("/tasks/1", headers=client, json={"status": "done"}).status_code == 403


def test_one_person_two_agencies():
    as_client, as_staff = login("sam@client.test", "client"), login("sam@client.test")
    assert [p["id"] for p in api.get("/projects", headers=as_client).json()] == [1]
    assert [p["id"] for p in api.get("/projects", headers=as_staff).json()] == [2]


def test_invite_resend_and_double_accept():
    h = login("admin@north.test")
    body = {"email": "new@north.test", "role": "agency_member"}
    old, new = (api.post("/invites", headers=h, json=body).json()["token"] for _ in range(2))

    def accept(token):
        return api.post("/invites/accept", json={"token": token, "password": "password123"}).status_code

    assert accept(old) == 404
    with ThreadPoolExecutor(2) as pool:
        assert sorted(pool.map(accept, [new, new])) == [200, 409]


def test_removed_member_is_unassigned_and_locked_out():
    admin, member = login("admin@north.test"), login("member@north.test")
    mid = member["X-Membership-Id"]
    assert api.delete(f"/projects/1/members/{mid}", headers=admin).status_code == 204
    tasks = api.get("/projects/1/tasks", headers=admin).json()
    assert all(t["assignee_id"] is None and t["status"] == "todo" for t in tasks)
    assert api.get("/tasks/1/comments", headers=member).status_code == 404
