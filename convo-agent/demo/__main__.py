"""python -m demo [--port 8700] [--host 127.0.0.1]   (from convo-agent/)"""
import argparse
import os

import uvicorn


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=int(os.environ.get("PORT", 8700)))
    ap.add_argument("--host", default=os.environ.get("HOST", "127.0.0.1"))
    args = ap.parse_args()
    print(f"convo-agent demo: http://{args.host}:{args.port}/")
    uvicorn.run("demo.server:app", host=args.host, port=args.port, log_level="warning")


if __name__ == "__main__":  # required: v5's tool workers run in spawned subprocesses
    main()
