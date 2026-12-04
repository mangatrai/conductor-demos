# v2: chat page on the API Gateway

The v1 chat in a web page. The browser calls the Orkes API Gateway directly; there is no backend of our own.
One POST runs the v1 workflow `convo_v1_chat_turn` once and returns its output.

```
browser ──POST /chat {sessionId, prevExecutionId, message}──▶ Orkes API Gateway ──▶ convo_v1_chat_turn
        ◀──────────── {reply, history, executionId, ...} ────────────────────────────┘
```

v2 adds no workflow. Memory works exactly as in v1: each turn reads the previous turn's execution by id.

## Prerequisites

- Everything from [v1](../v1/README.md#prerequisites), with `convo_v1_chat_turn` registered.
- API Gateway on your cluster (Orkes UI → API Gateway).
- Python 3.10 or later, only to serve the page and run the smoke test.

## Install

1. In the Orkes UI, set up the gateway:

   | What | Setting |
   | --- | --- |
   | Authentication | API key auth config, for example `wealth-advisor-key`, tied to an application that can run `convo_v1_chat_turn`. Copy the key it shows. |
   | Service | `wealth-advisor`, base path `/api/v1/wealth-advisor`, with the auth config above. |
   | CORS | Allowed origin: the page's origin, `http://localhost:8720` (or `http://localhost:8700` for the demo site), or `*` to allow both. Methods `POST, OPTIONS`, headers `Authorization, Content-Type`. |
   | Route | `POST /chat` → workflow `convo_v1_chat_turn`, version 1, synchronous, timeout 30 seconds. |

2. Install `requests` for the smoke test:

   ```bash
   pip install requests
   ```

3. Add the route's URL and the key to `.env` at the repository root (git-ignored):

   ```
   CONVO_GATEWAY_URL=https://<your-gateway-host>/api/v1/wealth-advisor/chat
   CONVO_GATEWAY_KEY=<gateway API key>
   ```

## Run

From `convo-agent/`:

| Command | What it does |
| --- | --- |
| `python -m v2.serve` | Serves the page on http://localhost:8720/. Ctrl+C stops it. |
| `python -m v2.smoke` | Automated test through the gateway. Exit code 0 means pass. See [Smoke test](#smoke-test). |

Open **http://localhost:8720/**, not `127.0.0.1:8720`: with a single allowed origin, CORS accepts only that exact origin.
The same page also runs inside the demo site (`python -m demo`, http://localhost:8700/v2/).

To try it:

1. "My client is 55 and wants to retire at 62." Then: "How many years does he have?" The answer is 7.
2. Reload the page. The conversation comes back, and the next message continues it.
3. **New chat** starts a fresh session.

Each reply links to its execution in the Orkes UI. The panel on the right shows the request the browser just sent
(route, masked key, body) and the gateway's answer (status, execution id): there is no server of ours in
between. Inside the demo site it also shows the steps of that execution.

Without the page, the route's cURL from the gateway UI works too:

```bash
curl -X POST "$CONVO_GATEWAY_URL" -H "Authorization: Bearer $CONVO_GATEWAY_KEY" \
     -H "Content-Type: application/json" \
     -d '{"sessionId": "s1", "prevExecutionId": "", "message": "Hi"}'
```

## How it works

| Piece | What it does |
| --- | --- |
| Gateway route `POST /chat` | Checks the API key, starts `convo_v1_chat_turn` with the request body as input, waits for it to finish and returns the workflow output as the response. |
| Gateway CORS | Tells the browser which page origin may call the route. |
| `web/index.html`, `app.js`, `style.css` | The page. It keeps three things in the browser's localStorage: the session id, the last completed execution id and the transcript it shows. |
| `serve.py` | A static file server. It adds `/config.js`, built from `.env`, so the gateway URL and key are not committed to the repository. |

Sending a message:

1. The page disables Send and shows "Thinking…".
2. It POSTs `{sessionId, prevExecutionId, message}` with the key in `Authorization: Bearer <key>`.
3. On success it shows the reply and stores the new `executionId` as the pointer for the next turn.
4. On an error it shows the message and a **Retry** button. The pointer does not move, so a retry continues
   from the last good turn.

The memory the model uses lives in Orkes (the workflow's `history`), not in the browser. The transcript in
localStorage is only for redrawing the page.

## Smoke test

`python -m v2.smoke` calls the gateway the way the page does and prints one line per check:

| Check | What it proves |
| --- | --- |
| Memory across turns | Turn 2 remembers turn 1 through the gateway: "55, retire at 62" → "7 years". |
| Ran `convo_v1_chat_turn` for our session | The route starts the v1 workflow with the request body as input (read back with the SDK). |
| Wrong key rejected | A bad key gets 401 or 403. |
| CORS allows the page origin | A preflight from `http://localhost:8720` is allowed. |
| CORS rejects another origin | With one allowed origin, a preflight from another origin is not allowed. Skipped when the gateway allows `*`. |
| Failed turn has no reply | A turn whose LLM call fails returns no reply, so the page shows an error and keeps its pointer. |
| Page server | `serve.py` serves the page and its config. |

## Known issues

- **The API key is visible in the browser.** Anyone with the page can read it from `/config.js`. Its reach is
  one gateway service, one origin and one route. Rotate it after demos. In production the gateway sits behind
  the company's own login.
- **With one allowed origin, the page must run on exactly that origin.** Another port or host is blocked by CORS.
  To change it, change the allowed origin in the gateway and use `python -m v2.serve --port N`, or allow `*`.
- **A turn slower than the route timeout (30 seconds) comes back as an error.** If that turn still finished in
  Orkes, the page does not know about it, and a retry continues from the turn before.
- **The transcript on screen can be longer than the model's memory.** The workflow keeps the last 20
  messages; the page shows everything since the session started.
- **The conversation lives in one browser.** Another browser or a cleared localStorage starts a new session.
- **Two tabs on the same session fork the conversation.** Each tab has its own pointer.

## Why this design

**Why no backend?** The point of v2 is that Orkes is the backend. The gateway handles the API key, CORS, the
request-to-workflow mapping and the response. Our code is a static page.

**Why reuse the v1 workflow?** Nothing about a turn changed; only the caller did. The terminal chat and the page
can even continue the same session, because both pass the same two values.

**Why keep the transcript in localStorage instead of a `GET /session` route?** A second route and a second
workflow would only redraw the screen after a reload. The browser already has the transcript, and the memory
that matters is in Orkes either way.

**Why `serve.py` instead of opening the HTML file?** A page opened from `file://` sends origin `null`, which CORS
cannot allow. Serving from localhost also lets `/config.js` come from `.env`, so the key is never in the
repository.
