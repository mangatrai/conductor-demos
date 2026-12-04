"""Thin REST client for Orkes Conductor.

The Python SDK has no human-task client, so the app talks to the REST API directly. Settings
come from the same env vars the SDK uses (CONDUCTOR_SERVER_URL, CONDUCTOR_AUTH_KEY,
CONDUCTOR_AUTH_SECRET), read from the repository-root .env. CONDUCTOR_UI_URL is optional:
the UI address when it is not the server URL minus /api.
"""

from __future__ import annotations

import os
import threading
import time
from pathlib import Path

import requests

_ENV_FILE = Path(__file__).resolve().parents[2] / ".env"


def load_env() -> None:
    """Load KEY=VALUE lines from the workspace .env without overriding real env vars."""
    if not _ENV_FILE.exists():
        return
    for line in _ENV_FILE.read_text().splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


load_env()


class OrkesError(RuntimeError):
    def __init__(self, status: int, path: str, body: str):
        super().__init__(f"{status} on {path}: {body[:400]}")
        self.status = status
        self.body = body


class Orkes:
    def __init__(self) -> None:
        self.base = os.environ["CONDUCTOR_SERVER_URL"].rstrip("/")
        self._key = os.environ.get("CONDUCTOR_AUTH_KEY", "")
        self._secret = os.environ.get("CONDUCTOR_AUTH_SECRET", "")
        if not (self._key and self._secret):
            raise SystemExit("Set CONDUCTOR_AUTH_KEY and CONDUCTOR_AUTH_SECRET in the repository .env")
        self._token: str | None = None
        self._token_at = 0.0
        self._lock = threading.Lock()
        self.session = requests.Session()

    def _auth(self) -> str:
        with self._lock:
            if not self._token or time.time() - self._token_at > 30 * 60:
                r = self.session.post(f"{self.base}/token",
                                      json={"keyId": self._key, "keySecret": self._secret}, timeout=15)
                r.raise_for_status()
                self._token = r.json()["token"]
                self._token_at = time.time()
            return self._token

    def call(self, method: str, path: str, *, json=None, params=None, raw: bool = False):
        for attempt in range(2):
            r = self.session.request(method, f"{self.base}{path}", json=json, params=params,
                                     headers={"X-Authorization": self._auth()}, timeout=30)
            if r.status_code == 401 and attempt == 0:
                self._token = None  # expired token, refresh once
                continue
            break
        if r.status_code >= 400:
            raise OrkesError(r.status_code, path, r.text)
        if raw:
            return r.text
        if not r.text:
            return None
        try:
            return r.json()
        except ValueError:
            return r.text

    @property
    def ui_base(self) -> str:
        if os.environ.get("CONDUCTOR_UI_URL"):
            return os.environ["CONDUCTOR_UI_URL"].rstrip("/")
        return self.base[: -len("/api")] if self.base.endswith("/api") else self.base

    # -- metadata ---------------------------------------------------------
    def register_task_defs(self, defs: list[dict]):
        return self.call("POST", "/metadata/taskdefs", json=defs)

    def update_task_defs(self, defs: list[dict]):
        for d in defs:
            self.call("PUT", "/metadata/taskdefs", json=d)

    def upsert_workflow_defs(self, defs: list[dict]):
        return self.call("PUT", "/metadata/workflow", json=defs)

    def save_user_form(self, form: dict):
        return self.call("POST", "/human/template", json=form, params={"newVersion": "false"})

    # -- workflows --------------------------------------------------------
    def start_workflow(self, name: str, input: dict, *, correlation_id: str | None = None) -> str:
        body = {"name": name, "input": input}
        if correlation_id:
            body["correlationId"] = correlation_id
        return self.call("POST", "/workflow", json=body, raw=True).strip('"')

    def get_workflow(self, workflow_id: str, include_tasks: bool = True) -> dict:
        return self.call("GET", f"/workflow/{workflow_id}",
                         params={"includeTasks": str(include_tasks).lower()})

    def search_workflows(self, *, query: str | None = None, free_text: str = "*",
                         size: int = 50, sort: str = "startTime:DESC") -> dict:
        params = {"start": 0, "size": size, "freeText": free_text, "sort": sort}
        if query:
            params["query"] = query
        return self.call("GET", "/workflow/search", params=params)

    def terminate_workflow(self, workflow_id: str, reason: str = "demo reset"):
        return self.call("DELETE", f"/workflow/{workflow_id}", params={"reason": reason})

    def remove_workflow(self, workflow_id: str):
        return self.call("DELETE", f"/workflow/{workflow_id}/remove")

    # -- human tasks ------------------------------------------------------
    def get_human_task(self, task_id: str) -> dict:
        return self.call("GET", f"/human/tasks/{task_id}", params={"withTemplate": "true"})

    def claim_human_task_external(self, task_id: str, user_id: str) -> dict:
        return self.call("POST", f"/human/tasks/{task_id}/externalUser/{user_id}",
                         params={"overrideAssignment": "true"})

    def complete_human_task(self, task_id: str, user_id: str, output: dict):
        """Claim the task as user_id, then complete it. Orkes checks the output against the form."""
        task = self.get_human_task(task_id)
        if task.get("state") != "IN_PROGRESS":
            self.claim_human_task_external(task_id, user_id)
        return self.call("POST", f"/human/tasks/{task_id}/update", json=output,
                         params={"complete": "true"})


_client: Orkes | None = None


def client() -> Orkes:
    global _client
    if _client is None:
        _client = Orkes()
    return _client
