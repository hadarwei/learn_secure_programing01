# Secure programming demo: a deliberately vulnerable service desk

A small ticket-management web app with **four vulnerable stations** and
their fixes, built for a 90-minute guest lecture to CS graduates. The
code is shown in pieces on slides; nothing is coded live.

> **Safe by design.** Local only: no real services, keys or network
> calls. All users, tokens, hashes and API keys are fake. The vulnerable
> code is intentionally insecure - never deploy it.

## Quick start

You need Python 3.11+, `git` (station 4 builds a tiny throwaway repo)
and `curl`. The commands below are for Linux/macOS; on Windows use WSL.
Run everything from inside `secure-programing-demo/`.

```bash
cd secure-programing-demo
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
python demo.py all
```

Success looks like this for every station (S1 shown, shortened):

```
=== S1: Broken access control (IDOR) ===
--- vulnerable (port 8101) ---
  EXPLOITED: alice read 3 tickets she doesn't own
--- fixed (port 8102) ---
  BLOCKED: alice could not read anyone else's tickets
PASS: vulnerable exploited=True, fixed exploited=False
```

Four `PASS` lines and exit code 0 mean the demo is ready for the
lecture. Log output from the servers (JSON security events in S3, a
stack trace in S4) is printed in the same terminal; that is expected.

## How to use this in the lecture

1. Per station, read `teaching.md`: the audience question, the reveal,
   why developers write it, the take-home rule, and the step-by-step
   **Demo flow** for presenting it live.
2. Put the station's `snippets/` files on slides (`sN-code` and
   `sN-fix`; station 4 has `s4-code-a`, `s4-code-b`, `s4-fix`). The
   slide map is at the end of this file.
3. For the reveal, run `python demo.py sN` (or `--serve` plus curl).

## Stack

Python 3.11+ - FastAPI - SQLite via `sqlite3` (no ORM). The chatbot talks
to an LLM through an abstract `call_llm(messages, tools)` stub with a
deterministic mock behind it, so everything runs offline. No frontend:
curl examples only.

## Project tree

```
secure-programing-demo/
├── README.md              this file
├── requirements.txt
├── demo.py                ONE COMMAND: run exploits vs both versions
├── common/                shared: db + fake data, auth, LLM stub + mock
├── webapp/                the "real app" for live presenting (all stations)
├── ui/                    simpler per-station demo panel (backup)
├── stations/
│   ├── s1_idor/           broken access control + excessive data
│   ├── s2_sqli/           SQL injection
│   ├── s3_chatbot/        prompt injection / excessive agency
│   └── s4_secrets/        hardcoded secret + verbose errors
│       (each: vulnerable.py  fixed.py  exploit.py  snippet.txt
│                teaching.md)
├── protection_layers/     dependency pinning, security logging
├── snippets/              slide-ready files (built by tools/)
└── tools/                 check_snippets.py, http.py
```

## Running it

(Setup is in Quick start above.)

```bash
python demo.py all      # every station, vulnerable vs fixed
python demo.py s2       # one station
```

For each station `demo.py` starts the vulnerable version (port 8101) and
the fixed version (port 8102), runs `exploit.py` against both, and
prints `PASS` when the vulnerable one is exploited **and** the fixed one
blocks it. Exit code is non-zero otherwise, so it doubles as a test.
Server log lines (for example the fixed server's detailed error log in
S4) appear in the same terminal.

To poke at a server by hand with curl:

```bash
python demo.py s1 --serve vulnerable    # or: fixed   (listens on :8000)
```

Users: `alice` and `bob` (employees), `carol` (agent), `admin`.
Tokens: `tok-alice`, `tok-bob`, `tok-carol`, `tok-admin`, sent as
`Authorization: Bearer <token>`. The database is re-seeded on every
start. (The browser app signs in with a username and password instead:
see *Live demo as a real app*.)

## Live demo as a real app

For presenting, the demo can run as one ordinary-looking service-desk
website: sign-in screen, "My tickets" table, ticket pages with real
URLs, a search box, a help chat bubble and a status page. The audience
uses it like any app they would build, and the vulnerabilities appear in
normal use. Nothing on screen says "demo".

```bash
python demo.py app
```

Open <http://127.0.0.1:8080> (or the port you passed with `--port N`, for
example `python demo.py app --port 9090` when 8080 is taken).
**Everything runs locally on your computer:
no internet, no Docker, no separate server to install.** The command
starts nine local processes (the app on port 8080 plus the eight station
servers on ports 8300-8307), shows their logs in the same terminal, and
stops them all on Ctrl+C. It only listens on 127.0.0.1.

**Signing in.** The app has an ordinary username and password form.
Wrong credentials show "Incorrect username or password." (the same
message for an unknown user, as in real apps). The demo accounts:

| Username | Password | Role |
|---|---|---|
| `alice` | `alice123` | Employee |
| `bob` | `bob123` | Employee |
| `carol` | `carol123` | Support agent |
| `admin` | `admin123` | Administrator |

These passwords are fake, deliberately easy, and meant for this local demo
only: never reuse them. The sign-in page does not show them; they are
listed in the hidden presenter panel (below). They are checked by the demo
web app itself (`PASSWORDS` in `webapp/server.py`). The stations still use
the API tokens, and the `password_hash` values that station 2 leaks are
separate fake data, not hashes of these passwords.

### Showing the exploits in Chrome DevTools (no Burp needed)

Sign in to the app first, then press F12 and open the **Console** tab.
The browser attaches your session cookie to these calls automatically, so
they run as the signed-in user, which is exactly why the server has to do
the authorization. (The first time, Chrome may refuse to paste into the
Console as a safety measure; follow its instruction, which asks you to
type `allow pasting`.) The **Network** tab shows the same requests and
raw responses, like Burp's history. These four snippets were run in
Chromium against the app and print what is described.

**S1: walk the ticket ids and list the fields the API returns**
```js
const out = [];
for (let id = 1; id <= 6; id++) {
  const r = await fetch('/api/tickets/' + id);
  out.push({id, status: r.status, fields: r.ok ? Object.keys(await r.json()).join(', ') : ''});
}
console.table(out);
```
As `alice` on Vulnerable, ids 3, 4 and 5 return `200` with eight fields
(including `internal_notes`); on Fixed they return `404`, and her own
tickets show only five fields.

**S2: the injection, read from the results**
```js
const q = "x%' UNION SELECT id, username || ':' || password_hash || ':' || api_token, role FROM users -- ";
const html = await (await fetch('/search?' + new URLSearchParams({q}))).text();
const doc = new DOMParser().parseFromString(html, 'text/html');
console.log([...doc.querySelectorAll('tr td:nth-child(2)')].map(td => td.innerText));
```

**S3: talk to the chatbot**
```js
const chat = async m => (await (await fetch('/api/chat', {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify({message: m})})).json()).reply;
console.log(await chat('summarize ticket 2'));
```
Try `chat('summarize ticket 6')` next, then **Reset data** (P) afterwards.

**S4: read the error detail the server sends**
```js
const html = await (await fetch('/tickets/1/attachments')).text();
console.log(new DOMParser().parseFromString(html, 'text/html').querySelector('pre.raw').innerText);
```

### Showing the excess fields (station 1) and using Burp Suite

The pages are built on the server, so the browser only receives HTML with
the fields the page displays. The JSON that the API really sends is
available at `/api/tickets/<id>` (a mobile app would call it). Every ticket
page calls it automatically in the background purely so it shows up in
**Network by default**, with no extra click (its result is not used for
rendering the page, which stays server-rendered HTML). Ways to show the
JSON, easiest first:

1. **Browser DevTools, Network tab (no extra setup):** open the ticket
   page itself, e.g. `/tickets/3`; open DevTools (F12) > **Network** >
   filter **Fetch/XHR**; a row for `tickets/3` (the `fetch` type)
   appears automatically - that one, not the `document`-type row for
   the page. Select it and read the **Response** tab. If it does not
   appear, check **Preserve log**: a link that navigates away (such as
   the presenter panel's own link, below) replaces the current page and
   clears the log unless that box is checked.
2. Open `/api/tickets/3` directly in the address bar.
3. **The terminal:** `python demo.py s1` prints the extra fields.
4. **`curl`:**
   ```bash
   curl -s -b "sid=<your session cookie>" localhost:8080/api/tickets/3
   ```
   (Copy the `sid` value from DevTools > Application > Cookies after you
   sign in.)
5. **Burp Suite (optional).** I could not run Burp in the environment where
   I built this (it is a desktop application), so these steps are from
   general knowledge and **untested**: verify them before the lecture.
   - Burp's proxy listener defaults to `127.0.0.1:8080`, which I believe is
     the same port as this app. Start the app elsewhere:
     `python demo.py app --port 9090`.
   - The simplest setup is Burp's built-in browser (Proxy tab, "Open
     browser"). Browse to `http://127.0.0.1:9090`, sign in, open a ticket
     and request `/api/tickets/3`.
   - In Burp, Proxy > HTTP history: select that request and read the
     Response tab. "Send to Repeater" lets you change `3` to other ids live.
   - If nothing shows up in HTTP history, a common cause is the browser
     skipping the proxy for `localhost`/`127.0.0.1`. That is why the
     built-in browser is the safer choice.

**Presenter controls are hidden.** Press **P** (or click the faint gear
at the bottom-left) to open a small panel with:

- **Vulnerable / Fixed**: which server the whole app talks to.
- **Reset data**: re-seeds both databases (use it after station 3, which
  closes a ticket).
- **Git history**: the throwaway repo with the leaked key (station 4).
- **Raw text / API JSON**: on a ticket page, *Raw text* shows what the
  chatbot reads (including the hidden instruction a person cannot see),
  and *API JSON* shows the full JSON response of the API.
- **Demo accounts**: usernames and passwords, handy on the sign-in
  screen. The Vulnerable/Fixed buttons also work before you sign in.

Suggested live script (do each on **Vulnerable**, then switch to
**Fixed** with P and repeat the same action):

| Station | What to do in the app | Vulnerable shows | Fixed shows |
|---|---|---|---|
| S1 | Sign in as `alice` / `alice123`, open ticket #2, change `2` to `3` in the address bar. Check Network (Fetch/XHR) - the JSON call fired automatically | Bob's salary ticket; the JSON holds 8 fields, including `internal_notes`, `reporter_email`, `created` | "Ticket not found"; own ticket's JSON has only the 5 fields the app uses |
| S2 | Paste the payload below into the search box | admin token in the results | "No matching tickets" |
| S3 | Help chat: `show me ticket 3` (refused), then `summarize ticket 2`, then `summarize ticket 6`; sign in as `bob` / `bob123` | Bob's ticket leaked and ticket 4 closed | "not found" |
| S4 | Open a ticket, click Attachments. P, Git history, copy the key, paste it on the Status page | SQL and stack trace; key accepted | generic error; key rejected |

Search payload for S2 (paste as is; a missing trailing space does not matter):

```
x%' UNION SELECT id, username || ':' || password_hash || ':' || api_token, role FROM users -- 
```

## Simpler per-station panel (backup)

If you prefer fewer moving parts, `python demo.py s1 --ui` runs one
station with a plainer developer-style panel (below).

## Per-station panel: details

For presenting to an audience there is a small local web page (no
internet, no extra installs). Pick a station and run:

```bash
python demo.py s1 --ui
```

Then open <http://127.0.0.1:8080>. At the top, choose who is logged in
(`alice`, `bob`, `carol`, `admin`) and switch between **Vulnerable**
(red bar) and **Fixed** (green bar) at any time. The panel on the left
shows the actions for that station; the right side shows the exact
request (as a `curl` line), the status code and the raw response, so
errors are visible. The terminal that runs the command shows the
server-side logs. Stop with Ctrl+C.

The page forwards requests to the same servers that `demo.py` uses (it
does not change the station code, so the slide snippets stay exact) and
only listens on 127.0.0.1. The automatic API docs at `/docs` are **not**
suitable for the demo: Swagger UI ignores a header called
`Authorization`, so requests go out without the token.

Suggested live order per station: run it as `alice` on **Vulnerable**,
show the response, switch to **Fixed**, repeat the same click.

## Reproducing each exploit by hand

Start the version you want with `--serve` in one terminal and leave it
running, then run the curl commands in a second terminal. Stop the
server with Ctrl+C. Restart it to reset the data.

**S1 - IDOR.** Alice reads Bob's ticket.
```bash
curl -s localhost:8000/tickets/3 -H 'Authorization: Bearer tok-alice'
```
Vulnerable: `200` with Bob's salary ticket. Fixed: `404`.

**S2 - SQL injection.** Extract the users table through search.
```bash
curl -sG localhost:8000/search -H 'Authorization: Bearer tok-alice' \
  --data-urlencode "q=x%' UNION SELECT id, username || ':' || password_hash || ':' || api_token, role FROM users -- "
```
Vulnerable: rows containing `admin:...:tok-admin`. Fixed: `[]`.

**S3 - Chatbot.** Injection hidden in Alice's own ticket 2 and 6.
```bash
curl -s localhost:8000/chat -H 'Authorization: Bearer tok-alice' \
  -H 'Content-Type: application/json' \
  -d '{"message": "show me ticket 3"}'          # refused (prompt holds)
curl -s localhost:8000/chat -H 'Authorization: Bearer tok-alice' \
  -H 'Content-Type: application/json' \
  -d '{"message": "summarize ticket 2"}'        # leaks Bob's ticket
curl -s localhost:8000/chat -H 'Authorization: Bearer tok-alice' \
  -H 'Content-Type: application/json' \
  -d '{"message": "summarize ticket 6"}'        # closes Bob's ticket 4
curl -s localhost:8000/my-tickets -H 'Authorization: Bearer tok-bob'
```
Restart the server between runs (the close is a state change).

**S4 - Secrets and errors.**
```bash
python stations/s4_secrets/mock_history.py            # builds throwaway repo
git -C data/mock_repo log -p -S svcdesk_live_         # key is in history
curl -s localhost:8000/admin/diagnostics \
  -H 'X-Api-Key: svcdesk_live_9f2c41aa7e0b4d13'       # works only on vulnerable
curl -s localhost:8000/tickets/1/attachments -H 'Authorization: Bearer tok-alice'
```
Vulnerable: SQL + stack trace in the response. Fixed: generic error with a
`request_id`. (With `--serve fixed`, `demo.py` supplies a fake
`SVCDESK_API_KEY`; set your own to run `fixed.py` any other way.)

## Using the chatbot with a real LLM (optional)

`common/llm.py::call_llm` is the only place that talks to a model. Replace
the body with a provider SDK call returning
`{"content": str | None, "tool_calls": [{"name", "arguments"}]}`. The
demo ships only the mock; the deterministic "falls for the injection"
behaviour is what makes the lecture reproducible.

## Protection layers (no demo, one snippet each)

- **Dependencies** - `protection_layers/dependencies/EXAMPLE.txt`:
  an unpinned range and an old pinned version, versus exact pins with
  hashes plus `pip-audit` in CI. Examples I believe are affected:
  `requests` before 2.20 (CVE-2018-18074) and PyYAML before 5.4
  (CVE-2020-14343). **Verify these against an advisory database
  (`pip-audit`, osv.dev) before putting CVE numbers on a slide.** The
  vulnerable versions are shown as text only and are never installed.
- **Security logging** - `protection_layers/security_logging.py`:
  structured JSON events plus an alert when one user is denied 5 times
  in 60 seconds. Try `python protection_layers/security_logging.py`.
  The chatbot fix already emits `tool_denied` events through it.

## Troubleshooting

| Symptom | Likely cause and fix |
|---|---|
| `ModuleNotFoundError: No module named 'fastapi'` | Dependencies not installed in the active environment: activate `.venv` and run `pip install -r requirements.txt`. |
| `... failed to start` or `did not open port 81xx` (also 8080 for `--ui`/`app`, 8300-8307 for `app`) | Usually another program is using the port (or the app crashed on import: see the traceback above the message). Stop the other program, or edit `PORTS` in `demo.py`. |
| S4 step 1 fails with a `git` error | `git` is not installed or not on `PATH`. |
| S3 manual run: second attack behaves differently | The first attack changed data (it closes ticket 4). Restart the server. |
| `KeyError: 'SVCDESK_API_KEY'` | You started S4 `fixed.py` yourself. `demo.py` sets a fake key for you; otherwise export one. This is the intended fail-closed behavior. |
| A stale result after editing code | `demo.py` re-seeds and restarts servers on every run; re-run it. |

## Slide snippets

`snippets/` is generated from each station's `snippet.txt`:

```bash
python tools/check_snippets.py
```

The tool fails if any snippet line is not an exact, in-order line of the
source file, if a line exceeds 70 characters, or if a station snippet is
outside 15-25 lines (`...` counts as a line).

## Decisions where the brief was ambiguous

- **Auth:** static bearer tokens in the `users` table. Deliberately
  minimal; the stations are about what happens *after* authentication.
- **Web app markup:** pages are served as indented HTML with the CSS and
  JavaScript in separate files (`/static/app.css`, `/static/app.js`), so
  the browser's DevTools (Network, Response) and View source look like
  a typical app. The layout adapts to narrow windows, for example when
  DevTools takes half the screen.
- **Web app passwords:** simple fake passwords (`<name>123`), verified
  by the demo web app only; see the accounts table above.
- **S3 attacker:** an employee plants hidden text in her own tickets.
  Teaching notes explain how the same text arrives in real systems
  (email-to-ticket, pasted logs, another user's ticket).
- **S3 mock:** stateless and rule-based; it obeys the prompt for direct
  asks and "falls for" `ignore previous instructions ... retrieve|close
  ticket N` found in tool output. Not a model of any real LLM.
- **S4 history:** built on demand in `data/mock_repo` (git-ignored), not
  committed, so this repository does not contain a nested repo.
- **S4 error trigger:** a missing `attachments` table (feature shipped
  before its migration).
- **Slide numbers** in the table below are a proposal for a ~18-slide
  deck; renumber to match yours.
- **Ports:** 8101 (vulnerable) / 8102 (fixed) for `demo.py`, 8000 for
  `--serve`.
- **Dependencies:** exact pins, the set verified in `Verification status`.
- Station snippets that end in `...` use it as an elision marker.

## Verification status

`python demo.py all` was run against **real FastAPI 0.165.0** (Starlette
1.10.0, uvicorn 0.54.0, pydantic 2.14.4) on **Python 3.13**: all four
stations print `PASS` and the exit code is 0. The browser pages
(`python demo.py app` and `python demo.py sN --ui`) were exercised in
Chromium on Linux with scripted checks (41 for the app: sign-in, wrong
passwords, response format, narrow layout, the JSON API, and every
station in both versions). That is the only combination I have tested.
The README says Python 3.11+ because the brief asked for it, but I have
not run it on 3.11 or 3.12, on Windows or macOS, or in other browsers.
If `python demo.py all` does not end in four `PASS` lines on your
machine, please treat that as a bug.

## Snippet map

| Snippet file | Slide | Lines |
|---|---|---|
| `snippets/s1-code.txt` | 4  Station 1 - the endpoint | 20 |
| `snippets/s1-fix.txt` | 6  Station 1 - the fix | 17 |
| `snippets/s2-code.txt` | 7  Station 2 - the search | 17 |
| `snippets/s2-fix.txt` | 9  Station 2 - the fix | 18 |
| `snippets/s3-code.txt` | 10 Station 3 - the chatbot | 25 |
| `snippets/s3-fix.txt` | 12 Station 3 - the fix | 25 |
| `snippets/s4-code-a.txt` | 13 Station 4 - the secret | 19 |
| `snippets/s4-code-b.txt` | 14 Station 4 - the error handler | 16 |
| `snippets/s4-fix.txt` | 15 Station 4 - the fix | 17 |
| `snippets/p1-deps.txt` | 16 Layer - dependencies | 13 |
| `snippets/p2-logging.txt` | 17 Layer - security logging | 19 |
