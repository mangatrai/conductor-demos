"""Small REST client for Conductor.

Settings come from the same env vars the SDK uses (CONDUCTOR_SERVER_URL, CONDUCTOR_AUTH_KEY,
CONDUCTOR_AUTH_SECRET), read from the repository-root .env. CONDUCTOR_UI_URL is optional: the UI
address when it is not the server URL minus /api.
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

    def _headers(self) -> dict:
        with self._lock:
            if not self._token or time.time() - self._token_at > 30 * 60:
                r = self.session.post(f"{self.base}/token",
                                      json={"keyId": self._key, "keySecret": self._secret}, timeout=15)
                r.raise_for_status()
                self._token = r.json()["token"]
                self._token_at = time.time()
            return {"X-Authorization": self._token}

    def call(self, method: str, path: str, *, json=None, params=None, raw: bool = False):
        for attempt in range(2):
            r = self.session.request(method, f"{self.base}{path}", json=json, params=params,
                                     headers=self._headers(), timeout=30)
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

    def check_now(self, workflow_id: str) -> None:
        """Ask Conductor to look at a workflow now: it times out silent tasks and schedules what comes next."""
        self.call("PUT", f"/workflow/decide/{workflow_id}", raw=True)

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

    # -- workflows --------------------------------------------------------
    def start_workflow(self, name: str, input: dict, *, version: int = 1, correlation_id: str | None = None,
                       task_to_domain: dict | None = None) -> str:
        body = {"name": name, "version": version, "input": input}
        if correlation_id:
            body["correlationId"] = correlation_id
        if task_to_domain:
            body["taskToDomain"] = task_to_domain
        return self.call("POST", "/workflow", json=body, raw=True).strip('"')

    def get_workflow(self, workflow_id: str) -> dict:
        return self.call("GET", f"/workflow/{workflow_id}", params={"includeTasks": "true"})

    def search_workflows(self, query: str, size: int = 20) -> list[dict]:
        out = self.call("GET", "/workflow/search",
                        params={"start": 0, "size": size, "freeText": "*", "sort": "startTime:DESC", "query": query})
        return out.get("results") or []

    def complete_task(self, workflow_id: str, task_id: str, output: dict):
        return self.call("POST", "/tasks", raw=True, json={
            "workflowInstanceId": workflow_id, "taskId": task_id, "status": "COMPLETED", "outputData": output})

    def terminate_workflow(self, workflow_id: str, reason: str):
        return self.call("DELETE", f"/workflow/{workflow_id}", params={"reason": reason})

    def remove_workflow(self, workflow_id: str):
        return self.call("DELETE", f"/workflow/{workflow_id}/remove", params={"archiveWorkflow": "false"})


_client: Orkes | None = None


def client() -> Orkes:
    global _client
    if _client is None:
        _client = Orkes()
    return _client
