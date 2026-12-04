"""Demo logic behind the web page: folder watcher, run list, task actions and reset.

The watcher checks ``data/shared_drop`` every couple of seconds and starts one
``acme_audit_file_processing`` run for each new file. Runs it started are recorded in
``data/runs.json`` so a file is never processed twice.
"""
from __future__ import annotations

import json
import os
import threading
import time
from datetime import datetime, timezone

from app.orkes import OrkesError, client
from workers import filestore

WORKFLOW = "acme_audit_file_processing"
REVIEWER_ID = "jamie.chen@acme-software.test"
REVIEWER_NAME = "Jamie Chen"
RUNS_FILE = filestore.DATA_DIR / "runs.json"
SCAN_SECONDS = 2.0
SETTLE_SECONDS = 1.0  # ignore files still being written

_lock = threading.RLock()
_cache: dict[str, tuple[float, dict]] = {}
_last_error: str | None = None

STEPS = [
    ("received", "Received", ["copy_to_input"]),
    ("read", "File read", ["read_audit_file"]),
    ("month", "Month chosen", ["choose_month", "check_month"]),
    ("staged", "Staged", ["filter_by_month"]),
    ("enriched", "Enriched by reviewer", ["enrich_file"]),
    ("validated", "Validated", ["validate_staged_file"]),
    ("published", "Published to outbox", ["enrich_to_outbox", "archive_original"]),
]
ACTIVE = {"SCHEDULED", "IN_PROGRESS"}
FAILED = {"FAILED", "FAILED_WITH_TERMINAL_ERROR", "TIMED_OUT", "CANCELED"}


def app_url() -> str:
    return os.environ.get("APP_URL", f"http://localhost:{os.environ.get('PORT', '8010')}")


# ---------------------------------------------------------------- run registry

def _load_runs() -> list[dict]:
    try:
        return json.loads(RUNS_FILE.read_text())
    except (FileNotFoundError, ValueError):
        return []


def _save_runs(runs: list[dict]) -> None:
    filestore.ensure_folders()
    tmp = RUNS_FILE.with_suffix(".tmp")
    tmp.write_text(json.dumps(runs, indent=2))
    tmp.replace(RUNS_FILE)


# ---------------------------------------------------------------- watcher

def scan_shared_drop() -> list[str]:
    """Start a run for every file in the shared drop that has not been picked up yet."""
    global _last_error
    started = []
    with _lock:
        runs = _load_runs()
        seen = {r["sourceFile"] for r in runs}
        now = time.time()
        for path in sorted(filestore.folder("shared_drop").glob("*.csv"), key=lambda p: p.stat().st_mtime):
            source = filestore.rel(path)
            if source in seen or now - path.stat().st_mtime < SETTLE_SECONDS:
                continue
            try:
                wf_id = client().start_workflow(WORKFLOW, {"sourceFile": source, "appUrl": app_url()},
                                                correlation_id=path.stem)
            except Exception as e:  # noqa: BLE001  (try again on the next scan)
                _last_error = f"Could not start processing for {path.name}: {e}"
                break
            _last_error = None
            runs.append({"workflowId": wf_id, "sourceFile": source, "fileName": path.name,
                         "startedAt": datetime.now(timezone.utc).isoformat(timespec="seconds")})
            started.append(wf_id)
        if started:
            _save_runs(runs)
    return started


def _watch_loop(stop: threading.Event) -> None:
    while not stop.is_set():
        try:
            scan_shared_drop()
        except Exception as e:  # noqa: BLE001
            print(f"watcher: {e}", flush=True)
        stop.wait(SCAN_SECONDS)


def start_watcher() -> threading.Event:
    filestore.ensure_folders()
    stop = threading.Event()
    threading.Thread(target=_watch_loop, args=(stop,), name="shared-drop-watcher", daemon=True).start()
    return stop


def new_audit_file() -> dict:
    path = filestore.generate_audit_file()
    # make it count as settled now, so the run starts right away instead of on the next scan
    past = time.time() - SETTLE_SECONDS - 0.1
    os.utime(path, (past, past))
    started = scan_shared_drop()
    return {"fileName": path.name, "path": filestore.rel(path), "workflowIds": started}


# ---------------------------------------------------------------- run state

def _workflow(wf_id: str) -> dict:
    hit = _cache.get(wf_id)
    if hit and (hit[1].get("status") != "RUNNING" or time.time() - hit[0] < 1.0):
        return hit[1]
    wf = client().get_workflow(wf_id)
    _cache[wf_id] = (time.time(), wf)
    return wf


def _base_ref(ref: str) -> str:
    return ref.split("__")[0]


def _summarize(run: dict) -> dict:
    wf = _workflow(run["workflowId"])
    tasks = wf.get("tasks", [])
    by_ref: dict[str, list[dict]] = {}
    for t in tasks:
        by_ref.setdefault(_base_ref(t["referenceTaskName"]), []).append(t)

    def last(ref):
        return (by_ref.get(ref) or [None])[-1]

    def out(ref):
        t = last(ref)
        return (t or {}).get("outputData") or {}

    read = out("read_audit_file")
    staged = out("filter_by_month")
    validated = out("validate_staged_file")
    published = out("enrich_to_outbox")
    month = (out("check_month").get("result") or {}).get("month")
    attempts = len(by_ref.get("enrich_file", []))
    failed_checks = sum(1 for t in by_ref.get("validate_staged_file", [])
                        if t.get("status") == "COMPLETED" and not (t.get("outputData") or {}).get("valid"))

    details = {
        "received": "From the shared drop",
        "read": f"{read['row_count']} records, {len(read.get('months', []))} months" if read else "",
        "month": filestore.month_label(month) if month and staged else "",
        "staged": f"{staged['staged_rows']} records" if staged else "",
        "enriched": f"Attempt {attempts}" if attempts > 1 else "",
        "validated": ("Passed" if validated.get("valid") else
                      f"{len(validated.get('errors', []))} problem(s), sent back" if validated else ""),
        "published": f"Batch {published['batch_id']}" if published else "",
    }

    steps = []
    for key, label, refs in STEPS:
        ts = sorted((t for r in refs for t in by_ref.get(r, [])), key=lambda t: t.get("seq", 0))
        latest = ts[-1] if ts else None
        if not latest:
            state = "pending"
        elif latest["status"] in ACTIVE:
            state = "person" if latest.get("taskType") == "HUMAN" else "active"
        elif latest["status"] in FAILED:
            state = "failed"
        elif any(r not in by_ref for r in refs):
            state = "active"  # the step's first task finished, its next one hasn't started yet
        elif key == "validated" and not validated.get("valid"):
            state = "warn"
        else:
            state = "done"
        steps.append({"key": key, "label": label, "state": state, "detail": details.get(key, "")})

    human = None
    for t in reversed(tasks):
        if t.get("taskType") == "HUMAN" and t["status"] in ACTIVE:
            inp = {k: v for k, v in (t.get("inputData") or {}).items() if not k.startswith("__")}
            human = {
                "taskId": t["taskId"],
                "kind": "month" if _base_ref(t["referenceTaskName"]) == "choose_month" else "enrich",
                "since": datetime.fromtimestamp((t.get("scheduledTime") or 0) / 1000, timezone.utc).isoformat(),
                "input": inp,
            }
            break

    failure = None
    if wf.get("status") in ("FAILED", "TIMED_OUT"):
        failure = wf.get("reasonForIncompletion") or "Processing stopped."

    return {
        "workflowId": run["workflowId"],
        "fileName": run["fileName"],
        "startedAt": run["startedAt"],
        "status": wf.get("status"),
        "month": month,
        "monthLabel": filestore.month_label(month) if month and staged else None,
        "steps": steps,
        "humanTask": human,
        "enrichAttempts": attempts,
        "failedChecks": failed_checks,
        "result": wf.get("output") if wf.get("status") == "COMPLETED" else None,
        "failure": failure,
        "orkesUrl": f"{client().ui_base}/execution/{run['workflowId']}",
    }


def state() -> dict:
    runs = list(reversed(_load_runs()))[:12]
    summaries = []
    for r in runs:
        try:
            summaries.append(_summarize(r))
        except OrkesError as e:
            if e.status != 404:
                raise
    tasks = []
    for s in summaries:
        if s["humanTask"]:
            tasks.append({**s["humanTask"], "workflowId": s["workflowId"], "fileName": s["fileName"],
                          "monthLabel": s["monthLabel"], "attempt": s["enrichAttempts"]})
    return {"runs": summaries, "tasks": tasks, "folders": filestore.list_folders(), "notice": _last_error}


# ---------------------------------------------------------------- task actions

def choose_month(task_id: str, month: str) -> None:
    client().complete_human_task(task_id, REVIEWER_ID, {"month": month})


def complete_enrichment(task_id: str, note: str = "") -> None:
    output = {"enrichmentDone": True}
    if note.strip():
        output["note"] = note.strip()
    client().complete_human_task(task_id, REVIEWER_ID, output)


# ---------------------------------------------------------------- reset

def reset(purge: bool = False) -> dict:
    o = client()
    terminated = removed = 0
    ids = {r["workflowId"] for r in _load_runs()}
    try:
        found = o.search_workflows(query=f"workflowType IN ({WORKFLOW})", size=200)
        ids |= {w["workflowId"] for w in found.get("results", [])}
    except OrkesError:
        pass
    for wf_id in ids:
        try:
            if o.get_workflow(wf_id, include_tasks=False).get("status") == "RUNNING":
                o.terminate_workflow(wf_id)
                terminated += 1
            if purge:
                o.remove_workflow(wf_id)
                removed += 1
        except OrkesError:
            pass
    files = 0
    with _lock:
        filestore.ensure_folders()
        for name in filestore.FOLDERS:
            for p in filestore.folder(name).glob("*.csv"):
                p.unlink()
                files += 1
        _save_runs([])
        _cache.clear()
    return {"terminated": terminated, "removed": removed, "files": files}
