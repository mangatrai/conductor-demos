"""Archive the Orkes executions behind every check and daily review to local files.

Orkes keeps executions for a limited time. They hold the exact model input and output of
every check (needed for decision replays and quotes), so this copies them before they expire.
Reads Orkes and Neon; writes only local files under research/archive/ (git-ignored). Makes no
LLM calls. Safe to run any number of times: it saves only what is not saved yet.

    python -m robo.archive

Layout (all JSON gzipped):
    archive/<run>/<fund>/checks/<session id>.agent.json.gz    agent execution (model input + output)
    archive/<run>/<fund>/checks/<session id>.session.json.gz  trading-session execution (market data, booking)
    archive/<run>/<fund>/reviews/<trading day>.json.gz        daily-review execution
    archive/llm_calls.jsonl        one line per LLM call: model, provider, responseId, tokens, finish reason
    archive/server_versions.jsonl  Orkes server version at each run of this script
"""
import datetime as dt
import gzip
import json
import os
import pathlib

import requests

from . import db, orkes

ARCHIVE = pathlib.Path(__file__).resolve().parents[1] / "research" / "archive"
DONE = {"COMPLETED", "FAILED", "FAILED_WITH_TERMINAL_ERROR", "TERMINATED", "TIMED_OUT"}


def now() -> str:
    return dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")


def fetch(eid: str) -> dict | None:
    """The finished execution with its tasks; None if Orkes no longer has it or it is still running."""
    r = orkes.api("GET", f"/workflow/{eid}?includeTasks=true")
    if r.status_code == 404:
        return None
    orkes.ok(r, f"get {eid}")
    ex = r.json()
    return ex if ex.get("status") in DONE else None


def save(path: pathlib.Path, ex: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_bytes(gzip.compress(json.dumps(ex, default=str).encode()))
    os.replace(tmp, path)  # a crash never leaves a half-written file that looks done


def load(path: pathlib.Path) -> dict:
    return json.loads(gzip.decompress(path.read_bytes()))


def append(name: str, lines: list[dict]) -> None:
    if lines:
        with open(ARCHIVE / name, "a") as f:
            f.writelines(json.dumps(line, default=str) + "\n" for line in lines)


def ms(value) -> str | None:
    return dt.datetime.fromtimestamp(value / 1000, dt.timezone.utc).isoformat() if value else None


def llm_calls(ex: dict, kind: str, fund: str, key: str) -> list[dict]:
    out = []
    for t in ex.get("tasks", []):
        if t.get("taskType") != "LLM_CHAT_COMPLETE":
            continue
        i, o = t.get("inputData") or {}, t.get("outputData") or {}
        out.append({
            "kind": kind, "fund": fund, "key": key, "execution_id": ex.get("workflowId"),
            "task_id": t.get("taskId"), "status": t.get("status"),
            "started": ms(t.get("startTime")), "ended": ms(t.get("endTime")),
            "provider": i.get("llmProvider"), "model": i.get("model"),
            "temperature": i.get("temperature"), "max_tokens": i.get("maxTokens"),
            "response_id": o.get("responseId"), "finish_reason": o.get("finishReason"),
            "prompt_tokens": o.get("promptTokens"), "completion_tokens": o.get("completionTokens"),
            "reasoning_tokens": o.get("reasoningTokens"), "total_tokens": o.get("tokenUsed"),
        })
    return out


CHECKS_SQL = """SELECT s.id, s.fund_id, f.run_id, s.agent_execution_id FROM sessions s
                JOIN funds f ON f.id = s.fund_id
                WHERE s.finished_at IS NOT NULL AND s.agent_execution_id IS NOT NULL
                ORDER BY s.id"""
REVIEWS_SQL = """SELECT r.fund_id, f.run_id, r.trading_day::text AS day, r.execution_id
                 FROM daily_reviews r JOIN funds f ON f.id = r.fund_id
                 WHERE r.execution_id IS NOT NULL ORDER BY r.trading_day, r.fund_id"""


def db_rows(query: str) -> list[dict]:
    """db.rows, tried once more if the connection was dropped (Neon closes idle ones)."""
    try:
        return db.rows(query)
    except requests.ConnectionError:
        return db.rows(query)


def archive_checks(rows: list[dict], stats: dict) -> None:
    for s in rows:
        run, fund = s["run_id"], s["fund_id"]
        folder = ARCHIVE / run / fund[len(run) + 1:] / "checks"
        agent_path = folder / f"{s['id']}.agent.json.gz"
        session_path = folder / f"{s['id']}.session.json.gz"
        if agent_path.exists() and session_path.exists():
            continue
        try:
            if agent_path.exists():
                agent = load(agent_path)
            else:
                agent = fetch(s["agent_execution_id"])
                if agent is None:
                    stats["missing"].append(f"check {s['id']} ({fund})")
                    continue
                save(agent_path, agent)
                append("llm_calls.jsonl", llm_calls(agent, "check", fund, str(s["id"])))
                stats["checks"] += 1
            parent = agent.get("parentWorkflowId")
            if parent and not session_path.exists():
                session = fetch(parent)
                if session is None:
                    stats["missing"].append(f"session of check {s['id']} ({fund})")
                else:
                    save(session_path, session)
        except Exception as e:  # keep going; the next run retries
            stats["errors"].append(f"check {s['id']} ({fund}): {e}")


def archive_reviews(rows: list[dict], stats: dict) -> None:
    for r in rows:
        run, fund = r["run_id"], r["fund_id"]
        path = ARCHIVE / run / fund[len(run) + 1:] / "reviews" / f"{r['day']}.json.gz"
        if path.exists():
            continue
        try:
            ex = fetch(r["execution_id"])
            if ex is None:
                stats["missing"].append(f"review {r['day']} ({fund})")
                continue
            save(path, ex)
            append("llm_calls.jsonl", llm_calls(ex, "review", fund, r["day"]))
            stats["reviews"] += 1
        except Exception as e:
            stats["errors"].append(f"review {r['day']} ({fund}): {e}")


def main() -> int:
    ARCHIVE.mkdir(parents=True, exist_ok=True)
    print(f"[{now()}] archive start", flush=True)
    stats = {"checks": 0, "reviews": 0, "missing": [], "errors": []}
    try:
        version = orkes.ok(orkes.api("GET", "/version"), "server version").text.strip()
        append("server_versions.jsonl", [{"checked_at": now(), "version": version}])
    except Exception as e:
        stats["errors"].append(f"server version: {e}")
    # Both lists are read first: copying the checks takes minutes, and the database drops the
    # connection in the meantime.
    try:
        checks, reviews = db_rows(CHECKS_SQL), db_rows(REVIEWS_SQL)
    except Exception as e:
        print(f"[{now()}] could not read the database: {e}", flush=True)
        return 1
    archive_checks(checks, stats)
    archive_reviews(reviews, stats)
    print(f"[{now()}] saved {stats['checks']} checks, {stats['reviews']} reviews; "
          f"not available (gone or still running): {len(stats['missing'])}; errors: {len(stats['errors'])}",
          flush=True)
    for line in stats["missing"] + stats["errors"]:
        print("  " + line)
    return 1 if stats["errors"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
