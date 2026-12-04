"""Chat sessions on top of long-running agent executions. Used by the terminal chat, the smoke test and the
web page.

One chat = one long-running execution. The agent's reply waits in a convo_v5_reply HUMAN task; the next user
message completes that task. The app keeps only `chat id -> execution ids` (a small JSON file); the
conversation itself lives in the executions on Orkes.

Flavors whose agents can't wait for a human inside an execution (v5b OpenAI Agents SDK) use mode
"per_message": every message is its own execution, its prompt seeded with the transcript so far.

Coming back to a chat (mode "long"):
  - execution still waiting on convo_v5_reply -> the message goes into it (same execution, full memory)
  - execution ended (max_turns reached, timed out, cancelled, failed) -> a new execution starts, its first
    prompt seeded with the transcript rebuilt from the earlier executions
"""
import json
import os
import threading
import time
from dataclasses import dataclass, field

from common.orkes import clients
from v5 import advisor

STORE = os.environ.get("CONVO_V5_CHATS", os.path.join(os.path.dirname(os.path.abspath(__file__)), ".chats.json"))
WAITING = ("SCHEDULED", "IN_PROGRESS")
REPLY_TOOL = "convo_v5_reply"  # the agent's human tool (v5a)
REPLY_TIMEOUT = 180  # seconds to wait for an answer, not counting time spent waiting for an approver


class ChatBusy(RuntimeError):
    """The agent is still working on the previous message."""


@dataclass
class Turn:
    reply: str
    execution_id: str
    reseeded: bool = False          # True when this message started a new execution seeded with the transcript
    actions: list = field(default_factory=list)  # convo_v5_action requests made while answering this message
    error: str = ""


def _replies(w):
    return [t for t in w.tasks if t.task_type == "HUMAN" and t.task_def_name == REPLY_TOOL]


def transcript(w, first_message):
    """The chat inside one execution: the user's first message, then each reply and the user's answer to it."""
    lines = [("user", first_message)]
    for t in _replies(w):
        lines.append(("agent", (t.input_data or {}).get("reply", "")))
        if t.status == "COMPLETED":
            lines.append(("user", (t.output_data or {}).get("response", "")))
    final = (w.output or {}).get("result") if w.status == "COMPLETED" else None
    if isinstance(final, str) and final.strip() and final != lines[-1][1]:
        lines.append(("agent", final))  # the agent answered in plain text and ended
    return lines


def seeded_prompt(history, message):
    text = "\n".join(f"{'User' if who == 'user' else 'Assistant'}: {line}" for who, line in history)
    return f"Earlier in this chat:\n{text}\n\nNew message from the user: {message}"


def start_framework(rt, agent, prompt):
    """Start an OpenAI Agents SDK / LangChain run and make sure its tool workers are running.

    These agents share their tools with v5a, which runs them under its own per-chat routing. Asking the
    runtime's worker manager to start again adds any workers this run still needs (running ones are skipped),
    whichever version was used first in this process."""
    eid = rt.start(agent, prompt).execution_id
    try:
        rt._worker_manager.start()
    except Exception:
        pass  # older/newer SDK without it: nothing to add
    return eid


class ChatSessions:
    """start(prompt) -> execution id and respond(execution id, message) come from the flavor (v5a: AgentRuntime).
    mode "long": one execution per chat (v5a). mode "per_message": one execution per message (respond unused)."""

    def __init__(self, flavor, start, respond, store=STORE, mode="long"):
        self.flavor, self._start, self._respond, self.store, self.mode = flavor, start, respond, store, mode
        self.wf = clients().get_workflow_client()
        self._lock = threading.Lock()

    # -- the chat id -> executions map ----------------------------------------------------------------------
    def _load(self):
        try:
            with open(self.store) as f:
                return json.load(f)
        except FileNotFoundError:
            return {}

    def _save_execution(self, chat_id, execution_id, first, seeded):
        with self._lock:
            data = self._load()
            chat = data.setdefault(chat_id, {"flavor": self.flavor, "executions": []})
            chat["executions"].append({"id": execution_id, "first": first, "seeded": seeded, "at": int(time.time())})
            with open(self.store, "w") as f:
                json.dump(data, f, indent=2)

    def executions(self, chat_id):
        return self._load().get(chat_id, {}).get("executions", [])

    # -- reading a chat -------------------------------------------------------------------------------------
    def history(self, chat_id):
        """The whole chat across its executions, as (who, text) pairs."""
        lines = []
        for e in self.executions(chat_id):
            lines += transcript(self.wf.get_workflow(e["id"], include_tasks=True), e["first"])
        return lines

    def timeline(self, chat_id):
        """The chat for the web page: one entry per message, oldest first, each with its execution id and time
        (ms). Each user message carries the actions requested while answering it, matched by start time."""
        entries = []
        for e in self.executions(chat_id):
            w = self.wf.get_workflow(e["id"], include_tasks=True)
            mine = [{"who": "user", "text": e["first"], "at": w.start_time, "executionId": e["id"],
                     "seeded": e.get("seeded", False), "actions": []}]
            for t in _replies(w):
                mine.append({"who": "agent", "text": (t.input_data or {}).get("reply", ""),
                             "at": t.scheduled_time, "executionId": e["id"]})
                if t.status == "COMPLETED":
                    mine.append({"who": "user", "text": (t.output_data or {}).get("response", ""),
                                 "at": t.end_time or t.update_time, "executionId": e["id"], "actions": []})
            final = (w.output or {}).get("result") if w.status == "COMPLETED" else None
            if isinstance(final, str) and final.strip() and final != mine[-1]["text"]:
                mine.append({"who": "agent", "text": final, "at": w.end_time, "executionId": e["id"]})
            users = [m for m in mine if m["who"] == "user"]
            for a in advisor.chat_actions(e["id"]):
                owner = [u for u in users if (u["at"] or 0) <= (a["startTime"] or 0)]
                (owner[-1] if owner else users[0])["actions"].append(a)
            if w.status != "RUNNING":
                mine.append({"who": "note", "text": f"execution {w.status.lower()}", "executionId": e["id"],
                             "at": w.end_time})
            entries += mine
        return entries

    def archive(self, chat_id):
        """Start over: forget this chat id's executions (they stay on Orkes) and return the last one's id."""
        with self._lock:
            data = self._load()
            chat = data.pop(chat_id, None)
            if chat:
                data[f"{chat_id}@{int(time.time())}"] = chat
            with open(self.store, "w") as f:
                json.dump(data, f, indent=2)
        return chat["executions"][-1]["id"] if chat and chat["executions"] else None

    def actions(self, chat_id):
        """Every action requested in this chat (all executions), oldest first."""
        return [a for e in self.executions(chat_id) for a in advisor.chat_actions(e["id"])]

    # -- sending a message ----------------------------------------------------------------------------------
    def send(self, chat_id, message, on_wait=None):
        """Send one user message and wait for the agent's answer. on_wait(execution_id) is called about once a
        second while waiting (the terminal chat uses it to show pending approvals)."""
        runs = self.executions(chat_id)
        if not runs:
            return self._new_execution(chat_id, message, [], on_wait)
        eid = runs[-1]["id"]
        w = self.wf.get_workflow(eid, include_tasks=True)
        if self.mode == "per_message":
            if w.status == "RUNNING":
                raise ChatBusy("The assistant is still working on the previous message.")
            return self._new_execution(chat_id, message, self.history(chat_id), on_wait)
        if w.status != "RUNNING":
            return self._new_execution(chat_id, message, self.history(chat_id), on_wait)
        replies = _replies(w)
        if not replies or replies[-1].status not in WAITING:
            raise ChatBusy("The assistant is still working on the previous message.")
        actions_before = len(advisor.chat_actions(eid))
        self._respond(eid, message)
        w = self._wait(eid, len(replies), on_wait)
        if w.status != "RUNNING" and len(_replies(w)) == len(replies):
            # Ended without answering (max_turns reached, or failed): continue in a new execution.
            history = self.history(chat_id)
            if history and history[-1] == ("user", message):
                history = history[:-1]
            return self._new_execution(chat_id, message, history, on_wait)
        return self._turn(w, eid, actions_before)

    def _new_execution(self, chat_id, message, history, on_wait):
        prompt = seeded_prompt(history, message) if history else message
        eid = self._start(prompt)
        self._save_execution(chat_id, eid, message, bool(history))
        w = self._wait(eid, 0, on_wait)
        return self._turn(w, eid, 0, reseeded=bool(history))

    def _wait(self, eid, seen, on_wait):
        """Until a new convo_v5_reply task is waiting, or the execution ends. Time spent while an action waits
        for its approver does not count toward REPLY_TIMEOUT."""
        budget = REPLY_TIMEOUT
        while True:
            w = self.wf.get_workflow(eid, include_tasks=True)
            replies = _replies(w)
            if (len(replies) > seen and replies[-1].status in WAITING) or w.status != "RUNNING":
                return w
            if on_wait:
                on_wait(eid)
            if not any(t.status == "IN_PROGRESS" and t.task_def_name == "request_action"
                       for t in w.tasks):
                budget -= 1
            if budget <= 0:
                raise TimeoutError(f"no answer from execution {eid} after {REPLY_TIMEOUT}s")
            time.sleep(1)

    def _turn(self, w, eid, actions_before, reseeded=False):
        replies = _replies(w)
        if replies and replies[-1].status in WAITING:
            reply = (replies[-1].input_data or {}).get("reply", "")
        else:
            reply = str((w.output or {}).get("result") or "")
        error = "" if w.status in ("RUNNING", "COMPLETED") else f"execution {w.status}: {w.reason_for_incompletion or ''}"
        return Turn(reply=reply, execution_id=eid, reseeded=reseeded, error=error,
                    actions=advisor.chat_actions(eid)[actions_before:])
