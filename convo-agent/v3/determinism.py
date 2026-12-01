"""Determinism demo:  python -m v3.determinism [--runs 3]

LLMs are not deterministic, so where is the determinism? In the flow around them:

- The classifier can only answer with the choices the workflow lists, and its answer is recorded on the execution.
- route_ref turns that recorded answer into one action with plain code: same answer, same action.
- The workflow definition fixes which tasks each action runs. There is no other path.

This script sends the same question several times, plus differently worded versions of it, and prints the path
each execution took. The wording of the replies varies; the path does not.
"""
import argparse
import uuid

from common.orkes import clients, ui_url
from v3.chat import turn

QUESTIONS = [
    ("What's in Raj Patel's portfolio?", None),
    ("Show me Raj Patel's holdings", "reworded"),
    ("how's raj patel's account looking", "reworded"),
    ("What is dollar-cost averaging? One sentence.", "different question"),
]


def main():
    ap = argparse.ArgumentParser(description="v3 determinism demo")
    ap.add_argument("--runs", type=int, default=3, help="how many times to send the first question")
    args = ap.parse_args()

    wf = clients().get_workflow_client()
    plan = [(QUESTIONS[0][0], "same question") for _ in range(args.runs)] + QUESTIONS[1:]
    paths = {}
    for message, kind in plan:
        run = turn(wf, "v3-determinism-" + uuid.uuid4().hex[:8], "", message)
        tasks = [t.reference_task_name for t in wf.get_workflow(run.workflow_id, include_tasks=True).tasks]
        d = (run.output or {}).get("decision") or {}
        path = " > ".join(t.replace("_ref", "") for t in tasks)
        paths.setdefault(path, []).append(message)
        print("\n%s  [%s]  %s" % (message, kind, ui_url("/execution/" + run.workflow_id)))
        print("  decision: %s, client %s (confidence %s)" % (d.get("action"), d.get("client"), d.get("clientConfidence")))
        print("  path:     %s" % path)
        print("  reply:    %s" % ((run.output or {}).get("reply") or "").replace("\n", " ")[:110])

    print("\n%d executions, %d distinct paths:" % (len(plan), len(paths)))
    for path, messages in paths.items():
        print("  %d x %s" % (len(messages), path))


if __name__ == "__main__":
    main()
