# Station 4 - Secrets and error handling

**Slides:** 13 (key), 14 (error handler), 15 (fix) - snippets
`s4-code-a`, `s4-code-b`, `s4-fix`

## (a) Question to ask the audience
> "A teammate notices the API key in `config.py` and pushes a commit that
> deletes it. Is the key safe now? And what does a user see when our
> database throws an error?"

## (b) What the reveal shows
This section describes the **terminal/scripted** version
(`python demo.py s4`) - useful for rehearsing or as a backup. For
presenting live in the browser, skip to **Demo flow (live)** below,
which tells the same story through the app.

Run `python demo.py s4`. Three steps:

1. **History remembers.** The script builds a tiny throwaway git repo
   (3 commits, last one "move API key to environment variable") and runs
   `git log -p -S svcdesk_live_`. The key appears in the old commit.
2. **The leaked key still works** against the vulnerable server
   (`/admin/diagnostics` -> `200`). Against the fixed server it returns
   `401`: the real key now lives in the environment, and the old one was
   **rotated** - that is the actual remediation, not the deletion.
3. **Errors talk too.** `/tickets/1/attachments` hits a table that was
   never migrated. The vulnerable server returns the SQL statement, its
   parameters, the exception type and a full stack trace with file
   paths. The fixed server returns `{"error": "Internal error",
   "request_id": ...}`; the same detail is in the **server log** (you can
   see it in the terminal running the demo).

## (c) Why developers write it this way
- A literal key is the fastest way to get an integration working; "I'll
  move it later" never gets scheduled.
- Verbose errors are genuinely useful in development, and a global
  debug handler is often left on in production because nothing breaks.
- Wrapping the DB error with the SQL "to help debugging" feels
  responsible. It is, as long as it goes to a log and not to the user.

## (d) Take-home rule
**Secrets live in the environment or a secrets manager, never in source
or history (and once exposed they must be rotated); clients get generic
errors while the details stay in server logs.**

## Demo flow (live)

**Where does each part actually happen?** This is the thing to get
straight before presenting: *everything the audience needs to see is in
the browser.* The terminal (where `python demo.py app` is running) is
the stand-in for "the server's own log" - a real operations team would
look at a log file or a monitoring tool, not a terminal, but the idea is
the same: detail that must never reach the client still has to go
*somewhere*, and that somewhere is server-side.

| What | Browser (client) | Terminal (server log) |
|---|---|---|
| Vulnerable error page | full SQL, params, exception type, stack trace | the server also logs its own copy of the same traceback - this is just uvicorn logging every server error, vulnerable or fixed, it is not part of the fix |
| Fixed error page | only `{"error": "Internal error", "request_id": "..."}` | the full traceback **plus** one line tagged `request <request_id> failed`, which is the piece that only exists in the fixed code and is what lets support match a user's report to a log entry |
| Git history / leaked key / Status page | everything - these are ordinary pages, nothing is terminal-only | not involved |

**The one real point about the terminal:** do not say "the detail only
shows up in the terminal for Fixed" - a traceback appears in the
terminal either way, because the server always logs its own errors, in
both versions. What actually changes with the fix is **what goes back to
the browser**. The terminal is there to show *where* the vulnerable
version's detail should have stayed in the first place, and to show the
`request_id`-tagged line that makes server-side logging actually useful
for support instead of just noise.

**Before you start**
- Run `python demo.py app` (add `--port 9090` if port 8080 is taken) and
  open <http://127.0.0.1:8080>. Keep the terminal visible throughout this
  station - it is part of the demo, not just diagnostics.
- Press **P**: the panel should show **Vulnerable** highlighted. Press P
  again to hide it. (If a previous station changed data, click **Reset
  data** in the same panel.)
- Sign in as `alice` / `alice123`.

This flow deliberately shows the fix *before* the git-history reveal:
by the time you ask "is this enough?", the audience has already seen
`fixed.py`'s current source with no key in it, so the question is live,
not rhetorical. A pleasant side effect - checked in the code, see the
note after step 7 - is that once you reach that point, git history is
genuinely the *only* way left to get the key: reading the current
source (the thing that gave it away in step 1) no longer works.

**Steps**
1. **Break something.** Open any ticket and click **Attachments**. The
   error page shows the SQL statement, its parameters, the exception
   type and a stack trace with file paths. *Say:* "A missing table. The
   user now knows our internals."
2. **Show the packet.** F12 > Network > the `/tickets/1/attachments`
   request: status `500`, and the body contains the details. *Ask:* "What
   did the user need to know? What did they get?"
3. **Show the vulnerable code.** Slides: `s4-code-a` (the key, in plain
   text, in the current source) and `s4-code-b` (the verbose error
   handler that produced what you just saw).
4. **Switch to Fixed** (P). Repeat step 1 (**Attachments** on any
   ticket): "Internal error" and a `request_id`, nothing else - that is
   the whole response now. Point at the terminal: find the line
   `ERROR:svcdesk:request <id> failed` whose id matches the `request_id`
   the browser just showed. *Say:* "Nothing was hidden from us - it moved
   from the browser to a place only we can see, and it's tagged so
   support can find the right line."
5. **Show the fix.** Slide: `s4-fix`. Point out: no key in this file at
   all now - it is read from `os.environ[...]`.
6. **Ask the audience: "Is this fix sufficient?"** The current code has
   no key and no verbose errors. *Let them answer before revealing.*
7. **Reveal: it is not the full story.** Press P, click **Git history**
   - a link that **navigates to a separate page** (`/presenter/history`),
   it will not appear inline on whatever page you were just on. That
   page's output of `git log -p -S svcdesk_live_` shows the key, inside a
   `diff` block, in the commit titled "Move API key to environment
   variable" - the very commit that "fixed" it. Copy the
   `svcdesk_live_...` key. *Say:* "Deleting it from the current file did
   not remove it from history - and at this point, with the fix already
   shown, this is the only place left where that key still exists in
   this app."
8. **Prove rotation happened.** Click **Status** in the top bar, paste
   the key (still in Fixed mode), press **Check status**: "Access
   denied: the service key was rejected." *Say:* "The old key is dead,
   not because we deleted a line, but because we rotated it."
9. **Contrast, optional.** Press P, switch to **Vulnerable**, open
   **Status** again, paste the same key: the ticket counts appear. *Say:*
   "Same key, same string we just saw rejected. It still works here
   because this version never rotated it - it's the literal string
   sitting in `vulnerable.py` right now." Switch back to Fixed
   afterwards.
10. *(Optional bonus: information disclosure)* In the **Network** tab,
   open the response headers of any request: `Server: BaseHTTP/0.6
   Python/3.13.x` tells an attacker the technology and version. Also
   `Set-Cookie` has `HttpOnly` and `SameSite=Lax` but no `Secure`, because
   the demo uses plain `http`; a real HTTPS site should add it. These are
   not part of the four stations and the demo does not change them.

**Backup:** `python demo.py s4`. This station changes no data.

## Side notes for Q&A
- Rewriting history does not undo exposure: assume anything pushed was
  copied. Rotate first, then clean up.
- Add secret scanning to CI and a pre-commit hook; fail startup when a
  required secret is missing (the fixed code does: `os.environ[...]`).
- The `request_id` lets support correlate a user report to the log line.
- All keys in this repo are fake and for this demo only.
- **Discussion prompt, not demonstrated here:** could station 3's bot
  ever leak `svcdesk_live_...`? In *this* app, no - checked and
  confirmed: the chatbot code and the secrets/diagnostics code share no
  code, no process, no database, and the bot's only tools
  (`get_my_ticket`, `close_my_ticket`) are scoped to tickets, with no
  path to the key or to `/admin/diagnostics`. But ask the class: *"What
  if a future version gave the bot a tool that could read environment
  variables, or call an internal diagnostics API?"* Then the station 3
  injection (hidden instructions in data the bot reads) and this
  station's secret could chain: the same "the tool layer doesn't check
  authorization" flaw from station 3 would let an injected instruction
  reach whatever the bot's tools can reach. The lesson: the blast radius
  of a prompt injection is exactly the set of tools and permissions you
  hand the bot - least privilege (station 3's fix) is also what keeps
  station 4's secrets out of reach.
