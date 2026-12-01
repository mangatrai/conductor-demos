"""Register (or update) the v1 workflow on Orkes:  python -m v1.register

Same result as importing convo_v1_chat_turn.json in the Orkes UI.
"""
import json
import os

from common.orkes import clients, ui_url

WORKFLOW_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "convo_v1_chat_turn.json")


def main():
    with open(WORKFLOW_FILE) as f:
        wf = json.load(f)
    clients().get_metadata_client().register_workflow_def(wf, overwrite=True)
    print("registered %s: %s" % (wf["name"], ui_url("/workflowDef/" + wf["name"])))


if __name__ == "__main__":
    main()
