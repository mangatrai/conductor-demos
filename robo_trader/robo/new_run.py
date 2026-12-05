"""Start a new run: every model gets the same cash and goal.

    python -m robo.new_run --goal "Beat the S&P 500." --cash 100000 --ends 2027-06-07
    python -m robo.new_run --test 60 --ends 2026-12-05T00:00:00Z --allow-closed   # quick test loop
"""
import argparse
import json

from . import config, orkes


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--goal", default="Beat the S&P 500.")
    ap.add_argument("--cash", type=float, default=100000)
    ap.add_argument("--ends", default="", help="end date/time (ISO); default 6 months")
    ap.add_argument("--test", type=int, default=0, help="seconds between checks, ignoring market hours")
    ap.add_argument("--allow-closed", action="store_true", help="fill orders while the market is closed")
    a = ap.parse_args()
    eid = orkes.start(config.WF_NEW_RUN, {"goal": a.goal, "starting_cash": a.cash, "ends_at": a.ends,
                                          "test_wait_seconds": a.test, "allow_closed": a.allow_closed})
    ex = orkes.wait(eid, 120)
    print(ex["status"], ex.get("reasonForIncompletion") or "")
    print(json.dumps(ex.get("output"), indent=1))
    print(f"execution: {orkes.URL.removesuffix('/api')}/execution/{eid}")


if __name__ == "__main__":
    main()
