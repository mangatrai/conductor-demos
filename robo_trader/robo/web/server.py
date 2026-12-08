"""Robo Stock Exchange dashboard: reads Neon, prices holdings live, and controls the fund workflows.

    python -m robo.web [--port 8760]      (from robo_trader/)
"""
import json
import threading
import time
from datetime import date
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlparse

import requests
from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from .. import config, db, orkes

STATIC = Path(__file__).parent / "static"
UI = orkes.URL.removesuffix("/api")
app = FastAPI(title="Robo Stock Exchange")
app.mount("/static", StaticFiles(directory=STATIC), name="static")

COLORS = {"claude": "#6c37bd", "openai": "#0c80ad", "kimi": "#14855a", "ergo": "#3b4a6b"}


def iso(col: str) -> str:
    return f"""to_char({col} AT TIME ZONE 'UTC', 'YYYY-MM-DD"T"HH24:MI:SS"Z"') AS {col.split('.')[-1]}"""


def _et_date(iso_or_none):  # ISO string or unix seconds
    from datetime import datetime, timezone
    from zoneinfo import ZoneInfo
    if isinstance(iso_or_none, (int, float)):
        t = datetime.fromtimestamp(iso_or_none, timezone.utc)
    else:
        t = datetime.fromisoformat(iso_or_none.replace("Z", "+00:00"))
    return t.astimezone(ZoneInfo("America/New_York")).date()


def num(x):
    return None if x is None else float(x)


# ---------------------------------------------------------------------------------------- live prices
_prices: dict = {"at": 0.0, "symbols": frozenset(), "data": {}}
_price_lock = threading.Lock()


def live_prices(symbols: set) -> dict:
    """Last price and previous close per symbol (Yahoo spark), cached for 30 seconds."""
    symbols = set(symbols) | {"^GSPC", "^IXIC"}
    with _price_lock:
        if symbols <= _prices["symbols"] and time.time() - _prices["at"] < 30:
            return _prices["data"]
    out = {}
    syms = sorted(symbols)
    for i in range(0, len(syms), 20):
        try:
            r = requests.get(f"{config.YAHOO}/v8/finance/spark", headers=config.YAHOO_HEADERS, timeout=15,
                             params={"symbols": ",".join(syms[i:i + 20]), "range": "1d", "interval": "5m"})
            for s, v in (r.json() or {}).items():
                closes = [c for c in (v.get("close") or []) if c is not None]
                ts = v.get("timestamp") or []
                out[s] = {"price": closes[-1] if closes else None, "prev": v.get("chartPreviousClose"),
                          "day": _et_date(ts[-1]) if ts else None}
        except Exception:  # noqa: BLE001  (show stored values if Yahoo is unreachable)
            pass
    with _price_lock:
        _prices.update(at=time.time(), symbols=frozenset(symbols), data=out)
    return out


# ---------------------------------------------------------------------------------------- Orkes state
_wf_cache: dict = {}


def workflow_status(wid: str | None) -> str | None:
    if not wid:
        return None
    hit = _wf_cache.get(wid)
    if hit and time.time() - hit[0] < 15:
        return hit[1]
    try:
        st = orkes.execution(wid, tasks=False).get("status")
    except Exception:  # noqa: BLE001
        st = None
    _wf_cache[wid] = (time.time(), st)
    return st


# ---------------------------------------------------------------------------------------- API
@app.get("/")
def index():
    return FileResponse(STATIC / "index.html")


@app.get("/api/runs")
def runs():
    rows = db.rows(f"""SELECT r.id, r.goal, r.starting_cash, {iso('r.starts_at')}, {iso('r.ends_at')},
                       (SELECT json_agg(json_build_object('id', f.id, 'label', f.label, 'status', f.status)
                                        ORDER BY f.id) FROM funds f WHERE f.run_id = r.id) AS funds
                       FROM runs r ORDER BY r.created_at DESC""")
    return {"runs": rows, "ui": UI}


@app.get("/api/run/{rid}")
def run(rid: str):
    fsub = "SELECT id FROM funds WHERE run_id = $1"
    run_rows, funds, positions, snaps, sessions, trades, reviews, stats = db.tx([
        (f"""SELECT id, goal, starting_cash, {iso('starts_at')}, {iso('ends_at')}, benchmark_start
             FROM runs WHERE id = $1""", [rid]),
        (f"""SELECT id, label, model, cash, policy, status, workflow_id, {iso('next_check_at')}, {iso('created_at')}
             FROM funds WHERE run_id = $1 ORDER BY id""", [rid]),
        (f"SELECT fund_id, symbol, quantity, avg_cost, {iso('opened_at')} FROM positions WHERE fund_id IN ({fsub})", [rid]),
        (f"""SELECT fund_id, {iso('taken_at')}, total_value, spx, ndx FROM snapshots
             WHERE fund_id IN ({fsub}) ORDER BY taken_at""", [rid]),
        (f"""SELECT id, fund_id, {iso('started_at')}, {iso('finished_at')}, market_view, notes, next_check_minutes,
             llm_calls, tool_calls, prompt_tokens, completion_tokens, tools, decision, agent_execution_id
             FROM sessions WHERE fund_id IN ({fsub}) ORDER BY id DESC LIMIT 400""", [rid]),
        (f"""SELECT id, fund_id, session_id, side, symbol, quantity, price, amount, status, reject_reason, reason,
             realized_pnl, {iso('executed_at')} FROM trades WHERE fund_id IN ({fsub}) ORDER BY id DESC LIMIT 1000""", [rid]),
        (f"""SELECT fund_id, trading_day::text AS trading_day, open_value, close_value, cash, holdings_value,
             day_return, total_return, spx, ndx, spx_day, ndx_day, spx_total, ndx_total, checks, trades_filled,
             trades_rejected, facts, summary, outcomes, self_assessment, goal_status, goal_assessment, next_steps,
             review_error, prompt_tokens, completion_tokens, execution_id
             FROM daily_reviews WHERE fund_id IN ({fsub}) ORDER BY trading_day DESC, fund_id""", [rid]),
        (f"""SELECT f.id AS fund_id,
               (SELECT count(*) FROM sessions s WHERE s.fund_id = f.id AND s.finished_at IS NOT NULL) AS checks,
               (SELECT count(DISTINCT (s.started_at AT TIME ZONE 'America/New_York')::date) FROM sessions s
                  WHERE s.fund_id = f.id AND s.finished_at IS NOT NULL) AS days_checked,
               (SELECT avg(s.next_check_minutes) FROM sessions s WHERE s.fund_id = f.id) AS avg_next,
               (SELECT avg(s.prompt_tokens) FROM sessions s WHERE s.fund_id = f.id) AS avg_prompt_tokens,
               (SELECT avg(s.completion_tokens) FROM sessions s WHERE s.fund_id = f.id) AS avg_completion_tokens,
               (SELECT sum(coalesce(s.prompt_tokens, 0) + coalesce(s.completion_tokens, 0)) FROM sessions s
                  WHERE s.fund_id = f.id) AS tokens,
               (SELECT avg(s.tool_calls) FROM sessions s WHERE s.fund_id = f.id) AS avg_tool_calls,
               (SELECT avg(s.llm_calls) FROM sessions s WHERE s.fund_id = f.id) AS avg_llm_calls,
               (SELECT count(*) FROM trades t WHERE t.fund_id = f.id AND t.status = 'filled' AND t.side = 'buy') AS buys,
               (SELECT count(*) FROM trades t WHERE t.fund_id = f.id AND t.status = 'filled' AND t.side = 'sell') AS sells,
               (SELECT count(*) FROM trades t WHERE t.fund_id = f.id AND t.status <> 'filled') AS rejected,
               (SELECT count(DISTINCT t.symbol) FROM trades t WHERE t.fund_id = f.id AND t.status = 'filled') AS tickers,
               (SELECT avg(t.amount) FROM trades t WHERE t.fund_id = f.id AND t.status = 'filled') AS avg_trade,
               (SELECT sum(t.amount) FROM trades t WHERE t.fund_id = f.id AND t.status = 'filled') AS traded,
               (SELECT sum(t.realized_pnl) FROM trades t WHERE t.fund_id = f.id AND t.status = 'filled') AS realized,
               (SELECT count(*) FROM daily_reviews d WHERE d.fund_id = f.id) AS trading_days,
               (SELECT to_char(max(s.started_at) FILTER (WHERE s.decision->>'policy' IS NOT NULL) AT TIME ZONE 'UTC',
                       'YYYY-MM-DD"T"HH24:MI:SS"Z"') FROM sessions s
                  WHERE s.fund_id = f.id) AS policy_changed_at,
               (SELECT count(*) FILTER (WHERE s.decision->>'policy' IS NOT NULL) FROM sessions s
                  WHERE s.fund_id = f.id) AS policy_versions
             FROM funds f WHERE f.run_id = $1""", [rid]),
    ])
    if not run_rows:
        raise HTTPException(404, "Run not found")
    r = run_rows[0]
    held = {p["symbol"] for p in positions}
    px = live_prices(held)
    spx, ndx = (px.get("^GSPC") or {}).get("price"), (px.get("^IXIC") or {}).get("price")
    bench = r.get("benchmark_start") or {}
    stats_by = {s["fund_id"]: s for s in stats}

    out_funds = []
    for f in funds:
        key = f["id"].rsplit("-", 1)[-1]
        hold, hv, day_pnl = [], 0.0, 0.0
        for p in (p for p in positions if p["fund_id"] == f["id"]):
            q, avg = float(p["quantity"]), float(p["avg_cost"])
            live = px.get(p["symbol"]) or {}
            price = live.get("price") or avg
            prev = live.get("prev")
            if prev and p["opened_at"] and _et_date(p["opened_at"]) == live.get("day"):
                prev = avg          # bought this session: its day starts at the purchase price
            hv += q * price
            if prev:
                day_pnl += q * (price - prev)
            hold.append({"symbol": p["symbol"], "quantity": q, "avg_cost": avg, "price": price,
                         "value": q * price, "day_change": (price / prev - 1) * 100 if prev else None,
                         "unrealized": (price - avg) * q, "unrealized_pct": (price / avg - 1) * 100,
                         "opened_at": p["opened_at"]})
        cash = float(f["cash"])
        total = cash + hv
        for h in hold:
            h["weight"] = h["value"] / total * 100 if total else 0
        hold.sort(key=lambda h: -h["value"])
        st = {k: num(v) if k not in ("fund_id", "policy_changed_at") else v for k, v in stats_by.get(f["id"], {}).items()}
        out_funds.append({
            **f, "key": key, "color": COLORS.get(key, "#57637f"), "cash": cash, "holdings_value": hv,
            "total": total, "day_pnl": day_pnl, "holdings": hold, "stats": st,
            "workflow_status": workflow_status(f["workflow_id"]),
            "workflow_url": f"{UI}/execution/{f['workflow_id']}" if f["workflow_id"] else None})

    return {
        "run": {**r, "starting_cash": float(r["starting_cash"])},
        "indexes": {"spx": spx, "ndx": ndx, "spx_start": bench.get("^GSPC"), "ndx_start": bench.get("^IXIC"),
                    "spx_prev": (px.get("^GSPC") or {}).get("prev"), "ndx_prev": (px.get("^IXIC") or {}).get("prev")},
        "funds": out_funds,
        "series": [{"fund_id": s["fund_id"], "t": s["taken_at"], "v": float(s["total_value"]),
                    "spx": num(s["spx"]), "ndx": num(s["ndx"])} for s in snaps],
        "sessions": sessions, "trades": trades, "reviews": reviews,
        "ui": UI, "now": time.time(),
    }


class NewRun(BaseModel):
    goal: str
    cash: float = 100000
    ends: str = ""          # YYYY-MM-DD


@app.post("/api/runs")
def new_run(body: NewRun):
    goal = body.goal.strip()
    if not goal:
        raise HTTPException(400, "Describe the goal for the funds.")
    if body.cash < 1000:
        raise HTTPException(400, "Starting cash must be at least $1,000.")
    ends = ""
    if body.ends:
        try:
            if date.fromisoformat(body.ends) <= date.today():
                raise HTTPException(400, "The end date must be in the future.")
        except ValueError:
            raise HTTPException(400, "End date must look like 2027-06-04.") from None
        ends = f"{body.ends}T23:59:00-05:00"
    eid = orkes.start(config.WF_NEW_RUN, {"goal": goal, "starting_cash": body.cash, "ends_at": ends,
                                          "test_wait_seconds": 0, "allow_closed": False})
    ex = orkes.wait(eid, 90)
    if ex.get("status") != "COMPLETED":
        raise HTTPException(502, f"The run did not start: {ex.get('reasonForIncompletion') or ex.get('status')}")
    return {"run_id": ex["output"]["run_id"], "execution_url": f"{UI}/execution/{eid}"}


@app.post("/api/fund/{fid}/{action}")
def control(fid: str, action: str):
    rows = db.rows("SELECT workflow_id, status FROM funds WHERE id = $1", fid)
    if not rows or not rows[0]["workflow_id"]:
        raise HTTPException(404, "Fund not found")
    wid = rows[0]["workflow_id"]
    if action == "pause":
        r, status = orkes.api("PUT", f"/workflow/{wid}/pause"), "paused"
    elif action == "resume":
        r, status = orkes.api("PUT", f"/workflow/{wid}/resume"), "active"
    elif action == "stop":
        r, status = orkes.api("DELETE", f"/workflow/{wid}?reason=Stopped%20from%20the%20dashboard"), "stopped"
    else:
        raise HTTPException(400, "Unknown action")
    if r.status_code >= 300:
        raise HTTPException(502, f"Orkes said: {r.text[:200]}")
    db.rows("UPDATE funds SET status = $2 WHERE id = $1", fid, status)
    _wf_cache.pop(wid, None)
    return {"status": status}


# ---------------------------------------------------------------------------------------- backfill
def _tool_detail(task: dict) -> dict:
    uri = ((task.get("inputData") or {}).get("http_request") or {}).get("uri") or ""
    u = urlparse(uri)
    qs = {k: v[0] for k, v in parse_qs(u.query).items()}
    name = task.get("taskDefName") or "tool"
    if name in ("robo_news", "robo_ticker_news"):
        detail = qs.get("q", "")
    elif name == "robo_market_news":
        body = ((task.get("inputData") or {}).get("http_request") or {}).get("body") or {}
        detail = f"{body.get('query', '')} ({body.get('time_range', '')})" if isinstance(body, dict) else ""
    elif name == "robo_price_bars":
        detail = f"{unquote(u.path.rsplit('/', 1)[-1])} {qs.get('range', '')} {qs.get('interval', '')}"
    else:
        detail = f"{qs.get('symbols', '')} {qs.get('range', '')} {qs.get('interval', '')}"
    return {"tool": name, "detail": " ".join(detail.split()), "ok": task.get("status") == "COMPLETED"}


def backfill_once(limit: int = 15) -> int:
    """Token and tool counts for finished checks, read from each check's agent execution."""
    todo = db.rows("""SELECT id, agent_execution_id FROM sessions WHERE agent_execution_id IS NOT NULL
                      AND finished_at IS NOT NULL AND prompt_tokens IS NULL ORDER BY id DESC LIMIT $1""", limit)
    for s in todo:
        try:
            ex = orkes.execution(s["agent_execution_id"], tasks=True)
        except Exception:  # noqa: BLE001
            continue
        llm = [t for t in ex.get("tasks", []) if t.get("taskType") == "LLM_CHAT_COMPLETE"]
        tools = [_tool_detail(t) for t in ex.get("tasks", []) if t.get("taskType") == "HTTP"]
        pt = sum(int((t.get("outputData") or {}).get("promptTokens") or 0) for t in llm)
        ct = sum(int((t.get("outputData") or {}).get("completionTokens") or 0) for t in llm)
        db.rows("""UPDATE sessions SET llm_calls = $2, tool_calls = $3, prompt_tokens = $4, completion_tokens = $5,
                   tools = $6::jsonb WHERE id = $1""", s["id"], len(llm), len(tools), pt, ct, json.dumps(tools))
    return len(todo)


def _backfill_loop():
    while True:
        try:
            backfill_once()
        except Exception:  # noqa: BLE001
            pass
        time.sleep(60)


threading.Thread(target=_backfill_loop, daemon=True).start()
