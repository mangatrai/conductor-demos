# v4: the same workflows as MCP tools

The v3 workflows become version 2 of the wealth-advisor API. The Orkes API Gateway serves that API as REST
routes and as MCP tools, so Claude Desktop (or any MCP client) can use the same portfolio lookup and chat
turn as the code and the web page. Every tool call is an execution in Orkes.

```
Claude Desktop ──stdio──▶ mcp-remote ──HTTPS + API key──▶ Orkes API Gateway (wealth-advisor-v2, MCP)
                                                            ├─ POST_portfolio ──▶ convo_v3_get_portfolio
                                                            └─ POST_chat      ──▶ convo_v3_chat_turn
```

v4 adds no workflows and no server code. It is gateway configuration, two input schemas, a smoke test and a
Claude Desktop config.

**Version numbers.** The API version moves only when the contract changes. Demo v2's page uses API v1
(`/api/v1/wealth-advisor`, the v1 chat). Demo v4 adds API v2 (`/api/v2/wealth-advisor`, the v3 workflows). Both
stay live, so each demo version still works on its own.

## Prerequisites

- Everything from [v3](../v3/README.md#prerequisites), with `convo_v3_chat_turn` and `convo_v3_get_portfolio`
  registered.
- The API key auth config from [v2](../v2/README.md#install) (for example `wealth-advisor-key`). Its application
  needs permission to run both v3 workflows.
- Python 3.10 or later with `mcp` (in `convo-agent/requirements.txt`), for the smoke test.
- Node.js (for `npx mcp-remote`) and Claude Desktop, for the Claude Desktop part.

## Install

1. **Schemas.** In the Orkes UI open Definitions → Schemas → New schema and paste each file from
   [`schemas/`](schemas/). The files are in the format the UI editor uses (`name`, `type`, `data`).

   | Schema | For | Inputs |
   | --- | --- | --- |
   | `convo_get_portfolio_input` | `POST /portfolio` | `clientName` (required) |
   | `convo_chat_turn_input` | `POST /chat` | `message` (required), `sessionId`, `prevExecutionId` |

   Each field has a description. The MCP client shows it to the model, so the wording matters.

2. **Service and routes.** In API Gateway create a second service:

   | What | Setting |
   | --- | --- |
   | Service | `wealth-advisor-v2`, base path `/api/v2/wealth-advisor`, the same API key auth config, MCP on. No CORS needed. |
   | Route | `POST /portfolio` → `convo_v3_get_portfolio`, synchronous, schema `convo_get_portfolio_input`. |
   | Route | `POST /chat` → `convo_v3_chat_turn`, synchronous, schema `convo_chat_turn_input`. |

   Give each route a description written for a model: what the tool returns, when to use it, and how to
   continue a conversation. The ones used in this demo:

   > **POST /portfolio:** Get one client's investment portfolio as structured data: holdings, total value, day
   > change, year-to-date return, cash, risk profile and advisor, priced with live market data. Use it when you
   > need the numbers rather than a written answer. Takes the client's full name, for example "Jane Doe". If the
   > client is not found, returns found = false and the list of known client names.

   > **POST /chat:** Ask the firm's wealth advisor assistant a question in plain language and get its written
   > reply. Use it for questions about a named client's portfolio (holdings, total value, returns, cash) or for
   > general wealth questions. The assistant remembers the conversation: for a follow-up, send the same sessionId
   > and set prevExecutionId to the executionId returned by the previous call. Leave both out to start a new
   > conversation.

   The service page shows the **MCP Tool Remote Endpoint**, for example
   `https://<gateway-host>/wealth-advisor-v2/mcp`.

3. **`.env`.** Add the endpoint to `.env` at the repository root (git-ignored). The key is the one from v2:

   ```
   CONVO_MCP_URL=https://<gateway-host>/wealth-advisor-v2/mcp
   CONVO_GATEWAY_KEY=<gateway API key>
   ```

4. **Claude Desktop.** Settings → Developer → Edit Config. Add the `mcpServers` entry from
   [`claude_desktop_config.example.json`](claude_desktop_config.example.json) as a top-level key, next to the
   keys already in the file. Put your endpoint in `args` and your key after `Bearer ` in `AUTH_HEADER`. Quit
   Claude Desktop (Cmd+Q) and open it again.

## Run

From `convo-agent/`:

| Command | What it does |
| --- | --- |
| `python -m v4.smoke` | Calls the tools over MCP, the way Claude Desktop does. Exit code 0 means pass. See [Smoke test](#smoke-test). |

In Claude Desktop, start a new chat. The tools are picked up automatically; approve the first call.

1. "What's in Jane Doe's portfolio?" Claude calls `POST_portfolio` and writes its own answer from the data.
2. "Ask the wealth advisor how Raj Patel's portfolio did this year." Claude calls `POST_chat`, which runs the
   whole v3 turn: classifier, lookup, answer.
3. "Ask the wealth advisor: and how much of that is in bonds?" Claude calls `POST_chat` again with the
   `prevExecutionId` from step 2, and the advisor answers from its own history.

Open Orkes → Executions and filter by workflow name to see each call: its input, every task, and for a chat
turn the lookup sub workflow.

## How it works

| Piece | What it does |
| --- | --- |
| Gateway service, MCP on | Serves each route as an MCP tool over Streamable HTTP at `/<service>/mcp`, besides the REST routes under the base path. |
| Tool name | Method and path: `POST /portfolio` becomes `POST_portfolio`. |
| Tool description | The route's description. |
| Tool input schema | The schema attached to the route: its fields, their descriptions and `required`. |
| Tool result | The workflow output as JSON text. |
| `mcp-remote` | A small local bridge. Claude Desktop starts it as a local MCP server; it forwards each message to the gateway URL with the `Authorization` header added. |

The chat tool keeps memory the same way as v1 to v3: the caller passes back the `executionId` of the last turn
as `prevExecutionId`, and the turn reads the history from that execution. Claude follows the tool description
to do this.

## Smoke test

`python -m v4.smoke` uses the MCP Python client and prints one line per check:

| Check | What it proves |
| --- | --- |
| Lists `POST_chat` and `POST_portfolio` | The service exposes exactly the two tools, with their required inputs from the schemas. |
| Portfolio: known client, live prices | `POST_portfolio` runs the lookup and returns live prices and a total. |
| Portfolio: unknown client | An unknown name returns `found` = false and the known client names. |
| Chat: lookup runs, reply uses the total | `POST_chat` runs the v3 turn: the classifier picks the lookup, and the reply contains the computed total. |
| Chat: follow-up restores the history | A second call with `prevExecutionId` restores the history and answers "that" from it. |

## Known issues

- **Claude often answers follow-ups itself.** Claude Desktop has its own memory, so after one answer it tends
  to call `POST_portfolio` and work out the rest, instead of asking the advisor again. To show the advisor's
  memory, say "ask the wealth advisor" in the follow-up.
- **The API key is in plain text in the Claude Desktop config file.** Its reach is one gateway service. Rotate
  it after demos.
- **Claude Desktop needs `mcp-remote` and Node.js.** Its custom connector form takes a URL and OAuth settings,
  but no fixed header, and this service uses an API key.
- **The route schema describes the tool; the workflow still checks its own input.** A call without `clientName`
  runs the lookup and returns `found` = false.
- **Schemas are created in the UI.** The application key used by the scripts in this demo has no permission to
  manage schemas. A key with that permission can use the schema API instead.

## Why this design

**Why a new service instead of new routes on the v1 service?** The MCP endpoint belongs to the service. With
both versions on one service, Claude would see two chat tools and could pick the old one. A second service is
also how a REST API is usually versioned: `/api/v1/...` keeps working while `/api/v2/...` adds features.

**Why no new workflows?** The tools are the v3 workflows. The point of v4 is that one backbone serves every
front door: the same `convo_v3_get_portfolio` runs for the chat, for the API and for Claude Desktop, with the
same audit trail.

**Why put the schema on the route, not on the workflow?** The route schema is what the MCP tool shows, and it
affects only gateway callers. The v3 chat calls the lookup as a sub workflow with extra inputs, and the scripts
start the workflows directly; none of that changes.

**Why lead with `POST_portfolio`?** A model calling a chatbot is chat inside chat. The stronger story is that an
outside agent uses the same business workflow, priced live and recorded in Orkes, and checks the numbers
itself.

**Why only three inputs on the chat tool?** `llmProvider` and `model` stay off the schema. A model could fill
them with guesses and break the turn. Switching providers is a demo for the web page and the terminal chat.
