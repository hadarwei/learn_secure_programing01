from fastapi import Depends, FastAPI, HTTPException
from pydantic import BaseModel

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


# FIX: the only fields a client is allowed to receive
class TicketOut(BaseModel):
    id: int
    owner_id: int
    title: str
    status: str
    body: str


# FIX: response_model drops every field not listed in TicketOut
@app.get("/tickets/{ticket_id}", response_model=TicketOut)
def get_ticket(ticket_id: int, user: dict = Depends(current_user)):
    db = get_db()
    row = db.execute(
        "SELECT * FROM tickets WHERE id = ?",
        (ticket_id,),
    ).fetchone()
    if row is None:
        raise HTTPException(404, "Ticket not found")
    # FIX: staff status comes from the server-side user record
    staff = user["role"] in ("agent", "admin")
    # FIX: only the owner or staff may read a ticket
    if row["owner_id"] != user["id"] and not staff:
        # FIX: same 404 as "missing", so ids can't be probed
        raise HTTPException(404, "Ticket not found")
    return dict(row)
