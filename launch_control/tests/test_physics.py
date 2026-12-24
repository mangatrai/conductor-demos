"""python -m pytest launch_control/tests      (no Conductor needed)"""
import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from consoles import physics as p  # noqa: E402

ANGLES = [1.6, 2.0, 2.4, 2.8, 3.2, 3.6, 4.0, 4.4]
CAPE = 28.6


def best(payload, latitude=CAPE):
    tries = [p.try_trajectory(payload, latitude, k, 250) for k in ANGLES]
    good = [t for t in tries if p.usable(t)]
    return max(good, key=lambda t: t["margin_kg"]) if good else None


def in_pieces(fly, state):
    """Fly 20 s at a time, sending the state through JSON each time, the way Conductor carries it."""
    rows = []
    while state["status"] == "FLYING":
        state, r, _ = fly(json.loads(json.dumps(state)), 20)
        rows += r
    return state, rows


@pytest.mark.parametrize("payload,engine_out", [(2000, None), (8000, None), (8000, 60.0), (16000, None)])
def test_handing_the_flight_over_changes_nothing(payload, engine_out):
    plan = best(payload)
    start = p.liftoff_state(payload, CAPE, plan["kick_deg"], 250, engine_out)
    whole, rows, _ = p.fly_ascent(start, 2000)
    assert in_pieces(p.fly_ascent, start) == (whole, rows)
    booster = p.booster_state(whole["booster"], plan["ship_km"])
    down, rows, _ = p.fly_booster(booster, 2000)
    assert in_pieces(p.fly_booster, booster) == (down, rows)


@pytest.mark.parametrize("latitude", [5.2, 26.0, 28.6, 37.8, -39.3])
@pytest.mark.parametrize("payload", [2000, 8000, 14000])
def test_reaches_the_planned_orbit_and_lands_the_booster(payload, latitude):
    plan = best(payload, latitude)
    s, _, _ = p.fly_ascent(p.liftoff_state(payload, latitude, plan["kick_deg"], 250), 2000)
    o = p.orbit(s)
    assert s["status"] == "ORBIT" and 245 < o["perigee_km"] < 255 and o["apogee_km"] < 290
    b, _, _ = p.fly_booster(p.booster_state(s["booster"], plan["ship_km"]), 2000)
    assert b["status"] == "LANDED" and b["touchdown"]["miss_m"] < 5


def test_engine_out_still_reaches_orbit_but_not_the_ship():
    plan = best(8000)
    s, _, events = p.fly_ascent(p.liftoff_state(8000, CAPE, plan["kick_deg"], 250, 60.0), 2000)
    assert s["status"] == "ORBIT" and s["engines"] == 8 and any(e["code"] == "ENGINE_OUT" for e in events)
    b, _, _ = p.fly_booster(p.booster_state(s["booster"], plan["ship_km"]), 2000)
    assert b["status"] == "SPLASHDOWN" and b["touchdown"]["miss_m"] > 10_000


def test_too_heavy_never_reaches_orbit():
    assert best(20_000) is None


def test_the_equator_helps():
    assert best(12_000, 5.2)["margin_kg"] > best(12_000, 28.6)["margin_kg"] > best(12_000, -39.3)["margin_kg"]


def test_atmosphere_matches_the_standard_tables():      # geopotential altitude
    for alt, density in ((0, 1.225), (11_000, 0.3639), (20_000, 0.0880), (50_000, 9.775e-4)):
        assert p.atmosphere(alt)[0] == pytest.approx(density, rel=0.01)
