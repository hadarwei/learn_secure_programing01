"""Deliberately minimal authentication: 'Authorization: Bearer <token>'.

Authentication is NOT what the stations are about. It exists so that
every request has a known caller (the stations are about what the server
does with that caller afterwards).
"""
from fastapi import Header, HTTPException

from common.db import get_db


def current_user(authorization: str = Header(default="")):
    if not authorization.startswith("Bearer "):
        raise HTTPException(401, "Missing bearer token")
    db = get_db()
    row = db.execute(
        "SELECT id, username, role FROM users WHERE api_token = ?",
        (authorization[len("Bearer "):],),
    ).fetchone()
    db.close()
    if row is None:
        raise HTTPException(401, "Invalid token")
    return dict(row)
