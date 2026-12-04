"""v5d: the wealth advisor written with LangChain (create_agent), run by Orkes.

The migration story: this is an ordinary LangChain agent. conductor-python's AgentRuntime extracts the model
and tools from it, Orkes runs the agent loop and the model calls, and each tool runs as a worker task here.
The tools call the same Orkes workflows as v5a and v5b (v5/advisor.py).

Like v5b, each message is its own execution, with the transcript in the prompt (session.py, "per_message").
Two LangChain specifics:
  - model: ChatOpenAI with the Orkes model name ("Orkes-OpenAI/..."). Orkes calls the model through its own
    integration, so the api_key here is a placeholder that is never used.
  - no checkpointer: a LangGraph checkpointer makes the SDK run the whole agent in one local worker instead.
"""
from typing import Literal

from langchain.agents import create_agent
from langchain_core.tools import tool
from langchain_openai import ChatOpenAI

from v5 import advisor

NAME = "convo_v5d_advisor"


@tool
def get_portfolio(clientName: str) -> dict:
    """Look up one client's investment portfolio by full client name: holdings, live prices and total value.
    Use it for any question about a named client's portfolio."""
    return advisor.get_portfolio(clientName)


@tool
def request_action(clientName: str,
                   action: Literal["buy", "sell", "move_cash", "transfer_out", "send_statement"],
                   amount: float,
                   details: str) -> dict:
    """Request an action in a client's account: buy, sell, move_cash (between holdings), transfer_out (money
    leaving the account) or send_statement. amount is the US dollar value (0 for send_statement); details says
    what exactly, e.g. "move cash into BND". A workflow decides who must approve and waits for them.
    Returns status EXECUTED, REJECTED or PENDING_APPROVAL, with the approver and a requestId."""
    return advisor.request_action(clientName, action, amount, details)


@tool
def check_action(requestId: str) -> dict:
    """Current state of an earlier request_action, by its requestId."""
    return advisor.check_action(requestId)


llm = ChatOpenAI(model=advisor.MODEL, api_key="not-used-orkes-calls-the-model")

agent = create_agent(model=llm, tools=[get_portfolio, request_action, check_action],
                     system_prompt=advisor.PERSONA, name=NAME)


def sessions(rt, **kwargs):
    """Chat sessions for this flavor: one execution per message, transcript in the prompt."""
    from v5.session import ChatSessions, start_framework
    return ChatSessions("v5d", start=lambda prompt: start_framework(rt, agent, prompt), respond=None,
                        mode="per_message", **kwargs)
