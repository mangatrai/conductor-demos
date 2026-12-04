"""v2 smoke test through the Orkes API Gateway:  python -m v2.smoke   (exit code 0 = pass)

It calls the gateway the same way the page does (POST, Bearer key) and needs CONVO_GATEWAY_URL and
CONVO_GATEWAY_KEY in .env.

1. Memory: turn 2 remembers turn 1, through the gateway.
2. The turn ran convo_v1_chat_turn with our session id (read back with the SDK).
3. A wrong key is rejected.
4. CORS: a preflight from http://localhost:8720 (the page) is allowed.
5. CORS: a preflight from another origin is not (skipped when the gateway allows *).
6. A failed turn comes back without a reply, so the page shows an error and keeps its pointer.
7. The page server serves the page and its config.
"""
import os
import socket
import sys
import threading
import urllib.parse
import uuid

import requests

from common.orkes import clients, ui_url
from v2 import serve

PAGE_ORIGIN = "http://localhost:8720"
MEMORY = ("My client is 55 and wants to retire at 62.", "How many years does he have?")


def post(url, key, body):
    """One turn, as the page sends it. Returns (status, workflow output or {}, raw text)."""
    r = requests.post(url, json=body, headers={"Authorization": "Bearer " + key}, timeout=60)
    try:
        data = r.json()
    except ValueError:
        data = {}
    out = data.get("output", data) if isinstance(data, dict) else {}
    return r.status_code, out, r.text


def preflight(url, origin):
    r = requests.options(url, timeout=15, headers={
        "Origin": origin, "Access-Control-Request-Method": "POST",
        "Access-Control-Request-Headers": "authorization,content-type"})
    return r.headers.get("Access-Control-Allow-Origin")


def main():
    ui_url()  # loads .env
    url, key = os.environ.get("CONVO_GATEWAY_URL"), os.environ.get("CONVO_GATEWAY_KEY")
    if not url or not key:
        print("Set CONVO_GATEWAY_URL and CONVO_GATEWAY_KEY in .env")
        return 2
    host = urllib.parse.urlparse(url).hostname
    try:
        socket.getaddrinfo(host, 443)
    except socket.gaierror:
        print("The gateway host %s does not resolve (DNS). Nothing to test yet." % host)
        return 2

    wf = clients().get_workflow_client()
    results = []

    def check(name, ok, execution_id=None, note=""):
        link = ui_url("/execution/" + execution_id) if execution_id else ""
        results.append(bool(ok))
        print("%-4s %-45s %s %s" % ("ok" if ok else "FAIL", name, link, note), flush=True)

    # 1. Memory through the gateway
    session = "v2-smoke-" + uuid.uuid4().hex[:8]
    _, first, raw = post(url, key, {"sessionId": session, "prevExecutionId": "", "message": MEMORY[0]})
    _, second, raw2 = post(url, key, {"sessionId": session, "prevExecutionId": first.get("executionId", ""),
                                     "message": MEMORY[1]})
    reply = (second.get("reply") or "").lower()
    check("memory across turns", second.get("restored") is True and len(second.get("history", [])) == 4
          and ("7" in reply or "seven" in reply), second.get("executionId"),
          "" if second.get("reply") else raw2[:200])

    # 2. What actually ran
    run_id = second.get("executionId")
    run = wf.get_workflow(run_id, include_tasks=False) if run_id else None
    check("ran convo_v1_chat_turn for our session",
          run is not None and run.workflow_name == "convo_v1_chat_turn" and run.input.get("sessionId") == session,
          run_id, "(correlationId=%r, createdBy=%r)" % (run.correlation_id, run.created_by) if run else "")

    # 3. Wrong key
    status, _, _ = post(url, "not-a-real-key", {"sessionId": session, "prevExecutionId": "", "message": "Hi"})
    check("wrong key rejected", status in (401, 403), note="(HTTP %s)" % status)

    # 4 and 5. CORS
    check("CORS allows the page origin", preflight(url, PAGE_ORIGIN) in (PAGE_ORIGIN, "*"))
    # The gateway always answers with its one allowed origin; the browser blocks any page whose origin differs.
    other = preflight(url, "http://example.com")
    if other == "*":
        print("skip CORS rejects another origin (the gateway allows any origin: *)", flush=True)
    else:
        check("CORS rejects another origin", other != "http://example.com", note="(Allow-Origin=%r)" % other)

    # 6. A failed turn (an unknown model fails the LLM task)
    status, out, raw = post(url, key, {"sessionId": session, "prevExecutionId": "", "message": "Hi",
                                       "model": "no-such-model"})
    check("failed turn has no reply", not out.get("reply"), note="(HTTP %s: %s)" % (status, raw[:150]))

    # 7. The page server, on a free port
    srv = serve.server(0)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    base = "http://127.0.0.1:%d" % srv.server_address[1]
    page, conf = requests.get(base + "/", timeout=5).text, requests.get(base + "/config.js", timeout=5).text
    srv.shutdown()
    check("page server serves page and config", "app.js" in page and url in conf)

    print("\n%d/%d checks passed" % (sum(results), len(results)))
    return 0 if all(results) else 1


if __name__ == "__main__":
    sys.exit(main())
