"""Orkes REST calls the Python SDK (2.0.0) has no client for: decision rules, user forms and human tasks.

Same credentials as the SDK (CONDUCTOR_SERVER_URL, CONDUCTOR_AUTH_KEY, CONDUCTOR_AUTH_SECRET). The token is
fetched once and refreshed when the server says it expired.
"""
import os
import threading

import requests

from common.orkes import _load_env


class OrkesError(RuntimeError):
    def __init__(self, status, method, path, body):
        super().__init__(f"{method} {path}: HTTP {status}: {str(body)[:300]}")
        self.status = status


_token = None
_lock = threading.Lock()


def _base():
    _load_env()
    return os.environ["CONDUCTOR_SERVER_URL"].rstrip("/")


def _fresh_token():
    global _token
    r = requests.post(_base() + "/token", json={"keyId": os.environ["CONDUCTOR_AUTH_KEY"],
                                                "keySecret": os.environ["CONDUCTOR_AUTH_SECRET"]}, timeout=30)
    r.raise_for_status()
    _token = r.json()["token"]
    return _token


def call(method, path, *, json=None, params=None, retry=True):
    """One REST call. Returns parsed JSON, text, or None for an empty body. Raises OrkesError on HTTP >= 400."""
    with _lock:
        token = _token or _fresh_token()
    r = requests.request(method, _base() + path, json=json, params=params,
                         headers={"X-Authorization": token}, timeout=30)
    if r.status_code == 401 and retry:
        with _lock:
            _fresh_token()
        return call(method, path, json=json, params=params, retry=False)
    if r.status_code >= 400:
        raise OrkesError(r.status_code, method, path, r.text)
    if not r.content:
        return None
    if r.headers.get("content-type", "").startswith("application/json"):
        return r.json()
    return r.text


# -- human tasks -----------------------------------------------------------------------------------------
def complete_human_task(task_id, user, output):
    """Answer a HUMAN task as `user`: claim it for that external user, then complete it. Orkes checks the
    output against the task's user form. A task left claimed by an earlier refused answer is completed as is."""
    try:
        call("POST", f"/human/tasks/{task_id}/externalUser/{user}", params={"overrideAssignment": "true"})
    except OrkesError as e:
        if not (e.status == 400 and "IN_PROGRESS" in str(e)):
            raise
    return call("POST", f"/human/tasks/{task_id}/update", json=output, params={"complete": "true"})
