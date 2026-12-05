"""python -m robo.web [--port 8760] [--host 127.0.0.1]   (from robo_trader/)"""
import argparse
import os

import uvicorn


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=int(os.environ.get("PORT", 8760)))
    ap.add_argument("--host", default="127.0.0.1")
    args = ap.parse_args()
    print(f"Robo Stock Exchange: http://{args.host}:{args.port}/")
    uvicorn.run("robo.web.server:app", host=args.host, port=args.port, log_level="warning")


if __name__ == "__main__":
    main()
