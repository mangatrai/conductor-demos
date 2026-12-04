"""v5b: the wealth advisor written with the OpenAI Agents SDK, run by Orkes.

A plain openai-agents Agent with @function_tool tools. conductor-python's AgentRuntime sends it to Orkes, which
compiles it into the same kind of agent workflow as v5a: Orkes calls the model, and each tool runs as a worker
task here. The tools call the same Orkes workflows as v5a (v5/advisor.py).

Difference from v5a: an OpenAI agent can't use a human tool, so a chat can't wait inside one execution.
Each message is its own execution, and its prompt carries the transcript (session.py, mode "per_message").

Uses openai-agents==0.22.2, the version pinned in requirements.txt for conductor-python 2.0.0.
"""
from typing import Literal

from agents import Agent, function_tool

from v5 import advisor

NAME = "convo_v5b_advisor"


@function_tool
def get_portfolio(clientName: str) -> dict:
    """Look up one client's investment portfolio by full client name: holdings, live prices and total value.
    Use it for any question about a named client's portfolio.

    Args:
        clientName: The client's full name, e.g. Jane Doe.
    """
    return advisor.get_portfolio(clientName)


@function_tool
def request_action(clientName: str,
                   action: Literal["buy", "sell", "move_cash", "transfer_out", "send_statement"],
                   amount: float,
                   details: str) -> dict:
    """Request an action in a client's account. A workflow decides who must approve and waits for them.
    Returns status EXECUTED, REJECTED or PENDING_APPROVAL, with the approver and a requestId.

    Args:
        clientName: The client's full name.
        action: buy, sell, move_cash (between holdings), transfer_out (money leaving the account) or send_statement.
        amount: The US dollar value; 0 for send_statement.
        details: What exactly, e.g. "move cash into BND".
    """
    return advisor.request_action(clientName, action, amount, details)


@function_tool
def check_action(requestId: str) -> dict:
    """Current state of an earlier request_action, by its requestId.

    Args:
        requestId: The requestId that request_action returned.
    """
    return advisor.check_action(requestId)


agent = Agent(name=NAME, model=advisor.MODEL, instructions=advisor.PERSONA,
              tools=[get_portfolio, request_action, check_action])


def sessions(rt, **kwargs):
    """Chat sessions for this flavor: one execution per message, transcript in the prompt."""
    from v5.session import ChatSessions, start_framework
    return ChatSessions("v5b", start=lambda prompt: start_framework(rt, agent, prompt), respond=None,
                        mode="per_message", **kwargs)
