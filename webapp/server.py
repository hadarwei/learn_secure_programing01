"""A small "real-looking" service-desk web app for the live demo.

It is an ordinary server-rendered site (login, tickets, search, help
chat, status page). Behind it, every request is forwarded to the demo's
station servers, so the audience experiences the vulnerabilities as
normal users of a normal app. The presenter switches between the
vulnerable and fixed servers with a hidden panel (press P).

Stdlib only, no internet, bound to 127.0.0.1. Station code is untouched.
"""
import html
import json
import os
import re
import secrets
import sys
import urllib.error
import urllib.parse
import urllib.request
from http import cookies
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)

import common.db as cdb  # noqa: E402
from ui.server import history_text  # noqa: E402

APP_PORT = 8080
STATIONS = ("s1", "s2", "s3", "s4")
VARIANTS = ("vulnerable", "fixed")
DB_NAMES = {v: f"app_{v}.db" for v in VARIANTS}
USERS = {  # username -> (token, role label)
    "alice": ("tok-alice", "Employee"),
    "bob": ("tok-bob", "Employee"),
    "carol": ("tok-carol", "Support agent"),
    "admin": ("tok-admin", "Administrator"),
}
OWNERS = {1: "alice", 2: "bob", 3: "carol", 4: "admin"}
# FAKE demo passwords, deliberately easy. Checked by this web app only;
# the stations authenticate with the tokens above, and the database's
# password_hash column is separate fake data.
PASSWORDS = {"alice": "alice123", "bob": "bob123",
             "carol": "carol123", "admin": "admin123"}
_OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}))


def backend_ports():
    """(station, variant) -> port, 8300.. (kept away from the other modes)."""
    return {(s, v): 8300 + i * 2 + j
            for i, s in enumerate(STATIONS)
            for j, v in enumerate(VARIANTS)}


def seed():
    """(Re)create the shared databases, one per version."""
    for variant in VARIANTS:
        cdb.DB_PATH = os.path.join(ROOT, "data", DB_NAMES[variant])
        os.environ.pop("SVCDESK_KEEP_DB", None)
        cdb.init_db()


CSS = """
:root{--bg:#f5f6f8;--card:#fff;--ink:#1b2430;--muted:#66717f;--line:#e1e5ea;
--brand:#2f5bea;--brand-ink:#fff;--ok:#067647;--ok-bg:#d1fadf;--warn:#b54708;
--warn-bg:#fef0c7;--bad:#b42318;--bad-bg:#fee4e2;--code:#0f1720}
@media(prefers-color-scheme:dark){:root{--bg:#10151b;--card:#18202a;
--ink:#e8edf3;--muted:#9aa7b6;--line:#2b3644;--brand:#6c8cff;
--brand-ink:#0b1020;--ok:#6ee7a8;--ok-bg:#12382a;--warn:#fdb022;
--warn-bg:#4a2d0a;--bad:#ff8a80;--bad-bg:#4a1d1a}}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--ink);
font:17px/1.5 system-ui,-apple-system,Segoe UI,Roboto,sans-serif}
a{color:var(--brand);text-decoration:none}a:hover{text-decoration:underline}
nav{display:flex;align-items:center;gap:20px;background:var(--card);
border-bottom:1px solid var(--line);padding:10px 28px;position:sticky;top:0}
.brand{font-weight:700;font-size:19px;color:var(--ink)}
.brand span{color:var(--brand)}
nav form.search{flex:1;max-width:460px;display:flex;gap:6px}
nav .sp{flex:1}
nav a{white-space:nowrap}
nav form.search{min-width:0}
nav form.search input{min-width:0}
@media(max-width:900px){nav{gap:12px;padding:10px 16px}
nav .sp{display:none}.user>div:nth-child(2){display:none}}
@media(max-width:640px){nav a[href="/status"]{display:none}
main{padding:18px 16px}}
input,select,button,textarea{font:inherit;padding:8px 12px;
border:1px solid var(--line);border-radius:8px;background:var(--card);
color:var(--ink)}
input:focus,textarea:focus{outline:2px solid var(--brand);outline-offset:1px}
nav form.search input{flex:1}
.btn{background:var(--brand);color:var(--brand-ink);border-color:var(--brand);
font-weight:600;cursor:pointer}
.btn.ghost{background:var(--card);color:var(--ink);border-color:var(--line)}
a.btn{display:inline-block;border:1px solid var(--line);border-radius:8px;text-decoration:none}
.user{display:flex;align-items:center;gap:10px;color:var(--muted);
font-size:15px}
.avatar{width:32px;height:32px;border-radius:50%;background:var(--brand);
color:var(--brand-ink);display:grid;place-items:center;font-weight:700}
main{max-width:980px;margin:0 auto;padding:28px}
h1{font-size:26px;margin:0 0 4px}
.sub{color:var(--muted);margin:0 0 20px}
.card{background:var(--card);border:1px solid var(--line);border-radius:12px;
padding:20px;margin-bottom:18px}
table{width:100%;border-collapse:collapse}
th,td{text-align:left;padding:12px 10px;border-bottom:1px solid var(--line)}
th{color:var(--muted);font-weight:600;font-size:14px}
tr:last-child td{border-bottom:0}
.chip{display:inline-block;padding:2px 10px;border-radius:999px;
font-size:14px;font-weight:600}
.chip.open{background:var(--warn-bg);color:var(--warn)}
.chip.closed{background:var(--ok-bg);color:var(--ok)}
.chip.other{background:var(--line);color:var(--muted)}
.meta{display:flex;gap:28px;flex-wrap:wrap;color:var(--muted);
font-size:15px;margin:6px 0 16px}
.meta b{color:var(--ink)}
.body{white-space:pre-wrap;word-break:break-word}
.empty{color:var(--muted);padding:12px 0}
.alert{border-radius:10px;padding:12px 16px;margin-bottom:16px}
.alert.err{background:var(--bad-bg);color:var(--bad)}
pre.raw{background:var(--code);color:#e6edf3;padding:14px;border-radius:10px;
overflow:auto;white-space:pre-wrap;word-break:break-word;max-height:50vh;
font:14px/1.5 ui-monospace,Menlo,Consolas,monospace}
.login{max-width:400px;margin:9vh auto}
.login .logo{font-weight:700;font-size:26px;text-align:center;
margin-bottom:18px}
.login .logo span{color:var(--brand)}
.login h1{font-size:20px;text-align:center;margin:18px 0 4px}
.login .sub{text-align:center}
.login label{display:block;font-weight:600;font-size:15px;margin:16px 0 6px}
.login input{width:100%}
.login .btn{width:100%;margin-top:22px;padding:11px}
.login .foot{text-align:center;color:var(--muted);font-size:14px;
margin-top:20px}
/* help chat */
#chat-btn{position:fixed;right:24px;bottom:24px;border-radius:999px;
padding:12px 20px;box-shadow:0 6px 20px rgba(0,0,0,.2)}
#chat{position:fixed;right:24px;bottom:84px;width:360px;max-width:92vw;
background:var(--card);border:1px solid var(--line);border-radius:14px;
box-shadow:0 12px 36px rgba(0,0,0,.25);display:none;flex-direction:column}
#chat.open{display:flex}
#chat header{padding:12px 16px;border-bottom:1px solid var(--line);
font-weight:700}
#log{padding:12px 16px;height:300px;overflow:auto;display:flex;
flex-direction:column;gap:8px}
.msg{padding:8px 12px;border-radius:12px;max-width:85%;
white-space:pre-wrap;word-break:break-word;font-size:16px}
.msg.me{align-self:flex-end;background:var(--brand);color:var(--brand-ink)}
.msg.bot{align-self:flex-start;background:var(--bg);border:1px solid var(--line)}
#chat form{display:flex;gap:8px;padding:12px;border-top:1px solid var(--line)}
#chat form input{flex:1;min-width:0}
/* presenter panel: hidden unless P is pressed */
#gear{position:fixed;left:10px;bottom:10px;width:26px;height:26px;opacity:.12;
border-radius:50%;padding:0;cursor:pointer;font-size:14px}
#gear:hover{opacity:.6}
#presenter{position:fixed;left:10px;bottom:46px;width:300px;background:#111;
color:#eee;border-radius:12px;padding:14px;display:none;font-size:15px;
box-shadow:0 10px 30px rgba(0,0,0,.4)}
#presenter.open{display:block}
#presenter h3{margin:0 0 8px;font-size:15px;letter-spacing:.04em}
#presenter .row{display:flex;gap:6px;margin:8px 0}
#presenter button,#presenter a.btn{flex:1;text-align:center;padding:7px;
border-radius:8px;border:1px solid #444;background:#222;color:#eee;
cursor:pointer;font-size:14px}
#presenter button.on{background:#b42318;border-color:#b42318}
#presenter button.on.fx{background:#067647;border-color:#067647}
#presenter small{color:#aaa}
#presenter .creds{margin:10px 0 4px;font-size:14px;color:#ddd}
#presenter .creds code{color:#9fe6b8}
"""

JS = """
const $=(i)=>document.getElementById(i);
addEventListener('keydown',(e)=>{
  if((e.key==='p'||e.key==='P')&&!/INPUT|TEXTAREA|SELECT/.test(
     document.activeElement.tagName)){$('presenter').classList.toggle('open');}
});
$('gear').onclick=()=>$('presenter').classList.toggle('open');
const chatBtn=$('chat-btn');
if(chatBtn){
  chatBtn.onclick=()=>$('chat').classList.toggle('open');
  const log=$('log');
  const add=(who,text)=>{const d=document.createElement('div');
    d.className='msg '+who;d.textContent=text;log.appendChild(d);
    log.scrollTop=log.scrollHeight;};
  add('bot','Hi! I can look up your tickets. What do you need help with?');
  $('chatform').onsubmit=async(e)=>{
    e.preventDefault();
    const box=$('chatmsg');const text=box.value.trim();if(!text)return;
    box.value='';add('me',text);
    try{
      const r=await fetch('/api/chat',{method:'POST',
        headers:{'Content-Type':'application/json'},
        body:JSON.stringify({message:text})});
      const j=await r.json();
      add('bot',r.ok&&j.reply?j.reply:'Sorry, the assistant is unavailable.');
    }catch(err){add('bot','Sorry, the assistant is unavailable.');}
  };
}
"""


def esc(value):
    return html.escape(str(value), quote=True)


def pretty(text):
    """Pretty-print JSON error bodies; make escaped text readable."""
    try:
        text = json.dumps(json.loads(text), indent=2)
    except ValueError:
        return text
    return text.replace("\\n", "\n").replace('\\"', '"')


def chip(status):
    kind = status if status in ("open", "closed") else "other"
    return f'<span class="chip {kind}">{esc(status)}</span>'


def visible_text(body):
    """What a person sees: HTML comments are not rendered (as in any
    markdown/HTML renderer), so hidden text stays hidden to humans."""
    return re.sub(r"<!--.*?-->", "", body, flags=re.S).strip()


_TOKEN = re.compile(r"(<pre\b.*?</pre>|<!--.*?-->|<[^>]+>)", re.S)
_BLOCK = {"html", "head", "body", "nav", "main", "div", "form", "table",
          "tr", "td", "th", "h1", "h2", "h3", "p", "button", "label",
          "select", "option", "title", "header", "section", "a",
          "script", "style"}
_VOID = {"meta", "link", "input", "br", "hr", "img"}


def format_html(doc):
    """Put the page on indented lines so View source and the Network >
    Response tab read like a hand-written page. Text inside <pre> and
    inside an element's own line is never changed."""
    out, depth, same_line = [], 0, False

    def newline():
        out.append("\n" + "  " * depth)

    for piece in _TOKEN.split(doc):
        if not piece:
            continue
        if not piece.startswith("<"):
            if not (piece.isspace() and "\n" in piece):
                out.append(piece)   # drop template-only line breaks
            continue
        if piece.startswith("<pre"):
            newline()
            out.append(piece)
            same_line = False
            continue
        found = re.match(r"</?([a-zA-Z0-9]+)", piece)
        name = found.group(1).lower() if found else ""
        if name in _VOID:
            newline()
            out.append(piece)
            same_line = False
        elif name in _BLOCK and piece.startswith("</"):
            depth -= 1
            if not same_line:
                newline()
            out.append(piece)
            same_line = False
        elif name in _BLOCK:
            newline()
            out.append(piece)
            depth += 1
            same_line = True
        else:
            out.append(piece)
    return "".join(out).lstrip()


class State:
    def __init__(self, ports):
        self.ports = ports
        self.variant = "vulnerable"
        self.sessions = {}


def make_handler(state):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        # ------------------------------------------------------ plumbing
        def user(self):
            jar = cookies.SimpleCookie(self.headers.get("Cookie", ""))
            sid = jar.get("sid")
            return state.sessions.get(sid.value) if sid else None

        def send(self, status, body, ctype="text/html; charset=utf-8",
                 extra=()):
            data = body.encode() if isinstance(body, str) else body
            self.send_response(status)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", "no-store")
            for name, value in extra:
                self.send_header(name, value)
            self.end_headers()
            self.wfile.write(data)

        def redirect(self, location, extra=()):
            self.send(303, "", extra=[("Location", location), *extra])

        def form(self):
            n = int(self.headers.get("Content-Length") or 0)
            raw = self.rfile.read(n).decode() if n else ""
            return {k: v[0] for k, v in urllib.parse.parse_qs(raw).items()}

        def call(self, station, method, path, user=None, body=None,
                 headers=None):
            port = state.ports[(station, state.variant)]
            req = urllib.request.Request(
                f"http://127.0.0.1:{port}{path}", method=method,
                data=body)
            if user:
                req.add_header("Authorization",
                               "Bearer " + USERS[user][0])
            for name, value in (headers or {}).items():
                req.add_header(name, value)
            try:
                with _OPENER.open(req, timeout=15) as resp:
                    return resp.status, resp.read().decode()
            except urllib.error.HTTPError as err:
                return err.code, err.read().decode()
            except urllib.error.URLError:
                return 502, '{"detail": "service unavailable"}'

        # ------------------------------------------------------- layout
        def page(self, title, content, user, status=200, next_path="/"):
            nav = ""
            chat = ""
            if user:
                initial = esc(user[0].upper())
                nav = f"""<nav>
<a class="brand" href="/tickets">Acme <span>Service Desk</span></a>
<a href="/tickets">My tickets</a><a href="/status">Status</a>
<form class="search" action="/search" method="get">
<input name="q" placeholder="Search my tickets" aria-label="search">
<button class="btn" type="submit">Search</button></form>
<div class="sp"></div>
<div class="user"><div class="avatar">{initial}</div>
<div>{esc(user)}<br><small>{esc(USERS[user][1])}</small></div>
<a href="/logout">Sign out</a></div></nav>"""
                chat = """<button class="btn" id="chat-btn">Help</button>
<div id="chat"><header>Support assistant</header><div id="log"></div>
<form id="chatform"><input id="chatmsg" autocomplete="off"
placeholder="Ask about a ticket..." aria-label="message">
<button class="btn" type="submit">Send</button></form></div>"""
            v = state.variant
            creds = "".join(
                f'<div><b>{esc(u)}</b> &nbsp;<code>{esc(PASSWORDS[u])}'
                f'</code></div>' for u in USERS)
            hit = re.fullmatch(r"/tickets/(\d+)", next_path)
            raw = (f'<div class="row"><a class="btn" href="/presenter/raw/'
                   f'{hit.group(1)}">Raw text</a><a class="btn" href='
                   f'"/api/tickets/{hit.group(1)}">API JSON</a></div>'
                   if hit else "")
            def mode_btn(name, fx=""):
                on = "on" + fx if v == name else ""
                return (f'<form method="post" action="/presenter/mode" '
                        f'style="display:contents"><input type="hidden" '
                        f'name="next" value="{esc(next_path)}">'
                        f'<button name="v" value="{name}" '
                        f'class="{on}">{name.title()}</button></form>')
            panel = f"""<button id="gear" title="Presenter (P)">&#9881;
</button><div id="presenter"><h3>PRESENTER</h3>
<div class="row">{mode_btn("vulnerable")}{mode_btn("fixed", " fx")}</div>
<div class="row"><form method="post" action="/presenter/reset"
style="display:contents"><input type="hidden" name="next"
value="{esc(next_path)}"><button>Reset data</button></form>
<a class="btn" href="/presenter/history">Git history</a></div>{raw}
<div class="creds"><small>Demo accounts (username / password)</small>
{creds}</div><small>Press P to hide. Current: {esc(v)}.</small></div>"""
            doc = (f'<!doctype html><html lang="en"><head><meta charset='
                   f'"utf-8"><meta name="viewport" content="width='
                   f'device-width,initial-scale=1"><title>{esc(title)} - '
                   f'Acme Service Desk</title><link rel="icon" '
                   f'href="data:,"><link rel="stylesheet" '
                   f'href="/static/app.css"></head><body>{nav}'
                   f'<main>{content}</main>{chat}{panel}<script '
                   f'src="/static/app.js" defer></script></body></html>')
            self.send(status, format_html(doc))

        def error_page(self, user, status, text, next_path):
            content = (f'<div class="alert err"><b>Something went '
                       f'wrong.</b> Please try again or contact support.'
                       f'</div><div class="card"><small>Details '
                       f'(HTTP {status})</small><pre class="raw">'
                       f'{esc(pretty(text))}</pre></div>')
            self.page("Error", content, user,
                      status if 400 <= status < 500 else 500, next_path)

        def not_found(self, user, next_path, what="Page"):
            self.page("Not found", f'<div class="card"><h1>{esc(what)} not '
                      f'found</h1><p class="sub">It may have been moved, '
                      f'or you may not have access.</p><a href="/tickets">'
                      f'Back to my tickets</a></div>', user, 404, next_path)

        # --------------------------------------------------------- pages
        def login_page(self, error=False, username=""):
            alert = ('<div class="alert err">Incorrect username or '
                     'password.</div>') if error else ""
            self.page(
                "Sign in",
                '<div class="login"><div class="logo">Acme <span>Service '
                'Desk</span></div><div class="card"><h1>Sign in</h1>'
                '<p class="sub">Use your company account.</p>' + alert +
                '<form method="post" action="/login"><label for="u">'
                'Username</label><input id="u" name="username" value="' +
                esc(username) + '" autocomplete="username" autofocus '
                'required><label for="p">Password</label><input id="p" '
                'name="password" type="password" autocomplete='
                '"current-password" required><button class="btn" '
                'type="submit">Sign in</button></form></div>'
                '<div class="foot">Acme Corp. For internal use only.'
                '</div></div>', None, 401 if error else 200)

        def tickets(self, user):
            status, text = self.call("s1", "GET", "/tickets", user)
            if status != 200:
                return self.error_page(user, status, text, "/tickets")
            rows = json.loads(text)
            body = "".join(
                f'<tr><td>#{r["id"]}</td><td><a href="/tickets/{r["id"]}">'
                f'{esc(r["title"])}</a></td><td>{chip(r["status"])}</td>'
                f'</tr>' for r in rows) or \
                '<tr><td colspan="3" class="empty">No tickets.</td></tr>'
            self.page("My tickets", f'<h1>My tickets</h1><p class="sub">'
                      f'Requests you have opened with IT.</p><div '
                      f'class="card"><table><tr><th>ID</th><th>Title</th>'
                      f'<th>Status</th></tr>{body}</table></div>', user,
                      next_path="/tickets")

        def ticket(self, user, tid):
            here = f"/tickets/{tid}"
            status, text = self.call("s1", "GET", here, user)
            if status in (401, 403, 404):
                return self.not_found(user, here, "Ticket")
            if status != 200:
                return self.error_page(user, status, text, here)
            t = json.loads(text)
            owner = OWNERS.get(t["owner_id"], f'user {t["owner_id"]}')
            self.page(f'Ticket #{t["id"]}', f'<p class="sub"><a href='
                      f'"/tickets">&larr; My tickets</a></p><div '
                      f'class="card"><h1>{esc(t["title"])}</h1><div '
                      f'class="meta"><span>Ticket <b>#{t["id"]}</b></span>'
                      f'<span>Status {chip(t["status"])}</span><span>'
                      f'Opened by <b>{esc(owner)}</b></span></div><div '
                      f'class="body">{esc(visible_text(t["body"]))}</div>'
                      f'</div><a class="btn ghost" style="padding:8px 14px"'
                      f' href="/tickets/{tid}/attachments">Attachments</a>'
                      # Demo only: fire the JSON API in the background so it
                      # shows up in Network by default (filter: Fetch/XHR),
                      # with no extra click. The page itself is still
                      # server-rendered from this same data; this call's
                      # result is not used for rendering.
                      f'<script>fetch("/api/tickets/{tid}")</script>',
                      user, next_path=here)

        def attachments(self, user, tid):
            here = f"/tickets/{tid}/attachments"
            status, text = self.call("s4", "GET", here, user)
            if status != 200:
                return self.error_page(user, status, text, here)
            files = json.loads(text)
            items = "".join(f'<tr><td>{esc(f["filename"])}</td><td>'
                            f'{esc(f["size"])}</td></tr>' for f in files) \
                or '<tr><td class="empty">No attachments.</td></tr>'
            self.page("Attachments", f'<p class="sub"><a href="/tickets/'
                      f'{tid}">&larr; Ticket #{tid}</a></p><div class='
                      f'"card"><h1>Attachments</h1><table>{items}</table>'
                      f'</div>', user, next_path=here)

        def search(self, user, query):
            q = query.get("q", [""])[0]
            sort = query.get("sort", ["created"])[0]
            qs = urllib.parse.urlencode({"q": q, "sort": sort})
            here = "/search?" + qs
            status, text = self.call("s2", "GET", "/search?" + qs, user)
            if status != 200:
                return self.error_page(user, status, text, here)
            rows = json.loads(text)
            items = "".join(
                f'<tr><td>#{r["id"]}</td><td><a href="/tickets/{r["id"]}">'
                f'{esc(r["title"])}</a></td><td>{chip(r["status"])}</td>'
                f'</tr>' for r in rows) or \
                '<tr><td colspan="3" class="empty">No matching tickets.' \
                '</td></tr>'
            opts = "".join(
                f'<option value="{o}"{" selected" if o == sort else ""}>'
                f'{o}</option>' for o in ("created", "title", "status"))
            self.page("Search", f'<h1>Search</h1><p class="sub">Results '
                      f'for &ldquo;{esc(q)}&rdquo;</p><form action='
                      f'"/search" style="margin-bottom:14px"><input '
                      f'name="q" value="{esc(q)}"> <select name="sort">'
                      f'{opts}</select> <button class="btn">Search</button>'
                      f'</form><div class="card"><table><tr><th>ID</th>'
                      f'<th>Title</th><th>Status</th></tr>{items}</table>'
                      f'</div>', user, next_path=here)

        def status_page(self, user, result=None):
            note = ""
            if result:
                code, text = result
                if code == 200:
                    rows = json.loads(text)
                    note = '<div class="card"><h1>Ticket counts</h1><table>' \
                        + "".join(f'<tr><td>{esc(k)}</td><td>{esc(v)}</td>'
                                  f'</tr>' for k, v in rows.items()) \
                        + '</table></div>'
                elif code == 401:
                    note = '<div class="alert err">Access denied: the ' \
                           'service key was rejected.</div>'
                else:
                    return self.error_page(user, code, text, "/status")
            self.page("Status", f'<h1>Service status</h1><p class="sub">'
                      f'Internal diagnostics for operations staff.</p>'
                      f'{note}<div class="card"><form method="post" action='
                      f'"/status"><label>Service key<br><input name="key" '
                      f'style="width:100%;margin:6px 0 12px" placeholder='
                      f'"svcdesk_live_..."></label><button class="btn">'
                      f'Check status</button></form></div>', user,
                      next_path="/status")

        # ------------------------------------------------------ dispatch
        def do_GET(self):
            url = urllib.parse.urlparse(self.path)
            path, query = url.path, urllib.parse.parse_qs(url.query)
            user = self.user()
            if path == "/static/app.css":
                return self.send(200, CSS.strip() + "\n",
                                 "text/css; charset=utf-8")
            if path == "/static/app.js":
                return self.send(200, JS.strip() + "\n",
                                 "text/javascript; charset=utf-8")
            if path == "/login":
                return self.login_page()
            if path == "/logout":
                sid = cookies.SimpleCookie(
                    self.headers.get("Cookie", "")).get("sid")
                if sid:
                    state.sessions.pop(sid.value, None)
                return self.redirect("/login", [
                    ("Set-Cookie", "sid=; Max-Age=0; Path=/")])
            if not user:
                if path.startswith("/api/"):
                    return self.send(401, '{"detail": "sign in"}',
                                     "application/json")
                return self.redirect("/login")
            if path == "/":
                return self.redirect("/tickets")
            m = re.fullmatch(r"/api/tickets/(\d+)", path)
            if m:   # the JSON API behind the pages (what a mobile app uses)
                code, text = self.call("s1", "GET",
                                       f"/tickets/{m.group(1)}", user)
                try:
                    text = json.dumps(json.loads(text), indent=2)
                except ValueError:
                    pass
                return self.send(code, text, "application/json")
            if path == "/tickets":
                return self.tickets(user)
            m = re.fullmatch(r"/tickets/(\d+)", path)
            if m:
                return self.ticket(user, m.group(1))
            m = re.fullmatch(r"/tickets/(\d+)/attachments", path)
            if m:
                return self.attachments(user, m.group(1))
            if path == "/search":
                return self.search(user, query)
            if path == "/status":
                return self.status_page(user)
            if path == "/presenter/history":
                return self.page("Git history", f'<h1>Git history</h1><p '
                                 f'class="sub">git log -p -S svcdesk_live_'
                                 f'</p><pre class="raw">'
                                 f'{esc(history_text())}</pre>', user,
                                 next_path="/presenter/history")
            m = re.fullmatch(r"/presenter/raw/(\d+)", path)
            if m:
                code, text = self.call("s1", "GET", f"/tickets/{m.group(1)}",
                                       user)
                shown = json.loads(text).get("body", text) \
                    if code == 200 else text
                return self.page("Raw ticket", f'<h1>Raw ticket text</h1>'
                                 f'<p class="sub">Everything the support '
                                 f'bot would read, including content a '
                                 f'person cannot see.</p><pre class="raw">'
                                 f'{esc(shown)}</pre>', user,
                                 next_path=self.path)
            self.not_found(user, "/tickets")

        def do_POST(self):
            path = urllib.parse.urlparse(self.path).path
            if path == "/login":
                form = self.form()
                name = form.get("username", "").strip().lower()
                expected = PASSWORDS.get(name)
                given = form.get("password", "")
                if expected is None or not secrets.compare_digest(
                        given.encode(), expected.encode()):
                    return self.login_page(error=True, username=name)
                sid = secrets.token_hex(16)
                state.sessions[sid] = name
                return self.redirect("/tickets", [(
                    "Set-Cookie",
                    f"sid={sid}; Path=/; HttpOnly; SameSite=Lax")])
            if path in ("/presenter/mode", "/presenter/reset"):
                form = self.form()
                if path == "/presenter/mode" and form.get("v") in VARIANTS:
                    state.variant = form["v"]
                if path == "/presenter/reset":
                    seed()
                nxt = form.get("next", "/")
                if not nxt.startswith("/") or nxt.startswith("//"):
                    nxt = "/"
                return self.redirect(nxt)
            user = self.user()
            if not user:
                if path == "/api/chat":
                    return self.send(401, '{"detail": "sign in"}',
                                     "application/json")
                return self.redirect("/login")
            if path == "/api/chat":
                n = int(self.headers.get("Content-Length") or 0)
                body = self.rfile.read(n)
                code, text = self.call(
                    "s3", "POST", "/chat", user, body,
                    {"Content-Type": "application/json"})
                return self.send(code, text, "application/json")
            if path == "/status":
                key = self.form().get("key", "")
                return self.status_page(user, self.call(
                    "s4", "GET", "/admin/diagnostics", None,
                    headers={"X-Api-Key": key}))
            self.not_found(user, "/tickets")

    return Handler


def serve(ports, port=APP_PORT):
    server = ThreadingHTTPServer(("127.0.0.1", port),
                                 make_handler(State(ports)))
    server.serve_forever()
