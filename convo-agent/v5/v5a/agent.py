"""v5a: the wealth advisor as a Conductor agent (conductor.ai.agents, the native SDK).

One chat = one long-running execution of this agent. The agent answers by calling convo_v5_reply, a human
tool: the reply waits in a HUMAN task until the user's next message arrives (session.py sends it).

Tools:
  get_portfolio   worker tool -> workflow convo_v3_get_portfolio
  request_action  worker tool -> workflow convo_v5_action (decision rule, then an approver, then the action)
  check_action    worker tool -> reads a convo_v5_action execution
  convo_v5_reply  human tool  -> the chat's answer, and the wait for the next message
"""
from conductor.ai.agents import Agent, human_tool, tool

from v5 import advisor

NAME = "convo_v5a_advisor"


@tool(timeout_seconds=120)
def get_portfolio(clientName: str) -> dict:
    """Look up one client's investment portfolio by full client name: holdings, live prices and total value.
    Use it for any question about a named client's portfolio."""
    return advisor.get_portfolio(clientName)


@tool(timeout_seconds=advisor.APPROVAL_WAIT + 120)
def request_action(clientName: str, action: str, amount: float, details: str) -> dict:
    """Request an action in a client's account: buy, sell, move_cash (between holdings), transfer_out (money
    leaving the account) or send_statement. amount is the US dollar value (0 for send_statement); details says
    what exactly, e.g. "move cash into BND". A workflow decides who must approve and waits for them.
    Returns status EXECUTED, REJECTED or PENDING_APPROVAL, with the approver and a requestId."""
    return advisor.request_action(clientName, action, amount, details)


# The SDK builds the input schema from type hints and has no enum support, so pin the allowed actions here:
# the model must pick one of them. Anything else that reaches the workflow hits the rule's catch-all row.
request_action._tool_def.input_schema["properties"]["action"]["enum"] = advisor.ACTIONS


@tool(timeout_seconds=60)
def check_action(requestId: str) -> dict:
    """Current state of an earlier request_action, by its requestId."""
    return advisor.check_action(requestId)


reply = human_tool(
    name="convo_v5_reply",
    description="Send your answer to the user and wait for their next message, which is returned to you.",
    input_schema={
        "type": "object",
        "properties": {"reply": {"type": "string", "description": "Your full answer to the user."}},
        "required": ["reply"],
    },
)

agent = Agent(
    name=NAME,
    model=advisor.MODEL,
    instructions=advisor.PERSONA + advisor.CHAT_RULE,
    tools=[get_portfolio, request_action, check_action, reply],
    max_turns=60,  # a chat that reaches it ends; session.py then continues it in a new execution
    stateful=True,  # each chat gets its own worker domain, so concurrent chats don't take each other's tool tasks
)


def sessions(rt, **kwargs):
    """Chat sessions for this flavor (see v5/session.py). rt is a started AgentRuntime."""
    from v5.session import ChatSessions
    return ChatSessions("v5a", start=lambda prompt: rt.start(agent, prompt).execution_id,
                        respond=lambda eid, message: rt.respond(eid, {"response": message}), **kwargs)
