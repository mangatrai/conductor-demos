"""Remove every mission of this demo from Conductor, running ones included."""
import sys

import _path  # noqa: F401
from app.orkes import OrkesError, client

WORKFLOWS = "launch_mission,launch_flight,launch_safing"


def main() -> int:
    o, removed, seen = client(), 0, set()
    for _ in range(20):
        found = [w for w in o.search_workflows(f"workflowType IN ({WORKFLOWS})", 100) if w["workflowId"] not in seen]
        if not found:
            break
        for w in found:
            seen.add(w["workflowId"])
            try:
                if w["status"] in ("RUNNING", "PAUSED"):
                    o.terminate_workflow(w["workflowId"], "demo reset")
                o.remove_workflow(w["workflowId"])
                removed += 1
            except OrkesError as e:
                if e.status != 404:
                    print(f"  could not remove {w['workflowId']}: {e}")
    print(f"  removed {removed} execution(s)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
