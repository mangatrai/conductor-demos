"""The control room: starts each console as a real process, and pulls its plug on request."""

from __future__ import annotations

import os
import signal
import subprocess
import sys
import threading
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

CONSOLES = [
    {"id": "weather", "name": "Weather", "job": "Watches wind, rain and lightning at the pad"},
    {"id": "range", "name": "Range safety", "job": "Keeps boats and aircraft out of the way"},
    {"id": "propulsion", "name": "Propulsion", "job": "Fills the tanks and runs the countdown"},
    {"id": "computer-a", "name": "Flight computer A", "job": "Plans and flies the rocket"},
    {"id": "computer-b", "name": "Flight computer B", "job": "Shares the flying with A"},
    {"id": "recovery", "name": "Recovery", "job": "Brings the booster home"},
]
NAMES = {c["id"]: c["name"] for c in CONSOLES}


class Console:
    def __init__(self, cid: str) -> None:
        self.id = cid
        self.proc: subprocess.Popen | None = None
        self.ready = False
        self.lost_at: float | None = None

    def plug_in(self) -> None:
        if self.proc and self.proc.poll() is None:
            return
        self.ready, self.lost_at = False, None
        self.proc = subprocess.Popen(
            [sys.executable, "-m", "consoles.run", self.id, "--with-parent"], cwd=ROOT, start_new_session=True,
            stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
        threading.Thread(target=self._read, args=(self.proc,), daemon=True).start()

    def _read(self, proc: subprocess.Popen) -> None:
        for line in proc.stdout:
            if line.startswith("READY"):
                self.ready = self.proc is proc
            elif "ERROR" in line or "Traceback" in line:
                print(f"[{self.id}] {line}", end="", flush=True)

    def pull_plug(self) -> int | None:
        """SIGKILL: no warning, no clean-up, nothing saved."""
        if not self.proc or self.proc.poll() is not None:
            return None
        pid = self.proc.pid
        os.kill(pid, signal.SIGKILL)
        self.proc.wait(timeout=5)
        return pid

    def view(self) -> dict:
        alive = bool(self.proc and self.proc.poll() is None)
        if not alive and self.lost_at is None:
            self.lost_at = time.time()
        state = "off" if not alive else ("on" if self.ready else "starting")
        return {"id": self.id, "state": state, "pid": self.proc.pid if self.proc else None, "lostAt": self.lost_at}


class ControlRoom:
    def __init__(self) -> None:
        self.consoles = {c["id"]: Console(c["id"]) for c in CONSOLES}

    def open(self) -> None:
        for c in self.consoles.values():
            c.plug_in()

    def close(self) -> None:
        for c in self.consoles.values():
            c.pull_plug()

    def view(self) -> list[dict]:
        return [{**meta, **self.consoles[meta["id"]].view()} for meta in CONSOLES]
