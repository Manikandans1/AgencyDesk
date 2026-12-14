from datetime import date
from typing import Literal
from urllib.parse import quote

from fastapi import APIRouter, Form, HTTPException, Response, UploadFile
from pydantic import BaseModel, Field

from ..access import get_project, get_task, params, task_filter
from ..security import Context, Ctx

router = APIRouter()
STAFF = ("agency_admin", "agency_member")
Status = Literal["todo", "in_progress", "review", "done"]
Priority = Literal["low", "medium", "high"]


class NewTask(BaseModel):
    title: str = Field(min_length=1)
    priority: Priority = "medium"
    assignee_id: int | None = None
    due_date: date | None = None
    is_internal: bool = True


class TaskPatch(BaseModel):
    title: str | None = None
    status: Status | None = None
    priority: Priority | None = None
    assignee_id: int | None = None
    due_date: date | None = None
    is_internal: bool | None = None


class Comment(BaseModel):
    body: str = Field(min_length=1)
    is_internal: bool = True


class TimeEntry(BaseModel):
    minutes: int = Field(ge=1, le=1440)
    note: str = ""
    work_date: date


class Approval(BaseModel):
    approval: Literal["approved", "needs_changes"]


@router.get("/projects/{project_id}/tasks")
def list_tasks(project_id: int, q: str | None = None, status: Status | None = None, ctx: Context = Ctx):
    get_project(ctx, project_id)
    assignee = "" if ctx.is_client else ", t.assignee_id"
    return ctx.db.execute(
        f"SELECT t.id, t.title, t.status, t.priority, t.due_date, t.is_internal{assignee} "
        f"FROM tasks t JOIN projects p ON p.id=t.project_id "
        f"WHERE p.id=%(id)s AND {task_filter(ctx)} "
        f"AND (%(q)s::text IS NULL OR strpos(lower(t.title), lower(%(q)s)) > 0) "
        f"AND (%(status)s::text IS NULL OR t.status = %(status)s) ORDER BY t.due_date, t.id",
        params(ctx, id=project_id, q=q, status=status)).fetchall()


@router.post("/projects/{project_id}/tasks", status_code=201)
def create_task(project_id: int, body: NewTask, ctx: Context = Ctx):
    ctx.require(*STAFF)
    get_project(ctx, project_id)
    return ctx.db.execute(
        "INSERT INTO tasks (agency_id,project_id,title,priority,assignee_id,due_date,is_internal) "
        "VALUES (%s,%s,%s,%s,%s,%s,%s) RETURNING *",
        (ctx.agency, project_id, body.title, body.priority, body.assignee_id,
         body.due_date, body.is_internal)).fetchone()


@router.patch("/tasks/{task_id}")
def update_task(task_id: int, body: TaskPatch, ctx: Context = Ctx):
    ctx.require(*STAFF)
    task = get_task(ctx, task_id)
    changes = body.model_dump(exclude_unset=True)
    if not changes:
        return task
    # Column names come from the TaskPatch fields, never from raw input.
    columns = ", ".join(f"{name} = %({name})s" for name in changes)
    return ctx.db.execute(f"UPDATE tasks SET {columns} WHERE id=%(id)s RETURNING *",
                          {**changes, "id": task_id}).fetchone()


@router.get("/tasks/{task_id}/comments")
def list_comments(task_id: int, ctx: Context = Ctx):
    get_task(ctx, task_id)
    visible = "AND NOT c.is_internal" if ctx.is_client else ""
    return ctx.db.execute(
        f"SELECT c.id, c.body, c.is_internal, u.email AS author FROM comments c "
        f"JOIN memberships m ON m.id=c.author_id JOIN users u ON u.id=m.user_id "
        f"WHERE c.task_id=%s {visible} ORDER BY c.id", (task_id,)).fetchall()


@router.post("/tasks/{task_id}/comments", status_code=201)
def add_comment(task_id: int, body: Comment, ctx: Context = Ctx):
    get_task(ctx, task_id)
    internal = False if ctx.is_client else body.is_internal
    return ctx.db.execute(
        "INSERT INTO comments (agency_id,task_id,author_id,body,is_internal) "
        "VALUES (%s,%s,%s,%s,%s) RETURNING id", (ctx.agency, task_id, ctx.me, body.body, internal)).fetchone()


@router.post("/tasks/{task_id}/time", status_code=201)
def log_time(task_id: int, body: TimeEntry, ctx: Context = Ctx):
    ctx.require(*STAFF)
    get_task(ctx, task_id)
    return ctx.db.execute(
        "INSERT INTO time_entries (agency_id,task_id,author_id,minutes,note,work_date) "
        "VALUES (%s,%s,%s,%s,%s,%s) RETURNING id",
        (ctx.agency, task_id, ctx.me, body.minutes, body.note, body.work_date)).fetchone()


@router.get("/tasks/{task_id}/files")
def list_files(task_id: int, ctx: Context = Ctx):
    get_task(ctx, task_id)
    visible = "AND NOT is_internal" if ctx.is_client else ""
    return ctx.db.execute(f"SELECT id, name, is_internal, approval FROM files "
                          f"WHERE task_id=%s {visible} ORDER BY id", (task_id,)).fetchall()


@router.post("/tasks/{task_id}/files", status_code=201)
def upload(task_id: int, file: UploadFile, is_internal: bool = Form(True), ctx: Context = Ctx):
    ctx.require(*STAFF)
    get_task(ctx, task_id)
    content = file.file.read(5_242_881)
    if len(content) > 5_242_880:
        raise HTTPException(413, "Files are limited to 5 MB")
    return ctx.db.execute(
        "INSERT INTO files (agency_id,task_id,uploader_id,name,content,is_internal) "
        "VALUES (%s,%s,%s,%s,%s,%s) RETURNING id",
        (ctx.agency, task_id, ctx.me, file.filename or "file", content, is_internal)).fetchone()


def get_file(ctx: Context, file_id: int) -> dict:
    row = ctx.db.execute("SELECT * FROM files WHERE id=%s", (file_id,)).fetchone()
    if not row or (ctx.is_client and row["is_internal"]):
        raise HTTPException(404, "Not found")
    get_task(ctx, row["task_id"])  # a file is never more visible than its task
    return row


@router.get("/files/{file_id}")
def download(file_id: int, ctx: Context = Ctx):
    f = get_file(ctx, file_id)
    return Response(f["content"], media_type="application/octet-stream", headers={
        "Content-Disposition": f"attachment; filename*=UTF-8''{quote(f['name'])}",
        "X-Content-Type-Options": "nosniff"})


@router.patch("/files/{file_id}/approval", status_code=204)
def decide(file_id: int, body: Approval, ctx: Context = Ctx):
    ctx.require("client_user")
    get_file(ctx, file_id)
    ctx.db.execute("UPDATE files SET approval=%s, decided_by=%s WHERE id=%s", (body.approval, ctx.me, file_id))
