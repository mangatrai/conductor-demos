"""Neon SQL over HTTPS from this machine (used by the dashboard and the schema setup)."""
import pathlib

import requests

from . import config

SCHEMA = pathlib.Path(__file__).resolve().parents[1] / "db" / "schema.sql"
_session = requests.Session()


def _post(body: dict) -> dict:
    if not config.NEON_URL:
        raise SystemExit("ROBO_NEON_URL is not set in .env")
    r = _session.post(config.NEON_SQL_URL, json=body, timeout=30,
                      headers={"Neon-Connection-String": config.NEON_URL})
    if r.status_code != 200:
        raise RuntimeError(f"Neon SQL failed: HTTP {r.status_code} {r.text[:300]}")
    return r.json()


def rows(query: str, *params) -> list[dict]:
    """One statement; returns its rows (numerics come back as strings)."""
    return _post({"query": query, "params": list(params)})["rows"]


def tx(statements: list[tuple]) -> list[list[dict]]:
    """Several statements in one transaction: [(query, [params]), ...] -> rows of each."""
    out = _post({"queries": [{"query": q, "params": list(p)} for q, p in statements]})
    return [r["rows"] for r in out["results"]]


def apply_schema() -> None:
    """Run db/schema.sql (idempotent)."""
    text = "\n".join(l for l in SCHEMA.read_text().splitlines() if not l.strip().startswith("--"))
    stmts = [s.strip() for s in text.split(";") if s.strip()]
    tx([(s, []) for s in stmts])
    print(f"schema applied: {len(stmts)} statements")


if __name__ == "__main__":
    apply_schema()
