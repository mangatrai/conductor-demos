"""v5 smoke test:  python -m v5.smoke [v5a|v5b]

Runs one chat against a v5 flavor on Orkes and checks:
  1. memory         "55, retiring at 62" then "How many years left?" -> 7
  2. tool           "What's in Jane Doe's portfolio?" calls get_portfolio, and starts no action
  3. log back in    a fresh session object (as after an app restart) continues the same execution
  4. ended chat     (v5a only) after the execution is cancelled, the next message starts a new one seeded with the transcript
  5. owner approval  $50,000 cash move -> the account owner approves -> EXECUTED
  6. no approval    a statement copy -> runs with no approver
  7. advisor reject  a $5,000 buy -> the advisors group rejects -> REJECTED
  8. visible        every execution (chat and actions) can be opened in Orkes
Approvals are answered through the Orkes Human Task API, as the web page does.
"""
import os
import re
import sys
import tempfile
import time

from conductor.ai.agents import AgentRuntime

from common.orkes import clients, ui_url
from v5 import advisor, orkes_rest
from v5.flavors import LABELS, sessions

results = []


def check(name, ok, detail=""):
    results.append(ok)
    print(f"{'PASS' if ok else 'FAIL'}  {name}" + (f"  ({detail})" if detail else ""))


def approver(decision, note):
    """on_wait callback: answer every pending approval in this chat as its assignee."""
    def on_wait(eid):
        for a in advisor.chat_actions(eid):
            if a["status"] == "PENDING_APPROVAL":
                user = a["assignee"] if a["approver"] != "Advisor" else "advisor.smoke"
                orkes_rest.complete_human_task(a["humanTaskId"], user, {"decision": decision, "note": note, "decidedBy": user})
    return on_wait


def seven(text):
    return re.search(r"\b(7|seven)\b", text, re.I) is not None


def end(rt, eid, reason):
    """Cancel a chat execution and wait until it has ended."""
    try:
        rt.cancel(eid, reason=reason)
    except Exception:
        pass
    for _ in range(10):
        if clients().get_workflow_client().get_workflow(eid, include_tasks=False).status != "RUNNING":
            return
        time.sleep(1)


def tools_called(eid):
    w = clients().get_workflow_client().get_workflow(eid, include_tasks=True)
    return {t.task_def_name for t in w.tasks}  # a worker task shows its tool name as its type


def main():
    flavor = (sys.argv[1:] or ["v5a"])[0]
    store = os.path.join(tempfile.mkdtemp(), "chats.json")
    chat = f"smoke-{flavor}-{int(time.time())}"
    wf = clients().get_workflow_client()
    print(f"flavor {flavor} ({LABELS[flavor]})")
    with AgentRuntime() as rt:
        s = sessions(flavor, rt, store=store)
        long = s.mode == "long"

        t = s.send(chat, "My client is 55, retiring at 62.")
        print(f"first execution: {ui_url('/execution/' + t.execution_id)}")
        first = t.execution_id
        t = s.send(chat, "How many years left?")
        check("1 memory: 55 -> 62 answers 7", seven(t.reply) and (t.execution_id == first) == long, t.reply[:120])

        t = s.send(chat, "What's in Jane Doe's portfolio?")
        check("2 tool: get_portfolio called, no action",
              "get_portfolio" in tools_called(t.execution_id) and not t.actions, t.reply[:120])

        s2 = sessions(flavor, rt, store=store)  # as if the app restarted
        t = s2.send(chat, "What retirement age did I mention for my client?")
        check("3 log back in: remembers 62" + (" in the same execution" if long else ""),
              "62" in t.reply and (t.execution_id == first or not long), t.reply[:120])

        if long:
            end(rt, first, "smoke: simulate an ended chat")
            t = s2.send(chat, "Remind me: how many years until my client retires?")
            check("4 ended chat: new execution seeded with transcript answers 7",
                  t.reseeded and t.execution_id != first and seven(t.reply), t.reply[:120])

        t = s2.send(chat, "Move $50,000 of Jane Doe's cash into BND.", on_wait=approver("APPROVE", "ok from smoke"))
        a = t.actions[0] if t.actions else {}
        check("5 owner approval: jane.doe approves, done",
              a.get("assignee") == "jane.doe" and a.get("status") == "EXECUTED" and "TX-" in t.reply, t.reply[:160])

        t = s2.send(chat, "Please send Jane Doe a copy of her latest statement.")
        a = t.actions[0] if t.actions else {}
        check("6 no approval: statement runs without an approver",
              a.get("approvalNeeded") is False and a.get("status") == "EXECUTED", t.reply[:120])

        t = s2.send(chat, "Buy $5,000 of VTI for Raj Patel.", on_wait=approver("REJECT", "not today"))
        a = t.actions[0] if t.actions else {}
        check("7 advisor reject: advisors group declines",
              a.get("approver") == "Advisor" and a.get("status") == "REJECTED", t.reply[:160])

        ids = [e["id"] for e in s2.executions(chat)] + [a["requestId"] for a in s2.actions(chat)]
        visible = all(wf.get_workflow(i, include_tasks=False).workflow_id == i for i in ids)
        check(f"8 visible: {len(ids)} executions open in Orkes", visible)
        for i in ids:
            print("   ", ui_url("/execution/" + i))

        if long:
            end(rt, s2.executions(chat)[-1]["id"], "smoke done")
    print(f"\n{sum(results)}/{len(results)} passed")
    return 0 if all(results) else 1


if __name__ == "__main__":  # required: tool workers run in spawned subprocesses
    sys.exit(main())
