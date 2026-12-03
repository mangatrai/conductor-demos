"""Terminal chat with a v5 agent:  python -m v5.chat [--chat NAME] [--flavor v5a|v5b]

Run it again later with the same --chat name to continue where you left off ("log back in").
When an action needs approval, you can answer here as the approver, or leave it to the Orkes Human Tasks
inbox (or the web page) and keep waiting.

Commands: /history  /actions  /quit
"""
import argparse
import sys

from conductor.ai.agents import AgentRuntime

from common.orkes import ui_url
from v5 import advisor, orkes_rest
from v5.flavors import FLAVORS, sessions
from v5.session import ChatBusy


def show_action(a):
    amount = f" ${a['amount']:,.0f}" if a.get("amount") else ""
    line = f"  [action] {a['action']}{amount} for {a['clientName']}: {a['status']}"
    if a.get("approvalNeeded"):
        line += f" | approver: {a['approver']}"
    print(line)
    print(f"           rule: {a.get('rule')}")
    print(f"           {ui_url('/execution/' + a['requestId'])}")


def approval_prompt():
    """on_wait callback: when an action is waiting for its approver, offer to answer as that approver here."""
    asked = set()

    def on_wait(eid):
        for a in advisor.chat_actions(eid):
            if a["status"] != "PENDING_APPROVAL" or a["requestId"] in asked:
                continue
            asked.add(a["requestId"])
            show_action(a)
            user = a["assignee"] if a["approverRole"] == "OWNER" else "priya.nair"
            ans = input(f"  Approve as {user}? [a]pprove / [r]eject / [w]ait for the Orkes inbox: ").strip().lower()
            if ans[:1] in ("a", "r"):
                note = input("  Note (optional): ").strip()
                orkes_rest.complete_human_task(a["humanTaskId"], user, {
                    "decision": "APPROVE" if ans[:1] == "a" else "REJECT", "note": note, "decidedBy": user})
            else:
                print("  Waiting. Approve it in Orkes: Human Tasks (or the web page).")
    return on_wait


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--chat", default="terminal", help="chat name; reuse it to continue a chat later")
    ap.add_argument("--flavor", default="v5a", choices=sorted(FLAVORS))
    args = ap.parse_args()

    with AgentRuntime() as rt:
        chats = sessions(args.flavor, rt)
        history = chats.history(args.chat)
        if history:
            print(f"Continuing chat '{args.chat}' ({len(chats.executions(args.chat))} execution(s)):")
            for who, text in history[-6:]:
                print(f"  {who}> {text}")
        print("Type a message (/history, /actions, /quit).")
        while True:
            try:
                msg = input("\nyou> ").strip()
            except (EOFError, KeyboardInterrupt):
                break
            if not msg:
                continue
            if msg == "/quit":
                break
            if msg == "/history":
                for who, text in chats.history(args.chat):
                    print(f"  {who}> {text}")
                continue
            if msg == "/actions":
                for a in chats.actions(args.chat):
                    show_action(a)
                continue
            try:
                turn = chats.send(args.chat, msg, on_wait=approval_prompt())
            except ChatBusy as e:
                print(f"  ({e})")
                continue
            if turn.reseeded and chats.mode == "long":
                print("  (earlier execution had ended: continued in a new one, seeded with the transcript)")
            for a in turn.actions:
                show_action(a)
            if turn.error:
                print(f"  ({turn.error})")
            print(f"agent> {turn.reply}")
            print(f"  {ui_url('/execution/' + turn.execution_id)}")
    print("Bye. The chat stays open on Orkes; run again with the same --chat to continue.")


if __name__ == "__main__":  # required: tool workers run in spawned subprocesses
    sys.exit(main())
