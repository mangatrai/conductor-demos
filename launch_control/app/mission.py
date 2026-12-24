"""Turns Conductor executions into what the page shows.

There is no database and no state in this app. Everything on the page is read back from the mission's
execution in Conductor, so the app can be restarted at any moment and the page picks up where it was.
"""

from __future__ import annotations

import os
import threading
import time

from app.control_room import NAMES
from app.orkes import OrkesError, client
from consoles.stations import CONSOLES

HANDLES = {  # who can pick up each task type
    "launch_try_trajectory": "a flight computer", "launch_poll_guidance": "a flight computer",
    "launch_fly_ascent": "a flight computer", "launch_deploy_payload": "a flight computer",
    "launch_poll_weather": "Weather", "launch_poll_range": "Range safety", "launch_poll_propulsion": "Propulsion",
    "launch_load_propellant": "Propulsion", "launch_drain_propellant": "Propulsion", "launch_open_pad": "Propulsion",
    "launch_countdown": "Propulsion", "launch_repair_engine": "Propulsion", "launch_position_ship": "Recovery", "launch_poll_recovery": "Recovery",
    "launch_fly_booster": "Recovery",
}
MISSION_VERSION = 2
QUESTIONS = {"launch": "director_decision", "repair": "repair_decision", "resume": "resume_decision"}
STATIONS = [("weather", "Weather"), ("range", "Range safety"), ("propulsion", "Propulsion"),
            ("guidance", "Flight computers"), ("recovery", "Recovery")]
DONE = ("COMPLETED", "FAILED", "TERMINATED", "TIMED_OUT")

_lock = threading.Lock()
_finished: dict[str, dict] = {}            # finished missions never change
_live: dict[str, tuple[float, dict]] = {}  # running ones are read at most once every 0.7 s


def _ref(task: dict) -> str:
    return task["referenceTaskName"].split("__")[0]


def _console(task: dict) -> str | None:
    out = task.get("outputData") or {}
    if out.get("console"):
        return out["console"]
    worker = task.get("workerId") or ""
    name = worker.rsplit("-", 1)[0]
    return name if name in NAMES else None


def _out(task: dict | None) -> dict:
    return (task or {}).get("outputData") or {}


def _result(task: dict | None) -> dict:
    return _out(task).get("result") or {}


class _View:
    def __init__(self, main: dict, child: dict | None) -> None:
        self.main, self.child = main, child
        self.tasks = main.get("tasks", []) + (child or {}).get("tasks", [])
        self.last: dict[str, dict] = {}            # latest attempt or iteration per task
        self.groups: dict[str, list[dict]] = {}    # every attempt, keyed by the full reference name
        for t in self.tasks:
            self.last[_ref(t)] = t
            self.groups.setdefault(t["referenceTaskName"], []).append(t)
        self.log: list[dict] = []

    def note(self, at: int, text: str, kind: str = "info", **extra) -> None:
        self.log.append({"at": at, "text": text, "kind": kind, **extra})

    def done(self, ref: str) -> dict | None:
        t = self.last.get(ref)
        return t if t and t["status"] == "COMPLETED" else None

    # -- pieces of the page ----------------------------------------------------------------------
    def pad(self) -> dict | None:
        t = self.done("pick_pad")
        if not t:
            return None
        r = _result(t)
        pad = r["pad"]
        if r["asked"]:
            why = "as you asked"
        elif pad.get("wind") is None:
            why = "without a weather report"
        else:
            why = f"the calmest of {len(r['considered'])} pads: wind {pad['wind']:.0f} m/s, gusts {pad['gusts']:.0f} m/s"
        self.note(t["endTime"], f"Launching from {pad['name']}, {pad['country']}, {why}.")
        return {**pad, "considered": r["considered"]}

    def trajectories(self) -> dict | None:
        tries = []
        for i in range(1, 30):
            t = self.last.get(f"trajectory_{i}")
            if not t:
                break
            o = _out(t) if t["status"] == "COMPLETED" else {}
            tries.append({"n": i, "status": t["status"], "kick": o.get("kick_deg"), "usable": o.get("usable"),
                          "margin": o.get("margin_kg"), "path": o.get("path"), "console": _console(t)})
        if not tries:
            return None
        best = self.done("pick_trajectory")
        r = _result(best)
        if best:
            if r["reaches_orbit"]:
                self.note(best["endTime"], f"{r['flown']} trajectories flown in parallel. The best one turns "
                                           f"{r['kick_deg']}° and leaves {r['margin_kg'] / 1000:.1f} t of propellant.")
            else:
                self.note(best["endTime"], f"{r['flown']} trajectories flown in parallel. None of them reaches orbit.", "bad")
        return {"tries": tries, "best": r or None}

    def _percent(self, ref: str) -> int | None:
        """Highest level reported by any attempt."""
        levels = [_out(t).get("percent") for t in self.tasks if _ref(t) == ref]
        levels = [x for x in levels if x is not None]
        return max(levels) if levels else (0 if ref in self.last else None)

    def tanks(self) -> dict:
        levels = {k: self._percent(f"load_{k}") for k in ("kerosene", "oxygen")}
        for k in levels:
            drained = _out(self.last.get(f"drain_{k}")).get("percent")
            if drained is not None:
                levels[k] = drained
        ready = self.done("vehicle_ready")
        if ready:
            self.note(ready["endTime"], "Tanks full: 518 t of kerosene and liquid oxygen. The landing ship is in place.")
        return {**levels, "ship": self._percent("position_ship"),
                "draining": "drain_oxygen" in self.last}

    def poll(self) -> dict | None:
        tallies = [t for t in self.tasks if _ref(t) == "tally" and t["status"] == "COMPLETED"]
        if "go_no_go" not in self.last:
            return None
        for t in tallies:
            r = _result(t)
            if r["verdict"] == "GO":
                self.note(t["endTime"], "Everyone is ready.", "good")
            elif r["verdict"] == "HOLD":
                self.note(t["endTime"], f"Hold. {' '.join(r['reasons'])}", "warn")
            else:
                self.note(t["endTime"], f"NO-GO. {' '.join(r['reasons'])}", "bad")
        iteration = max((t.get("iteration") or 1) for t in self.tasks if _ref(t) == "go_no_go")
        stations = []
        for key, name in STATIONS:
            t = self.last.get(f"poll_{key}")
            fresh = t if t and (t.get("iteration") or 1) == iteration else None
            o = _out(fresh) if fresh and fresh["status"] == "COMPLETED" else {}
            stations.append({"id": key, "name": name, "go": o.get("go"), "text": o.get("reason") or o.get("note"),
                             "answered": bool(o)})
        hold = self.last.get("hold")
        verdict = _result(tallies[-1]).get("verdict") if len(tallies) >= iteration else None
        return {"attempt": iteration, "stations": stations, "verdict": verdict,
                "reasons": _result(tallies[-1]).get("reasons") if verdict else [],
                "holding": bool(hold and hold["status"] not in DONE)}

    def decision(self) -> dict | None:
        t = self.last.get("director_decision")
        if not t:
            return None
        d = _out(t).get("decision")
        if t["status"] == "COMPLETED":
            self.note(t["endTime"], "You said go." if d == "GO" else "You called it off.", "good" if d == "GO" else "bad")
        return {"decision": d}

    def question(self) -> dict | None:
        """What the mission is waiting for the player to decide."""
        for kind, ref in QUESTIONS.items():
            t = self.last.get(ref)
            if t and t["status"] not in DONE:
                return {"kind": kind, "taskId": t["taskId"], "since": t["startTime"]}
        return None

    def repair(self) -> dict | None:
        if "repair_decision" not in self.last:
            return None
        for ref, go, stop in (("repair_decision", "You sent the crew to fix the engine.", "You called it off."),
                              ("resume_decision", "You said carry on. The count starts again.", "You called it off.")):
            t = self.done(ref)
            if t:
                yes = _out(t).get("decision") == "GO"
                self.note(t["endTime"], go if yes else stop, "good" if yes else "bad")
        fixed = self.done("repair_engine")
        if fixed:
            self.note(fixed["endTime"], "Engine 5 has a new igniter and passed its test.", "good")
        o = _out(self.last.get("repair_engine"))
        return {"started": "repair_engine" in self.last, "percent": o.get("percent") or 0, "step": o.get("step"),
                "fixed": bool(o.get("fixed"))}

    def count(self) -> dict | None:
        t = self.last.get("countdown")
        if not t:
            return None
        o = _out(t)
        for c in (x for x in self.tasks if _ref(x) == "countdown" and x["status"] == "COMPLETED"):
            if _out(c)["result"] == "ABORT":
                self.note(c["endTime"], _out(c)["reason"], "bad")
            else:
                self.note(c["endTime"], "Liftoff.", "good")
        return {"zeroAt": o.get("zero_at"), "result": o.get("result"), "reason": o.get("reason"),
                "restarts": o.get("restarts", 0) + (t.get("retryCount") or 0)}

    def leg(self, name: str, refs: tuple[str, ...]) -> dict | None:
        segments, rows = [], []
        for full, attempts in self.groups.items():
            if full.split("__")[0] not in refs:
                continue
            final = attempts[-1]
            o = _out(final) if final["status"] == "COMPLETED" else {}
            segments.append({
                "from": o.get("from_t"), "to": o.get("to_t"), "status": final["status"],
                "console": _console(final), "lost": [_console(a) for a in attempts[:-1]],
                "since": final.get("scheduledTime"), "flying": o.get("status") == "FLYING" or not o,
            })
            rows += o.get("telemetry") or []
            for e in o.get("events") or []:
                bad = e["code"] in ("DEPLETED", "IMPACT", "BAD_ORBIT", "BOOSTER_LOST", "ENGINE_OUT")
                good = e["code"] in ("SECO", "LANDED")
                self.note(final["endTime"], e["text"], "bad" if bad else "good" if good else "info",
                          leg=name, t=e["t"], code=e["code"])
        if not segments:
            return None
        status = _out(self.last.get(refs[-1])).get("status") or "FLYING"
        return {"rows": rows, "segments": segments, "status": status, "ended": status != "FLYING"}

    def rescues(self) -> list[dict]:
        """Every time a console went quiet holding work and Conductor gave the work to someone else.

        A console that held several tasks at once went quiet once, not several times.
        """
        found, quiet = [], {}
        pairs = [(before, after) for attempts in self.groups.values() for before, after in zip(attempts, attempts[1:])
                 if before["status"] == "TIMED_OUT"]
        for before, after in sorted(pairs, key=lambda p: (p[0]["endTime"], p[1].get("startTime") or float("inf"))):
            lost, taker = _console(before), _console(after)
            if before["endTime"] - quiet.get(lost, 0) < 3000:
                continue
            quiet[lost] = before["endTime"]
            gap = ((after.get("startTime") or 0) - before["startTime"]) / 1000
            who = NAMES.get(lost, "A console")
            if taker and taker != lost:
                text = f"{who} went quiet. Orkes gave its work to {NAMES.get(taker)} {gap:.1f} seconds later."
            elif taker:
                text = f"{who} went quiet. Orkes kept its work until it came back, {gap:.0f} seconds later."
            else:
                text = f"{who} went quiet. Orkes is keeping its work until someone can take it."
            at = after.get("startTime") or after.get("scheduledTime") or before["endTime"]
            found.append({"lost": lost, "taker": taker, "seconds": round(gap, 1) if taker else None, "at": at})
            flown = _out(after).get("from_t")
            leg = {"fly_boost": "ascent", "fly_orbit": "ascent", "fly_booster": "booster"}.get(_ref(after))
            self.note(at, text, "rescue", **({"leg": leg, "t": flown} if leg and flown is not None else {}))
        return found

    def waiting_for(self) -> dict | None:
        """A task nobody has picked up: its console is unplugged."""
        now = time.time() * 1000
        for t in self.tasks:
            if t["status"] != "SCHEDULED" or t["taskDefName"] not in HANDLES:
                continue
            # a task that reported progress is scheduled again on purpose, a moment later
            since = max(t.get("scheduledTime") or 0, t.get("updateTime") or 0) + 1000 * (t.get("callbackAfterSeconds") or 0)
            if now - since > 2500:
                return {"who": HANDLES[t["taskDefName"]], "task": t["taskDefName"], "since": since}
        return None

    def build(self) -> dict:
        m, base = self.main, client().ui_base
        self.note(m["createTime"], f"Mission {m['input'].get('missionName')} started with "
                                   f"{float(m['input'].get('payloadKg') or 0) / 1000:.1f} t on board.")
        out = {
            "id": m["workflowId"], "name": m["input"].get("missionName"), "status": m["status"],
            "payloadKg": m["input"].get("payloadKg"), "startedAt": m["createTime"], "endedAt": m.get("endTime"),
            "problems": {k: bool(m["input"].get(k)) for k in ("boatInRange", "igniterFault", "engineOut")},
            "url": f"{base}/execution/{m['workflowId']}",
            "childUrl": f"{base}/execution/{self.child['workflowId']}" if self.child else None,
            "pad": self.pad(), "trajectories": self.trajectories(), "tanks": self.tanks(), "poll": self.poll(),
            "decision": self.decision(), "count": self.count(), "repair": self.repair(), "question": self.question(),
            "ascent": self.leg("ascent", ("fly_boost", "fly_orbit")),
            "booster": self.leg("booster", ("fly_booster",)),
            "rescues": self.rescues(), "waitingFor": self.waiting_for() if m["status"] == "RUNNING" else None,
            "report": (m.get("output") or {}).get("report"),
            "failure": m.get("reasonForIncompletion") if m["status"] in ("FAILED", "TIMED_OUT", "TERMINATED") else None,
        }
        safe = self.done("open_pad")
        if safe:
            self.note(safe["endTime"], f"Vehicle safe: {_out(safe)['drained_t']:.0f} t drained, and the pad is open again.")
        out["phase"] = self.phase(out)
        out["log"] = sorted(self.log, key=lambda e: (e["at"], e.get("t", 0)))
        return out

    def phase(self, o: dict) -> str:
        if o["status"] != "RUNNING":
            return "done"
        if "safing" in self.last:
            return "safing"
        if "flight" in self.last:
            return "flight"
        if o["count"]:
            return "repair" if o["count"]["result"] == "ABORT" else "countdown"
        if o["decision"]:
            return "decision"
        if o["poll"]:
            return "poll"
        if o["tanks"]["kerosene"] is not None:
            return "fueling"
        return "planning"


def _hurry(execution: dict) -> None:
    """Have a silent console noticed as soon as its response timeout is over.

    Conductor checks a workflow when something happens in it, and otherwise about every 30 seconds. A rocket on
    its first stage has nothing else going on, so the app asks for the check. Without the app the handover still
    happens, only later.
    """
    now = time.time() * 1000
    for t in execution.get("tasks", []):
        limit = t.get("responseTimeoutSeconds") or 0
        if t["status"] == "IN_PROGRESS" and t["taskDefName"] in HANDLES and limit \
                and now - (t.get("updateTime") or t["startTime"]) > 1000 * limit + 300:
            try:
                client().check_now(execution["workflowId"])
            except OrkesError:
                pass        # it moved on by itself in the meantime
            return


def read(mission_id: str) -> dict:
    with _lock:
        if mission_id in _finished:
            return _finished[mission_id]
        at, view = _live.get(mission_id, (0.0, None))
        if view and time.time() - at < 0.7:
            return view
        main = client().get_workflow(mission_id)
        child_id = next((t.get("subWorkflowId") for t in main.get("tasks", [])
                         if t["taskType"] == "SUB_WORKFLOW" and t.get("subWorkflowId")), None)
        child = client().get_workflow(child_id) if child_id else None
        for execution in (main, child):
            if execution and execution["status"] == "RUNNING":
                _hurry(execution)
        view = _View(main, child).build()
        if view["status"] == "RUNNING":
            _live[mission_id] = (time.time(), view)
        else:
            _live.pop(mission_id, None)
            _finished[mission_id] = view
        return view


def start(name: str, payload_kg: float, pad: str, problems: dict) -> str:
    domain = os.environ.get("LAUNCH_DOMAIN")     # set it when several people play on one cluster
    return client().start_workflow(
        "launch_mission", {"missionName": name, "payloadKg": payload_kg, "padId": pad, **problems},
        version=MISSION_VERSION, correlation_id=name,
        task_to_domain={task: domain for tasks in CONSOLES.values() for task in tasks} if domain else None)


def decide(mission_id: str, kind: str, go: bool) -> None:
    question = read(mission_id).get("question") or {}
    if question.get("kind") != kind:        # an old page or a double click must not answer the next question
        raise ValueError("That question has already been answered.")
    client().complete_task(mission_id, question["taskId"], {"decision": "GO" if go else "SCRUB"})
    _live.pop(mission_id, None)


def recent(size: int = 12) -> list[dict]:
    """Past and running missions, newest first, straight from Conductor's search."""
    out = []
    for r in client().search_workflows("workflowType IN (launch_mission)", size):
        try:
            v = read(r["workflowId"])
        except OrkesError:
            continue
        rep = v.get("report") or {}
        out.append({"id": v["id"], "name": v["name"], "status": v["status"], "payloadKg": v["payloadKg"],
                    "pad": (v.get("pad") or {}).get("name"), "outcome": rep.get("outcome"),
                    "booster": (rep.get("booster") or {}).get("status"), "rescues": len(v["rescues"]),
                    "startedAt": v["startedAt"], "problems": v["problems"]})
    return out
