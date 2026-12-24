"""Fly real missions against the running app and check what Conductor recorded.

    python scripts/smoke_test.py [--url http://localhost:8020] [flight|early|scrub|repair|abort|hold|heavy ...]

flight  kills a flight computer and the recovery console in mid-flight. The interrupted flight must come
        out identical, to the last digit, to the same flight calculated here in one go.
early   kills the flight computer on the first stage, when nothing else is going on: the handover must be quick
scrub   the director says no: the tanks must be drained again
repair  an engine fault stops the count: fix it, say continue, and the same mission reaches orbit
abort   the same fault, but the answer is no: the tanks must be drained
hold    a boat in the danger zone holds the count once, then the launch goes ahead
heavy   20 t is too much: guidance must refuse
"""
import argparse
import sys
import time

import requests

import _path  # noqa: F401
from app.orkes import client
from consoles import physics

URL = "http://localhost:8020"


def api(path, body=None):
    r = requests.get(URL + path, timeout=40) if body is None else requests.post(URL + path, json=body, timeout=40)
    r.raise_for_status()
    return r.json()


def check(ok, text):
    print(f"  {'ok  ' if ok else 'FAIL'} {text}")
    if not ok:
        raise SystemExit(1)


def fly(name, *, answers=None, on_view=None, **options):
    """Answers every question with go, unless `answers` says otherwise."""
    mid = api("/api/missions", {"name": f"Test {name}", "payloadKg": 8000, **options})["id"]
    asked, deadline = [], time.time() + 240
    while time.time() < deadline:
        v = api(f"/api/missions/{mid}")
        if on_view:
            on_view(v)
        q = v["question"]
        if q and q["taskId"] not in asked:
            asked.append(q["taskId"])
            api(f"/api/missions/{mid}/decision", {"kind": q["kind"], "go": (answers or {}).get(q["kind"], True)})
        if v["status"] != "RUNNING":
            return v
        time.sleep(0.8)
    raise SystemExit(f"  FAIL {name}: still {v['phase']} after four minutes")


def contiguous(leg):
    s = leg["segments"]
    return all(a["to"] == b["from"] for a, b in zip(s, s[1:]))


def flight():
    killed = {}

    def sabotage(v):
        for leg, after in (("ascent", 230), ("booster", 260)):
            segments = (v[leg] or {}).get("segments") or []
            now = segments[-1] if segments else None
            if leg not in killed and now and now["status"] == "IN_PROGRESS" and len(segments) > 1 \
                    and (segments[-2]["to"] or 0) >= after:
                pid = api(f"/api/consoles/{now['console']}/unplug", {})["killed"]
                killed[leg] = (now["console"], time.time(), segments[-2]["to"])
                print(f"       kill -9 {pid} ({now['console']}) after T+{segments[-2]['to']:.0f}")
        console, at, _ = killed.get("booster", (None, 0, 0))
        if console and time.time() - at > 6:
            api(f"/api/consoles/{console}/plug", {})

    try:
        v = fly("flight", on_view=sabotage)
    finally:
        for console, *_ in killed.values():
            api(f"/api/consoles/{console}/plug", {})
    check(v["report"]["outcome"] == "ORBIT", "reached orbit")
    check(v["report"]["booster"]["status"] == "LANDED", "booster landed on the ship")
    check(set(killed) == {"ascent", "booster"}, "two consoles were killed in mid-flight")
    check(len([r for r in v["rescues"] if r["taker"]]) >= 1, f"work was handed over: {[r['seconds'] for r in v['rescues']]} s")
    check(contiguous(v["ascent"]) and contiguous(v["booster"]), "no segment was flown twice or skipped")

    child = client().get_workflow(v["childUrl"].rsplit("/", 1)[1])
    i, last = child["input"], child["variables"]
    s, _, _ = physics.fly_ascent(physics.liftoff_state(i["payloadKg"], i["latitude"], i["kickDeg"], i["targetKm"]), 2000)
    b, _, _ = physics.fly_booster(physics.booster_state(s["booster"], i["shipKm"]), 2000)
    check(last["ascent"] == s, "final rocket state is identical to an uninterrupted flight")
    check(last["booster"] == b, "final booster state is identical to an uninterrupted flight")


def early():
    killed = {}

    def sabotage(v):
        segments = (v["ascent"] or {}).get("segments") or []
        if not killed and len(segments) > 1 and segments[-1]["status"] == "IN_PROGRESS" and (segments[-2]["to"] or 0) >= 40:
            killed["console"] = segments[-1]["console"]
            pid = api(f"/api/consoles/{killed['console']}/unplug", {})["killed"]
            print(f"       kill -9 {pid} ({killed['console']}) after T+{segments[-2]['to']:.0f}")

    try:
        v = fly("early", on_view=sabotage)
    finally:
        if killed:
            api(f"/api/consoles/{killed['console']}/plug", {})
    took = [r["seconds"] for r in v["rescues"] if r["taker"]]
    check(took and max(took) < 10, f"the other computer took over quickly: {took} s")
    check(v["report"]["outcome"] == "ORBIT" and contiguous(v["ascent"]), "reached orbit, no segment flown twice or skipped")


def scrub():
    v = fly("scrub", answers={"launch": False})
    check(v["report"]["outcome"] == "SCRUBBED" and v["ascent"] is None, "scrubbed on the director's word")
    check(v["tanks"]["oxygen"] == 0 and v["tanks"]["kerosene"] == 0, "tanks drained")


def repair():
    v = fly("repair", igniterFault=True)
    check(v["repair"]["fixed"], "the count stopped and the engine was fixed")
    check(v["report"]["outcome"] == "ORBIT", "the same mission counted down again and reached orbit")


def abort():
    v = fly("abort", igniterFault=True, answers={"repair": False})
    check(v["report"]["outcome"] == "SCRUBBED" and "Engine 5" in v["report"]["reason"], "engine fault stopped the launch")
    check(v["tanks"]["oxygen"] == 0, "tanks drained")


def hold():
    v = fly("hold", boatInRange=True, engineOut=True)
    check(v["poll"]["attempt"] == 2, "the count held once and carried on")
    check(v["report"]["outcome"] == "ORBIT", "reached orbit on eight engines")
    check(v["report"]["booster"]["status"] == "SPLASHDOWN", "the booster could not reach the ship and came down softly")


def heavy():
    v = fly("heavy", payloadKg=20000)
    check(v["report"]["outcome"] == "SCRUBBED" and v["decision"] is None, f"refused: {v['report']['reason']}")


def main():
    global URL
    ap = argparse.ArgumentParser()
    ap.add_argument("--url", default=URL)
    ap.add_argument("cases", nargs="*", default=["flight", "early", "scrub", "repair", "abort", "hold", "heavy"])
    args = ap.parse_args()
    URL = args.url.rstrip("/")
    for case in args.cases:
        print(f"\n{case}")
        globals()[case]()
    print("\nAll good.")


if __name__ == "__main__":
    sys.exit(main())
