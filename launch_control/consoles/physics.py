"""Flight physics for the Maestro launch vehicle.

Every function here is pure: state in, state out, no clock, no randomness, no files. That is what
makes the flight safe to hand over. A flight computer that takes over mid-ascent gets the last
state recorded in Conductor and calculates exactly what the first one would have.

The model is a point mass in the plane of the orbit: a round, rotating Earth, the 1976 standard
atmosphere, Mach-dependent drag, and an engine whose thrust rises as the air thins. The first stage
flies a gravity turn. The second stage flies closed-loop Powered Explicit Guidance, so it corrects for
a heavier payload or a lost engine by itself. The booster comes home on two burns and lands on a ship.
"""

from __future__ import annotations

import math

MU = 3.986004418e14       # Earth's gravity, m^3/s^2
RE = 6_371_000.0          # Earth's radius, m
OMEGA = 7.2921159e-5      # Earth's rotation, rad/s
G0 = 9.80665
DT = 0.1                  # integration step, s

VEHICLE = {
    "name": "Maestro",
    "s1_dry": 25_600.0, "s1_prop": 411_000.0, "s1_reserve": 34_000.0,
    "s1_thrust_sl": 7_607_000.0, "s1_thrust_vac": 8_227_000.0, "s1_isp_vac": 311.0, "s1_engines": 9,
    "s2_dry": 4_000.0, "s2_prop": 107_500.0, "s2_thrust": 981_000.0, "s2_isp": 348.0,
    "fairing": 1_900.0, "area": 10.52,
}
V = VEHICLE
S1_MDOT = V["s1_thrust_vac"] / (V["s1_isp_vac"] * G0)
S2_VE = V["s2_isp"] * G0
S2_MDOT = V["s2_thrust"] / S2_VE

KICK_START, KICK_END = 10.0, 22.0   # seconds of flight during which the pitch-over happens
SEP_COAST = 3.0                     # stage separation, engines off
S2_IGNITION = 8.0                   # seconds after MECO
FAIRING_ALT = 110_000.0
MIN_MARGIN_KG = 1_000.0             # second-stage propellant that must be left on the best trajectory
MAX_Q_LIMIT_KPA = 38.0
MIN_PERIGEE_KM = 140.0

# 1976 standard atmosphere: base altitude (m), base temperature (K), lapse rate (K/m), base pressure (Pa)
_LAYERS = [
    (0.0, 288.15, -0.0065, 101325.0), (11_000.0, 216.65, 0.0, 22632.1), (20_000.0, 216.65, 0.001, 5474.89),
    (32_000.0, 228.65, 0.0028, 868.019), (47_000.0, 270.65, 0.0, 110.906), (51_000.0, 270.65, -0.0028, 66.9389),
    (71_000.0, 214.65, -0.002, 3.95642),
]


def atmosphere(alt: float) -> tuple[float, float, float]:
    """(density kg/m^3, pressure Pa, speed of sound m/s) at an altitude in metres."""
    if alt > 86_000.0:
        p = 0.3734 * math.exp(-(alt - 86_000.0) / 6_500.0)
        return p / (287.053 * 186.9), p, 274.1
    h = max(alt, 0.0)
    for base, t0, lapse, p0 in reversed(_LAYERS):
        if h >= base:
            break
    t = t0 + lapse * (h - base)
    if lapse:
        p = p0 * (t / t0) ** (-G0 / (287.053 * lapse))
    else:
        p = p0 * math.exp(-G0 * (h - base) / (287.053 * t0))
    return p / (287.053 * t), p, math.sqrt(1.4 * 287.053 * t)


def drag_coefficient(mach: float) -> float:
    if mach < 0.8:
        return 0.30
    if mach < 1.2:
        return 0.30 + 0.25 * (mach - 0.8) / 0.4
    if mach < 4.0:
        return 0.55 - 0.25 * (mach - 1.2) / 2.8
    return 0.30


# -- shared kinematics ------------------------------------------------------------------------------

def _frame(s: dict) -> dict:
    """Local view of an inertial state: altitude, up/east directions, air-relative velocity."""
    r = math.hypot(s["x"], s["y"])
    ux, uy = s["x"] / r, s["y"] / r          # up
    ex, ey = -uy, ux                         # downrange (the direction the Earth turns)
    vr = s["vx"] * ux + s["vy"] * uy
    vh = s["vx"] * ex + s["vy"] * ey
    vh_air = vh - s["omega"] * r
    return {"r": r, "alt": r - RE, "ux": ux, "uy": uy, "ex": ex, "ey": ey, "vr": vr, "vh": vh,
            "vh_air": vh_air, "speed": math.hypot(vr, vh_air)}


def downrange(s: dict) -> float:
    """Distance over the ground from the pad, m."""
    return (math.atan2(s["y"], s["x"]) - s["omega"] * s["t"]) * RE


def _push(s: dict, f: dict, a_up: float, a_east: float, dt: float) -> None:
    """Advance position and velocity by dt under gravity plus the given acceleration (semi-implicit)."""
    g = MU / (f["r"] * f["r"])
    s["vx"] += ((a_up - g) * f["ux"] + a_east * f["ex"]) * dt
    s["vy"] += ((a_up - g) * f["uy"] + a_east * f["ey"]) * dt
    s["x"] += s["vx"] * dt
    s["y"] += s["vy"] * dt
    s["t"] = round(s["t"] + dt, 3)


def orbit(s: dict) -> dict:
    """Perigee and apogee altitude (km) of the current path."""
    r = math.hypot(s["x"], s["y"])
    v2 = s["vx"] ** 2 + s["vy"] ** 2
    h = s["x"] * s["vy"] - s["y"] * s["vx"]
    energy = v2 / 2 - MU / r
    if energy >= 0:
        return {"perigee_km": None, "apogee_km": None, "period_min": None}
    a = -MU / (2 * energy)
    e = math.sqrt(max(0.0, 1 - h * h / (MU * a)))
    return {"perigee_km": round((a * (1 - e) - RE) / 1000, 1), "apogee_km": round((a * (1 + e) - RE) / 1000, 1),
            "period_min": round(2 * math.pi * math.sqrt(a ** 3 / MU) / 60, 1)}


# -- ascent -----------------------------------------------------------------------------------------

def liftoff_state(payload_kg: float, latitude: float, kick_deg: float, target_km: float,
                  engine_out_at: float | None = None) -> dict:
    omega = OMEGA * math.cos(math.radians(latitude))  # what the pad's latitude gives away of Earth's spin
    return {
        "t": 0.0, "x": RE, "y": 0.0, "vx": 0.0, "vy": omega * RE, "omega": omega,
        "stage": 1, "s1_prop": V["s1_prop"], "s2_prop": V["s2_prop"], "payload": float(payload_kg),
        "fairing": True, "engines": V["s1_engines"], "engine_out_at": engine_out_at,
        "kick": kick_deg, "target_r": RE + target_km * 1000, "peg": None, "meco_t": None,
        "max_q": 0.0, "max_q_done": False, "status": "FLYING",
    }


def ascent_mass(s: dict) -> float:
    m = V["s2_dry"] + s["s2_prop"] + s["payload"] + (V["fairing"] if s["fairing"] else 0.0)
    return m + (V["s1_dry"] + s["s1_prop"] if s["stage"] == 1 else 0.0)


def _peg(s: dict, f: dict, accel: float) -> dict:
    """Powered Explicit Guidance: steering constants A, B and time to go T for the target orbit."""
    rt, r = s["target_r"], f["r"]
    vt = math.sqrt(MU / rt)
    tau = S2_VE / accel
    p = s["peg"]
    big_t = p["T"] if p else min(330.0, tau * 0.85)
    a = b = 0.0
    for _ in range(12 if p is None else 3):
        big_t = min(max(big_t, 1.0), tau * 0.98)
        b0 = -S2_VE * math.log(1 - big_t / tau)
        b1 = b0 * tau - S2_VE * big_t
        c0 = b0 * big_t - b1
        c1 = c0 * tau - S2_VE * big_t * big_t / 2
        d1, d2 = -f["vr"], rt - r - f["vr"] * big_t
        det = b0 * c1 - b1 * c0
        a, b = (d1 * c1 - b1 * d2) / det, (b0 * d2 - c0 * d1) / det
        c = (MU / r ** 2 - f["vh"] ** 2 / r) / accel
        fr = a + c
        frd = (a + b * big_t - fr) / big_t       # gravity and centrifugal force cancel at the target
        ft, ftd, ftdd = 1 - fr * fr / 2, -fr * frd, -frd * frd / 2
        dv = ((rt * vt - r * f["vh"]) / ((r + rt) / 2)
              + S2_VE * big_t * (ftd + ftdd * tau) + ftdd * S2_VE * big_t ** 2 / 2)
        dv /= max(0.2, ft + ftd * tau + ftdd * tau ** 2)
        big_t = tau * (1 - math.exp(-max(dv, 1.0) / S2_VE))
    return {"A": a, "B": b, "T": big_t, "at": s["t"]}


def _event(events: list, s: dict, code: str, text: str) -> None:
    events.append({"t": round(s["t"], 1), "code": code, "text": text})


def _ascent_step(s: dict, events: list) -> dict:
    """One integration step. Returns the values worth showing on a screen."""
    f = _frame(s)
    rho, press, sound = atmosphere(f["alt"])
    q = 0.5 * rho * f["speed"] ** 2
    mass = ascent_mass(s)
    drag = q * V["area"] * drag_coefficient(f["speed"] / sound) / mass
    air = max(f["speed"], 1.0)
    throttle, thrust, pitch = 0.0, 0.0, 90.0

    if s["stage"] == 1:
        if s["engine_out_at"] and s["engines"] == V["s1_engines"] and s["t"] >= s["engine_out_at"]:
            s["engines"] -= 1
            _event(events, s, "ENGINE_OUT", "Engine 5 is out. Eight engines carry on and burn longer.")
        if s["t"] < KICK_START:
            pitch = 90.0
        elif s["t"] < KICK_END:
            pitch = 90.0 - s["kick"] * min(1.0, (s["t"] - KICK_START) / 6.0)
        else:
            pitch = math.degrees(math.atan2(f["vr"], f["vh_air"]))
        full = V["s1_thrust_vac"] - (V["s1_thrust_vac"] - V["s1_thrust_sl"]) * press / 101325.0
        full *= s["engines"] / V["s1_engines"]
        throttle = 0.78 if 26_000 < q and f["speed"] < 600 else 1.0      # ease off through max-Q
        throttle = max(0.5, min(throttle, 3.9 * G0 * mass / full))       # keep the ride under 4 g
        thrust = full * throttle
        s["s1_prop"] -= S1_MDOT * throttle * s["engines"] / V["s1_engines"] * DT
        if q > s["max_q"]:
            s["max_q"] = q
        elif not s["max_q_done"] and s["t"] > 40 and q < 0.98 * s["max_q"]:
            s["max_q_done"] = True
            _event(events, s, "MAX_Q", f"Max-Q: the air pushed back with {s['max_q'] / 1000:.0f} kPa.")
        if s["s1_prop"] <= V["s1_reserve"]:
            s.update(stage=0, meco_t=s["t"])
            _event(events, s, "MECO", f"Main engine cutoff at {f['alt'] / 1000:.0f} km and {f['speed'] * 3.6:,.0f} km/h.")
            s["booster"] = {k: s[k] for k in ("t", "x", "y", "vx", "vy", "omega")} | {"prop": s["s1_prop"]}
    elif s["stage"] == 0:                                                # coast between the stages
        since = s["t"] - s["meco_t"]
        if since >= SEP_COAST and not s.get("sep"):
            s["sep"] = True
            _event(events, s, "STAGE_SEP", "Stage separation. The booster turns for home.")
        if since >= S2_IGNITION:
            s["stage"] = 2
            _event(events, s, "SES", "Second stage is burning.")
        pitch = math.degrees(math.atan2(f["vr"], f["vh_air"]))
    elif s["stage"] == 2:
        accel = V["s2_thrust"] / mass
        if s["fairing"] and f["alt"] >= FAIRING_ALT:
            s["fairing"] = False
            _event(events, s, "FAIRING", "Fairing away. The payload sees space for the first time.")
        p = s["peg"]
        if p is None or (p["T"] > 8.0 and s["t"] - p["at"] >= 1.0):
            if p:
                p["T"] -= s["t"] - p["at"]
            p = s["peg"] = _peg(s, f, accel)
        comp = (MU / f["r"] ** 2 - f["vh"] ** 2 / f["r"]) / accel
        sine = max(-0.5, min(0.95, p["A"] + p["B"] * (s["t"] - p["at"]) + comp))
        pitch = math.degrees(math.asin(sine))
        throttle, thrust = 1.0, V["s2_thrust"]
        s["s2_prop"] -= S2_MDOT * DT

    a = thrust / mass
    up = a * math.sin(math.radians(pitch)) - drag * f["vr"] / air
    east = a * math.cos(math.radians(pitch)) - drag * f["vh_air"] / air
    _push(s, f, up, east, DT)

    if s["stage"] == 2:
        v_now = math.hypot(s["vx"], s["vy"])
        if v_now >= math.sqrt(MU / s["target_r"]) and f["alt"] > 120_000:
            if (orbit(s)["perigee_km"] or 0) > MIN_PERIGEE_KM:
                s["status"] = "ORBIT"
                _event(events, s, "SECO", "Second stage cutoff. Maestro is in orbit.")
            else:
                s["status"] = "LOST"
                _event(events, s, "BAD_ORBIT", "Fast enough, but on a path that falls back into the atmosphere.")
        elif s["s2_prop"] <= 0:
            s["status"] = "LOST"
            _event(events, s, "DEPLETED", "The second stage ran dry before reaching orbit.")
    if s["t"] > 20 and f["alt"] < 0:
        s["status"] = "LOST"
        _event(events, s, "IMPACT", "The vehicle came back down.")
    return {"alt": f["alt"], "speed": f["speed"], "g": math.hypot(up, east) / G0, "q": q, "pitch": pitch,
            "throttle": throttle}


def _sample(s: dict, view: dict) -> list:
    """One telemetry row: t, altitude km, downrange km, speed m/s, g, q kPa, pitch, stage, propellant %."""
    prop = (s["s1_prop"] / V["s1_prop"]) if s["stage"] < 2 else (s["s2_prop"] / V["s2_prop"])
    return [round(s["t"], 1), round(view["alt"] / 1000, 3), round(downrange(s) / 1000, 3), round(view["speed"], 1),
            round(view["g"], 2), round(view["q"] / 1000, 2), round(view["pitch"], 1), s["stage"],
            round(max(0.0, prop) * 100, 1)]


def fly_ascent(state: dict, seconds: float, until_separation: bool = False) -> tuple[dict, list, list]:
    """Fly on from `state` for up to `seconds`. Returns (new state, telemetry rows, events)."""
    s = {**state, "peg": dict(state["peg"]) if state.get("peg") else None}
    rows, events, end = [], [], s["t"] + seconds - 1e-6
    n = 0
    while s["status"] == "FLYING" and s["t"] < end:
        view = _ascent_step(s, events)
        n += 1
        if n % 10 == 0 or s["status"] != "FLYING":
            rows.append(_sample(s, view))
        if until_separation and s.get("sep"):
            rows.append(_sample(s, view))
            break
    return s, rows, events


# -- booster return ---------------------------------------------------------------------------------

ENTRY_ALT, ENTRY_SPEED = 62_000.0, 1_000.0
FIN_REACH = 8_000.0                 # how far the grid fins can move the landing point, m
LANDING_BURN_CEILING = 7_000.0      # above this the air is still doing the braking
LANDING_ENGINE = V["s1_thrust_vac"] / V["s1_engines"]


def booster_state(sep: dict, ship_km: float | None) -> dict:
    return {**sep, "phase": "COAST", "ship": ship_km * 1000 if ship_km is not None else None,
            "drift": 0.0, "time_left": 60.0, "aimed_at": -1.0, "status": "FLYING"}


def _predict_miss(s: dict) -> tuple[float, float]:
    """Fly the rest of the descent without steering: (metres short of the ship, seconds to touchdown)."""
    ghost = {**s, "ship": None}
    while ghost["status"] == "FLYING":
        _booster_step(ghost, [])
    return s["ship"] - downrange(ghost), ghost["t"] - s["t"]


def _booster_step(s: dict, events: list) -> dict:
    f = _frame(s)
    rho, press, sound = atmosphere(f["alt"])
    mass = V["s1_dry"] + s["prop"]
    q = 0.5 * rho * f["speed"] ** 2
    drag = q * V["area"] * 1.35 / mass                    # flying engines-first, grid fins out
    air = max(f["speed"], 0.5)
    thrust = 0.0
    side = 0.0
    descending = f["vr"] < 0
    ship_off = (s["ship"] - downrange(s)) if s["ship"] is not None else 0.0

    if s["phase"] == "COAST" and descending and f["alt"] < ENTRY_ALT:
        s["phase"] = "ENTRY"
        _event(events, s, "ENTRY_BURN", "Booster entry burn: three engines slow it before the thick air.")
    if s["phase"] == "ENTRY":
        thrust = 3 * LANDING_ENGINE * 0.9
        if f["speed"] < ENTRY_SPEED or s["prop"] < 9_000:
            s["phase"], thrust = "GLIDE", 0.0
    if s["phase"] == "GLIDE":
        # grid fins: steer toward the ship with whatever the air allows
        if s["ship"] is not None and f["alt"] > 1_000:
            if s["t"] - s["aimed_at"] >= 1.0:
                s["drift"], s["time_left"], s["aimed_at"] = *_predict_miss(s), s["t"]
            aim = s["drift"] if abs(s["drift"]) < FIN_REACH else 0.0      # too far: save the booster instead
            side = 3.0 * aim / max(6.0, s["time_left"]) ** 2
            side = max(-0.35 * drag, min(0.35 * drag, side))
        full = LANDING_ENGINE * (1 - 0.075 * press / 101325.0)
        room = full * 0.86 / mass - G0
        if f["alt"] < LANDING_BURN_CEILING and f["alt"] <= f["vr"] ** 2 / (2 * room):
            s["phase"] = "LANDING"
            _event(events, s, "LANDING_BURN", "Landing burn: one engine, one try.")
    if s["phase"] == "LANDING":
        full = LANDING_ENGINE * (1 - 0.075 * press / 101325.0)
        need = f["vr"] ** 2 / (2 * max(f["alt"], 0.5)) + G0 - drag
        thrust = max(0.40 * full, min(full, need * mass))
        tgo = max(1.0, 2 * f["alt"] / max(4.0, -f["vr"]))
        speed = 2 * ship_off / tgo        # shrinks to zero exactly at the deck
        if abs(speed) > 120.0:            # the ship is out of reach: come straight down and land soft
            speed = 0.0
        side = max(-6.0, min(6.0, (speed - f["vh_air"]) / max(0.8, tgo * 0.3)))
    s["prop"] = max(0.0, s["prop"] - thrust / (283.0 * G0) * DT)
    if s["prop"] <= 0:
        thrust = 0.0

    a = thrust / mass
    if s["phase"] == "LANDING":
        up, east = a - drag * f["vr"] / air, side - drag * f["vh_air"] / air
    else:
        up = (-a - drag) * f["vr"] / air
        east = (-a - drag) * f["vh_air"] / air + side
    dt = DT
    if s["phase"] == "LANDING" and f["vr"] < 0 and f["alt"] + f["vr"] * DT <= 0:
        dt = max(0.01, f["alt"] / -f["vr"])
    _push(s, f, up, east, dt)

    after = _frame(s)
    if after["alt"] <= 0.6 or (s["phase"] == "LANDING" and after["vr"] >= 0):
        miss = abs(ship_off)
        soft = after["speed"] < 8.0
        on_ship = soft and miss < 40
        s["status"] = "LANDED" if on_ship else ("SPLASHDOWN" if soft else "LOST")
        s["touchdown"] = {"miss_m": round(miss, 1), "speed_ms": round(after["speed"], 1),
                          "prop_kg": round(s["prop"])}
        if on_ship:
            _event(events, s, "LANDED", "Booster is on the ship, " + ("dead centre." if miss < 1 else f"{miss:.0f} m from the centre."))
        elif soft:
            _event(events, s, "SPLASHDOWN", f"Soft splashdown, {miss / 1000:.1f} km from the ship.")
        else:
            _event(events, s, "BOOSTER_LOST", f"The booster hit the water at {after['speed'] * 3.6:.0f} km/h.")
    return {"alt": max(0.0, after["alt"]), "speed": after["speed"], "g": math.hypot(up, east) / G0, "q": q,
            "thrust": thrust > 0}


def fly_booster(state: dict, seconds: float) -> tuple[dict, list, list]:
    """Fly the booster on. Rows: t, altitude km, downrange km, speed m/s, g, burning, propellant kg."""
    s, rows, events = dict(state), [], []
    end, n = s["t"] + seconds - 1e-6, 0
    while s["status"] == "FLYING" and s["t"] < end:
        view = _booster_step(s, events)
        n += 1
        if n % 10 == 0 or s["status"] != "FLYING":
            rows.append([round(s["t"], 1), round(view["alt"] / 1000, 3), round(downrange(s) / 1000, 3),
                         round(view["speed"], 1), round(view["g"], 2), view["thrust"], round(s["prop"])])
    return s, rows, events


# -- planning ---------------------------------------------------------------------------------------

def try_trajectory(payload_kg: float, latitude: float, kick_deg: float, target_km: float) -> dict:
    """Fly a whole mission ahead of time with one pitch-over angle and report how it went."""
    s, rows, _ = fly_ascent(liftoff_state(payload_kg, latitude, kick_deg, target_km), 900)
    out = {"kick_deg": kick_deg, "reaches_orbit": s["status"] == "ORBIT",
           "margin_kg": round(max(0.0, s["s2_prop"])), "max_q_kpa": round(s["max_q"] / 1000, 1),
           "flight_seconds": round(s["t"]), **orbit(s),
           "path": [[r[2], r[1]] for r in rows[::12]] + [[rows[-1][2], rows[-1][1]]]}
    if s.get("booster"):
        b, _, _ = fly_booster(booster_state(s["booster"], None), 900)
        out["ship_km"] = round(downrange(b) / 1000, 2)
    return out


def usable(candidate: dict) -> bool:
    return candidate["reaches_orbit"] and candidate["max_q_kpa"] <= MAX_Q_LIMIT_KPA
