"""Housekeeping for runs.

    python -m robo.admin runs                    # list runs with their funds and activity
    python -m robo.admin delete-run <run_id>     # stop the run's fund workflows, then delete all its data
    python -m robo.admin schema                  # create or update the tables (safe to re-run)
"""
import sys

from . import db, orkes

TABLES = ("dividends", "daily_reviews", "trades", "snapshots", "positions", "sessions")   # children first


def runs() -> None:
    rows = db.rows("""
        SELECT r.id, r.goal, r.starts_at::date AS starts, r.ends_at::date AS ends,
               string_agg(f.id || ' (' || f.status || ')', ', ' ORDER BY f.id) AS funds,
               (SELECT count(*) FROM sessions s JOIN funds g ON g.id = s.fund_id WHERE g.run_id = r.id) AS checks,
               (SELECT count(*) FROM trades t JOIN funds g ON g.id = t.fund_id WHERE g.run_id = r.id) AS trades
        FROM runs r LEFT JOIN funds f ON f.run_id = r.id GROUP BY r.id ORDER BY r.created_at""")
    if not rows:
        print("no runs")
    for r in rows:
        print(f"{r['id']}  {r['starts']} -> {r['ends']}  checks {r['checks']}, trades {r['trades']}")
        print(f"    goal: {r['goal']}\n    funds: {r['funds']}")


def delete_run(run_id: str) -> None:
    funds = db.rows("SELECT id, workflow_id FROM funds WHERE run_id = $1", run_id)
    if not funds and not db.rows("SELECT 1 FROM runs WHERE id = $1", run_id):
        raise SystemExit(f"no run {run_id}")
    for f in funds:
        if not f["workflow_id"]:
            continue
        st = orkes.api("GET", f"/workflow/{f['workflow_id']}?includeTasks=false")
        if st.status_code == 200 and st.json().get("status") in ("RUNNING", "PAUSED"):
            orkes.ok(orkes.api("DELETE", f"/workflow/{f['workflow_id']}?reason=Run%20deleted"),
                     f"stop {f['id']}")
            print(f"stopped the workflow of {f['id']}")
    sub = "SELECT id FROM funds WHERE run_id = $1"
    db.tx([(f"DELETE FROM {t} WHERE fund_id IN ({sub})", [run_id]) for t in TABLES]
          + [("DELETE FROM funds WHERE run_id = $1", [run_id]), ("DELETE FROM runs WHERE id = $1", [run_id])])
    print(f"deleted run {run_id} ({len(funds)} funds and all their checks, trades, snapshots and reviews)")


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "runs"
    if cmd == "runs":
        runs()
    elif cmd == "delete-run" and len(sys.argv) == 3:
        delete_run(sys.argv[2])
    elif cmd == "schema":
        db.apply_schema()
    else:
        raise SystemExit(__doc__)
