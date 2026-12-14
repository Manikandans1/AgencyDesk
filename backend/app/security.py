import os
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

import jwt
import psycopg
from fastapi import Depends, Header, HTTPException

from .db import transaction

SECRET = os.getenv("JWT_SECRET", "development-only-secret-change-before-deploying")


def issue_token(user_id: int) -> str:
    expires = datetime.now(timezone.utc) + timedelta(hours=8)
    return jwt.encode({"sub": str(user_id), "exp": expires}, SECRET, algorithm="HS256")


@dataclass
class Context:
    db: psycopg.Connection
    me: int  # membership id
    agency: int
    role: str
    client: int | None

    @property
    def is_client(self) -> bool:
        return self.role == "client_user"

    def require(self, *roles: str) -> None:
        if self.role not in roles:
            raise HTTPException(403, "Your role cannot do this")


def context(authorization: str = Header(""), x_membership_id: int = Header()):
    try:
        claims = jwt.decode(authorization.removeprefix("Bearer "), SECRET, algorithms=["HS256"])
    except jwt.InvalidTokenError:
        raise HTTPException(401, "Please sign in again")
    with transaction() as db:
        # Role is read on every request, so revocation takes effect immediately.
        m = db.execute("SELECT * FROM memberships WHERE id=%s AND user_id=%s",
                       (x_membership_id, int(claims["sub"]))).fetchone()
        if not m:
            raise HTTPException(403, "No access to this workspace")
        db.execute("SET LOCAL ROLE agencydesk_app")
        db.execute("SELECT set_config('app.agency_id', %s, true)", (str(m["agency_id"]),))
        yield Context(db, m["id"], m["agency_id"], m["role"], m["client_id"])


# scope="function" commits before the response is sent.
Ctx = Depends(context, scope="function")
