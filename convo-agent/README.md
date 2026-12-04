# convo-agent: a conversational assistant built on Orkes Conductor, one version at a time

A wealth-advisor assistant, built in five steps. Each step adds one thing and shows more of what Orkes Conductor
can do. Every version stays in the tree as `vN/`, has its own README, and runs on its own.

| Version | What it adds | Orkes features it uses | Details |
|---|---|---|---|
| **v1** | Terminal chat with memory across executions | Workflow, Switch, Get Workflow, Inline, LLM Chat Complete, AI prompt | [v1/README.md](v1/README.md) |
| **v2** | The v1 chat as a web page, with no backend of its own | API Gateway (REST route to a workflow, API key, CORS) | [v2/README.md](v2/README.md) |
| **v3** | The assistant does real work: portfolio lookups with live prices | HTTP task, Sub Workflow, a classifier as a router, secrets, environment variables | [v3/README.md](v3/README.md) |
| **v4** | The same workflows as tools for Claude Desktop and other AI clients | API Gateway as an MCP server, input schemas | [v4/README.md](v4/README.md) |
| **v5** | An AI agent in three frameworks that can act, with approvals | Agents (Conductor Agents SDK, OpenAI Agents SDK, LangChain), Human Task with user form, decision rule | [v5/README.md](v5/README.md) |

Every answer is an Orkes execution, so you can open any of them in the Orkes UI and see how it was produced.
The product requirements are in [design/PRD.md](../design/PRD.md).

## Quick start

You need Python 3.13 and an Orkes Conductor cluster (5.6 or later for v5) with an application access key.

```bash
# from the repository root: one .env for every demo (git-ignored)
cp .env.example .env            # set CONDUCTOR_SERVER_URL, CONDUCTOR_AUTH_KEY, CONDUCTOR_AUTH_SECRET
cd convo-agent
uv pip install -r requirements.txt
```

Add the convo-agent settings you need (gateway URL and key for v2 and v4) to the same `.env`; they are listed in
[`.env.example`](.env.example). Then follow each version's README: its **Prerequisites** (LLM integration,
AI prompt, secrets, gateway service) and **Install** (`python -m vN.register`).

Run every command from `convo-agent/`.

### The demo site: every version in one place

```bash
python -m demo                  # http://localhost:8700/
```

One page per version, all from one process: v1 and v3 as a console-style chat with a live **What Orkes did** panel
(every step of the execution as it runs, with timings), the v2 page, the v4 MCP tools (list and call them, plus the
Claude Desktop setup), and the v5 app. Run each version's install steps first.

A switch at the top picks the mode, so you can choose per audience:

- **Plain:** home plus a page per version.
- **Tour:** the versions as five levels with challenges ("Make it remember", "Get a request approved", ...). Each is
  checked against a real Orkes execution and unlocks the Orkes features it used. Progress is kept per signed-in
  name (`demo/.progress.json`). **Reset tour** in the header starts over for the next audience: challenges cleared
  and a new conversation in every version (past executions stay in Orkes).

For v2 inside the site, add `http://localhost:8700` to the allowed origins of the `wealth-advisor` gateway service
(the browser calls the gateway directly; see [v2/README.md](v2/README.md)).

Each version also runs on its own:

| Version | Run | Test |
|---|---|---|
| v1 | `python -m v1.chat` (terminal) | `python -m v1.smoke` |
| v2 | `python -m v2.serve`, then http://localhost:8720/ | `python -m v2.smoke` |
| v3 | `python -m v3.chat` (terminal); `python -m v3.durability`, `python -m v3.determinism` | `python -m v3.smoke` |
| v4 | Claude Desktop, configured from `v4/claude_desktop_config.example.json` | `python -m v4.smoke` |
| v5 | `python -m v5.web`, then http://localhost:8750/; or `python -m v5.chat` | `python -m v5.smoke v5a` (or `v5b`, `v5d`) |

## Demo script per version

**v1: memory without a database**
1. `python -m v1.chat`.
2. Say "My client is 55 and wants to retire at 62", then ask "How many years does she have left?". The assistant
   remembers.
3. Open the execution link printed under the reply: Switch → Get Workflow (the previous turn) → Inline → LLM → Inline.
4. `/quit` prints a resume command (`--session S --prev E`): run it and the conversation continues.

**v2: a web page on the API Gateway**
1. `python -m v2.serve`, open http://localhost:8720/.
2. Ask a question. The browser calls the Orkes API Gateway, which runs the v1 workflow.
3. Reload the page: the conversation comes back, and the next message continues it.

**v3: the assistant does real work**
1. `python -m v3.chat`.
2. "What's in Jane Doe's portfolio?" → live numbers. Open the execution and click the lookup step to see the child
   execution with the raw API responses.
3. "What is a Roth IRA?" → no lookup: the Switch takes the default branch.
4. `python -m v3.durability`: a turn fails at the answer step and is rerun from that step only.

**v4: the same workflows as MCP tools**
1. `python -m v4.smoke` calls both tools over MCP, the way Claude Desktop does.
2. Add the server to Claude Desktop (see [v4/README.md](v4/README.md)) and ask Claude how Raj Patel's portfolio did
   this year. Each tool call is an execution in Orkes.

**v5: an AI agent in three frameworks, with approvals**
1. `python -m v5.register`, then `python -m v5.web` and open http://localhost:8750/.
2. Sign in as Priya Nair. Ask about Jane Doe's portfolio, then "Move $50,000 of Jane Doe's cash into bonds (BND)."
3. The request appears on the Approvals panel and in Orkes → Human Tasks. Approve it as Jane Doe: the assistant
   finishes it.
4. Switch the framework at the top (Conductor Agents SDK, OpenAI Agents SDK, LangChain) and try again.

## Layout

| Path | What it is |
|---|---|
| `common/orkes.py` | The Orkes connection every version uses (reads the repository-root `.env`). |
| `demo/` | The demo site (`python -m demo`): home, version pages, tour mode. |
| `vN/` | One version: its workflow JSON and `register.py` (where it has workflows), entry points, smoke test and README. |
| `../design/PRD.md` | Product requirements for all five versions (repository root). |

## Troubleshooting

- **401 or 403 from Orkes**: check `CONDUCTOR_SERVER_URL` (it ends in `/api`) and the access key in the
  repository-root `.env`. Each version's README lists the roles and permissions its application needs.
- **An LLM step fails**: the workflow names an LLM integration and model (for example `Orkes-OpenAI` /
  `gpt-6.2-sol`). The integration must exist in your cluster and your application needs Execute access to it.
- **Port already in use**: the demo site, v2 and v5 take `--port N`.
