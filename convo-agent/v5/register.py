"""Register what the v5 agents call on Orkes:  python -m v5.register

1. Decision rule `convo_v5_action_rules` from rules/convo_v5_action_rules.csv (Definitions > Decision Rules).
   Every run saves the CSV, so a demo starts from the repo's rules. Edit the rule live in the Orkes UI; the
   next action uses it.
2. User form `convo_v5_approval_form` (the approver's form).
3. Workflow `convo_v5_action`: decision rule -> approval (HUMAN task) when needed -> the action (simulated).

The agents themselves need no registration: the SDK sends the agent to the server when it starts a chat.
"""
import json
import os
import sys

from common.orkes import clients, ui_url
from v5 import orkes_rest
from v5.orkes_rest import OrkesError

HERE = os.path.dirname(os.path.abspath(__file__))
RULE_NAME = "convo_v5_action_rules"


def main():
    with open(os.path.join(HERE, "rules", RULE_NAME + ".csv")) as f:
        csv = f.read()
    try:
        orkes_rest.call("POST", "/business-rules", json={"name": RULE_NAME, "csvData": csv})
    except OrkesError as e:
        if e.status == 403:
            sys.exit(f"Orkes refused to save decision rule '{RULE_NAME}' (403). Give the application behind "
                     "CONDUCTOR_AUTH_KEY the 'Business Rule Manager' role in Access Control > Applications, "
                     "then run this again.")
        raise
    print(f"saved decision rule {RULE_NAME}: {ui_url('/businessRules')}")

    with open(os.path.join(HERE, "forms", "convo_v5_approval_form.json")) as f:
        form = json.load(f)
    orkes_rest.call("POST", "/human/template", json=form, params={"newVersion": "false"})
    print(f"saved user form {form['name']}")

    with open(os.path.join(HERE, "workflows", "convo_v5_action.json")) as f:
        wf = json.load(f)
    clients().get_metadata_client().register_workflow_def(wf, overwrite=True)
    print(f"registered {wf['name']}: {ui_url('/workflowDef/' + wf['name'])}")


if __name__ == "__main__":
    main()
