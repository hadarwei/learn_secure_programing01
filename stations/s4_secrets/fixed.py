import logging
import os
import uuid

from fastapi import Depends, FastAPI, Header, HTTPException, Request
from fastapi.responses import JSONResponse

from common.auth import current_user
from common.db import get_db, init_db

logging.basicConfig(level=logging.INFO)
log = logging.getLogger("svcdesk")

app = FastAPI(title="Service Desk - diagnostics")
init_db()

# FIX: secret from the environment; startup fails if unset
API_KEY = os.environ["SVCDESK_API_KEY"]


def query(sql, params=()):
    try:
        return get_db().execute(sql, params).fetchall()
    except Exception as e:
        raise RuntimeError(f"DB error: {e} | SQL: {sql} | {params}")


@app.exception_handler(Exception)
async def on_error(request: Request, exc: Exception):
    # FIX: an id the user can quote to support
    request_id = uuid.uuid4().hex[:8]
    # FIX: full detail goes to the server log only
    log.error("request %s failed", request_id, exc_info=exc)
    # FIX: the client gets a generic message and nothing internal
    return JSONResponse(
        status_code=500,
        content={"error": "Internal error", "request_id": request_id},
    )


@app.get("/admin/diagnostics")
def diagnostics(x_api_key: str = Header(default="")):
    if x_api_key != API_KEY:
        raise HTTPException(401, "Bad API key")
    rows = query("SELECT status, COUNT(*) AS n FROM tickets "
                 "GROUP BY status")
    return {r["status"]: r["n"] for r in rows}


@app.get("/tickets/{ticket_id}/attachments")
def attachments(ticket_id: int, user: dict = Depends(current_user)):
    rows = query(
        "SELECT filename, size FROM attachments WHERE ticket_id = ?",
        (ticket_id,),
    )
    return [dict(r) for r in rows]
