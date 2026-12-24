"""Register the task definitions and workflows in Conductor (safe to run again).

Workflow steps written in JavaScript live in workflows/js/ and are placed into the definitions here.
"""
import json
import sys

import _path
from app.orkes import OrkesError, client

WORKFLOWS = _path.DEMO_DIR / "workflows"
NAMES = ["launch_safing", "launch_flight", "launch_mission"]


def with_scripts(node):
    if isinstance(node, dict):
        return {k: with_scripts(v) for k, v in node.items()}
    if isinstance(node, list):
        return [with_scripts(v) for v in node]
    if isinstance(node, str) and node.startswith("@js/"):
        return (WORKFLOWS / node[1:]).read_text()
    return node


def main() -> int:
    o = client()
    defs = json.loads((WORKFLOWS / "task_defs.json").read_text())
    try:
        o.register_task_defs(defs)
    except OrkesError:
        o.update_task_defs(defs)
    print(f"  {len(defs)} task definitions")
    for name in NAMES:
        o.upsert_workflow_defs([with_scripts(json.loads((WORKFLOWS / f"{name}.json").read_text()))])
        print(f"  workflow: {name}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
