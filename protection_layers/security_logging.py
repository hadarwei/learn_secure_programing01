"""Structured security events + an alert on repeated denied access."""
import json
import logging
import sys
import time
from collections import defaultdict, deque

logger = logging.getLogger("security")
if not logger.handlers:
    handler = logging.StreamHandler(sys.stderr)
    handler.setFormatter(logging.Formatter("%(message)s"))
    logger.addHandler(handler)
    logger.setLevel(logging.INFO)
    logger.propagate = False

WINDOW_SECONDS = 60
THRESHOLD = 5
_recent = defaultdict(deque)


def security_event(event, **fields):
    now = time.time()
    logger.warning(json.dumps({"ts": round(now, 3), "event": event,
                               **fields}))
    who = fields.get("user", "unknown")
    hits = _recent[who]
    hits.append(now)
    while hits and now - hits[0] > WINDOW_SECONDS:
        hits.popleft()
    if len(hits) == THRESHOLD:
        logger.critical(json.dumps({
            "event": "ALERT_repeated_denied_access",
            "user": who, "count": len(hits),
            "window_seconds": WINDOW_SECONDS,
        }))


if __name__ == "__main__":
    for ticket in range(1, 7):
        security_event("access_denied", user="alice", ticket=ticket)
