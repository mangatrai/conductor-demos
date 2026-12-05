"""Minimal Orkes REST client (token auth) used by the setup scripts and the dashboard."""
import os
import time

import requests

from . import config  # noqa: F401  (loads .env)

URL = os.environ.get("CONDUCTOR_SERVER_URL", "").rstrip("/")
_token = {"value": None, "at": 0.0}


def token() -> str:
    if not _token["value"] or time.time() - _token["at"] > 1800:
        r = requests.post(f"{URL}/token", json={
            "keyId": os.environ["CONDUCTOR_AUTH_KEY"],
            "keySecret": os.environ["CONDUCTOR_AUTH_SECRET"]}, timeout=30)
        r.raise_for_status()
        _token.update(value=r.json()["token"], at=time.time())
    return _token["value"]


def api(method: str, path: str, body=None, **kw) -> requests.Response:
    return requests.request(method, f"{URL}{path}", json=body,
                            headers={"X-Authorization": token()}, timeout=60, **kw)


def ok(r: requests.Response, what: str) -> requests.Response:
    if r.status_code >= 300:
        raise RuntimeError(f"{what}: HTTP {r.status_code} {r.text[:400]}")
    return r


def register_workflows(defs: list) -> None:
    ok(api("PUT", "/metadata/workflow", defs), "register workflows")


def start(name: str, inp: dict, correlation_id: str | None = None) -> str:
    body = {"name": name, "input": inp}
    if correlation_id:
        body["correlationId"] = correlation_id
    return ok(api("POST", "/workflow", body), f"start {name}").text.strip().strip('"')


def execution(eid: str, tasks: bool = True) -> dict:
    return ok(api("GET", f"/workflow/{eid}?includeTasks={'true' if tasks else 'false'}"),
              f"get {eid}").json()


def wait(eid: str, timeout: int = 600) -> dict:
    end = time.time() + timeout
    while True:
        ex = execution(eid)
        if ex["status"] not in ("RUNNING", "PAUSED") or time.time() > end:
            return ex
        time.sleep(2)
