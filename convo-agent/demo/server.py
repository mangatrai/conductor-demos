"""The demo site: every convo-agent version in one place, in plain or guided-tour mode.

    python -m demo [--port 8700]      (from convo-agent/)

  /        home: the five versions (plain) or the journey as levels with challenges (tour)
  /v1 /v3  console-style chat that runs the version's workflow, with the steps Orkes ran, live
  /v2/     the v2 page as is (the browser calls the Orkes API Gateway itself)
  /v4      the v4 MCP tools: list them, call one; Claude Desktop setup
  /v5/     the v5 app (mounted; its agents and workers run in this process)

Tour progress is kept per signed-in name in demo/.progress.json. A challenge is marked done only from a real
execution that shows it: the server checks the execution, never the browser's word.
"""
import json
import os
import re
import threading
import time
from contextlib import asynccontextmanager
from pathlib import Path

from conductor.client.http.models.start_workflow_request import StartWorkflowRequest
from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse, RedirectResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from common.orkes import _load_env, clients, ui_url
from demo.content import CHALLENGES, LEVELS, STEP_LABELS
from v5.web import server as v5web

_load_env()
HERE = Path(__file__).resolve().parent
APP_DIR = HERE.parent
STATIC = HERE / "static"
PROGRESS = Path(os.environ.get("CONVO_DEMO_PROGRESS", HERE / ".progress.json"))
CONSOLE_WORKFLOWS = {"v1": ("convo_v1_chat_turn", APP_DIR / "v1" / "convo_v1_chat_turn.json"),
                     "v3": ("convo_v3_chat_turn", APP_DIR / "v3" / "convo_v3_chat_turn.json")}
PROVIDERS = {"openai": None,  # the workflow's own default
             "anthropic": {"llmProvider": "Orkes-Anthropic", "model": "claude-haiku-5-5"}}


@asynccontextmanager
async def lifespan(_app):
    async with v5web.lifespan(v5web.app):  # v5's agent runtime and tool workers live in this process
        yield


app = FastAPI(title="convo-agent demo", lifespan=lifespan)
wf = clients().get_workflow_client()


@app.middleware("http")
async def recheck_pages(request, call_next):
    """Pages and their scripts: browsers recheck them on each load (etag), so an updated page is never stale."""
    response = await call_next(request)
    response.headers.setdefault("Cache-Control", "no-cache")
    return response


# ------------------------------------------------------------------------------------------------ pages
@app.get("/")
def home():
    return FileResponse(STATIC / "index.html")


@app.get("/v1")
@app.get("/v3")
def console_page():
    return FileResponse(STATIC / "console.html")


@app.get("/v4")
def tools_page():
    return FileResponse(STATIC / "tools.html")


@app.get("/v2")
def v2_slash():
    return RedirectResponse("/v2/")  # the page's relative links need the trailing slash


@app.get("/v5")
def v5_slash():
    return RedirectResponse("/v5/")


@app.get("/v2/")
def v2_page():
    """The v2 page as is: inside the site it loads /static/site.js for the header, sign-in and tour."""
    return FileResponse(APP_DIR / "v2" / "web" / "index.html")


@app.get("/v2/config.js")
def v2_config():
    _load_env()
    cfg = {"gatewayUrl": os.environ.get("CONVO_GATEWAY_URL", ""), "gatewayKey": os.environ.get("CONVO_GATEWAY_KEY", ""),
           "uiUrl": ui_url()}
    return Response("window.CONVO = %s;\n" % json.dumps(cfg), media_type="application/javascript")


app.mount("/static", StaticFiles(directory=STATIC), name="static")
app.mount("/v2", StaticFiles(directory=APP_DIR / "v2" / "web"), name="v2")
app.mount("/v5", v5web.app)


# ------------------------------------------------------------------------------------------------ site data
@app.get("/api/site")
def site():
    return {"uiUrl": ui_url(), "levels": LEVELS, "challenges": CHALLENGES,
            "gatewayConfigured": bool(os.environ.get("CONVO_GATEWAY_URL")),
            "mcpConfigured": bool(os.environ.get("CONVO_MCP_URL"))}


# ------------------------------------------------------------------------------------------------ progress
_lock = threading.Lock()


def _who(name):
    who = re.sub(r"[^a-z0-9]+", "-", (name or "").strip().lower()).strip("-")
    if not who:
        raise HTTPException(400, "sign in first")
    return who


def _load_progress():
    try:
        return json.loads(PROGRESS.read_text())
    except (FileNotFoundError, ValueError):
        return {}


def mark(name, challenge, evidence=""):
    """Record a completed challenge. Called only after the server has checked an execution."""
    if not name or challenge not in CHALLENGES:
        return
    who = _who(name)
    with _lock:
        data = _load_progress()
        done = data.setdefault(who, {}).setdefault("done", {})
        if challenge not in done:
            done[challenge] = {"at": int(time.time() * 1000), "evidence": evidence}
            PROGRESS.write_text(json.dumps(data, indent=2))


@app.get("/api/progress/{name}")
def get_progress(name: str):
    _check_v5(name)
    return {"done": _load_progress().get(_who(name), {}).get("done", {})}


@app.delete("/api/progress/{name}")
def reset_progress(name: str):
    """Start the tour over: clear the challenges and start new v5 conversations (every framework), since v5
    progress is read from those. The browser clears its own v1 / v2 / v3 conversations. Executions stay on Orkes."""
    with _lock:
        data = _load_progress()
        data.pop(_who(name), None)
        PROGRESS.write_text(json.dumps(data, indent=2))
    if "chats" in v5web.state:
        for flavor in v5web.state["chats"]:
            try:
                v5web.reset_chat(name, flavor)
            except Exception:
                pass  # nothing to start over for this framework
    return {"reset": True}


class Evidence(BaseModel):
    executionId: str = Field(min_length=8, max_length=64)


@app.post("/api/progress/{name}/v2")
def check_v2(name: str, body: Evidence):
    """The v2 page keeps its last execution id in the browser; the server checks that execution: a completed
    v1 chat turn that came in through the API Gateway."""
    try:
        w = wf.get_workflow(body.executionId, include_tasks=False)
    except Exception:
        return {"ok": False}
    via_gateway = "requestMetadata" in (w.input or {})
    ok = w.workflow_name == "convo_v1_chat_turn" and w.status == "COMPLETED" and via_gateway
    if ok:
        mark(name, "v2.web", body.executionId)
    return {"ok": ok}


def _check_v5(name):
    """v5 challenges, from the v5 app's own conversations for this name (every framework)."""
    if not name or "chats" not in v5web.state:
        return
    try:
        cid = _who(name)
        used = []
        for flavor, chats in v5web.state["chats"].items():
            chat_id = f"web-{flavor}-{cid}"
            if chats.executions(chat_id):
                used.append(flavor)
            for a in chats.actions(chat_id):
                if a.get("status") == "EXECUTED" and a.get("approvalNeeded"):
                    mark(name, "v5.approve", a["requestId"])
                if a.get("status") == "REJECTED":
                    mark(name, "v5.decline", a["requestId"])
        if len(used) >= 2:
            mark(name, "v5.frameworks", ",".join(used))
    except Exception:
        pass  # progress is best effort; the demo itself must never fail because of it


# ------------------------------------------------------------------------------------------------ v1 / v3 console
def _flatten(tasks, depth=0, out=None):
    out = [] if out is None else out
    for t in tasks:
        out.append({"ref": t["taskReferenceName"], "type": t["type"], "depth": depth,
                    "label": STEP_LABELS.get(t["taskReferenceName"], t["taskReferenceName"]),
                    "description": t.get("description", ""), "optional": t.get("optional", False)})
        for branch in (t.get("decisionCases") or {}).values():
            _flatten(branch, depth + 1, out)
        _flatten(t.get("defaultCase") or [], depth + 1, out)
    return out


PLANS = {v: _flatten(json.loads(path.read_text())["tasks"]) for v, (_, path) in CONSOLE_WORKFLOWS.items()}


class Turn(BaseModel):
    sessionId: str = Field(min_length=1, max_length=80)
    prevExecutionId: str = ""
    message: str = Field(min_length=1, max_length=2000)
    provider: str = "openai"
    name: str = ""


@app.post("/api/console/{version}/turn")
def console_turn(version: str, body: Turn):
    """Start one turn (not wait for it): the page then follows the execution step by step."""
    if version not in CONSOLE_WORKFLOWS:
        raise HTTPException(404, "unknown version")
    name, _ = CONSOLE_WORKFLOWS[version]
    req = StartWorkflowRequest(name=name, version=1, correlation_id=body.sessionId, input={
        "sessionId": body.sessionId, "prevExecutionId": body.prevExecutionId, "message": body.message.strip(),
        **(PROVIDERS.get(body.provider) or {})})
    return {"executionId": wf.start_workflow(req)}


@app.get("/api/console/{version}/execution/{execution_id}")
def console_execution(version: str, execution_id: str, name: str = ""):
    """The execution as the steps panel shows it: every step of the workflow, run or skipped, with timings."""
    if version not in CONSOLE_WORKFLOWS:
        raise HTTPException(404, "unknown version")
    w = wf.get_workflow(execution_id, include_tasks=True)
    ran = {t.reference_task_name: t for t in w.tasks}
    finished = w.status != "RUNNING"
    steps = []
    for p in PLANS[version]:
        t = ran.get(p["ref"])
        if t is None:
            status, ms, note = ("skipped" if finished else "pending"), None, ""
        else:
            status = {"COMPLETED": "done", "IN_PROGRESS": "running", "SCHEDULED": "running"}.get(t.status, "failed")
            ms = (t.end_time - t.start_time) if t.end_time and t.start_time else None
            note = ""
            if p["type"] == "SWITCH":
                note = "→ " + ", ".join(str(x) for x in ((t.output_data or {}).get("evaluationResult") or []))
        steps.append({**p, "status": status, "ms": ms, "note": note})
    out = w.output or {}
    if finished and name:
        _console_challenges(version, name, w, out)
    return {"status": w.status, "steps": steps, "reply": out.get("reply"), "restored": out.get("restored"),
            "decision": out.get("decision"), "lookup": out.get("lookup"),
            "provider": (w.input or {}).get("llmProvider") or "Orkes-OpenAI",
            "totalMs": (w.end_time - w.start_time) if w.end_time and w.start_time else None,
            "reason": w.reason_for_incompletion, "url": ui_url("/execution/" + execution_id)}


def _console_challenges(version, name, w, out):
    if w.status != "COMPLETED":
        return
    eid = w.workflow_id
    if version == "v1":
        if out.get("restored"):
            mark(name, "v1.memory", eid)
        if "anthropic" in str((w.input or {}).get("llmProvider", "")).lower():
            mark(name, "v1.provider", eid)
    if version == "v3":
        if (out.get("lookup") or {}).get("found"):
            mark(name, "v3.lookup", eid)
        if (out.get("decision") or {}).get("action") == "unknown_client":
            mark(name, "v3.unknown", eid)


# ------------------------------------------------------------------------------------------------ v4 MCP tools
async def _mcp(action, tool=None, args=None):
    import httpx2
    from mcp.client.session import ClientSession
    from mcp.client.streamable_http import streamable_http_client

    _load_env()
    url, key = os.environ.get("CONVO_MCP_URL"), os.environ.get("CONVO_GATEWAY_KEY")
    if not (url and key):
        raise HTTPException(503, "Set CONVO_MCP_URL and CONVO_GATEWAY_KEY in .env (see v4/README.md).")
    async with httpx2.AsyncClient(headers={"Authorization": "Bearer " + key}, timeout=httpx2.Timeout(90)) as http, \
            streamable_http_client(url, http_client=http) as (read, write), ClientSession(read, write) as mcp:
        await mcp.initialize()
        if action == "list":
            return [{"name": t.name, "description": t.description, "inputSchema": t.input_schema}
                    for t in (await mcp.list_tools()).tools]
        result = await mcp.call_tool(tool, args or {})
        text = result.content[0].text if result.content else ""
        try:
            data = json.loads(text)
        except (ValueError, TypeError):
            data = None
        return {"isError": bool(result.is_error), "text": text, "data": data}


@app.get("/api/v4/tools")
async def v4_tools():
    return {"tools": await _mcp("list"), "url": os.environ.get("CONVO_MCP_URL", "")}


class ToolCall(BaseModel):
    tool: str = Field(pattern="^[A-Za-z0-9_]+$")
    args: dict = {}
    name: str = ""


@app.post("/api/v4/call")
async def v4_call(body: ToolCall):
    started = time.time()
    res = await _mcp("call", body.tool, body.args)
    res["ms"] = int((time.time() - started) * 1000)
    data = res.get("data") or {}
    if not res["isError"] and (data.get("found") or data.get("reply")):
        mark(body.name, "v4.tool", data.get("executionId") or body.tool)
    if data.get("executionId"):
        res["url"] = ui_url("/execution/" + data["executionId"])
    return res


@app.get("/api/v4/claude-desktop")
def v4_claude_desktop():
    return json.loads((APP_DIR / "v4" / "claude_desktop_config.example.json").read_text())
