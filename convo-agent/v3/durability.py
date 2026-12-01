"""Durability demo:  python -m v3.durability

A turn fails at its last LLM step, after the classifier and the portfolio lookup already ran. Orkes kept every
finished step, so we rerun the turn from the failed step only:

1. Start a turn whose answer step is broken (a model that does not exist). The turn FAILS at chat_ref.
2. Rerun it from chat_ref with the model fixed. The classifier and the lookup are NOT called again: same task ids,
   same results. Only chat_ref and save_ref run.
3. Continue the conversation from the recovered execution. Its memory is intact.

The same recovery in the Orkes UI: open the failed execution, click chat_ref, then "Rerun from this task"
(or "Retry" when the cause was temporary, such as a provider outage).
"""
import time
import uuid

from conductor.client.http.models import RerunWorkflowRequest
from conductor.client.http.models.start_workflow_request import StartWorkflowRequest

from common.orkes import clients, ui_url
from v3.chat import WORKFLOW, describe, turn


def wait_done(wf, workflow_id, timeout=30):
    start = time.time()
    while True:
        run = wf.get_workflow(workflow_id, include_tasks=True)
        if run.status != "RUNNING" or time.time() - start > timeout:
            return run
        time.sleep(0.5)


def table(run, before=None):
    for t in run.tasks:
        if before is None:
            note = ""
        elif before.get(t.reference_task_name) == t.task_id:
            note = "kept (not run again)"
        else:
            note = "ran now"
        print("    %-16s %-28s %s" % (t.reference_task_name, t.status, note))


def main():
    wf = clients().get_workflow_client()
    session = "v3-durability-" + uuid.uuid4().hex[:8]
    message = "What's in Jane Doe's portfolio?"

    print("1. A turn whose answer step is broken (model = no-such-model)")
    wid = wf.start_workflow(StartWorkflowRequest(name=WORKFLOW, version=1, correlation_id=session, input={
        "sessionId": session, "message": message, "model": "no-such-model"}))
    failed = wait_done(wf, wid)
    print("   %s: %s\n   %s" % (failed.status, failed.reason_for_incompletion, ui_url("/execution/" + wid)))
    table(failed)

    print("\n2. Rerun from chat_ref with the model fixed")
    chat = [t for t in failed.tasks if t.reference_task_name == "chat_ref"][0]
    before = {t.reference_task_name: t.task_id for t in failed.tasks}
    wf.rerun_workflow(wid, RerunWorkflowRequest(re_run_from_task_id=chat.task_id,
                                                task_input=dict(chat.input_data, model="gpt-6-luna")))
    time.sleep(1)
    recovered = wait_done(wf, wid)
    print("   %s (same execution id)" % recovered.status)
    table(recovered, before)
    print("   bot> %s" % recovered.output.get("reply"))
    print("        %s" % describe(recovered.output))

    print("\n3. Continue the conversation from the recovered turn")
    nxt = turn(wf, session, wid, "And how did she do this year?")
    print("   restored history: %s" % nxt.output.get("restored"))
    print("   bot> %s" % nxt.output.get("reply"))
    print("        %s" % ui_url("/execution/" + nxt.workflow_id))


if __name__ == "__main__":
    main()
