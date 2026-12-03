"""v5 web page: the chat, and next to it every human-in-the-loop step the chat triggered.

    python -m v5.web [--port 8750]      (from convo-agent/)

One server runs every flavor (v5/flavors.py) in one AgentRuntime. The page switches between them with
?flavor=...; each flavor keeps its own conversations, and all share the same approval workflow.

Why a server (same reasons as dispute_demo's FastAPI app):
  - the agent's Python side runs here: AgentRuntime starts and continues chats, and runs the tool workers
    (get_portfolio, request_action, check_action) that the agent's executions call;
  - approvals are answered through the Orkes Human Task API, which needs the Orkes key; the browser never
    sees it.

The page polls GET /api/chats/{chat} while the agent works. A message is answered in a background thread,
because an answer can wait a long time for an approver, and the approver may be using this same page.
"""
import os
import re
import threading
import time
from contextlib import asynccontextmanager
from pathlib import Path

from conductor.ai.agents import AgentRuntime
from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from common.orkes import ui_url
from v5 import orkes_rest
from v5.orkes_rest import OrkesError
from v5.session import ChatBusy

STATIC = Path(__file__).resolve().parent / "static"
from v5.flavors import BLURBS, FLAVORS, LABELS, sessions

DEFAULT_FLAVOR = os.environ.get("CONVO_V5_FLAVOR", "v5a")

state = {}          # rt, chats: flavor -> ChatSessions
working = {}        # chat id -> {"since": ms, "error": str} while a message is being answered
working_lock = threading.Lock()


@asynccontextmanager
async def lifespan(_app):
    with AgentRuntime() as rt:
        state["rt"] = rt
        state["chats"] = {f: sessions(f, rt) for f in FLAVORS}
        yield


app = FastAPI(title="convo-agent v5", lifespan=lifespan)
app.mount("/static", StaticFiles(directory=STATIC), name="static")


def _chat(name, flavor):
    """(chat id, ChatSessions) for a signed-in name and a flavor. Each flavor keeps its own conversations."""
    if flavor not in FLAVORS:
        raise HTTPException(404, f"unknown flavor {flavor}")
    cid = re.sub(r"[^a-z0-9]+", "-", name.strip().lower()).strip("-")
    if not cid:
        raise HTTPException(400, "chat name is empty")
    return f"web-{flavor}-{cid}", state["chats"][flavor]


FlavorParam = Query(DEFAULT_FLAVOR)


@app.get("/")
def page():
    return FileResponse(STATIC / "index.html")


@app.get("/api/config")
def config():
    return {"uiUrl": ui_url(), "defaultFlavor": DEFAULT_FLAVOR,
            "flavors": [{"id": f, "label": LABELS[f], "blurb": BLURBS[f]} for f in FLAVORS]}


@app.get("/api/chats/{name}")
def get_chat(name: str, flavor: str = FlavorParam):
    cid, chats = _chat(name, flavor)
    with working_lock:
        busy = dict(working.get(cid) or {})
    timeline = chats.timeline(cid)
    msg = busy.get("message")
    if msg and not busy.get("error"):
        # The message being answered shows at once, even before Orkes has recorded it (a new execution
        # takes a few seconds to start).
        users = [m for m in timeline if m["who"] == "user"]
        recorded = users and users[-1]["text"] == msg and (users[-1]["at"] or 0) >= busy["since"] - 5000
        if not recorded:
            timeline.append({"who": "user", "text": msg, "at": busy["since"], "actions": []})
    return {"chat": cid, "flavor": flavor, "timeline": timeline,
            "working": bool(busy) and not busy.get("error"), "error": busy.get("error", "")}


class Message(BaseModel):
    message: str = Field(min_length=1, max_length=4000)


@app.post("/api/chats/{name}/messages", status_code=202)
def post_message(name: str, body: Message, flavor: str = FlavorParam):
    cid, chats = _chat(name, flavor)
    with working_lock:
        if cid in working and not working[cid].get("error"):
            raise HTTPException(409, "The assistant is still answering the previous message.")
        working[cid] = {"since": int(time.time() * 1000), "message": body.message.strip()}

    def answer():
        try:
            chats.send(cid, body.message.strip())
            with working_lock:
                working.pop(cid, None)
        except ChatBusy as e:
            with working_lock:
                working[cid] = {"error": str(e)}
        except Exception as e:  # shown on the page; the chat itself stays on Orkes
            with working_lock:
                working[cid] = {"error": f"{type(e).__name__}: {e}"[:400]}

    threading.Thread(target=answer, daemon=True).start()
    return {"accepted": True}


@app.post("/api/chats/{name}/reset")
def reset_chat(name: str, flavor: str = FlavorParam):
    """Start over. The old executions stay on Orkes; the last one is cancelled if it still waits."""
    cid, chats = _chat(name, flavor)
    last = chats.archive(cid)
    with working_lock:
        working.pop(cid, None)
    if last:
        try:
            state["rt"].cancel(last, reason="chat reset from the web page")
        except Exception:
            pass  # already ended
    return {"archived": last}


class Decision(BaseModel):
    decision: str = Field(pattern="^(APPROVE|REJECT)$")
    note: str = ""
    user: str = Field(min_length=1, max_length=120)


@app.post("/api/approvals/{task_id}")
def decide(task_id: str, body: Decision):
    """Answer an approval as `user` (the page offers the task's assignee). Orkes checks it against the form."""
    try:
        orkes_rest.complete_human_task(task_id, body.user, {"decision": body.decision, "note": body.note,
                                                                      "decidedBy": body.user})
    except OrkesError as e:
        raise HTTPException(e.status if 400 <= e.status < 500 else 502, str(e))
    return {"ok": True}
