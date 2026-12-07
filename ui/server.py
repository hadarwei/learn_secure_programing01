"""Local demo UI (stdlib only, no internet needed).

Serves one HTML page and forwards /api/<vulnerable|fixed>/... to the
matching backend on 127.0.0.1. The station apps are not modified, so the
slide snippets stay exact. Bound to 127.0.0.1 only: a demo tool, never
expose it.
"""
import json
import os
import re
import subprocess
import sys
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
# Ignore any system proxy: we only talk to 127.0.0.1.
_OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}))
FORWARD_HEADERS = ("Authorization", "X-Api-Key", "Content-Type")


def history_text():
    """Build the throwaway repo from station 4 and search it for the key."""
    sys.path.insert(0, os.path.join(ROOT, "stations", "s4_secrets"))
    from mock_history import build
    repo = build()
    out = subprocess.run(
        ["git", "-C", repo, "log", "-p", "--all", "-S", "svcdesk_live_"],
        capture_output=True, text=True, check=True)
    return out.stdout


def make_handler(station, ports):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def _send(self, status, body, ctype="application/json"):
            if isinstance(body, str):
                body = body.encode()
            self.send_response(status)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)

        def _forward(self, variant, path):
            length = int(self.headers.get("Content-Length") or 0)
            data = self.rfile.read(length) if length else None
            req = urllib.request.Request(
                f"http://127.0.0.1:{ports[variant]}{path}",
                data=data, method=self.command)
            for name in FORWARD_HEADERS:
                if self.headers.get(name):
                    req.add_header(name, self.headers[name])
            try:
                with _OPENER.open(req, timeout=15) as resp:
                    status, body = resp.status, resp.read()
            except urllib.error.HTTPError as err:
                status, body = err.code, err.read()
            except urllib.error.URLError:
                status = 502
                body = json.dumps({"detail": "backend not reachable"})
            self._send(status, body)

        def _route(self):
            if self.command == "GET" and self.path == "/":
                with open(os.path.join(HERE, "index.html"), "rb") as f:
                    return self._send(200, f.read(),
                                      "text/html; charset=utf-8")
            if self.path == "/config.json":
                return self._send(200, json.dumps({"station": station}))
            if self.path == "/history":
                return self._send(200, history_text(),
                                  "text/plain; charset=utf-8")
            match = re.match(r"^/api/(vulnerable|fixed)(/.*)$", self.path)
            if match:
                return self._forward(match.group(1), match.group(2))
            self._send(404, json.dumps({"detail": "ui: not found"}))

        do_GET = do_POST = _route

    return Handler


def serve(station, ports, port=8080):
    server = ThreadingHTTPServer(("127.0.0.1", port),
                                 make_handler(station, ports))
    server.serve_forever()
