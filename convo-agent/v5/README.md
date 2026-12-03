# v5: the same assistant as an AI agent, in three frameworks, with approvals

The wealth-advisor assistant again, now as a **code-first AI agent** that Orkes runs. It is written three times,
in three agent frameworks, and one web page switches between them:

| | Framework | The agent code |
| --- | --- | --- |
| **v5a** | Conductor Agents SDK (`conductor.ai.agents`) | [`v5a/agent.py`](v5a/agent.py) |
| **v5b** | OpenAI Agents SDK (`openai-agents`) | [`v5b/agent.py`](v5b/agent.py) |
| **v5d** | LangChain (`create_agent`) | [`v5d/agent.py`](v5d/agent.py) |

All three have the same persona and the same tools, and Orkes runs them the same way: Orkes makes the model calls
and runs the agent loop; each tool runs as a worker task. v5b and v5d are ordinary OpenAI Agents SDK and LangChain
agents: the migration story is that an existing agent moves onto Orkes without a rewrite.

New in v5: the assistant can **act**, and some actions need a person's sign-off first.

> **You:** Move $50,000 of Jane Doe's cash into BND.
> *(The approval rules send it to the account owner. Jane Doe approves on the Approvals panel.)*
> **Assistant:** Done. $50,000 of Jane Doe's cash was moved into BND. Confirmation: TX-1D68F235.

Who must approve is decided by a **decision rule** saved in Orkes, not by the model. The approval is an Orkes
**Human Task** with a form, shown on the web page and in the Orkes Human Tasks inbox.

## What it looks like

Start a conversation from a card, or type your own question. The bar at the top picks the framework.

![The welcome screen: starter questions, the framework switcher and the Approvals panel](docs/welcome.png)

Asking for an action that needs sign-off: the assistant waits, and the request appears on the Approvals panel
with the rule that applied and who must approve. The same request is in the Orkes Human Tasks inbox.

![A $50,000 cash move waiting for the account owner's approval](docs/approval-pending.png)

Once Jane Doe approves, the workflow carries out the request and the assistant confirms it.

![The approved request, done, with its confirmation number](docs/approved-done.png)

## Prerequisites

- Everything from [v1](../v1/README.md#prerequisites): Python 3.13, `.env` with your Orkes server and application
  key.
- [v3](../v3/README.md) installed: the tools look up portfolios with the workflow `convo_v3_get_portfolio`.
- Orkes Conductor **5.6 or later** with the **Agents** runtime enabled (decision rules need 5.6).
- An LLM integration named **`Orkes-OpenAI`** with the model `gpt-6.2-sol` (set `CONVO_V5_MODEL` to use another,
  e.g. `Orkes-Anthropic/claude-sonnet-5-5`), with **Execute** access for your application.
- Your application's roles (Access Control → Applications): **Workflow Manager** (start and read agent
  executions), **Business Rule Manager** (save the approval rule), and permission to create user forms.

## Install

```bash
cd convo-agent
uv pip install -r requirements.txt     # conductor-python with the openai-agents and langchain extras
python -m v5.register
```

`v5.register` saves three things in Orkes:

| What | Where in the Orkes UI |
| --- | --- |
| Decision rule `convo_v5_action_rules`, from [`rules/convo_v5_action_rules.csv`](rules/convo_v5_action_rules.csv) | Definitions → Decision Rules |
| User form `convo_v5_approval_form`, from [`forms/convo_v5_approval_form.json`](forms/convo_v5_approval_form.json) | Definitions → User Forms |
| Workflow `convo_v5_action`, from [`workflows/convo_v5_action.json`](workflows/convo_v5_action.json) | Definitions → Workflow |

The agents need no registration: the SDK sends each agent to Orkes the first time it starts a chat.
Running `v5.register` again resets the decision rule to the CSV.

## Run

From `convo-agent/`:

| Command | What it does |
| --- | --- |
| `python -m v5.web` | The web page at http://localhost:8750/: chat, Approvals panel, framework switcher. Runs all three agents and their tool workers. |
| `python -m v5.chat --chat NAME [--flavor v5a\|v5b\|v5d]` | Terminal chat. Run it again with the same name to continue. Approve pending requests right there, or in Orkes. |
| `python -m v5.smoke [v5a\|v5b\|v5d]` | Automated test of one framework, 2–4 minutes. Exit code 0 means pass. See [Smoke test](#smoke-test). |

Things to try on the page (the starter cards on a new conversation send these):

1. Sign in as **Priya Nair**. "How is Jane Doe's portfolio doing this year?" Live numbers from
   `convo_v3_get_portfolio`, as in v3.
2. "Jane Doe is 55 and wants to retire at 62. Is her current mix right for that?", then the follow-up chip "How
   many years does she have left?" (7): the assistant remembers.
3. "Move $50,000 of Jane Doe's cash into bonds (BND)." Over $10,000, so the rule sends it to **the account owner**.
   The assistant waits; the request appears on the Approvals panel and in Orkes → Human Tasks. Approve it as Jane Doe.
4. "Buy $5,000 of QQQ for Raj Patel." Goes to **the advisors group**. Decline it with a note: the assistant passes
   the note on.
5. "Send Maria Gomez her latest statement." **No approval** needed: done right away.
6. "Transfer $2,000 from Tom Becker's account to his bank." Under $10,000, but money leaving the account always
   needs **the account owner**.
7. Sign out and sign in again with the same name: the conversation continues.
8. Switch the framework at the top. Each framework keeps its own conversation; the approvals work the same.
9. In Orkes → Definitions → Decision Rules, change `>10000` to `>100000` and ask for the $50,000 move again: it now
   goes to an advisor. No deploy.

The clients and advisors are fictional. Signing in only picks a name; there is no password.

## How it works

### One agent, three frameworks

| | v5a Conductor Agents SDK | v5b OpenAI Agents SDK | v5d LangChain |
| --- | --- | --- | --- |
| Agent | `Agent(...)` | `agents.Agent(...)` | `create_agent(ChatOpenAI(...), ...)` |
| Tools | `@tool` | `@function_tool` | `@tool` (langchain_core) |
| Model calls | Orkes (LLM Chat Complete tasks) | Orkes | Orkes |
| A conversation is | **one execution** for the whole chat | one execution per message | one execution per message |
| Memory | in the execution | the transcript is sent with each message | the transcript is sent with each message |

All three call the same tool functions in [`advisor.py`](advisor.py), which start Orkes workflows. [`flavors.py`](flavors.py)
lists the frameworks; adding one is a new `vX/agent.py` and one line there.

**v5a: one execution holds the conversation.** The agent answers by calling its human tool `convo_v5_reply`. The
reply waits in a Human task until the next message arrives, which completes that task, and the agent continues
with its full history. A conversation can sit idle for days. The app keeps only `chat → execution id`; the
conversation itself lives in Orkes. If the execution has ended (for example it reached `max_turns`), the next
message starts a new execution seeded with the transcript of the earlier ones.

**v5b and v5d: one execution per message.** These frameworks' agents can't pause for a person inside a run, so
each message starts a new execution whose prompt carries the conversation so far. Approvals still pause: the
`request_action` tool waits for the approval workflow (below).

Sessions, for every framework, are in [`session.py`](session.py). The `chat → executions` map is the local file
`v5/.chats.json`; a production app would keep it in its database.

### The tools

| Tool | What it does |
| --- | --- |
| `get_portfolio(clientName)` | Runs `convo_v3_get_portfolio` and returns holdings with live prices. |
| `request_action(clientName, action, amount, details)` | Runs `convo_v5_action` and waits for the outcome (up to 30 minutes, `CONVO_APPROVAL_WAIT`). `action` is one of `buy`, `sell`, `move_cash`, `transfer_out`, `send_statement`: the model can only pick from that list. |
| `check_action(requestId)` | The current state of an earlier request. |

The model decides when to call a tool. A question never starts an action. Each action's correlation id is the
agent execution that asked for it, which is how the page shows every request next to the message that made it.

### Approvals: `convo_v5_action`

| Task | Type | What it does |
| --- | --- | --- |
| `decide` | Business Rule | Who must approve? Rule `convo_v5_action_rules`, first matching row wins. |
| `route` | Inline | Turns the answer into an assignee: the account owner (external user, e.g. `jane.doe`), the `advisors` group, or nobody. |
| `approval_gate` | Switch | Runs `approval` only when someone must approve. |
| `approval` | Human | Waits for the approver. Form `convo_v5_approval_form`: request details (read only), **Approve / Reject**, a note. |
| `verdict` | Inline | Approved if no approval was needed or the approver chose Approve. |
| `act_gate`, `execute_action` | Switch, Inline | Carries out the approved action and returns a confirmation number. |

The rule ([`rules/convo_v5_action_rules.csv`](rules/convo_v5_action_rules.csv)):

| action | amount | approver | reason |
| --- | --- | --- | --- |
| send_statement | Any | NONE | A statement copy changes nothing in the account |
| transfer_out | Any | OWNER | Money leaving the account |
| Any | > 10000 | OWNER | Over $10,000 |
| buy, sell, move_cash | Any | ADVISOR | Trade or cash move up to $10,000 |
| Any | Any | ADVISOR | No other rule matched: an advisor reviews it |

The last row means anything unexpected still gets a human review.

Approvals are answered through the Orkes Human Task API: the page (and the terminal chat) claims the task for the
approver and completes it, and Orkes checks the answer against the form (an answer other than Approve or Reject is
refused). The approver's id is saved with the answer as `decidedBy`.

**The demo stand-in:** `execute_action` is an Inline task that records the action and returns a `TX-` confirmation;
there is no brokerage behind this demo. In a real system, replace it with an HTTP or worker task that calls the
brokerage or payments API. The rest of the workflow stays the same.

If a tool task is retried (say the app restarts mid-wait), `request_action` gets the same approval request back
instead of filing a second one: the request is started with an idempotency key made of the execution id and the
request. So asking for the very same action again in the same execution returns the first request's outcome.

### The web page

[`web/server.py`](web/server.py) is a FastAPI app, like `dispute_demo`'s. It serves the page and runs the agents'
Python side: the agent runtime that starts and continues conversations, and the tool workers. It answers
approvals through the Orkes Human Task API, so the Orkes key never reaches the browser. The page
([`web/static/`](web/static/)) polls the server while the assistant works.

## Smoke test

`python -m v5.smoke v5a` (or `v5b`, `v5d`) runs one conversation through one framework and answers the approvals
itself:

| # | Check |
| --- | --- |
| 1 | "55, retiring at 62", then "How many years left?" answers 7 |
| 2 | "What's in Jane Doe's portfolio?" calls `get_portfolio` and starts no action |
| 3 | A fresh session object (as after an app restart) continues the conversation |
| 4 | v5a only: after the execution is cancelled, the next message continues in a new execution, seeded with the transcript |
| 5 | A $50,000 cash move goes to `jane.doe`, is approved and done |
| 6 | A statement copy needs no approval |
| 7 | A $5,000 buy goes to the advisors group and is declined |
| 8 | Every execution (conversation and actions) opens in Orkes |

## Claude Agent SDK

Not built here. With conductor-python you would pass Claude Agent SDK options (system prompt, model, tools) to the
same `AgentRuntime`. The difference is where the agent runs: the whole Claude agent loop runs inside **one worker
task** on your machine, calling Claude directly with your Anthropic key. Its tools are Claude Code tools, so
`get_portfolio` would come from an MCP server ([v4](../v4/README.md) already exposes it). Orkes records the run and
each tool call, and gives it retries, timeouts and scheduling.

That suits a Claude Code style agent that works on files or repositories, where you want Orkes for durability and
audit. For this assistant we want Orkes itself to run the model calls and each tool as separate steps, so the three
frameworks above are the better fit.

## Why it matters

- **Bring your own framework.** The same Orkes features (durable runs, retries, audit trail, Human Tasks, decision
  rules) apply to an agent written natively, with the OpenAI Agents SDK, or with LangChain.
- **The model asks; the rules decide.** The model only fills in a typed request. Whether a person must approve, and
  which person, is a decision rule anyone can read and change in Orkes.
- **People are part of the flow.** An approval can wait minutes or days. The conversation survives restarts and
  continues where it stopped.
