# v1: chat with memory

A terminal chat with a wealth-advisor assistant. Each message is one short run of the Orkes workflow
`convo_v1_chat_turn`. The conversation is stored in Orkes: each turn reads the previous turn's execution
by id and carries its history forward.

```
turn 1: convo_v1_chat_turn(sessionId=S, prevExecutionId="",  message) -> execution E1 (reply, history)
turn 2: convo_v1_chat_turn(sessionId=S, prevExecutionId=E1, message) -> E2 reads E1's history
```

## Prerequisites

- Python 3.10 or later.
- An Orkes Conductor cluster and an application key whose role can register and run workflows.
- An LLM integration with at least one model, and Execute permission on it for your application key
  (Access Control → Applications → your app → Permissions → Integration). The defaults are
  `Orkes-OpenAI` / `gpt-6-luna`. Any other integration works, for example `Orkes-Anthropic` / `claude-haiku-5-5`.
- The AI prompt `convo_wealth_advisor` (Definitions → AI Prompts). Select every model you will run it with,
  and use this template:

  ```
  You are a wealth advisor assistant helping a financial advisor with questions about their clients.

  - Be concise: a few sentences unless the advisor asks for detail.
  - Use what the advisor has already told you in this conversation, such as client ages, goals and numbers, instead of asking again.
  - When you calculate something, show the short arithmetic.
  - If you need information you don't have, say what is missing.
  - Never make up account balances, holdings or market data.
  ```

## Install

1. Install the Conductor Python SDK (v1 needs nothing else):

   ```bash
   pip install "conductor-python>=2,<3"
   ```

2. Create `.env` at the repository root (it is git-ignored):

   ```
   CONDUCTOR_SERVER_URL=https://<your-cluster>/api
   CONDUCTOR_AUTH_KEY=<key id>
   CONDUCTOR_AUTH_SECRET=<key secret>
   ```

3. Register the workflow (or paste `convo_v1_chat_turn.json` into Definitions → Workflow in the UI):

   ```bash
   cd convo-agent
   python -m v1.register
   ```

## Run

From `convo-agent/`:

| Command | What it does |
| --- | --- |
| `python -m v1.chat` | Chat in the terminal. Each reply prints a link to its execution. `/quit` leaves and prints a resume command. |
| `python -m v1.chat --session S --prev E` | Continue session `S` from its last completed execution `E`. |
| `python -m v1.chat --provider Orkes-Anthropic --model claude-haiku-5-5` | Use another LLM. Only the inputs change, not the workflow. |
| `python -m v1.smoke` | Automated test, about 20 seconds. Exit code 0 means pass. See [Smoke test](#smoke-test). |

Without Python: in the UI, run the workflow with `sessionId` and `message`, then put the execution id in the
next run's `prevExecutionId`.

To see a whole conversation in the UI, search executions by correlation id. The chat sets the correlation id
to the session id.

## How it works

| Task | Type | What it does |
| --- | --- | --- |
| `has_prev_ref` | Switch | Turn 1 has no previous execution id, so it skips the load. |
| `load_prev_ref` | Get Workflow | Reads the previous execution by id. Optional: a bad id starts fresh instead of failing the turn. |
| `build_ref` | Inline (JavaScript) | Keeps the old history only if that execution COMPLETED and has the same `sessionId`. Builds the messages: history + new message. |
| `chat_ref` | LLM Chat Complete | Calls `llmProvider` / `model`, with the AI prompt `convo_wealth_advisor` as `instructions`. |
| `save_ref` | Inline (JavaScript) | Appends the user message and the reply, and keeps the last 20 messages. |

Workflow output: `reply`, `history`, `executionId`, `sessionId`, `restored` (true if the history was carried over).

The client holds only two values: the session id and the last completed execution id. A failed turn does not
move the pointer, so the next message continues from the last good turn.

## Smoke test

`python -m v1.smoke` runs 17 short turns and prints one line per check, with a link to the execution:

| Check | What it proves |
| --- | --- |
| Memory (default LLM) | Turn 2 remembers turn 1: "55, retire at 62" → "7 years". |
| Memory (second LLM) | The same on `Orkes-Anthropic` / `claude-haiku-5-5`, with only the inputs changed. `--swap PROVIDER/MODEL` picks another LLM, `--swap ""` skips this check. |
| Trim | After 11 turns, the history holds the last 20 messages and starts with a user message. |
| Other session's id | An execution id from another session starts fresh. |
| Unknown id | An id that does not exist starts fresh. Get Workflow fails, but it is optional, so the turn completes. |
| Failed previous turn | A turn whose LLM call failed is not used as memory. |

## Known issues

- **History is capped at 20 messages** (10 exchanges). Older messages are dropped, not summarized.
- **Losing the execution id starts a new conversation.** To recover it, search by correlation id
  (the session id) and pass the newest completed execution as `--prev`.
- **The chat waits 30 seconds for a reply.** A slower turn prints `turn ended RUNNING`. The turn still
  finishes in Orkes, but the chat does not pick it up.
- **Memory lasts only as long as the cluster keeps executions.** If the previous execution is gone, the
  turn starts fresh (`restored: false`).
- **Two messages sent in parallel from the same turn fork the conversation.** Each one sees only the old
  history.
- **The AI prompt must list every model you use.** Add a model to the prompt before you pass it as `--model`.
- **Replies vary in length by model.** Haiku answers at more length than Luna with the same prompt.
- **No `temperature`.** Current Claude models reject it, so the workflow does not send it.
- **`maxTokens` is 500.** Reasoning models spend some of it on thinking, so a long answer could be cut off.
  This has not happened in tests.

## Why this design

**Why not let the client keep the history?** This is the multi-turn example in the Orkes LLM Chat Complete docs:
one task, and the client sends the whole history every time. It is simpler, but then Orkes is only an LLM
proxy. Every client (terminal, web page, API) has to store and trim the conversation itself. In v1, any client
can continue a conversation with one id.

**Why not OpenAI's `previousResponseId`?** OpenAI then keeps the conversation, and the workflow is one task. But
it only works with OpenAI, so switching to Anthropic breaks the conversation. The history also leaves Orkes:
an execution shows only the newest message, and you cannot trim it or check which session it belongs to.

**Why not one long-running workflow per chat?** Each message would need a Wait or Human task, plus an idle
timeout, a session length limit and a client that polls for the reply. The execution would sit idle while the
user thinks. With one short run per message, the reply comes straight back.

**Why pass the previous execution id instead of searching for it?** Reading an execution by id always returns
the turn that just finished. Search results can lag a few seconds behind.

**Why Inline tasks instead of JSON JQ Transform or Set Variable?** The two history steps have to decide (use
the old history or not), join lists and cut a list to 20. A `${...}` reference cannot do any of that, and
Set Variable only stores values that `${...}` gives it. JQ and Inline can both compute; Inline is plain
JavaScript, which is easier to read and explain.

**Why a saved AI prompt instead of a system message?** You can change the instructions in the Orkes UI without
touching the workflow, and the next turn uses them. The prompt is managed in one place, so later versions can reuse it.
