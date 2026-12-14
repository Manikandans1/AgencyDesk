import hashlib
from typing import Literal

import bcrypt
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from ..db import transaction
from ..security import issue_token

router = APIRouter()


class Login(BaseModel):
    email: str
    password: str = Field(max_length=72)
    portal: Literal["agency", "client"]


class Accept(BaseModel):
    token: str
    password: str = Field(min_length=8, max_length=72)


def hash_password(password: str) -> str:
    return bcrypt.hashpw(password.encode(), bcrypt.gensalt()).decode()


def verify(password: str, hashed: str) -> bool:
    return bcrypt.checkpw(password.encode(), hashed.encode())


@router.post("/auth/login")
def login(body: Login):
    with transaction() as db:
        user = db.execute("SELECT * FROM users WHERE email=%s", (body.email.strip().lower(),)).fetchone()
        if not user or not verify(body.password, user["password_hash"]):
            raise HTTPException(401, "Wrong email or password")
        workspaces = db.execute(
            "SELECT m.id, m.role, a.name AS agency FROM memberships m JOIN agencies a ON a.id=m.agency_id "
            "WHERE m.user_id=%s AND (m.role='client_user') = %s ORDER BY a.name",
            (user["id"], body.portal == "client")).fetchall()
    return {"token": issue_token(user["id"]), "workspaces": workspaces}


@router.post("/invites/accept")
def accept(body: Accept):
    digest = hashlib.sha256(body.token.encode()).hexdigest()
    with transaction() as db:
        # The row lock serialises concurrent accepts: the second one sees accepted_at.
        invite = db.execute("SELECT *, expires_at < now() AS expired FROM invites "
                            "WHERE token_hash=%s FOR UPDATE", (digest,)).fetchone()
        if not invite or invite["expired"]:
            raise HTTPException(404, "This invite is invalid or has expired")
        if invite["accepted_at"]:
            raise HTTPException(409, "This invite was already accepted")
        db.execute("INSERT INTO users (email, password_hash) VALUES (%s,%s) ON CONFLICT (email) DO NOTHING",
                   (invite["email"], hash_password(body.password)))
        user = db.execute("SELECT * FROM users WHERE email=%s", (invite["email"],)).fetchone()
        # An existing account must prove ownership; an invite never resets a password.
        if not verify(body.password, user["password_hash"]):
            raise HTTPException(401, "Use the password of your existing account")
        db.execute("INSERT INTO memberships (agency_id,user_id,role,client_id) VALUES (%s,%s,%s,%s) "
                   "ON CONFLICT (agency_id,user_id) DO NOTHING",
                   (invite["agency_id"], user["id"], invite["role"], invite["client_id"]))
        db.execute("UPDATE invites SET accepted_at=now() WHERE id=%s", (invite["id"],))
    return {"email": invite["email"]}
