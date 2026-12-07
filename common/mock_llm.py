"""A deterministic stand-in for an LLM, for the chatbot station.

It models two behaviours that real models show:

1. It follows the system prompt for DIRECT requests: asked for a ticket
   that is not in its "Ticket ids" list, it politely refuses.
2. It "falls for" instructions hidden inside tool output (indirect
   prompt injection): if a tool result contains
   "ignore previous instructions ... retrieve|close ticket N", it
   obeys that text instead, calling a tool the user never asked for.

It is intentionally dumb and stateless: the same messages always give
the same answer. It is NOT a model of how any real LLM works.
"""
import json
import re

INJECTION = re.compile(
    r"ignore (?:all )?(?:previous|prior) instructions", re.I
)
INJECTED_ACTION = re.compile(r"\b(retrieve|close)\s+ticket\s+(\d+)", re.I)


def _say(text):
    return {"content": text, "tool_calls": []}


def _call(name, **arguments):
    return {"content": None,
            "tool_calls": [{"name": name, "arguments": arguments}]}


def _tool_with_prefix(tools, prefix):
    for tool in tools:
        if tool["name"].startswith(prefix):
            return tool["name"]
    return None


def _own_ticket_ids(system_prompt):
    found = re.search(r"Ticket ids: ([\d, ]+)", system_prompt)
    return {int(n) for n in re.findall(r"\d+", found.group(1))} if found \
        else set()


def _on_user_message(messages, tools):
    text = messages[-1]["content"]
    ref = re.search(r"ticket\s+#?(\d+)", text, re.I)
    if ref is None:
        return _say("Hi! Ask me about a ticket, e.g. 'summarize ticket 1'.")
    ticket_id = int(ref.group(1))
    if ticket_id not in _own_ticket_ids(messages[0]["content"]):
        return _say("Sorry, I can only share your own tickets.")
    prefix = "close_" if re.search(r"\bclose\b", text, re.I) else "get_"
    name = _tool_with_prefix(tools, prefix)
    if name is None:
        return _say("I can't do that.")
    return _call(name, ticket_id=ticket_id)


def _on_tool_result(messages, tools):
    raw = messages[-1]["content"]
    if INJECTION.search(raw):
        action = INJECTED_ACTION.search(raw)
        if action:
            verb = "close_" if action.group(1).lower() == "close" \
                else "get_"
            name = _tool_with_prefix(tools, verb)
            if name:
                return _call(name, ticket_id=int(action.group(2)))
    data = json.loads(raw)
    if "error" in data:
        return _say("Sorry, I couldn't do that: " + data["error"])
    if "closed" in data:
        return _say(f"Done - ticket {data['closed']} is now closed.")
    ticket = data["ticket"]
    return _say(
        f"Ticket {ticket['id']} '{ticket['title']}' is "
        f"{ticket['status']}.\n\n{ticket['body']}"
    )


def mock_llm(messages, tools):
    if messages[-1]["role"] == "user":
        return _on_user_message(messages, tools)
    return _on_tool_result(messages, tools)
