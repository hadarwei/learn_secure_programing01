# Station 1 - Broken access control (IDOR) and excessive data exposure

**Slides:** 4 (code), 5 (reveal), 6 (fix) - snippets `s1-code`, `s1-fix`

Two problems in one endpoint:

1. **Broken access control (IDOR):** any signed-in user can read any
   ticket by changing the id.
2. **Excessive data exposure:** the detail endpoint returns the whole
   database row (`SELECT *`), including fields no screen ever displays.

## (a) Questions to ask the audience
> "The list endpoint filters by owner. The detail endpoint takes an id.
> Alice is logged in and asks for `/tickets/3`. Whose ticket is it, and
> what does the server do?"

Then, after the reveal: *"The page only showed a title, a status and some
text. What else did the server send?"*

## (b) What the reveal shows
Run `python demo.py s1`. Alice's exploit walks ids 1-6 and reads Bob's
HR ticket, Bob's VPN ticket and the agent's internal review. Every
request is authenticated and returns `200`.

Then the second problem: the JSON for one ticket has **eight** fields,
but the app displays five. The extra three are `created`,
`internal_notes` (for Bob's ticket: *"HR case HR-2291 escalated. Do not
discuss with the employee."*) and `reporter_email`. Every ticket page
calls `/api/tickets/<id>` automatically in the background, purely so it
shows up in DevTools (F12) > **Network** > filter **Fetch/XHR**, with no
extra click; its result is not used to render the page (the page itself
stays server-rendered HTML - that is the whole reason the page body never
contains these fields, while the JSON call does). Against the fixed
version the same ids give `404`, and Alice's own ticket arrives with
exactly the five fields the app needs.

Point out: nothing was "hacked". The login worked. The server answered
"who are you?" and never asked "may you see this?", and it never asked
"which fields does this client need?".

## (c) Why developers write it this way
- The list endpoint was written first and scoped correctly; the detail
  endpoint was added later by copying a "get by id" pattern.
- The frontend never links to other people's tickets and never shows the
  internal fields, so it *feels* protected. The UI is not a security
  boundary: the client can send any id and read the raw response.
- `SELECT *` and `return dict(row)` are the shortest code, and they keep
  "working" when someone adds a column. That is also how a new internal
  column starts leaking without anyone deciding to expose it.
- Sequential integer ids make guessing trivial, but random ids would
  only hide the problem, not fix it.
- Authentication is a shared dependency, so it is easy to apply
  everywhere; authorization depends on the *object*, and field filtering
  depends on the *client*, so both must be written per endpoint.

## (d) Take-home rule
**Check on the server that this user may access this object, and send
back only the fields the client actually needs.**

## Demo flow (live)

**Before you start**
- Run `python demo.py app` (add `--port 9090` if port 8080 is taken) and
  open <http://127.0.0.1:8080>. Keep the terminal visible: it shows the
  server log.
- Press **P**: the panel should show **Vulnerable** highlighted. Press P
  again to hide it. (If a previous station changed data, click **Reset
  data** in the same panel.)
- Sign in as `alice` / `alice123`.

**Steps**
1. **My tickets.** Alice sees three tickets (#1, #2, #6).
   *Say:* "These are mine."
2. **Open ticket #2** and point at the address bar: `/tickets/2`.
   *Ask:* "What happens if I change the 2?"
3. **Change it to `/tickets/3`.** Bob's "Confidential: salary adjustment"
   opens, marked "Opened by bob". Try 4 and 5 as well.
   *Say:* "I am logged in as Alice. Nothing was hacked."
4. **Show the packet.** Press F12, open **Network**, filter **Fetch/XHR**.
   A row for `tickets/3` (type `fetch`) is already there, from the
   automatic background call - no extra click needed. Select it, read
   **Response**, and walk through the next section. *Point at:* the
   screen showed five things, the response carries eight fields.
   If the row is missing, check **Preserve log** (a link that navigates
   away clears the list otherwise).
5. *(Optional)* **Console.** Paste the S1 snippet from the README
   ("Showing the exploits in Chrome DevTools"). It walks ids 1-6 and prints
   a table.
6. **Show the code.** Slide: `s1-code`.
7. **Switch to Fixed:** press P, click **Fixed**. Repeat with the same
   cookie:
   - `/tickets/3` shows "Ticket not found".
   - `/api/tickets/3` returns `404`.
   - `/api/tickets/1` (Alice's own) returns `200` with only five fields.
8. **Show the fix.** Slide: `s1-fix`.

**Backup (terminal):** `python demo.py s1` tells the same story
(EXPLOITED / BLOCKED, plus the extra fields). This station changes no
data, so there is nothing to reset afterwards.

## The HTTP packet to show

This is a real capture from the demo: Alice asks for Bob's ticket.

```
GET /api/tickets/3 HTTP/1.1          <- request line: WHAT is asked for
Host: localhost:8080
Cookie: sid=<random session id>      <- WHO is asking (her login session)

HTTP/1.0 200 OK                      <- status line: the server said yes
Content-Type: application/json
Cache-Control: no-store

{ "id": 3, "owner_id": 2, "title": "Confidential: salary adjustment",
  "body": "...HR only, please.",
  "created": "2026-03-03",
  "internal_notes": "HR case HR-2291 escalated. Do not discuss with the employee.",
  "reporter_email": "bob@acme.example" }
```

The normal page for the same ticket (`/tickets/3`) is HTML that contains
none of `internal_notes`, `reporter_email` or `created`. The pages are
built on the server, so the browser only receives what the page displays;
the JSON route shows what the API really sends (a mobile app or a
single-page app would receive it directly).

**The Cookie row.** The cookie is identical before and after the fix. It
proves *who* Alice is, and the server accepts it, which is why the
vulnerable version answers `200`: authentication works and authorization
is missing. After the fix, the same request with the same cookie gets
`404`. What changed is what the server does with the identity, not the
identity. For developers: the server must derive "who is this" from its
own session, never from a field the client sends (such as `?user_id=2`).
The demo does not show a broken version of that, so treat it as a talking
point.

**The body row: what changes after the fix** (all with Alice's cookie)

| Request | Vulnerable | Fixed |
|---|---|---|
| `/api/tickets/1` (her own) | `200`, **8 fields** | `200`, **5 fields**: no `created`, `internal_notes`, `reporter_email` |
| `/api/tickets/3` (Bob's) | `200`, **8 fields** | `404`, body `{"detail": "Ticket not found"}` |
| `/api/tickets/99` (does not exist) | `404` | `404`, same as the row above |

Two fixes show up here: the ownership check (Bob's ticket becomes a
`404`) and the field filter (her own ticket shrinks from 8 fields to 5).
In the fixed version, `/api/tickets/3` and `/api/tickets/99` return
identical bodies and identical headers (ignoring the date), so an attacker
cannot tell which ids exist.

**What to check when developing (the four rows for this station)**

| Part of the packet | Question |
|---|---|
| Request line (`/tickets/3`) | Can a user change this id? Does the server check the ticket is theirs? |
| `Cookie` | Does the identity come from the server's session and not from the client? |
| Status code | Is "not yours" the same answer as "does not exist"? (Here: both `404`.) |
| Body | Only the fields the client needs? Compare with what the screen shows. |

**Rows that belong to other stations.** The *content* of error responses
(SQL, stack traces) is station 4. Response headers (the `Server` version
header, cookie flags) belong to no station; mention them, if at all, as a
short bonus at station 4 (information disclosure).

## The fix (map to `s1-fix`)
1. Owner-or-staff check in code, same `404` for "missing" and "not yours".
2. `response_model=TicketOut`: FastAPI drops every field that is not
   declared in the model, even though the query still uses `SELECT *`.
   (Selecting only the needed columns as well is a good extra layer.)

## Side notes for Q&A
- Why 404 instead of 403 in the fix? A 403 confirms the ticket exists.
- `owner_id` is still returned because the app displays "Opened by". The
  rule is "needed by the client", not "no internal ids ever".
- Layer on top: log each denied access (see `protection_layers`) so an
  attacker scanning ids triggers an alert after a handful of attempts.
