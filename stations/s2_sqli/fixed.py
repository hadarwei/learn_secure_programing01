from fastapi import Depends, FastAPI, HTTPException

from common.auth import current_user
from common.db import get_db, init_db

app = FastAPI(title="Service Desk - search")
init_db()

# FIX: the only columns a caller may sort by
SORT_COLUMNS = {"created", "title", "status"}


@app.get("/search")
def search(q: str = "", sort: str = "created",
           user: dict = Depends(current_user)):
    # FIX: identifiers can't be bound, so allow-list them
    if sort not in SORT_COLUMNS:
        raise HTTPException(400, "Invalid sort column")
    db = get_db()
    sql = "SELECT id, title, status FROM tickets "
    # FIX: values travel as parameters, never inside the SQL text
    sql += "WHERE owner_id = ? AND title LIKE ?"
    # FIX: safe only because sort was checked against the allow-list
    sql += " ORDER BY " + sort
    # FIX: bind the values in the same order as the placeholders
    rows = db.execute(sql, (user["id"], "%" + q + "%")).fetchall()
    return [dict(r) for r in rows]
