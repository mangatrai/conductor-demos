"""Start the control room: the web app, which starts the six consoles.

    python run.py [--port 8020]      (start.sh does setup first, then runs this)
"""

import argparse
import os
import sys
from pathlib import Path

import uvicorn

ROOT = Path(__file__).resolve().parent


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=int(os.environ.get("PORT", 8020)))
    ap.add_argument("--host", default=os.environ.get("HOST", "127.0.0.1"))
    args = ap.parse_args()
    os.chdir(ROOT)
    sys.path.insert(0, str(ROOT))
    print(f"\n  Maestro Launch Control   http://localhost:{args.port}/\n", flush=True)
    uvicorn.run("app.main:app", host=args.host, port=args.port, log_level="warning", timeout_graceful_shutdown=2)


if __name__ == "__main__":
    main()
