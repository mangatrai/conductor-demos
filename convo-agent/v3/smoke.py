"""v3 smoke test on Orkes:  python -m v3.smoke   (exit code 0 = pass)

0. Without overrides, the turn takes its URLs from the Orkes environment variables convo_*_url.
1. Portfolio question: the classifier routes to the lookup, and the reply uses the live total.
2. Follow-up with a pronoun ("she"): the classifier resolves it from the history.
3. General question: no lookup runs.
4. Unknown client: no lookup runs; the turn says so.
5. Lookup data is not saved to history.
6. Prices unavailable: the turn completes with stored prices (live = false).
7. Classifier unavailable: the turn completes as a general question.
8. Recovery: a turn that fails at the answer step is rerun from that step; the decision and lookup are not redone.
"""
import re
import sys
import time
import uuid

from conductor.client.http.models import RerunWorkflowRequest
from conductor.client.http.models.start_workflow_request import StartWorkflowRequest

from common.orkes import clients, ui_url
from v3.chat import WORKFLOW, turn

BROKEN_PRICES = "https://query1.finance.yahoo.com/v8/finance/no-such-endpoint"
BROKEN_DECISIONS = "https://api.openai.com/v1/no-such-endpoint"


def session():
    return "v3-smoke-" + uuid.uuid4().hex[:8]


def path(wf, run):
    """The task reference names this execution ran, in order."""
    return [t.reference_task_name for t in wf.get_workflow(run.workflow_id, include_tasks=True).tasks]


def output(run):
    return run.output if run is not None and run.status == "COMPLETED" else {}


def action(run):
    return (output(run).get("decision") or {}).get("action")


def wait_done(wf, workflow_id, timeout=30):
    start = time.time()
    while True:
        run = wf.get_workflow(workflow_id, include_tasks=True)
        if run.status != "RUNNING" or time.time() - start > timeout:
            return run
        time.sleep(0.5)


def main():
    wf = clients().get_workflow_client()
    results = []

    def check(name, ok, run, note=""):
        link = ui_url("/execution/" + run.workflow_id) if run is not None else ""
        results.append(bool(ok))
        print("%-4s %-44s %s %s" % ("ok" if ok else "FAIL", name, link, note), flush=True)

    # 1. Portfolio question
    s = session()
    first = turn(wf, s, "", "What's in Jane Doe's portfolio? Give the total value.")
    lookup = output(first).get("lookup") or {}
    total = str(int(lookup.get("totalValue") or 0))
    digits = re.sub(r"\D", "", output(first).get("reply", ""))
    check("portfolio question uses the live total",
          action(first) == "lookup" and lookup.get("found") and lookup.get("live") and int(total) > 0
          and total[:3] in digits,
          first, "(total %s)" % total)

    # 0. URLs from the environment variables (no override was passed in turn 1)
    config = [t for t in wf.get_workflow(first.workflow_id, include_tasks=True).tasks
              if t.reference_task_name == "config_ref"]
    urls = (config[0].output_data or {}).get("result") or {} if config else {}
    check("URLs from environment variables",
          all(str(urls.get(k, "")).startswith("https://") for k in ("dataUrl", "pricesUrl", "decisionsUrl")), first)

    # 2. Follow-up with a pronoun
    second = turn(wf, s, first.workflow_id, "And how did she do this year?")
    d = output(second).get("decision") or {}
    check("pronoun resolved from history",
          output(second).get("restored") and d.get("action") == "lookup" and d.get("clientName") == "Jane Doe", second)

    # 3 and 4. No lookup for a general question or an unknown client
    general = turn(wf, session(), "", "What is a Roth IRA? One sentence.")
    check("general question: no lookup", action(general) == "general" and "lookup_ref" not in path(wf, general), general)
    unknown = turn(wf, session(), "", "What's in Zelda Quimby's portfolio?")
    check("unknown client: no lookup",
          action(unknown) == "unknown_client" and "lookup_ref" not in path(wf, unknown), unknown)

    # 5. The system note with the numbers is never saved
    history = output(second).get("history", [])
    check("lookup data not saved to history",
          len(history) == 4 and all(m["role"] in ("user", "assistant") for m in history), second)

    # 6. Prices unavailable
    stale = turn(wf, session(), "", "What's in Raj Patel's portfolio?", {"pricesUrl": BROKEN_PRICES})
    lk = output(stale).get("lookup") or {}
    check("prices down: stored prices, live = false", lk.get("found") and lk.get("live") is False, stale)

    # 7. Classifier unavailable
    blind = turn(wf, session(), "", "What's in Raj Patel's portfolio?", {"decisionsUrl": BROKEN_DECISIONS})
    check("classifier down: answered as general", action(blind) == "general" and output(blind).get("reply"), blind)

    # 8. Fail at the answer step, then rerun from it
    wid = wf.start_workflow(StartWorkflowRequest(name=WORKFLOW, version=1, input={
        "sessionId": session(), "message": "What's in Tom Becker's portfolio?", "model": "no-such-model"}))
    failed = wait_done(wf, wid)
    before = {t.reference_task_name: t.task_id for t in failed.tasks}
    chat = [t for t in failed.tasks if t.reference_task_name == "chat_ref"][0]
    wf.rerun_workflow(wid, RerunWorkflowRequest(re_run_from_task_id=chat.task_id,
                                                task_input=dict(chat.input_data, model="gpt-6-luna")))
    time.sleep(1)
    rerun = wait_done(wf, wid)
    after = {t.reference_task_name: t.task_id for t in rerun.tasks}
    kept = [ref for ref in ("decide_ref", "lookup_ref") if before.get(ref) and before[ref] == after.get(ref)]
    check("rerun from chat_ref keeps decision + lookup",
          failed.status == "FAILED" and rerun.status == "COMPLETED" and len(kept) == 2, rerun)

    print("\n%d/%d checks passed" % (sum(results), len(results)))
    return 0 if all(results) else 1


if __name__ == "__main__":
    sys.exit(main())
