import hashlib
import secrets
from typing import Literal

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from ..access import get_project, params, project_filter, task_filter
from ..security import Context, Ctx

router = APIRouter()
ADMIN = "agency_admin"


class NewClient(BaseModel):
    name: str = Field(min_length=1)


class NewProject(NewClient):
    client_id: int


class Member(BaseModel):
    membership_id: int


class Invite(BaseModel):
    email: str = Field(pattern=r"^\s*\S+@\S+\s*$")
    role: Literal["agency_admin", "agency_member", "client_user"]
    client_id: int | None = None


@router.post("/clients", status_code=201)
def create_client(body: NewClient, ctx: Context = Ctx):
    ctx.require(ADMIN)
    return ctx.db.execute("INSERT INTO clients (agency_id,name) VALUES (%s,%s) RETURNING *",
                          (ctx.agency, body.name)).fetchone()


@router.get("/projects")
def list_projects(ctx: Context = Ctx):
    return ctx.db.execute(f"SELECT p.id, p.name FROM projects p WHERE {project_filter(ctx)} ORDER BY p.name",
                          params(ctx)).fetchall()


@router.post("/projects", status_code=201)
def create_project(body: NewProject, ctx: Context = Ctx):
    ctx.require(ADMIN)
    return ctx.db.execute("INSERT INTO projects (agency_id,client_id,name) VALUES (%s,%s,%s) RETURNING *",
                          (ctx.agency, body.client_id, body.name)).fetchone()


@router.get("/projects/{project_id}/members")
def list_members(project_id: int, ctx: Context = Ctx):
    ctx.require(ADMIN, "agency_member")
    get_project(ctx, project_id)
    return ctx.db.execute(
        "SELECT pm.membership_id, u.email FROM project_members pm "
        "JOIN memberships m ON m.id=pm.membership_id JOIN users u ON u.id=m.user_id "
        "WHERE pm.project_id=%s", (project_id,)).fetchall()


@router.post("/projects/{project_id}/members", status_code=204)
def add_member(project_id: int, body: Member, ctx: Context = Ctx):
    ctx.require(ADMIN)
    get_project(ctx, project_id)
    ctx.db.execute(
        "INSERT INTO project_members (agency_id,project_id,membership_id,member_role) "
        "SELECT agency_id, %s, id, role FROM memberships WHERE id=%s AND role <> 'client_user' "
        "ON CONFLICT DO NOTHING", (project_id, body.membership_id))


@router.delete("/projects/{project_id}/members/{membership_id}", status_code=204)
def remove_member(project_id: int, membership_id: int, ctx: Context = Ctx):
    ctx.require(ADMIN)
    get_project(ctx, project_id)
    # Started work returns to the queue; the foreign key then clears the assignee.
    ctx.db.execute("UPDATE tasks SET status='todo' WHERE project_id=%s AND assignee_id=%s "
                   "AND status='in_progress'", (project_id, membership_id))
    ctx.db.execute("DELETE FROM project_members WHERE project_id=%s AND membership_id=%s",
                   (project_id, membership_id))


@router.get("/projects/{project_id}/dashboard")
def dashboard(project_id: int, ctx: Context = Ctx):
    get_project(ctx, project_id)
    source = f"FROM tasks t JOIN projects p ON p.id=t.project_id WHERE p.id=%(id)s AND {task_filter(ctx)}"
    args = params(ctx, id=project_id)
    counts = ctx.db.execute(f"SELECT t.status, count(*) AS n {source} GROUP BY t.status", args).fetchall()
    hours = ctx.db.execute(
        f"SELECT coalesce(sum(e.minutes),0)::float / 60 AS hours FROM time_entries e "
        f"WHERE e.task_id IN (SELECT t.id {source})", args).fetchone()
    return {"counts": {r["status"]: r["n"] for r in counts}, "hours": hours["hours"]}


@router.post("/invites", status_code=201)
def invite(body: Invite, ctx: Context = Ctx):
    """Creates or resends. A resend replaces the token on the same pending row."""
    ctx.require(ADMIN)
    email = body.email.strip().lower()
    if ctx.db.execute("SELECT 1 FROM memberships m JOIN users u ON u.id=m.user_id "
                      "WHERE m.agency_id=%s AND u.email=%s", (ctx.agency, email)).fetchone():
        raise HTTPException(409, "Already a member of this agency")
    token = secrets.token_urlsafe(32)
    ctx.db.execute(
        "INSERT INTO invites (agency_id,email,role,client_id,token_hash,expires_at) "
        "VALUES (%s,%s,%s,%s,%s, now() + interval '7 days') "
        "ON CONFLICT (agency_id,email) WHERE accepted_at IS NULL DO UPDATE SET "
        "role=excluded.role, client_id=excluded.client_id, "
        "token_hash=excluded.token_hash, expires_at=excluded.expires_at",
        (ctx.agency, email, body.role, body.client_id, hashlib.sha256(token.encode()).hexdigest()))
    return {"token": token}  # a production build would email this instead
