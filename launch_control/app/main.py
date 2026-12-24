"""Web app for Maestro Launch Control: one page plus a small JSON API."""

from __future__ import annotations

import hashlib
import threading
from contextlib import asynccontextmanager
from pathlib import Path

import requests
from fastapi import Body, FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse

from app import mission
from app.control_room import ControlRoom
from app.orkes import OrkesError, client

STATIC = Path(__file__).resolve().parent / "static"
room = ControlRoom()
_start_lock = threading.Lock()


@asynccontextmanager
async def lifespan(_app: FastAPI):
    room.open()
    yield
    room.close()


app = FastAPI(title="Maestro Launch Control", lifespan=lifespan)


@app.exception_handler(OrkesError)
def _orkes_error(_: Request, e: OrkesError):
    return JSONResponse({"detail": f"Orkes returned {e.status}: {e.body[:300]}"}, status_code=502)


@app.exception_handler(requests.RequestException)
def _unreachable(_: Request, e: requests.RequestException):
    return JSONResponse({"detail": "Cannot reach Orkes right now. Trying again."}, status_code=503)


@app.get("/", include_in_schema=False)
def page():
    # The scripts' addresses change with their content, so a browser never runs an old script on a new page.
    html = (STATIC / "index.html").read_text()
    for name in ("scene.js", "app.js"):
        version = hashlib.sha256((STATIC / name).read_bytes()).hexdigest()[:10]
        html = html.replace(f"/static/{name}", f"/static/{name}?v={version}")
    return HTMLResponse(html, headers={"Cache-Control": "no-cache"})


@app.get("/static/{name}", include_in_schema=False)
def asset(name: str):
    path = STATIC / Path(name).name
    if not path.is_file():
        raise HTTPException(404)
    return FileResponse(path)


@app.get("/api/consoles")
def consoles():
    return room.view()


@app.get("/api/missions")
def missions():
    return {"missions": mission.recent(), "orkes": client().ui_base}


@app.get("/api/missions/{mission_id}")
def one_mission(mission_id: str):
    return mission.read(mission_id)


@app.post("/api/missions")
def launch(body: dict = Body(...)):
    name = str(body.get("name") or "").strip()[:40] or "Prelude"
    try:
        payload = float(body.get("payloadKg", 8000))
    except (TypeError, ValueError):
        raise HTTPException(400, "The payload must be a number")
    if not 1000 <= payload <= 20000:
        raise HTTPException(400, "The payload must be between 1 and 20 tonnes")
    problems = {k: bool(body.get(k)) for k in ("boatInRange", "igniterFault", "engineOut")}
    with _start_lock:
        return {"id": mission.start(name, payload, str(body.get("pad") or "auto"), problems)}


@app.post("/api/missions/{mission_id}/decision")
def decide(mission_id: str, body: dict = Body(...)):
    try:
        mission.decide(mission_id, str(body.get("kind") or "launch"), bool(body.get("go")))
    except ValueError as e:
        raise HTTPException(409, str(e))
    return {"ok": True}


@app.post("/api/consoles/{console_id}/{action}")
def console_action(console_id: str, action: str):
    console = room.consoles.get(console_id)
    if not console or action not in ("unplug", "plug"):
        raise HTTPException(404)
    if action == "unplug":
        return {"killed": console.pull_plug()}
    console.plug_in()
    return {"ok": True}
