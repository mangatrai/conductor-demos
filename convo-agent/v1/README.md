# v1: chat with memory across executions

Each chat message is one short run of the workflow `convo_v1_chat_turn`. A turn reads the previous turn's
execution by id, so the conversation lives in Orkes, not in the client and not at the LLM vendor.

```
turn 1: chat_turn(sessionId=S, prevExecutionId="",  message) -> execution E1 (output: reply, history)
turn 2: chat_turn(sessionId=S, prevExecutionId=E1, message) -> E2 reads E1's history with GET_WORKFLOW
```

## The workflow (`convo_v1_chat_turn.json`)

| Task | Type | What it does |
| --- | --- | --- |
| `has_prev_ref` | Switch | Is there a previous execution id? Turn 1 skips the load. |
| `load_prev_ref` | Get Workflow | Reads the previous execution by id. Optional, so a bad id just starts fresh. |
| `build_ref` | JSON JQ Transform | Keeps the old history only if that turn COMPLETED and belongs to this session; builds the LLM messages (system prompt + history + new message). |
| `chat_ref` | LLM Chat Complete | Calls the LLM integration named in `llmProvider`, with `model`. |
| `save_ref` | JSON JQ Transform | Appends the user message and the reply; keeps the last 20. |

Output: `reply`, `history`, `executionId`, `sessionId`, `restored`.

The system prompt is not stored in the history: it comes from the input every turn.

## Run it

From `convo-agent/`, with the repo `.env` pointing at your Orkes cluster:

```bash
python -m v1.register   # or import convo_v1_chat_turn.json in the Orkes UI
python -m v1.chat       # chat in the terminal; each reply prints its execution link
python -m v1.smoke      # automated check: memory across turns, other sessions start fresh
```

Without the script: in the Orkes UI, Run Workflow with `sessionId` and `message`, then copy the execution id
into the next run's `prevExecutionId`.

## In Orkes

- Open any execution: the input has the user message, the output has the reply and the history.
- Search executions by correlation id = the session id: every turn of the session is listed.
- Swap the LLM by changing only the `llmProvider` and `model` inputs (`--provider` / `--model` in the chat).
