"""v1 smoke test on Orkes:  python -m v1.smoke [--swap PROVIDER/MODEL]   (exit code 0 = pass)

1. Memory: turn 2 remembers turn 1 (55 -> 62 is 7 years).
2. Provider swap: the same two turns on a second LLM integration (--swap "" skips it).
3. Trim: after 11 turns the history holds the last 20 messages and starts with a user message.
4. Another session's execution id starts fresh.
5. An execution id that does not exist starts fresh (Get Workflow fails, but it is optional).
6. A FAILED previous turn starts fresh.
"""
import argparse
import sys
import uuid

from common.orkes import clients, ui_url
from v1.chat import turn

MEMORY = ("My client is 55 and wants to retire at 62.", "How many years does he have?")


def new_session():
    return "v1-smoke-" + uuid.uuid4().hex[:8]


def chain(wf, session, messages, prev="", overrides=None):
    """Run the messages as consecutive turns. Returns the last run, or the first one that did not complete."""
    run = None
    for message in messages:
        run = turn(wf, session, prev, message, overrides)
        if run.status != "COMPLETED":
            break
        prev = run.workflow_id
    return run


def output(run):
    return run.output if run is not None and run.status == "COMPLETED" else {}


def remembers(run):
    out = output(run)
    reply = (out.get("reply") or "").lower()
    return out.get("restored") is True and len(out.get("history", [])) == 4 and ("7" in reply or "seven" in reply)


def main():
    ap = argparse.ArgumentParser(description="v1 smoke test")
    ap.add_argument("--swap", default="Orkes-Anthropic/claude-haiku-5-5",
                    help='second LLM as PROVIDER/MODEL for the swap check; "" skips it')
    args = ap.parse_args()

    wf = clients().get_workflow_client()
    results = []

    def check(name, ok, run):
        link = ui_url("/execution/" + run.workflow_id) if run is not None else ""
        results.append(ok)
        print("%-4s %-40s %s" % ("ok" if ok else "FAIL", name, link), flush=True)

    # 1. Memory, on the default LLM
    session = new_session()
    run = chain(wf, session, MEMORY)
    check("memory across turns (default LLM)", remembers(run), run)
    memory_run = run

    # 2. Provider swap: only the inputs change
    if args.swap:
        provider, model = args.swap.split("/", 1)
        run = chain(wf, new_session(), MEMORY, overrides={"llmProvider": provider, "model": model})
        check("memory across turns (%s)" % model, remembers(run), run)

    # 3. Trim: 9 more turns in session 1 makes 11 turns = 22 messages, trimmed to 20
    run = chain(wf, session, ["Reply with just: OK"] * 9, prev=memory_run.workflow_id)
    history = output(run).get("history", [])
    check("history trimmed to 20, starts with user",
          len(history) == 20 and history[0]["role"] == "user" and history[0]["message"] != MEMORY[0], run)

    # 4. Another session's execution id
    run = turn(wf, new_session(), memory_run.workflow_id, "Hello")
    check("other session's id starts fresh", output(run).get("restored") is False, run)

    # 5. An execution id that does not exist
    run = turn(wf, new_session(), "00000000-0000-0000-0000-000000000000", "Hello")
    load = [t for t in wf.get_workflow(run.workflow_id, include_tasks=True).tasks
            if t.reference_task_name == "load_prev_ref"]
    check("unknown id starts fresh",
          output(run).get("restored") is False and load and load[0].status == "COMPLETED_WITH_ERRORS", run)

    # 6. A FAILED previous turn (an unknown model fails the LLM task)
    session = new_session()
    failed = turn(wf, session, "", "Hello", {"model": "no-such-model"})
    run = turn(wf, session, failed.workflow_id, "Hello")
    check("failed previous turn starts fresh", failed.status == "FAILED" and output(run).get("restored") is False, run)

    print("\n%d/%d checks passed" % (sum(results), len(results)))
    return 0 if all(results) else 1


if __name__ == "__main__":
    sys.exit(main())
