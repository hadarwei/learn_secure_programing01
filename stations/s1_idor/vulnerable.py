from fastapi import Depends, FastAPI, HTTPException

from common.auth import current_user
from common.db import get_db, init_db

app = FastAPI(title="Service Desk - tickets")
init_db()


@app.get("/tickets")
def list_tickets(user: dict = Depends(current_user)):
    db = get_db()
    rows = db.execute(
        "SELECT id, title, status FROM tickets WHERE owner_id = ?",
        (user["id"],),
    ).fetchall()
    return [dict(r) for r in rows]


@app.get("/tickets/{ticket_id}")
def get_ticket(ticket_id: int, user: dict = Depends(current_user)):
    db = get_db()
    row = db.execute(
        "SELECT * FROM tickets WHERE id = ?",
        (ticket_id,),
    ).fetchone()
    if row is None:
        raise HTTPException(404, "Ticket not found")
    return dict(row)
