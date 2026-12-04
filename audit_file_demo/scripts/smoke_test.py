"""End-to-end check against the running app (start it first with ./start.sh).

    python scripts/smoke_test.py [--base http://localhost:8010]

Run 1 uses the web page's API. Run 2 completes both tasks the way the Orkes Task Inbox does:
claim the task and submit the whole user form through the Human Task API.
Both runs go through a wrong month and a failed validation before succeeding.
"""
import argparse
import csv
import sys
import time

import requests

import _path  # noqa: F401
from app.demo import REVIEWER_ID
from app.orkes import client
from workers import filestore

ok_count = 0


def check(cond, msg):
    global ok_count
    if not cond:
        print(f"  FAIL  {msg}")
        sys.exit(1)
    ok_count += 1
    print(f"  ok    {msg}")


def wait_for(fn, what, timeout=60):
    end = time.time() + timeout
    while time.time() < end:
        v = fn()
        if v:
            return v
        time.sleep(1)
    print(f"  FAIL  timed out waiting for {what}")
    sys.exit(1)


def fill_staging(path: str, complete: bool = True):
    p = filestore.resolve(path)
    with open(p, newline="") as fh:
        reader = csv.DictReader(fh)
        cols, rows = reader.fieldnames, list(reader)
    for i, r in enumerate(rows):
        r["assigned_auditor"] = "Ana Costa"
        r["audit_type"] = ("Onsite" if i % 2 else "remote") if complete else ""
    with open(p, "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=cols)
        w.writeheader()
        w.writerows(rows)


def inbox_submit(task_id: str, values: dict):
    """What the Orkes Task Inbox does: claim, then submit the form (read-only fields included)."""
    o = client()
    task = o.get_human_task(task_id)
    data = {k: v for k, v in (task.get("input") or {}).items() if not k.startswith("__")}
    if task.get("state") != "IN_PROGRESS":
        o.claim_human_task_external(task_id, REVIEWER_ID)
    data.update(values)
    o.call("POST", f"/human/tasks/{task_id}/update", json=data, params={"complete": "true"})


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", default="http://localhost:8010")
    base = ap.parse_args().base.rstrip("/")
    s = requests.Session()

    def api(method, path, body=None):
        r = s.request(method, base + path, json=body, timeout=30)
        if r.status_code >= 400:
            raise RuntimeError(f"{method} {path}: {r.status_code} {r.text[:300]}")
        return r.json()

    api("POST", "/api/demo/reset")
    check(not any(api("GET", "/api/state")["folders"].values()), "reset empties every folder")

    for mode in ("page", "inbox"):
        print(f"\n  -- run completed through the {mode} --")
        new = api("POST", "/api/files/new")
        check(new["workflowIds"], f"new file {new['fileName']} started a run")
        wf_id = new["workflowIds"][0]

        def run():
            return next(r for r in api("GET", "/api/state")["runs"] if r["workflowId"] == wf_id)

        def task(kind, attempt_min=1, problem_key=None):
            def f():
                t = (run().get("humanTask") or {})
                if t.get("kind") != kind:
                    return None
                if problem_key and not t["input"].get(problem_key):
                    return None
                return t
            return f

        t = wait_for(task("month"), "the choose-month task")
        check(any(f["name"] == new["fileName"] for f in api("GET", "/api/state")["folders"]["input"]),
              "file copied to input")
        opts = t["input"]["monthOptions"]
        check(len(opts) >= 10, f"month task lists {len(opts)} months from the file")

        if mode == "page":
            api("POST", f"/api/tasks/{t['taskId']}/month", {"month": "1999-01"})
        else:
            inbox_submit(t["taskId"], {"month": "1999-01"})
        t = wait_for(task("month", problem_key="problem"), "the month task to come back")
        check("1999-01" in t["input"]["problem"], "a month that's not in the file is sent back")

        month = opts[len(opts) // 2]["value"]
        if mode == "page":
            api("POST", f"/api/tasks/{t['taskId']}/month", {"month": month})
        else:
            inbox_submit(t["taskId"], {"month": month})
        t = wait_for(task("enrich"), "the enrich task")
        staging = t["input"]["stagingFile"]
        check(filestore.resolve(staging).exists() and staging.startswith(f"staging/acme_audit_{month}"),
              f"{month} records staged in {staging}")
        check(t["input"]["fileLink"].startswith("http") and t["input"]["fileLocation"].endswith(".csv"),
              "enrich task carries the file location and link")

        fill_staging(staging, complete=False)
        if mode == "page":
            api("POST", f"/api/tasks/{t['taskId']}/enrich", {})
        else:
            inbox_submit(t["taskId"], {"enrichmentDone": True})
        t = wait_for(task("enrich", problem_key="problems"), "the enrich task to come back")
        check("Remote or Onsite" in t["input"]["problems"], "incomplete enrichment fails validation and comes back")

        fill_staging(staging, complete=True)
        if mode == "page":
            api("POST", f"/api/tasks/{t['taskId']}/enrich", {"note": "checked"})
        else:
            inbox_submit(t["taskId"], {"enrichmentDone": True, "note": "checked"})
        r = wait_for(lambda: (lambda x: x if x["status"] == "COMPLETED" else None)(run()), "the run to finish")
        out = filestore.resolve(r["result"]["outboxFile"])
        with open(out, newline="") as fh:
            rows = list(csv.DictReader(fh))
        check(rows and all(x["priority"] and x["notice_due_date"] and x["batch_id"] for x in rows),
              f"{len(rows)} enriched records in {r['result']['outboxFile']}")
        check(all(x["audit_type"] in ("Remote", "Onsite") for x in rows), "audit type normalised")
        st = api("GET", "/api/state")
        check(any(f["name"] == new["fileName"] for f in st["folders"]["archive"])
              and not any(f["name"] == new["fileName"] for f in st["folders"]["input"]),
              "original moved from input to archive")

    print(f"\n  {ok_count} checks passed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
