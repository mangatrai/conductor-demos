"""What each console in the control room does: plain functions that Conductor workers call.

A function returns a dict (done), or TaskInProgress (still working: Conductor keeps the output so far
and hands the task out again after a pause). Nothing is remembered in the process itself, which is why
any console can be killed at any moment.

(No `from __future__ import annotations` here: the SDK reads the real parameter types.)
"""

import os
import time

from conductor.client.context import TaskInProgress, get_task_context

from consoles import physics

SEGMENT_SECONDS = 20                                            # seconds of flight per task
SEGMENT_PACE = float(os.environ.get("LAUNCH_SEGMENT_PACE", 1.7))   # real seconds each one takes
COUNT_FROM = 10
FULL_LOAD_STEPS = 5


def _signed(out: dict) -> dict:
    """Record which console did the work."""
    return {**out, "console": os.environ.get("LAUNCH_CONSOLE", "local"), "pid": os.getpid()}


def _step() -> int:
    """How many times this task has been handed out so far (1 on the first go)."""
    return max(1, get_task_context().get_poll_count())


def _pace(started: float) -> None:
    time.sleep(max(0.0, SEGMENT_PACE - (time.time() - started)))


# -- weather ----------------------------------------------------------------------------------------

def poll_weather(observation: dict = None, limits: dict = None) -> dict:
    if not observation:
        return _signed({"go": False, "reason": "No weather report from the pad."})
    wind, gusts, rain = (observation.get(k) or 0 for k in ("wind_speed_10m", "wind_gusts_10m", "precipitation"))
    problem = None
    if (observation.get("weather_code") or 0) >= 95:
        problem = "Thunderstorm at the pad."
    elif wind > limits["wind"]:
        problem = f"Wind is {wind:.0f} m/s and the limit is {limits['wind']}."
    elif gusts > limits["gusts"]:
        problem = f"Gusts reach {gusts:.0f} m/s and the limit is {limits['gusts']}."
    elif rain > limits["rain"]:
        problem = f"Rain at the pad, {rain:.1f} mm."
    if problem:
        return _signed({"go": False, "reason": problem, "observation": observation})
    return _signed({"go": True, "note": f"Wind {wind:.0f} m/s, gusts {gusts:.0f} m/s", "observation": observation})


# -- range ------------------------------------------------------------------------------------------

def poll_range(boatInRange: bool = False, previousAttempt: int = None) -> dict:
    time.sleep(0.6)
    if boatInRange and not previousAttempt:
        return _signed({"go": False, "reason": "A fishing boat is inside the exclusion zone."})
    return _signed({"go": True, "note": "Air and sea are clear" + (", the boat has left" if boatInRange else "")})


# -- propulsion -------------------------------------------------------------------------------------

def load_propellant(propellant: str, tonnes: float):
    step = _step()
    percent = min(100, round(100 * step / FULL_LOAD_STEPS))
    out = _signed({"propellant": propellant, "percent": percent, "loaded_t": round(tonnes * percent / 100, 1),
                   "full_t": tonnes})
    time.sleep(0.5)
    return out if percent >= 100 else TaskInProgress(callback_after_seconds=1, output=out)


def drain_propellant(propellant: str, loaded: dict = None):
    """Undo load_propellant. Drains what was really loaded, so a half-filled tank is fine too."""
    start = (loaded or {}).get("loaded_t") or 0
    full = (loaded or {}).get("full_t") or 1
    left = max(0.0, start - full * _step() / 3)
    out = _signed({"propellant": propellant, "left_t": round(left, 1), "percent": round(100 * left / full),
                   "drained_t": round(start - left, 1)})
    time.sleep(0.5)
    return out if left <= 0 else TaskInProgress(callback_after_seconds=1, output=out)


def open_pad(oxygen: dict = None, kerosene: dict = None) -> dict:
    drained = sum((d or {}).get("drained_t") or 0 for d in (oxygen, kerosene))
    return _signed({"pad_open": True, "drained_t": round(drained, 1)})


def poll_propulsion(kerosene: dict = None, oxygen: dict = None) -> dict:
    time.sleep(0.4)
    if min((kerosene or {}).get("percent", 0), (oxygen or {}).get("percent", 0)) < 100:
        return _signed({"go": False, "reason": "The tanks are not full."})
    return _signed({"go": True, "note": f"{kerosene['loaded_t'] + oxygen['loaded_t']:.0f} t of propellant on board"})


def countdown(igniterFault: bool = False, engineFixed: bool = False):
    """Ten seconds to liftoff. If this console goes quiet and comes back, the count starts over."""
    before = get_task_context().task.output_data or {}
    now = time.time()
    zero_at = before.get("zero_at")
    restarts = before.get("restarts", 0)
    if not zero_at or now > zero_at + 2.5:
        restarts += 1 if zero_at else 0
        zero_at = now + COUNT_FROM
    left = zero_at - now
    out = _signed({"zero_at": zero_at, "restarts": restarts})
    if igniterFault and not engineFixed and left <= 1.6:
        return {**out, "result": "ABORT",
                "reason": "Engine 5 did not come up to pressure, so the computer shut all nine engines down before liftoff."}
    if left <= 1.2:
        time.sleep(max(0.0, left))
        return {**out, "result": "LIFTOFF"}
    return TaskInProgress(callback_after_seconds=1, output=out)


REPAIR_STEPS = ["The crew is on its way to the pad", "Opening up engine 5", "Fitting a new igniter", "Testing the igniter",
                "Clearing the pad"]


def repair_engine(engine: int = 5):
    step = min(_step(), len(REPAIR_STEPS))
    out = _signed({"engine": engine, "percent": round(100 * step / len(REPAIR_STEPS)), "step": REPAIR_STEPS[step - 1],
                   "fixed": step == len(REPAIR_STEPS)})
    time.sleep(0.8)
    return out if out["fixed"] else TaskInProgress(callback_after_seconds=1, output=out)


# -- flight computers -------------------------------------------------------------------------------

def try_trajectory(kickDeg: float, payloadKg: float, latitude: float, targetKm: float) -> dict:
    result = physics.try_trajectory(payloadKg, latitude, kickDeg, targetKm)
    time.sleep(0.3)
    return _signed({**result, "usable": physics.usable(result)})


def poll_guidance(trajectory: dict, payloadKg: float) -> dict:
    time.sleep(0.5)
    margin = trajectory.get("margin_kg", 0)
    if not trajectory.get("reaches_orbit"):
        return _signed({"go": False, "permanent": True,
                        "reason": f"No trajectory gets {payloadKg / 1000:.1f} t to orbit from this pad."})
    if margin < physics.MIN_MARGIN_KG:
        return _signed({"go": False, "permanent": True,
                        "reason": f"Only {margin:.0f} kg of propellant would be left. The rule is {physics.MIN_MARGIN_KG:.0f} kg."})
    return _signed({"go": True, "note": f"{margin / 1000:.1f} t of propellant to spare"})


def fly_ascent(state: dict = None, plan: dict = None, untilSeparation: bool = False) -> dict:
    """Fly the next segment from the last recorded state, or from the pad when there is none."""
    started = time.time()
    if not state:
        state = physics.liftoff_state(plan["payloadKg"], plan["latitude"], plan["kickDeg"], plan["targetKm"],
                                      engine_out_at=60.0 if plan.get("engineOut") else None)
    new, rows, events = physics.fly_ascent(state, SEGMENT_SECONDS, untilSeparation)
    leg = "SEPARATED" if new.get("sep") else ("BOOST" if new["status"] == "FLYING" else "LOST")
    _pace(started)
    return _signed({"state": new, "status": new["status"], "leg": leg, "from_t": state["t"], "to_t": new["t"],
                    "telemetry": rows, "events": events})


def deploy_payload(status: str = None, state: dict = None, payloadKg: float = 0) -> dict:
    if status != "ORBIT":
        return _signed({"outcome": "LOST", "orbit": None})
    time.sleep(1.0)
    return _signed({"outcome": "ORBIT", "orbit": {**physics.orbit(state), "left_kg": round(state["s2_prop"]),
                                                  "seconds": round(state["t"])}, "deployed_kg": payloadKg})


# -- recovery ---------------------------------------------------------------------------------------

def position_ship(shipKm: float):
    percent = min(100, 25 * _step())
    out = _signed({"percent": percent, "ship_km": shipKm})
    time.sleep(0.4)
    return out if percent >= 100 else TaskInProgress(callback_after_seconds=1, output=out)


def poll_recovery(ship: dict = None) -> dict:
    time.sleep(0.3)
    if (ship or {}).get("percent", 0) < 100:
        return _signed({"go": False, "reason": "The landing ship is not in position."})
    return _signed({"go": True, "note": f"Ship waiting {ship['ship_km']:.0f} km downrange"})


def fly_booster(state: dict = None, separation: dict = None, shipKm: float = 0) -> dict:
    started = time.time()
    state = state or physics.booster_state(separation, shipKm)
    new, rows, events = physics.fly_booster(state, SEGMENT_SECONDS)
    _pace(started)
    landing = {"status": new["status"], **new.get("touchdown", {})} if new["status"] != "FLYING" else None
    return _signed({"state": new, "status": new["status"], "from_t": state["t"], "to_t": new["t"],
                    "telemetry": rows, "events": events, "landing": landing})


_FLIGHT = {"launch_try_trajectory": try_trajectory, "launch_poll_guidance": poll_guidance,
           "launch_fly_ascent": fly_ascent, "launch_deploy_payload": deploy_payload}

CONSOLES = {
    "weather": {"launch_poll_weather": poll_weather},
    "range": {"launch_poll_range": poll_range},
    "propulsion": {"launch_load_propellant": load_propellant, "launch_drain_propellant": drain_propellant,
                   "launch_open_pad": open_pad, "launch_poll_propulsion": poll_propulsion,
                   "launch_countdown": countdown, "launch_repair_engine": repair_engine},
    "computer-a": _FLIGHT,
    "computer-b": _FLIGHT,
    "recovery": {"launch_position_ship": position_ship, "launch_poll_recovery": poll_recovery,
                 "launch_fly_booster": fly_booster},
}
