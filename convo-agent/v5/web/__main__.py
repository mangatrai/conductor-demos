"""python -m v5.web [--port 8750] [--host 127.0.0.1] [--flavor v5a]   (--flavor: which one the page opens on)"""
import argparse
import os

import uvicorn

from v5.flavors import FLAVORS, LABELS


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=int(os.environ.get("PORT", 8750)))
    ap.add_argument("--host", default=os.environ.get("HOST", "127.0.0.1"))
    ap.add_argument("--flavor", default=os.environ.get("CONVO_V5_FLAVOR", "v5a"), choices=sorted(FLAVORS))
    args = ap.parse_args()
    os.environ["CONVO_V5_FLAVOR"] = args.flavor
    print(f"v5 chat ({', '.join(LABELS[f] for f in FLAVORS)}): http://{args.host}:{args.port}/")
    uvicorn.run("v5.web.server:app", host=args.host, port=args.port, log_level="warning")


if __name__ == "__main__":  # required: the agent's tool workers run in spawned subprocesses
    main()
