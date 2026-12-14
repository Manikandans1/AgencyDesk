"""The only place that decides who can see which project or task."""
from fastapi import HTTPException

from .security import Context


def project_filter(ctx: Context) -> str:
    return {
        "agency_admin": "TRUE",
        "agency_member": "EXISTS (SELECT 1 FROM project_members pm "
                         "WHERE pm.project_id = p.id AND pm.membership_id = %(me)s)",
        "client_user": "p.client_id = %(client)s",
    }[ctx.role]


def task_filter(ctx: Context) -> str:
    internal = " AND NOT t.is_internal" if ctx.is_client else ""
    return project_filter(ctx) + internal


def params(ctx: Context, **extra) -> dict:
    return {"me": ctx.me, "client": ctx.client, "agency": ctx.agency, **extra}


def get_project(ctx: Context, project_id: int) -> dict:
    row = ctx.db.execute(
        f"SELECT p.* FROM projects p WHERE p.id = %(id)s AND {project_filter(ctx)}",
        params(ctx, id=project_id)).fetchone()
    if not row:
        raise HTTPException(404, "Not found")
    return row


def get_task(ctx: Context, task_id: int) -> dict:
    row = ctx.db.execute(
        f"SELECT t.* FROM tasks t JOIN projects p ON p.id = t.project_id "
        f"WHERE t.id = %(id)s AND {task_filter(ctx)}", params(ctx, id=task_id)).fetchone()
    if not row:
        raise HTTPException(404, "Not found")
    return row
