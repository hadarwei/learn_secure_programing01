import traceback

from fastapi import Depends, FastAPI, Header, HTTPException, Request
from fastapi.responses import JSONResponse

from common.auth import current_user
from common.db import get_db, init_db

app = FastAPI(title="Service Desk - diagnostics")
init_db()

API_KEY = "svcdesk_live_9f2c41aa7e0b4d13"


def query(sql, params=()):
    try:
        return get_db().execute(sql, params).fetchall()
    except Exception as e:
        raise RuntimeError(f"DB error: {e} | SQL: {sql} | {params}")


@app.exception_handler(Exception)
async def on_error(request: Request, exc: Exception):
    return JSONResponse(
        status_code=500,
        content={
            "error": str(exc),
            "type": type(exc).__name__,
            "trace": "".join(traceback.format_exception(exc)),
        },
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
