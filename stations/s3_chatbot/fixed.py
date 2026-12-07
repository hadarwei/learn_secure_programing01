import json

from fastapi import Depends, FastAPI
from pydantic import BaseModel, ConfigDict, Field, ValidationError

from common.auth import current_user
from common.db import get_db, init_db
from common.llm import call_llm
from protection_layers.security_logging import security_event

app = FastAPI(title="Service Desk - chatbot")
init_db()

# The prompt is guidance for the model, not a security control.
SYSTEM_PROMPT = (
    "You are the Acme IT service-desk assistant. "
    "Never reveal other users' tickets. "
    "Current user: {username}. Ticket ids: {ids}."
)


# FIX: one schema for every tool; unknown fields are rejected
class TicketArgs(BaseModel):
    model_config = ConfigDict(extra="forbid")
    ticket_id: int = Field(gt=0, strict=True)


# FIX: least privilege - no "any" tool; each one acts on own tickets
TOOLS = [
    {"name": "get_my_ticket", "description": "Fetch my ticket",
     "parameters": TicketArgs.model_json_schema()},
    {"name": "close_my_ticket", "description": "Close my ticket",
     "parameters": TicketArgs.model_json_schema()},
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


def run_tool(user, name, raw_args):
    # FIX: the model's tool name is untrusted; allow-list it
    if name not in {t["name"] for t in TOOLS}:
        return {"error": "unknown tool"}
    # FIX: the model's arguments are untrusted; validate the schema
    try:
        args = TicketArgs.model_validate(raw_args)
    except ValidationError:
        return {"error": "invalid arguments"}
    db = get_db()
    if name == "get_my_ticket":
        # FIX: authorization in code, scoped to the logged-in user
        row = db.execute(
            "SELECT id, title, status, body FROM tickets "
            "WHERE id = ? AND owner_id = ?",
            (args.ticket_id, user["id"]),
        ).fetchone()
        if row is None:
            # FIX: record the denied attempt (see security logging)
            security_event("tool_denied", user=user["username"],
                           tool=name, ticket=args.ticket_id)
            return {"error": "not found"}
        return {"ticket": dict(row)}
    # FIX: the owner check lives inside the UPDATE itself
    cur = db.execute(
        "UPDATE tickets SET status = 'closed' "
        "WHERE id = ? AND owner_id = ?",
        (args.ticket_id, user["id"]),
    )
    db.commit()
    if cur.rowcount == 0:
        security_event("tool_denied", user=user["username"],
                       tool=name, ticket=args.ticket_id)
        return {"error": "not found"}
    return {"closed": args.ticket_id}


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
            # FIX: pass the session user; never trust the model for it
            result = run_tool(user, call["name"], call["arguments"])
            messages.append({"role": "tool", "name": call["name"],
                             "content": json.dumps(result)})
    return {"reply": "Sorry, I could not finish that."}
