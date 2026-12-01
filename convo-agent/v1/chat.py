"""Terminal chat on the v1 workflow. Each message is one run of convo_v1_chat_turn.

    python -m v1.chat                                   # new session
    python -m v1.chat --session S --prev EXECUTION_ID   # continue an earlier session
    python -m v1.chat --provider Orkes-Anthropic --model claude-haiku-5-5  # swap the LLM: inputs only, no workflow edit

The script holds only two pointers: the session id and the last completed execution id.
The conversation itself lives in Orkes, in each execution's output.
"""
import argparse
import uuid

from conductor.client.http.models.start_workflow_request import StartWorkflowRequest

from common.orkes import clients, ui_url

WORKFLOW = "convo_v1_chat_turn"


def turn(workflow_client, session, prev, message, overrides=None):
    """Run one turn and wait for it (Orkes synchronous execution). Returns a WorkflowRun."""
    request = StartWorkflowRequest(
        name=WORKFLOW,
        version=1,
        correlation_id=session,  # so Orkes search by correlation id lists every turn of the session
        input={"sessionId": session, "prevExecutionId": prev, "message": message, **(overrides or {})},
    )
    return workflow_client.execute_workflow(request, wait_for_seconds=30)


def main():
    ap = argparse.ArgumentParser(description="v1 chat: one workflow execution per message")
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
            prev = run.workflow_id  # only a completed turn moves the memory pointer
        else:
            print("(turn ended %s, open the execution to see why)" % run.status)
        print("     %s" % ui_url("/execution/" + run.workflow_id))

    print("\nresume with: python -m v1.chat --session %s --prev %s" % (session, prev))


if __name__ == "__main__":
    main()
