"""Register (or update) the v3 workflows on Orkes:  python -m v3.register

Same result as importing the two JSON files in the Orkes UI. The portfolio workflow goes first, because the
chat turn calls it as a sub workflow.
"""
import json
import os

from common.orkes import clients, ui_url

HERE = os.path.dirname(os.path.abspath(__file__))
WORKFLOWS = ["convo_v3_get_portfolio.json", "convo_v3_chat_turn.json"]


def main():
    metadata = clients().get_metadata_client()
    for name in WORKFLOWS:
        with open(os.path.join(HERE, name)) as f:
            wf = json.load(f)
        metadata.register_workflow_def(wf, overwrite=True)
        print("registered %s: %s" % (wf["name"], ui_url("/workflowDef/" + wf["name"])))


if __name__ == "__main__":
    main()
