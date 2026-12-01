"""v4 smoke test over MCP:  python -m v4.smoke   (exit code 0 = pass)

It talks to the API Gateway's MCP endpoint with the official MCP Python client, the way Claude Desktop does.
It needs CONVO_MCP_URL (the wealth-advisor-v2 service's MCP endpoint) and CONVO_GATEWAY_KEY in .env.

1. The service lists two tools, POST_chat and POST_portfolio, with their required inputs.
2. POST_portfolio for a known client returns the portfolio priced live.
3. POST_portfolio for an unknown client returns found = false and the known client names.
4. POST_chat, portfolio question: the v3 chat turn looks the client up and the reply uses the total.
5. POST_chat, follow-up with "that" and prevExecutionId: the turn restores the history and answers from it.
"""
import asyncio
import json
import os
import re
import sys
import uuid

import httpx2
from mcp.client.session import ClientSession
from mcp.client.streamable_http import streamable_http_client

from common.orkes import _load_env, ui_url

EXPECTED_TOOLS = {"POST_chat": ["message"], "POST_portfolio": ["clientName"]}


def parse(result):
    """The tool result is the workflow output as JSON text."""
    if result.is_error or not result.content:
        return {}
    try:
        return json.loads(result.content[0].text)
    except (ValueError, AttributeError):
        return {}


async def run(url, key):
    results = []

    def check(name, ok, execution_id=None, note=""):
        link = ui_url("/execution/" + execution_id) if execution_id else ""
        results.append(bool(ok))
        print("%-4s %-44s %s %s" % ("ok" if ok else "FAIL", name, link, note), flush=True)

    headers = {"Authorization": "Bearer " + key}
    async with httpx2.AsyncClient(headers=headers, timeout=httpx2.Timeout(90)) as http, \
            streamable_http_client(url, http_client=http) as (read, write), \
            ClientSession(read, write) as mcp:
        await mcp.initialize()

        # 1. Tool list
        tools = {t.name: t.input_schema.get("required") for t in (await mcp.list_tools()).tools}
        check("lists POST_chat and POST_portfolio", tools == EXPECTED_TOOLS, note=str(tools))

        # 2. Known client
        p = parse(await mcp.call_tool("POST_portfolio", {"clientName": "Jane Doe"}))
        check("portfolio: known client, live prices",
              p.get("found") and p.get("live") and (p.get("totalValue") or 0) > 0,
              note="(total %s)" % p.get("totalValue"))

        # 3. Unknown client
        p = parse(await mcp.call_tool("POST_portfolio", {"clientName": "Nobody Atall"}))
        check("portfolio: unknown client lists known names",
              p.get("found") is False and "Jane Doe" in (p.get("knownClients") or []))

        # 4. Chat, portfolio question
        session = "v4-smoke-" + uuid.uuid4().hex[:8]
        first = parse(await mcp.call_tool("POST_chat", {
            "message": "What's in Jane Doe's portfolio? Give the total value.", "sessionId": session}))
        lookup = first.get("lookup") or {}
        total = str(int(lookup.get("totalValue") or 0))
        digits = re.sub(r"\D", "", first.get("reply") or "")
        check("chat: lookup runs, reply uses the total",
              (first.get("decision") or {}).get("action") == "lookup" and int(total) > 0 and total[:3] in digits,
              first.get("executionId"), "(total %s)" % total)

        # 5. Chat, follow-up on the same conversation
        second = parse(await mcp.call_tool("POST_chat", {
            "message": "How much of that is in bonds?", "sessionId": session,
            "prevExecutionId": first.get("executionId") or ""}))
        check("chat: follow-up restores the history",
              second.get("restored") is True and len(second.get("history") or []) == 4
              and "bond" in (second.get("reply") or "").lower(),
              second.get("executionId"))

    print("\n%d/%d checks passed" % (sum(results), len(results)))
    return 0 if all(results) else 1


def main():
    _load_env()
    url, key = os.environ.get("CONVO_MCP_URL"), os.environ.get("CONVO_GATEWAY_KEY")
    if not url or not key:
        print("Set CONVO_MCP_URL and CONVO_GATEWAY_KEY in .env")
        return 2
    return asyncio.run(run(url, key))


if __name__ == "__main__":
    sys.exit(main())
