"""Register task definitions, user forms and the workflow in Orkes (safe to run again)."""
import json
import sys

import _path
from app.orkes import OrkesError, client

DEMO = _path.DEMO_DIR


def main() -> int:
    o = client()
    defs = json.loads((DEMO / "workflows" / "task_defs.json").read_text())
    try:
        o.register_task_defs(defs)
    except OrkesError:
        o.update_task_defs(defs)
    print(f"  task definitions: {', '.join(d['name'] for d in defs)}")

    for path in sorted((DEMO / "forms").glob("*.json")):
        form = json.loads(path.read_text())
        try:
            o.save_user_form(form)
        except OrkesError as e:
            print(f"  could not save form {form['name']}: {e}")
            print("  (Human Tasks must be enabled on the cluster, and the key needs permission to manage forms)")
            return 1
        print(f"  user form: {form['name']}")

    wf = json.loads((DEMO / "workflows" / "acme_audit_file_processing.json").read_text())
    o.upsert_workflow_defs([wf])
    print(f"  workflow: {wf['name']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
