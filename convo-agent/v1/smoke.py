"""v1 smoke test on Orkes:  python -m v1.smoke   (exit code 0 = pass)

1. Two turns chained by execution id: turn 2 must remember turn 1 (55 -> 62 is 7 years).
2. A previous execution id from another session must start fresh (restored = false).
"""
import sys
import uuid

from common.orkes import clients, ui_url
from v1.chat import turn


def main():
    wf = clients().get_workflow_client()
    session, prev, run = "v1-smoke-" + uuid.uuid4().hex[:8], "", None
    for message in ("My client is 55 and wants to retire at 62.", "How many years does he have?"):
        run = turn(wf, session, prev, message)
        print("%-9s %s" % (run.status, ui_url("/execution/" + run.workflow_id)))
        if run.status != "COMPLETED":
            print("FAIL: turn did not complete")
            return 1
        prev = run.workflow_id

    out = run.output
    print("reply: %s" % out["reply"])
    remembered = out["restored"] and len(out["history"]) == 4 and ("7" in out["reply"] or "seven" in out["reply"].lower())

    other = turn(wf, "v1-smoke-other", prev, "Hello")
    isolated = other.status == "COMPLETED" and other.output["restored"] is False

    print("memory across turns: %s" % ("ok" if remembered else "FAIL"))
    print("other session starts fresh: %s" % ("ok" if isolated else "FAIL"))
    return 0 if remembered and isolated else 1


if __name__ == "__main__":
    sys.exit(main())
