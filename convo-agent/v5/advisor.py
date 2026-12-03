"""What every v5 flavor shares: the model, the persona and the tool functions.

Each flavor wraps these plain functions in its own tool decorator (v5a: @tool, v5b: @function_tool,
v5d: LangChain @tool). The tools are thin: each starts an Orkes workflow and reads its result.

  get_portfolio   -> workflow convo_v3_get_portfolio (from v3)
  request_action  -> workflow convo_v5_action: decision rule -> approval (HUMAN task) when needed -> action
  check_action    -> reads a convo_v5_action execution
"""
import os
import time

from conductor.client.http.models.start_workflow_request import IdempotencyStrategy, StartWorkflowRequest

from common.orkes import _load_env, clients

_load_env()  # at import too: tool workers run in spawned subprocesses

MODEL = os.environ.get("CONVO_V5_MODEL", "Orkes-OpenAI/gpt-6.2-sol")
ACTION_WORKFLOW = "convo_v5_action"
ACTIONS = ["buy", "sell", "move_cash", "transfer_out", "send_statement"]
APPROVAL_WAIT = int(os.environ.get("CONVO_APPROVAL_WAIT", "1800"))  # seconds request_action waits for an approver

PERSONA = (
    "You are a friendly, concise wealth advisor's assistant. Remember what the user tells you about their clients.\n"
    "- For any question about a named client's portfolio, call get_portfolio with the client's full name and "
    "answer from its result. Never invent holdings.\n"
    "- When the user asks you to DO something in a client's account (buy, sell, move cash between holdings, "
    "transfer money out of the account, send a statement), call request_action once. amount is the US dollar "
    "value (0 for a statement); if the user gives shares, price them with get_portfolio first. Never decide "
    "approval yourself: the request_action workflow decides who approves, and waits for them.\n"
    "- Report its result plainly: EXECUTED (say it is done and give the confirmation number), "
    "REJECTED (say who declined it and their note), or PENDING_APPROVAL (say who must approve). "
    "For a later question about a pending request, call check_action with its requestId.\n"
    "- Questions are not actions: never call request_action to answer a question."
)

CHAT_RULE = (" This is an ongoing chat. Always answer the user by calling convo_v5_reply; never answer in plain "
             "text. Its result is the user's next message.")


def _wf():
    return clients().get_workflow_client()


def get_portfolio(clientName: str) -> dict:
    """Look up one client's investment portfolio by full client name: holdings, live prices and total value.
    Use it for any question about a named client's portfolio."""
    wf = _wf()
    wid = wf.start_workflow_by_name("convo_v3_get_portfolio", {"clientName": clientName})
    for _ in range(60):  # poll instead of a sync execute
        run = wf.get_workflow(wid, include_tasks=False)
        if run.status != "RUNNING":
            return {"status": run.status, "workflowId": wid, **(run.output or {})}
        time.sleep(1)
    return {"status": "TIMED_OUT", "workflowId": wid}


def action_state(wid: str) -> dict:
    """Summarize one convo_v5_action execution for the model, the terminal chat and the web page."""
    w = _wf().get_workflow(wid, include_tasks=True)
    inp, out = w.input or {}, w.output or {}
    route = next((t.output_data.get("result", {}) for t in w.tasks if t.reference_task_name == "route"
                  and t.status == "COMPLETED"), {})
    human = next((t for t in w.tasks if t.task_type == "HUMAN"), None)
    state = {
        "requestId": wid,
        "clientName": inp.get("clientName"), "action": inp.get("action"), "amount": inp.get("amount"),
        "details": inp.get("details"),
        "approvalNeeded": route.get("approvalNeeded"),
        "approver": route.get("approverLabel"),
        "approverRole": route.get("approver"),  # OWNER / ADVISOR / NONE
        "assignee": route.get("assignee"),
        "rule": route.get("reason"),
        "startTime": w.start_time,
    }
    if w.status == "RUNNING":
        state["status"] = "PENDING_APPROVAL" if human else "DECIDING"
        if human:
            state["humanTaskId"] = human.task_id
    elif w.status == "COMPLETED":
        state.update({k: out.get(k) for k in ("status", "decision", "note", "confirmation", "executedAt",
                                               "summary")})
    else:
        state["status"] = w.status  # FAILED / TERMINATED / TIMED_OUT
    if human is not None and human.status == "COMPLETED":
        state["decidedBy"] = (human.output_data or {}).get("decidedBy")
    return state


def _current_execution_id() -> str:
    """The agent execution this tool call belongs to: the worker's task context (conductor-python), which
    works the same whichever framework wrote the agent."""
    try:
        from conductor.client.context.task_context import get_task_context
        return get_task_context().get_workflow_instance_id() or ""
    except Exception:  # not running inside a worker (e.g. called directly)
        return ""


def request_action(clientName: str, action: str, amount: float, details: str, chat_id: str = "") -> dict:
    """Ask for an action in a client's account. Starts convo_v5_action, which decides who must approve, waits
    for them, then runs the action. Waits up to APPROVAL_WAIT seconds for the outcome.

    chat_id defaults to the agent execution calling this tool. It is the correlation id (the web page finds a chat's actions by it) and part of the idempotency
    key: if this tool task is retried, say after a worker restart, it gets the same request back instead of a
    second approval. So repeating the very same request in the same chat returns the first one's outcome."""
    chat_id = chat_id or _current_execution_id()
    req = StartWorkflowRequest(name=ACTION_WORKFLOW, version=1, correlation_id=chat_id or None, input={
        "clientName": clientName, "action": action, "amount": float(amount or 0), "details": details})
    if chat_id:
        req.idempotency_key = f"{chat_id}:{action}:{clientName}:{float(amount or 0):.2f}"
        req.idempotency_strategy = IdempotencyStrategy.RETURN_EXISTING
    wid = _wf().start_workflow(req)
    deadline = time.time() + APPROVAL_WAIT
    while True:
        state = action_state(wid)
        if state["status"] not in ("DECIDING", "PENDING_APPROVAL") or time.time() > deadline:
            return state
        time.sleep(2)


def check_action(requestId: str) -> dict:
    """Current state of an earlier request_action, by its requestId."""
    return action_state(requestId)


def chat_actions(chat_execution_id: str) -> list[dict]:
    """Every convo_v5_action a chat execution started (correlation id = the chat execution id), oldest first."""
    found = _wf().get_by_correlation_ids(ACTION_WORKFLOW, [chat_execution_id], include_completed=True,
                                         include_tasks=False)
    runs = sorted(found.get(chat_execution_id, []), key=lambda w: w.start_time or 0)
    return [action_state(w.workflow_id) for w in runs]
