from fastapi import Depends, FastAPI

from common.auth import current_user
from common.db import get_db, init_db

app = FastAPI(title="Service Desk - search")
init_db()


@app.get("/search")
def search(q: str = "", sort: str = "created",
           user: dict = Depends(current_user)):
    db = get_db()
    sql = "SELECT id, title, status FROM tickets "
    sql += "WHERE owner_id = " + str(user["id"])
    sql += " AND title LIKE '%" + q + "%'"
    sql += " ORDER BY " + sort
    rows = db.execute(sql).fetchall()
    return [dict(r) for r in rows]
