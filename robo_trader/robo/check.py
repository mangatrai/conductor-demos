"""Read-only setup check: .env, Neon tables, Yahoo Finance, and what is registered in Orkes.

    python -m robo.check

Writes nothing, so it is safe to run while a run is live.
"""
import os

import requests

from . import config, db, orkes

TABLES = ("runs", "funds", "positions", "sessions", "trades", "snapshots", "daily_reviews")
results = []


def check(name, fn):
    try:
        detail = fn()
        results.append(True)
        print(f"  ok    {name}" + (f": {detail}" if detail else ""))
    except Exception as e:  # noqa: BLE001
        results.append(False)
        print(f"  FAIL  {name}: {str(e)[:200]}")


def env():
    missing = [k for k in ("CONDUCTOR_SERVER_URL", "CONDUCTOR_AUTH_KEY", "CONDUCTOR_AUTH_SECRET", "ROBO_NEON_URL")
               if not os.environ.get(k)]
    if missing:
        raise RuntimeError("missing in .env: " + ", ".join(missing))


def neon():
    have = {r["table_name"] for r in db.rows(
        "SELECT table_name FROM information_schema.tables WHERE table_schema = 'public'")}
    missing = [t for t in TABLES if t not in have]
    if missing:
        raise RuntimeError("missing tables (run python -m robo.admin schema): " + ", ".join(missing))
    return f"{db.rows('SELECT count(*) AS n FROM runs')[0]['n']} run(s)"


def yahoo():
    r = requests.get(f"{config.YAHOO}/v8/finance/spark", headers=config.YAHOO_HEADERS, timeout=15,
                     params={"symbols": "^GSPC", "range": "1d", "interval": "1d"})
    r.raise_for_status()
    return f"S&P 500 at {r.json()['^GSPC']['close'][-1]:,.2f}"


def definition(name):
    def fn():
        r = orkes.api("GET", f"/metadata/workflow/{name}")
        if r.status_code != 200:
            raise RuntimeError(f"not registered (HTTP {r.status_code}); run python -m robo.register")
    return fn


def prompt(name):
    def fn():
        r = orkes.api("GET", f"/prompts/{name}")
        if r.status_code != 200:
            raise RuntimeError(f"not found (HTTP {r.status_code}); run python -m robo.register agents")
        return "exists (its model associations show in the Orkes UI)"
    return fn


if __name__ == "__main__":
    print("Robo Stock Exchange setup check")
    check(".env", env)
    check("Neon tables", neon)
    check("Yahoo Finance", yahoo)
    for wf in (config.WF_NEW_RUN, config.WF_FUND, config.WF_SESSION, config.WF_REVIEW):
        check(f"workflow {wf}", definition(wf))
    for f in config.FUNDS:
        check(f"agent {f['agent']} ({f['model']})", definition(f["agent"]))
    for p in (config.PROMPT_NAME, config.REVIEW_PROMPT_NAME):
        check(f"prompt {p}", prompt(p))
    print("all good" if all(results) else f"{results.count(False)} problem(s)")
    raise SystemExit(0 if all(results) else 1)
