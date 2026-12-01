# v3: the chat does real work

The v1 chat, plus one ability: when the advisor asks about a client, the turn looks up that client's portfolio,
prices it with live market data and answers with the actual numbers.

> **You:** What's in Jane Doe's portfolio?
> **Bot:** Jane Doe's portfolio totals $1,250,162: VTI $500,096 (40%), VXUS $250,010 (20%), BND $312,529 (25%) …
> **You:** And how did she do this year?
> **Bot:** Jane's portfolio is up 3.9% year to date …
> **You:** What is a Roth IRA?
> **Bot:** *(no lookup, a plain answer)*

A purpose-built **classifier** (the OpenAI Decisions API) decides whether a message needs data, and a **chat
model** writes the answer. Orkes runs both, plus the HTTP calls in between, and records every step.

![convo_v3_chat_turn flow](flow.svg)

## Prerequisites

- Everything from [v1](../v1/README.md#prerequisites): the Python SDK, `.env`, an LLM integration and the AI
  prompt `convo_wealth_advisor`.
- An **OpenAI API key with access to the Decisions API** (beta, `gpt-6-luna` only). The Orkes LLM integration's
  key cannot be referenced from a workflow, so v3 needs its own copy as a secret.
- An **Orkes secret** named `openai_api_key` holding that key (Orkes UI → Secrets → Add secret), with **Read**
  access for your application (Access Control → Applications → your app → Permissions → Secrets).
- Three **Orkes environment variables** (Definitions → Environment Variables), type Plain Text:

  | Name | Value |
  | --- | --- |
  | `convo_data_url` | `https://raw.githubusercontent.com/mangatrai/conductor-demos/main/convo-agent/v3/data/portfolios.json` |
  | `convo_prices_url` | `https://query1.finance.yahoo.com/v8/finance/spark` |
  | `convo_decisions_url` | `https://api.openai.com/v1/decisions` |

- Internet access from your cluster to `raw.githubusercontent.com`, `api.openai.com` and
  `query1.finance.yahoo.com`.

## Install

Register both workflows (or import the two JSON files in Definitions → Workflow, `convo_v3_get_portfolio`
first, because the chat turn calls it):

```bash
cd convo-agent
python -m v3.register
```

## Run

From `convo-agent/`:

| Command | What it does |
| --- | --- |
| `python -m v3.chat` | Chat in the terminal. Each reply prints the route the turn took and a link to its execution. |
| `python -m v3.chat --session S --prev E` | Continue session `S` from its last completed execution `E`. |
| `python -m v3.smoke` | Automated test, about 30 seconds. Exit code 0 means pass. See [Smoke test](#smoke-test). |
| `python -m v3.durability` | A turn fails at the answer step and is rerun from that step only. See [Durability](#durability). |
| `python -m v3.determinism` | The same question several ways; prints the path each execution took. See [Determinism](#determinism). |

Things to try:

1. "What's in Jane Doe's portfolio?" Live numbers. Open the execution and click `lookup_ref` to see the child
   execution with the raw API responses.
2. "And how did she do this year?" The classifier works out "she" from the conversation.
3. "What is a Roth IRA?" No lookup: `need_lookup_ref` takes the default branch.
4. "What's in Zelda Quimby's portfolio?" Not a client, so no lookup, and the bot says so.

The clients are fictional. Their holdings (share counts) are in [`data/portfolios.json`](data/portfolios.json); the
prices are real.

## How it works

### The chat turn: `convo_v3_chat_turn`

| Task | Type | What it does |
| --- | --- | --- |
| `config_ref` | Inline | Picks the three URLs: from the environment variables, or from the run's input when it passes its own. |
| `has_prev_ref`, `load_prev_ref`, `build_ref` | Switch, Get Workflow, Inline | Memory, exactly as in v1. |
| `roster_ref` | HTTP, optional | Fetches the client list from `data/portfolios.json`. |
| `question_ref` | Inline | Builds the classifier request: the last 6 messages plus two questions (below). |
| `decide_ref` | HTTP, optional | Calls the OpenAI Decisions API with the key from the secret `openai_api_key`. |
| `route_ref` | Inline | Turns the classifier's answers into one action (table below). |
| `need_lookup_ref` | Switch | Runs `lookup_ref` only for the action `lookup`. |
| `lookup_ref` | Sub Workflow, optional | Runs `convo_v3_get_portfolio` as a child execution. |
| `context_ref` | Inline | Adds a system message for this turn only: the portfolio numbers, "no such client" or "ask which client". |
| `chat_ref` | LLM Chat Complete | The answer, with the AI prompt, the history, the system message and the new message. |
| `save_ref` | Inline | Saves the history as in v1. The system message is never saved. |

Inputs: `sessionId`, `prevExecutionId`, `message`, `llmProvider`, `model`. Optional: `dataUrl`, `pricesUrl`,
`decisionsUrl` replace the environment variables for one run. Output: v1's `reply`, `history`, `executionId`,
`sessionId`, `restored`, plus `decision` (what `route_ref` decided and why) and `lookup` (`null`, or the client,
total, YTD return, whether prices were live, and the child execution id).

### The classifier: OpenAI Decisions API

The Decisions API answers only with choices the request lists, each with a probability and a confidence. It does
not write text. `question_ref` asks two questions:

```json
{"model": "gpt-6-luna",
 "input": "advisor: What's in Jane Doe's portfolio?\nassistant: ...\nadvisor: And how did she do this year?",
 "questions": [
   {"type": "choice", "name": "intent", "instructions": "What does the advisor's LAST message ask for?",
    "choices": [{"value": "portfolio", "description": "a specific client's holdings, value, allocation or performance"},
                {"value": "general",   "description": "anything else: concepts, planning math, small talk"}]},
   {"type": "choice", "name": "client", "instructions": "Which client is the LAST message about? ...",
    "choices": [{"value": "Jane Doe", "description": "Jane Doe, Moderate risk client of advisor Priya Nair"},
                "... one choice per client from the client list ...",
                {"value": "none", "description": "no specific client, or a client who is not in this list"}]}]}
```

Answer (shortened): `intent` = `portfolio` (confidence 0.94), `client` = `Jane Doe` (confidence 0.99).

`route_ref` turns the answers into one action:

| Classifier answer | Action | The reply |
| --- | --- | --- |
| portfolio, a known client, confidence ≥ 0.6 | `lookup` | Uses the live numbers. |
| portfolio, client `none` | `unknown_client` | Says this is not a client, and lists the known ones. |
| portfolio, client confidence < 0.6 | `clarify` | Asks which client the advisor means. |
| general, or no answer (classifier failed) | `general` | A plain answer, as in v1. |

### The lookup: `convo_v3_get_portfolio`

Its own workflow (input `clientName`), so other callers can use it too; v4 offers it as an MCP tool.

| Task | Type | What it does |
| --- | --- | --- |
| `config_ref` | Inline | Picks `dataUrl` and `pricesUrl`, as in the chat turn. |
| `holdings_ref` | HTTP, optional, 1 retry | Fetches the clients and their share counts. |
| `pick_ref` | Inline | Finds the client (case-insensitive) and lists the symbols to price. |
| `prices_ref` | HTTP, optional, 1 retry | One Yahoo Finance call for all symbols: last price, today's change and last year's close. |
| `value_ref` | Inline | Shares × price per holding, totals, today's and year-to-date change. Prices are rounded to cents first, so shares × price always equals the value shown. Without live prices it uses the stored `fallbackPrice` values and sets `live` to false. |

Output: `found`, `clientName`, `riskProfile`, `advisor`, `live`, `asOf`, `totalValue`, `dayChangePct`,
`ytdReturnPct`, `cash`, `holdings`, `error`, `knownClients`.

### The secret

`decide_ref` sends `Authorization: Bearer ${workflow.secrets.openai_api_key}`. Orkes puts the value in at run
time, and the execution shows the task input as `Bearer ***`. Two things to know:

- **Masking covers the task input, not the response.** A service that echoes request headers back would put the
  real value in the task output. The Decisions API does not echo it.
- **A misspelled secret name does not fail the task.** Orkes sends the name itself (`Bearer no_such_secret`), and
  the input still shows `***`. If a keyed API answers 401, check the secret name first.

## Durability

Orkes stores the output of every finished task on the execution. A turn that fails halfway does not lose the
work it already did, and it can continue from the failed step.

`python -m v3.durability` shows it:

1. A turn runs with a model that does not exist. The classifier and the lookup complete; `chat_ref` fails, so
   the execution is FAILED.
2. The execution is rerun **from `chat_ref`** with the model fixed. The 9 tasks before it keep their task ids
   and results: the Decisions API and Yahoo are not called again. Only `chat_ref` and `save_ref` run, and the
   execution COMPLETES under the same id.
3. The next message passes that execution id as `prevExecutionId`. The memory is intact.

The same in the Orkes UI: open the failed execution and re-run it from `chat_ref` (when an input must change), or
retry it (when the cause was temporary, such as a provider outage).

Optional tasks are the other half. If the client list, the classifier, the prices or the whole lookup fail, the
failure is recorded on the execution and the turn still answers: as a general question, with stored prices, or
saying the data is unavailable.

## Determinism

The LLMs are not deterministic: the same question gets differently worded answers. The flow around them is:

- The classifier can only answer with the listed choices, and its answer is recorded on the execution.
- `route_ref` maps that recorded answer to an action with plain code. Same answer, same action.
- The workflow definition fixes which tasks each action runs. There is no other path.
- A rerun reuses the recorded answer instead of asking again, so a recovered turn takes the path the original
  took.

`python -m v3.determinism` sends "What's in Raj Patel's portfolio?" three times, two rewordings of it and one
general question, then counts the paths:

```
6 executions, 2 distinct paths:
  5 x config > has_prev > build > roster > question > decide > route > need_lookup > lookup > context > chat > save
  1 x config > has_prev > build > roster > question > decide > route > need_lookup > context > chat > save
```

## Smoke test

`python -m v3.smoke` prints one line per check, with a link to the execution:

| Check | What it proves |
| --- | --- |
| URLs from environment variables | A normal run takes all three URLs from the `convo_*_url` variables. |
| Portfolio question uses the live total | The classifier routes to the lookup, prices are live, and the reply contains the computed total. |
| Pronoun resolved from history | "And how did she do this year?" after a Jane Doe question looks up Jane Doe. |
| General question: no lookup | A general question never runs `lookup_ref`. |
| Unknown client: no lookup | A name that is not a client never runs `lookup_ref`. |
| Lookup data not saved to history | The history holds only user and assistant messages. |
| Prices down | With `pricesUrl` pointing nowhere, the turn completes with stored prices and `live` = false. |
| Classifier down | With `decisionsUrl` pointing nowhere, the turn completes as a general question. |
| Rerun from `chat_ref` | A turn that fails at `chat_ref` completes after a rerun from that task, without running the classifier or the lookup again. |

## Known issues

- **The Decisions API is in beta** and supports only `gpt-6-luna`. Without access, every turn is answered as a
  general question, and no lookups happen.
- **The Yahoo Finance endpoint is unofficial.** It needs no key, but has no SLA and its terms allow personal use.
  When it fails, the lookup uses the stored prices and says they are not live.
- **Edits to `portfolios.json` take up to 5 minutes to show.** `raw.githubusercontent.com` caches files.
- **Year-to-date returns assume no trades this year.** They compare today's prices with last year's closing
  prices for the current share counts.
- **The classifier sees the last 6 messages.** A pronoun that refers further back is not resolved, and the bot
  asks which client, or answers generally.
- **Every turn fetches the client list,** even for general questions. It is one small HTTP call.
- **The client threshold (0.6) is a starting value.** A vague message about a real client can land on `clarify`.

## Why this design

**Why a classifier instead of asking the chat model for JSON?** A chat model told to "answer in JSON" can return
anything; the Decisions API can only return the listed choices, with a confidence. It is also faster and cheaper
(input tokens only), and the decision is a separate, readable step in the execution. Each step uses the kind
of model built for it.

**Why a code step (`route_ref`) between the classifier and the Switch?** The rules (thresholds, what `none`
means, what happens when the classifier fails) live in one small function you can read and test. The Switch then
branches on one value.

**Why give the classifier the client list?** It can only pick a client that exists. A name that is not a client
becomes `none`, so the lookup is never called with a made-up name.

**Why a sub workflow for the lookup?** It is reusable on its own (v4 exposes it over MCP), and its execution is a
separate record with the raw API responses, linked from the turn.

**Why is the lookup a system message, and why is it not saved?** The numbers are for this answer. Saving them
would make the history large and would let a later turn answer from stale prices. Every portfolio question
looks the numbers up again.

**Why an HTTP task for the Decisions API?** Orkes has no built-in task for it. An HTTP task with a secret works
for any API, and the key stays out of the workflow definition.

**Why fictional holdings and real prices?** No public API has client portfolios; that is private bank data. Real
prices make the numbers change every day, which shows that the data comes from a live call.

**Why environment variables for the URLs, and why `config_ref`?** The URLs are settings, not data: they belong
to the cluster, and both workflows use them. In an environment variable, a URL changes in one place without
editing a workflow. A workflow input's default cannot read an environment variable (it stays the literal
text `${workflow.env...}`), so `config_ref` makes the choice instead: the run's input if it has one, otherwise the
variable. The smoke test uses that to point one URL at a broken address and check the failure paths.

**Why are so many tasks optional?** For a chat, a degraded answer is better than a failed turn. Each optional
task's failure is still recorded on the execution.
