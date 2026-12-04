"""Web app for the Acme Software audit file demo: one page plus a small JSON API."""
from __future__ import annotations

import html
import subprocess
import sys
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import Body, FastAPI, HTTPException
from fastapi.responses import FileResponse, HTMLResponse

from app import demo
from app.orkes import OrkesError, client
from workers import filestore

STATIC = Path(__file__).resolve().parent / "static"


@asynccontextmanager
async def lifespan(_app: FastAPI):
    stop = demo.start_watcher()
    yield
    stop.set()


app = FastAPI(title="Acme Audit File Processing", lifespan=lifespan)


def _orkes_error(e: OrkesError) -> HTTPException:
    return HTTPException(status_code=502, detail=f"Orkes returned {e.status}: {e.body[:300]}")


@app.get("/", include_in_schema=False)
def page():
    return FileResponse(STATIC / "index.html")


@app.get("/api/meta")
def meta():
    return {"orkesUi": client().ui_base, "reviewer": demo.REVIEWER_NAME,
            "dataDir": str(filestore.DATA_DIR)}


@app.get("/api/state")
def get_state():
    try:
        return demo.state()
    except OrkesError as e:
        raise _orkes_error(e)


@app.post("/api/files/new")
def new_file():
    try:
        return demo.new_audit_file()
    except OrkesError as e:
        raise _orkes_error(e)


@app.post("/api/tasks/{task_id}/month")
def choose_month(task_id: str, body: dict = Body(...)):
    month = str(body.get("month", "")).strip()
    if not month:
        raise HTTPException(400, "Choose a month")
    try:
        demo.choose_month(task_id, month)
    except OrkesError as e:
        raise _orkes_error(e)
    return {"ok": True}


@app.post("/api/tasks/{task_id}/enrich")
def complete_enrichment(task_id: str, body: dict = Body(default={})):
    try:
        demo.complete_enrichment(task_id, str(body.get("note", "")))
    except OrkesError as e:
        raise _orkes_error(e)
    return {"ok": True}


@app.post("/api/demo/reset")
def reset():
    try:
        return demo.reset(purge=False)
    except OrkesError as e:
        raise _orkes_error(e)


def _file(path: str) -> Path:
    try:
        p = filestore.resolve(path)
    except ValueError:
        raise HTTPException(400, "Not a demo file")
    if not p.is_file():
        raise HTTPException(404, f"{path} is no longer there")
    return p


def _open_locally(p: Path) -> bool:
    cmd = {"darwin": ["open"], "win32": ["cmd", "/c", "start", ""]}.get(sys.platform, ["xdg-open"])
    try:
        subprocess.Popen([*cmd, str(p)])
        return True
    except OSError:
        return False


@app.post("/api/files/open")
def open_file(body: dict = Body(...)):
    p = _file(str(body.get("path", "")))
    if not _open_locally(p):
        raise HTTPException(500, "Could not open the file on this computer")
    return {"ok": True, "path": str(p)}


@app.get("/files/open", response_class=HTMLResponse)
def open_file_link(path: str):
    """Link used from the Orkes Task Inbox: opens the file on this computer."""
    p = _file(path)
    opened = _open_locally(p)
    name = html.escape(p.name)
    msg = "is open in your spreadsheet app" if opened else "could not be opened automatically"
    return f"""<!doctype html><html><head><meta charset="utf-8"><title>{name}</title>
<style>body{{font-family:system-ui,sans-serif;background:#f5f6fa;color:#1c1f2e;display:grid;place-items:center;height:100vh;margin:0}}
.card{{background:#fff;border-radius:12px;padding:28px 32px;box-shadow:0 1px 3px rgba(0,0,0,.08);max-width:520px}}
a{{color:#4f46e5}}</style></head><body><div class="card"><h3 style="margin-top:0">{name} {msg}.</h3>
<p>Fill in the missing details, save the file where it is, then go back to the task and mark it complete.</p>
<p><a href="/files/download?path={html.escape(path)}">Download a copy</a></p></div></body></html>"""


@app.get("/files/download")
def download(path: str):
    p = _file(path)
    return FileResponse(p, media_type="text/csv", filename=p.name)
