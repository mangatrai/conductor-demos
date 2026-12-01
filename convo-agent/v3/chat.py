"""Terminal chat on the v3 workflow. Each message is one run of convo_v3_chat_turn.

    python -m v3.chat                                   # new session
    python -m v3.chat --session S --prev EXECUTION_ID   # continue an earlier session
    python -m v3.chat --provider Orkes-Anthropic --model claude-haiku-5-5

Each reply is followed by the route the turn took (what the classifier decided) and a link to the execution.
"""
import argparse
import time
import uuid

from conductor.client.http.models.start_workflow_request import StartWorkflowRequest

from common.orkes import clients, ui_url

WORKFLOW = "convo_v3_chat_turn"


def turn(workflow_client, session, prev, message, overrides=None, timeout=30):
    """Run one turn and wait for it (Orkes synchronous execution). Returns the run (status, output, workflow_id)."""
    request = StartWorkflowRequest(
        name=WORKFLOW,
        version=1,
        correlation_id=session,  # Orkes search by correlation id lists every turn of the session
        input={"sessionId": session, "prevExecutionId": prev, "message": message, **(overrides or {})},
    )
    start = time.time()
    run = workflow_client.execute_workflow(request, wait_for_seconds=timeout)
    # Keep waiting until the turn has finished, within the same time budget.
    while run.status == "RUNNING" and time.time() - start < timeout:
        time.sleep(0.5)
        run = workflow_client.get_workflow(run.workflow_id, include_tasks=True)
    return run


def describe(out):
    """One line: the action the turn took and why, plus the lookup result."""
    d, lookup = out.get("decision") or {}, out.get("lookup")
    line = "route: %s (%s)" % (d.get("action"), d.get("reason"))
    if lookup and lookup.get("found"):
        line += " | %s $%s, %s prices as of %s" % (lookup["clientName"], format(round(lookup["totalValue"]), ","),
                                                    "live" if lookup["live"] else "stored", lookup["asOf"])
    elif lookup:
        line += " | lookup failed: %s" % lookup.get("error")
    return line


def main():
    ap = argparse.ArgumentParser(description="v3 chat: one workflow execution per message")
    ap.add_argument("--session", help="session id to continue (the correlation id)")
    ap.add_argument("--prev", default="", help="last completed execution id of that session")
    ap.add_argument("--provider", help="llmProvider input: an LLM integration name in Orkes")
    ap.add_argument("--model", help="model input")
    args = ap.parse_args()

    overrides = {k: v for k, v in (("llmProvider", args.provider), ("model", args.model)) if v}
    workflow_client = clients().get_workflow_client()
    session, prev = args.session or str(uuid.uuid4()), args.prev
    print("session %s (type /quit to leave)" % session)

    while True:
        try:
            message = input("you> ").strip()
        except (EOFError, KeyboardInterrupt):
            break
        if message == "/quit":
            break
        if not message:
            continue
        try:
            run = turn(workflow_client, session, prev, message, overrides)
        except Exception as e:  # network or API error: keep the session, let the user retry
            print("(error: %s)" % e)
            continue
        if run.status == "COMPLETED":
            print("bot> %s" % run.output["reply"])
            print("     %s" % describe(run.output))
            prev = run.workflow_id  # only a completed turn moves the memory pointer
        else:
            print("(turn ended %s, open the execution to see why)" % run.status)
        print("     %s" % ui_url("/execution/" + run.workflow_id))

    print("\nresume with: python -m v3.chat --session %s --prev %s" % (session, prev))


if __name__ == "__main__":
    main()
