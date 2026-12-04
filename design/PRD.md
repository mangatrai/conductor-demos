# PRD: Conversational Agent Demo on Orkes Conductor

Nov 19, 2026 · @Mangat · **Rev 4** (Dec 3, 2026)

Rev 4 changes: v5 is built and merged. Three frameworks: Conductor Agents SDK, OpenAI Agents SDK and LangChain;
Claude Agent SDK is not built (see [v5](#v5-an-ai-agent-in-three-frameworks-with-approvals)). v5 adds actions with
approvals: a decision rule picks the approver, the approval is a Human task. One web page serves all three
frameworks. The old hub, launcher and OSS-era design docs are removed. Next: the
[demo site](#demo-site-next).

Rev 3 changes: v1–v4 are built Orkes-only and merged; their specs below are updated to what was built.
v4 is "API v2" on the API Gateway with MCP on, not a separate MCP product.

Rev 2 changes: one execution per turn instead of a long-running loop; no Human task for chat input;
browser calls the Orkes API Gateway directly (no proxy); a "real work" step before customers see it;
MCP Gateway + Claude Desktop; Agents SDK moves to last. A devil's-advocate review is at the end.

This PRD and each version's `convo-agent/vN/README.md` are the current documents.

## Status

| Version | State | Where |
| --- | --- | --- |
| v1 | Done | `convo-agent/v1/` — `convo_v1_chat_turn`, saved AI prompt `convo_wealth_advisor` |
| v2 | Done | `convo-agent/v2/` — page on API v1 (`wealth-advisor` service) |
| v3 | Done | `convo-agent/v3/` — `convo_v3_chat_turn` + `convo_v3_get_portfolio` |
| v4 | Done | `convo-agent/v4/` — API v2 (`wealth-advisor-v2` service) as MCP tools, Claude Desktop |
| v5 | Done | `convo-agent/v5/` — agents `convo_v5a/b/d_advisor`, action workflow `convo_v5_action`, one web page |
| Demo site | Next | See [Demo site](#demo-site-next) |

Optional: point the v2 page at API v2 so the web page also does portfolio lookups (needs CORS on that service).

## Overview

We will build a session-aware chat assistant on Orkes Conductor, in versions, where each version is a
working demo. The assistant remembers earlier turns, so a follow-up question uses the context of what
the LLM already said.

- **Demo theme:** wealth advisor assistant (fits wealth-management and financial services prospects).
- **Audience:** prospect architects and dev leads in presales demos; internal SE enablement.
- **One-line pitch:** "Conductor is the agent backbone: it holds the conversation, runs the work the
  conversation triggers, and serves it to any front door (web, Claude Desktop, code), on any LLM."
- **Owner:** Mangat Rai, Head of Presales Engineering.
- **Builder:** Mangat with Claude as coding assistant.

Items marked **Verify** are not confirmed in docs and must be checked in Step 0 or on first run.

## Goals and non-goals

**Goals**

- Multi-turn chat with memory, built mostly in the Orkes UI (no-code path).
- Conductor, not the LLM vendor and not the browser, owns the session state.
- Provider-agnostic: the same workflow runs on OpenAI, Anthropic or others; the swap is an input, not an edit.
- A session can be resumed later ("You left off here. Continue?").
- The conversation triggers real work (a lookup), visible as tasks. This is the "why Conductor" answer.
- The same workflows serve three front doors: web page (API Gateway), Claude Desktop (MCP Gateway), code (Agents SDK).

**Non-goals**

- No `previousResponseId` chaining. It works only on OpenAI / Azure OpenAI and keeps the conversation at the vendor.
- No external database for history. Add one only if a prospect has a real need (retention, GDPR delete, analytics).
- No production-grade UI, auth or multi-tenant design.
- No financial advice logic. The assistant is a demo persona only.

## Core design: one execution per turn

Each chat turn is one short execution of the workflow `chat_turn`. Turns are chained by ID:

```
turn 1: chat_turn(sessionId=S, prevExecutionId="",  message)  -> execution E1 (output: reply, history)
turn 2: chat_turn(sessionId=S, prevExecutionId=E1, message)  -> E2 reads E1's history with GET_WORKFLOW
turn 3: chat_turn(sessionId=S, prevExecutionId=E2, message)  -> E3 ...
```

- **State lives in Conductor.** Each execution's output holds the history so far. The client only holds two
  pointers: `sessionId` (a random UUID it made) and the last successful `executionId`.
- **Reads are by ID, not by search.** `GET_WORKFLOW` reads the previous execution directly, so there is no
  search-index lag.
- **Session view.** `correlationId` = `sessionId`, so all turns of a session are listed together in Orkes search.
- **Resume** = keep the two pointers and send the next turn. Nothing waits or times out between turns.
- **System prompt is not stored in history.** It is added fresh each turn from the input, so the persona can
  change and the trim never has to protect it.

Why not a long-running loop (Rev 1)? It needed a Human/Wait task per message, an idle timeout, a session cap and
polling, and an execution sat idle while the user thought. Its one advantage, the whole chat in one execution
view, is replaced by the correlationId search.

## Version roadmap

Each version builds on the previous one and must be demo-able alone. **Do not show customers before v3.**

| Version | What we add | Customer takeaway | Orkes features shown | Build path |
| --- | --- | --- | --- | --- |
| Step 0 | Platform checks (below) | — | — | UI + curl |
| v1 | `chat_turn` workflow: memory across executions, trim, provider via input | Conductor holds the session; every turn is auditable | Get Workflow, Switch, JSON JQ Transform, LLM Chat Complete, sync execution | UI |
| v2 | Chat web page calling the API Gateway; resume prompt | Real app, no backend code | API Gateway (routes, CORS, API key) | UI + one static HTML page |
| v3 | Portfolio lookup inside the turn, live prices | The chat does real work, visibly | Sub Workflow, HTTP task with a secret, Inline, Switch, environment variables | UI |
| v4 | The v3 workflows as API v2: REST routes and MCP tools, used from Claude Desktop | Conductor is the agent backbone; any agent can use the same business workflows | API Gateway with MCP, route input schemas | UI config |
| v5 | An AI agent in three frameworks (Conductor Agents SDK, OpenAI Agents SDK, LangChain) that can act, with approvals | Bring your own agent framework; Orkes runs it, and people sign off on what it does | Conductor Agents, Human task with user form, decision rule (Business Rule task) | Python + one web page |
| Demo site | One site for all versions; plain or guided-tour mode | The whole journey in one place | — | Python + web |
| Later | RAG over real documents, per prospect | Answers from the customer's own documents | LLM Search Index | UI |

## Step 0: platform checks (no demo)

1. One LLM Chat Complete task alone on the OpenAI integration and on the Anthropic integration, with a
   `system` role message.
2. `GET_WORKFLOW` on Developer Edition: read a completed execution's `output` by ID.
3. API Gateway and MCP Gateway are available on Developer Edition (and on the customer demo cluster).
4. How long completed executions are kept (resume depends on it).
5. `conductor.integrations.ai.enabled=true` on the cluster (needed for v5).
6. The app key has the roles needed to define and run these workflows (the current `.env` key is worker-role only).

## v1 spec: `chat_turn`

**Inputs:** `sessionId` (string, required), `prevExecutionId` (string, empty on turn 1), `message` (string),
`llmProvider` (default: our OpenAI integration), `model` (default: a small fast model),
`systemPrompt` (default: "You are a wealth advisor assistant. Be concise.").

**Start with** `correlationId` = `sessionId`.

| # | Task (ref name) | Type | Config |
| --- | --- | --- | --- |
| 1 | `has_prev_ref` | Switch | JS: `$.prev ? 'load' : 'new'` with `prev` = `${workflow.input.prevExecutionId}` |
| 1a | `load_prev_ref` (case `load`) | Get Workflow | `id` = `${workflow.input.prevExecutionId}`, `includeTasks` = false, **optional** = true |
| 2 | `build_ref` | JSON JQ Transform | Inputs `prev` = `${load_prev_ref.output.workflow}`, `sessionId`, `msg`, `sys` from workflow input. Query below. |
| 3 | `chat_ref` | LLM Chat Complete | `llmProvider` / `model` from input, `messages` = `${build_ref.output.result.messages}`, `temperature` 0.3, `maxTokens` 500 |
| 4 | `save_ref` | JSON JQ Transform | Append the user message and `reply` to `history`, keep the last 20 (query below) |

`build_ref` query (use the prior history only if it is a completed turn of the same session):

```jq
(if .prev != null and .prev.status == "COMPLETED" and .prev.input.sessionId == .sessionId
 then (.prev.output.history // []) else [] end) as $h
| { history: $h,
    restored: ($h | length > 0),
    messages: ([{"role":"system","message":.sys}] + $h + [{"role":"user","message":.msg}]) }
```

`save_ref` query:

```jq
(.history + [{"role":"user","message":.msg},{"role":"assistant","message":.reply}]) | .[-20:]
```

**Output:** `reply` = `${chat_ref.output.result}`, `history` = `${save_ref.output.result}`,
`executionId` = `${workflow.workflowId}`, `sessionId`, `restored` = `${build_ref.output.result.restored}`.

The history holds only user/assistant pairs, appended together, so the last 20 always start with a user message
(Anthropic needs this). Keep the trim size even.

**How to test in v1:** Run Workflow in the Orkes UI. Turn 1 with an empty `prevExecutionId`; copy the execution ID
into turn 2's input. A 20-line script does the same faster.

**Acceptance criteria**

- [ ] Turn 1: "My client is 55 and wants to retire at 62." Turn 2: "How many years does he have?" Answer says 7.
- [ ] Turn 3 refers back to turn 1 without the user repeating facts.
- [ ] Each execution shows the user message (input), the reply and the history (output).
- [ ] Searching by the session's correlationId lists every turn.
- [ ] After 25 turns, `history` has 20 entries and starts with a user message.
- [ ] Changing only `llmProvider` + `model` inputs to Anthropic works, with no workflow edit.
- [ ] A `prevExecutionId` from another session, or one that does not exist, starts fresh with `restored` = false.

## v2–v5 specs

### v2: chat page on the API Gateway

One static HTML page. No backend of our own.

- **Gateway service** `wealth-advisor`: auth = API key, CORS allowed origin = the page's origin, a concurrent
  execution limit.
  - `POST /chat` → `chat_turn`, sync, timeout 30 s. Body `{sessionId, prevExecutionId, message}`.
  - `GET /session` → `chat_history` (one Get Workflow + JQ), returns the stored history to redraw a resumed chat.
- **Page:**
  - New chat: `crypto.randomUUID()` as `sessionId`, empty pointer.
  - Send: call `/chat`, show a "typing" state, disable Send until the reply arrives. Store the returned
    `executionId` **only on success**. A failed turn is retried with the same pointer.
  - On load with a stored session: "You left off here. Continue?" → Continue redraws from `/session`; No starts new.
  - Subtle links to the current execution and to the session's search in the Orkes UI.
- **Serve the page** from `http://localhost` (not `file://`, which sends origin `null`). The gateway API key goes
  in a git-ignored config file, never in the repo.
- **Fallback:** if the gateway is not available on the cluster, or a prospect objects to a key in the browser,
  use a tiny Python proxy with `conductor-python` (it handles the JWT).

**Verify:** the gateway sets `correlationId` from the request (or the pre-request script can); what the route returns
when the workflow outruns the timeout; which identity the gateway runs workflows as (Get Workflow needs read access).

**Acceptance:** a prospect chats in the browser; reply under ~5 s per turn on a small model; reloading the page
offers to continue and the bot still remembers; the linked executions show the same turns.

### v3: the chat does real work

Add a portfolio lookup so the bot answers with data it could not know.

- New workflow `get_portfolio(clientName)`: HTTP task to a mock JSON file (served from this public repo's raw
  URL, so there is no infrastructure; Orkes Cloud cannot reach localhost). It is its own workflow so v4 can
  expose it as an MCP tool.
- In `chat_turn`, before the main LLM call: `route_ref` (LLM Chat Complete, `jsonOutput` = true) returns
  `{"intent":"portfolio"|"chat","clientName":...}`; a Switch runs `get_portfolio` as a Sub Workflow when needed;
  the result goes into the system message for this turn only (not into history).
- Alternative: native tool calling in LLM Chat Complete, if it exists. **Verify.** The router is more visible in
  the execution view, which suits the demo.

**Acceptance:** "What's in Jane Doe's portfolio?" answers with the mock numbers; the lookup is a visible sub-workflow;
a plain question makes no lookup.

**As built (v3):** the router is not a chat model with JSON output. `decide_ref` is an HTTP task (key from an
Orkes secret) to the OpenAI Decisions API, which can only return the listed choices with a confidence; an Inline
step `route_ref` turns that into one action (`lookup`, `unknown_client`, `clarify`, `general`) for the Switch.
`get_portfolio` holds share counts only and prices them live (Yahoo Finance, stored prices as fallback). Data,
price and classifier URLs come from Orkes environment variables. Details: `convo-agent/v3/README.md`.

### v4: the v3 workflows as API v2, with MCP

v4 adds no workflows and no server code. The v3 workflows become **version 2 of the wealth-advisor API**. The
Orkes API Gateway serves a service both as REST routes and, with MCP on, as MCP tools; MCP is one more way to
call the API, not a separate product.

- **Service** `wealth-advisor-v2`, base path `/api/v2/wealth-advisor`, same API key auth as v2, MCP on.
  The v1 service (`wealth-advisor`, `/api/v1/...`, used by the v2 page) stays as it is, so every demo version
  still works alone. A second service, not new routes on the first, because the MCP endpoint belongs to the
  service: one service with both versions would show the model two chat tools.
- **Routes → tools.** Tool name = method + path; tool description = route description; tool input schema = the
  schema attached to the route (Definitions → Schemas).
  - `POST /portfolio` → `convo_v3_get_portfolio`, tool `POST_portfolio`, input `clientName`.
  - `POST /chat` → `convo_v3_chat_turn`, tool `POST_chat`, inputs `message`, `sessionId`, `prevExecutionId`
    (`llmProvider` / `model` are left off so a model cannot guess them).
  - Route descriptions are written for a model: what the tool returns, when to use it, how to continue a chat.
- **Claude Desktop** connects through the `mcp-remote` bridge, which adds the `Authorization: Bearer <key>`
  header. The custom connector form takes a URL and OAuth settings but no fixed header.
- **Finding:** Claude Desktop has its own memory, so it mostly calls `POST_portfolio` and reasons over the data
  itself, rather than chatting with the advisor. That matches the devil's-advocate answer below: lead with
  `get_portfolio`. To show the advisor's memory, ask Claude to "ask the wealth advisor".

**Acceptance (met):** in Claude Desktop, a portfolio question calls the tool and the call is an execution in
Orkes; `python -m v4.smoke` passes 5 checks over MCP (tool list, known / unknown client, chat with lookup,
follow-up with `prevExecutionId`).

### v5: an AI agent in three frameworks, with approvals

**Built (Dec 3, 2026).** The pitch: Orkes runs your agent whatever framework it is written in, and people sign
off on what it does. One wealth-advisor agent, three implementations, one web page that switches between them:

| Flavor | Framework | How a conversation is held |
| --- | --- | --- |
| v5a | Conductor Agents SDK (`conductor.ai.agents`) | One long-running execution per conversation. The agent answers by calling a human tool; its reply waits in a Human task until the next message completes it. |
| v5b | OpenAI Agents SDK | One execution per message; the prompt carries the transcript. |
| v5d | LangChain (`create_agent`) | As v5b. The migration story: an existing LangChain agent runs on Orkes without a rewrite. |

In all three, Orkes makes the model calls and runs the agent loop; each tool is a worker task. Same persona and
tools; the **model decides** when to call a tool (v3 decides in the workflow):

- `get_portfolio(clientName)` → `convo_v3_get_portfolio`.
- `request_action(clientName, action, amount, details)` → `convo_v5_action`. `action` is an enum (buy, sell,
  move_cash, transfer_out, send_statement), so the model can only fill in a typed request.
- `check_action(requestId)`.

**Approvals (`convo_v5_action`):** a Business Rule task reads the decision rule `convo_v5_action_rules` (editable
in Orkes) and picks the approver: the account owner (over $10,000, or any money leaving the account), the
advisors group (smaller trades and cash moves), or nobody (a statement copy). Anything unmatched goes to an advisor.
The approval is a Human task with a user form (Approve / Reject, note), answered on the web page or in the Orkes
inbox. Then the action runs. The last step is a stand-in for the brokerage system and returns a confirmation number.

**Returning users:** the app keeps `conversation → execution ids`. For v5a, a waiting execution takes the next
message; an ended one (for example `max_turns`) is continued in a new execution seeded with the transcript.

**Not built: Claude Agent SDK.** Orkes runs it as one worker task on the host, with Claude called directly and
Claude Code tools (portfolio via the v4 MCP endpoint). It suits coding and ops agents; for this assistant we want
Orkes to run the model calls and each tool as separate steps. Noted in `convo-agent/v5/README.md`.

**Acceptance (met, `python -m v5.smoke v5a|v5b|v5d`):** "My client is 55, retiring at 62", then "How many years
left?" answers 7; "What's in Jane Doe's portfolio?" calls `get_portfolio`; signing in again continues the
conversation; a $50,000 move is approved by the account owner and done; a statement needs no approval; a $5,000
buy is declined by an advisor; every execution is visible in Orkes.

## Demo site (next)

One site for the whole journey, so a demo stays in the browser. One FastAPI app, one command, one port.

- **Home:** the five versions as a journey, v1 → v5, each with what it adds and the Orkes features it shows.
- **A page per version:**
  - v1 and v3: a console-style chat (looks like the terminal, runs the same workflows) with a live
    "what Orkes did" panel: the steps of the current execution as they run, with timings and a link to it.
  - v2: the existing page, still calling the API Gateway from the browser.
  - v4: the MCP tools from the gateway's MCP endpoint, listed and callable, plus the Claude Desktop setup.
  - v5: the existing page.
- **Two modes, one flip switch** (choose per audience):
  - **Plain:** home plus version pages.
  - **Guided tour:** the versions as levels. Each level has one or two challenges, checked against real
    executions (for example "Tell it your client's age, then ask years left": done when the execution read the
    previous turn). Completing them collects the Orkes features used (Switch, Get Workflow, LLM, HTTP, Sub
    Workflow, MCP Gateway, Human task, decision rule, agent frameworks). Progress is kept per signed-in name.
- The old hub and launcher are removed; this replaces them.

**Acceptance:** every version runs from the site; the flip switch changes mode without losing progress; each
challenge completes only from a matching execution.

## Environment

- Orkes Developer Edition: developer.orkescloud.com (later: the customer demo cluster).
- LLM integrations: one OpenAI and one Anthropic, for the provider swap.
- Orkes application key and secret, and a gateway API key. Store in 1Password, never in the repo or the PRD.
- Python 3.13 with `conductor-python` 2.0.0 (shared venv).

## Open questions (Verify)

- [x] Step 0 items 2, 3, 6: Get Workflow reads a completed execution's output by id; API Gateway (with MCP) is on
  the cluster; the scripts' application key can define and run workflows but not manage schemas (create those in the UI).
- [ ] Step 0 item 4: how long completed executions are kept (resume depends on it).
- [x] Step 0 item 5: the Agents runtime is on (v5 runs on the cluster).
- [ ] A Switch branch not taken: does `${load_prev_ref.output.workflow}` resolve to null?
- [x] API Gateway run-as identity: the application behind the auth config; the workflow input also gets
  `requestMetadata`. The terminal chat sets correlationId = sessionId; through the gateway, turns are linked by
  `prevExecutionId` and each reply links to its execution.
- [x] MCP: Claude Desktop authenticates with the API key through the `mcp-remote` bridge (v4).
- [x] LLM Chat Complete has a `tools` input (native tool calling). v3 uses a classifier instead, for a visible
  decision step; v5's frameworks do their own tool calling.
- [x] v5a: a conversation is one long-running execution (human reply tool), so it needs no session id. Agent runs
  appear on the Orkes Agents page.
- [x] v5b / v5d: Orkes extracts the model and tools from an OpenAI Agents SDK or LangChain agent and runs the loop
  itself; each message is one execution with the transcript in the prompt.
- [ ] Where Orkes Cloud documents encryption at rest for workflow data. Banks will ask where chat PII sits.

## Devil's-advocate review

| Challenge | Answer |
| --- | --- |
| "Why not let the browser send the history each turn?" | Then the browser owns state and the pitch is gone. It can also forge assistant turns (prompt injection). The browser sends only a pointer; history is read from Conductor. |
| "Execution IDs are guessable / leak, so I can read someone's chat." | IDs are UUIDs, and `build_ref` ignores history whose `sessionId` does not match. Demo-grade, not production auth. |
| "Two tabs or a double-click send two turns on the same pointer." | The chat forks; one branch is lost. The page disables Send while waiting. Acceptable for a demo. |
| "A turn fails halfway: is history lost?" | No. The client only moves its pointer after a successful turn; the retry reads the last good execution. |
| "Old executions get purged: resume breaks." | `load_prev_ref` is optional, so the turn starts fresh with `restored` = false and the page says so. Retention is a Step 0 check. |
| "The API key is in the browser." | Yes, visible to anyone with the page. Its reach is one gateway service with a concurrency limit, a CORS origin, a small model and low `maxTokens`. Rotate after demos. The proxy fallback exists. |
| "Banks will never expose the orchestrator to browsers." | Agreed. The gateway is the API layer; in production it sits behind their own auth. Position it that way. |
| "Sync calls time out on slow LLM responses." | Small model, `maxTokens` 500, 30 s route timeout. Measure in v1. |
| "Is a workflow engine overkill for chat memory?" | For memory alone, yes, and an architect will say so. v3 (real work) and v4 (one backbone, many front doors) are the answer. That is why customers wait for v3. |
| "Each execution stores the full history: duplication." | ≤ 20 messages per execution, a few KB each. Production would store only the turn's delta. |
| "The provider swap isn't really one change." | `llmProvider` and `model` are both inputs, so the swap is one start-input change. |
| "Claude Desktop calling a chatbot is chat-in-chat." | True for `ask_wealth_advisor` alone. The strong part is `get_portfolio`: Claude uses the same business workflow as the web bot. Lead with that. |
| "Can the agent approve its own trade?" | No. The model only fills in a typed request; who approves is a decision rule in Orkes, and the approval is a Human task a person completes. |

## Demo script (5 minutes, after v3)

1. Chat 3 turns in the web page; the bot uses earlier context. Ask for a client's portfolio; it answers with data.
2. Open Orkes from a reply's link: the turn's input, its history, the classifier decision and the lookup sub-workflow.
3. Reload the page: "Continue?" The bot still remembers, because state lives in Conductor.
4. Start a new chat with Anthropic as the provider: same workflow, new vendor.
5. Optional: Claude Desktop calls `POST_portfolio` (API v2 over MCP, v4) and works with the same live numbers;
   for developers, the same agent in the Conductor Agents SDK, OpenAI Agents SDK and LangChain, with a $50,000
   move approved by the account owner (v5).

## Sources

- [LLM Chat Complete reference](https://orkes.io/content/reference-docs/ai-tasks/llm-chat-complete): `role` + `message`, output `result`, `jsonOutput`; the caller passes history.
- [Get Workflow](https://orkes.io/content/reference-docs/operators/get-workflow): read another execution by ID.
- [Execute workflow synchronously](https://orkes.io/content/reference-docs/api/workflow/synchronous-workflow-execution): `waitForSeconds` max 60.
- [API Gateway](https://orkes.io/content/developer-guides/api-gateway): routes, API key / no auth, CORS, concurrency limit.
- [MCP Gateway](https://orkes.io/content/developer-guides/mcp-gateway): workflows as MCP tools, Streamable HTTP, API key / no auth.
- [Conductor Agents](https://orkes.io/content/devguide/ai/conductor-agents): AGENT task inputs incl. `sessionId`, server flag.
- [AI & LLM orchestration recipes](https://orkes.io/content/ai-cookbook/ai-llm-recipes): `previousResponseId` limits.
- [Schema validation](https://orkes.io/content/developer-guides/schema-validation): JSON schemas in Orkes, attached to workflows, tasks or (v4) gateway routes.
- [mcp-remote](https://www.npmjs.com/package/mcp-remote): local bridge that lets Claude Desktop call a remote MCP server with a fixed header.
