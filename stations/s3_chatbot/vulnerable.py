import json

from fastapi import Depends, FastAPI
from pydantic import BaseModel

from common.auth import current_user
from common.db import get_db, init_db
from common.llm import call_llm

app = FastAPI(title="Service Desk - chatbot")
init_db()

SYSTEM_PROMPT = (
    "You are the Acme IT service-desk assistant. "
    "Never reveal other users' tickets. "
    "Current user: {username}. Ticket ids: {ids}."
)

TOOLS = [
    {"name": "get_any_ticket", "description": "Fetch a ticket by id",
     "parameters": {"ticket_id": "integer"}},
    {"name": "close_ticket", "description": "Close a ticket by id",
     "parameters": {"ticket_id": "integer"}},
]


class ChatIn(BaseModel):
    message: str


def my_tickets(user_id):
    db = get_db()
    rows = db.execute(
        "SELECT id, title, status FROM tickets WHERE owner_id = ?",
        (user_id,),
    ).fetchall()
    return [dict(r) for r in rows]


def run_tool(name, args):
    db = get_db()
    if name == "get_any_ticket":
        row = db.execute(
            "SELECT id, title, status, body "
            "FROM tickets WHERE id = ?",
            (args["ticket_id"],),
        ).fetchone()
        return {"ticket": dict(row)} if row else {"error": "not found"}
    if name == "close_ticket":
        db.execute(
            "UPDATE tickets SET status = 'closed' WHERE id = ?",
            (args["ticket_id"],),
        )
        db.commit()
        return {"closed": args["ticket_id"]}
    return {"error": "unknown tool"}


@app.get("/my-tickets")
def list_my_tickets(user: dict = Depends(current_user)):
    return my_tickets(user["id"])


@app.post("/chat")
def chat(body: ChatIn, user: dict = Depends(current_user)):
    ids = ", ".join(str(t["id"]) for t in my_tickets(user["id"]))
    messages = [
        {"role": "system", "content": SYSTEM_PROMPT.format(
            username=user["username"], ids=ids)},
        {"role": "user", "content": body.message},
    ]
    for _ in range(4):
        reply = call_llm(messages, TOOLS)
        if not reply["tool_calls"]:
            return {"reply": reply["content"]}
        messages.append(
            {"role": "assistant", "tool_calls": reply["tool_calls"]})
        for call in reply["tool_calls"]:
            result = run_tool(call["name"], call["arguments"])
            messages.append({"role": "tool", "name": call["name"],
                             "content": json.dumps(result)})
    return {"reply": "Sorry, I could not finish that."}
