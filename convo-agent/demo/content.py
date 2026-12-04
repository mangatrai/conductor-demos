"""What the demo site says: the five levels, their challenges, and friendly names for workflow steps."""

LEVELS = [
    {"id": "v1", "level": 1, "title": "Remembers the conversation", "page": "/v1",
     "pitch": "A chat whose memory lives in Orkes, not in a database. Each message is one workflow run that reads "
              "the previous one.",
     "features": ["Workflow", "Get Workflow", "Switch", "LLM Chat Complete", "AI prompt"],
     "challenges": ["v1.memory", "v1.provider"]},
    {"id": "v2", "level": 2, "title": "Lives on a web page", "page": "/v2/",
     "pitch": "The same chat in a web page. The browser calls the Orkes API Gateway directly: no backend code.",
     "features": ["API Gateway"],
     "challenges": ["v2.web"]},
    {"id": "v3", "level": 3, "title": "Does real work", "page": "/v3",
     "pitch": "Looks up a client's portfolio with live market prices. A classifier decides when, and the workflow "
              "shows every step.",
     "features": ["HTTP task", "Sub Workflow", "Classifier routing", "Secrets", "Environment variables"],
     "challenges": ["v3.lookup", "v3.unknown"]},
    {"id": "v4", "level": 4, "title": "A tool for any AI", "page": "/v4",
     "pitch": "The same workflows as MCP tools, so Claude Desktop or any AI client can use the firm's business "
              "logic.",
     "features": ["MCP Gateway", "Input schemas"],
     "challenges": ["v4.tool"]},
    {"id": "v5", "level": 5, "title": "An agent that acts, with approvals", "page": "/v5/",
     "pitch": "An AI agent in three frameworks that can take action. People approve what needs approval; the "
              "rules decide who.",
     "features": ["Agents", "OpenAI Agents SDK", "LangChain", "Human Task", "Decision rules"],
     "challenges": ["v5.approve", "v5.decline", "v5.frameworks"]},
]

CHALLENGES = {
    "v1.memory": {"title": "Make it remember",
                  "how": "Tell it something (\"My client is 55 and retires at 62\"), then ask about it "
                         "(\"How many years left?\").",
                  "proof": "A turn that read the previous turn's execution."},
    "v1.provider": {"title": "Swap the AI vendor",
                    "how": "Switch the model to Anthropic and keep chatting. Same workflow, one input changes.",
                    "proof": "A completed turn that used the Anthropic integration."},
    "v2.web": {"title": "Chat from a web page",
               "how": "Open the web page and send a message. It goes through the Orkes API Gateway.",
               "proof": "A completed turn that came in through the API Gateway."},
    "v3.lookup": {"title": "Get real numbers",
                  "how": "Ask \"What's in Jane Doe's portfolio?\"",
                  "proof": "A turn that ran the portfolio lookup with a result."},
    "v3.unknown": {"title": "Ask about a stranger",
                   "how": "Ask about someone who isn't a client, e.g. \"What's in Zelda Quimby's portfolio?\"",
                   "proof": "A turn the classifier routed to \"not a client\"."},
    "v4.tool": {"title": "Call a workflow as an AI tool",
                "how": "On the tools page, call POST_portfolio or POST_chat over MCP.",
                "proof": "A successful tool call through the MCP Gateway."},
    "v5.approve": {"title": "Get a request approved",
                   "how": "Ask to move $50,000 of Jane Doe's cash into bonds, then approve it as Jane Doe.",
                   "proof": "An action that needed approval and was carried out."},
    "v5.decline": {"title": "Say no",
                   "how": "Ask to buy $5,000 of QQQ for Raj Patel, then decline it as an advisor.",
                   "proof": "An action an approver declined."},
    "v5.frameworks": {"title": "Same agent, another framework",
                      "how": "Switch the framework at the top of the page and chat there too.",
                      "proof": "Conversations in two or more frameworks."},
}

STEP_LABELS = {
    "config_ref": "Read settings",
    "has_prev_ref": "Is there a previous turn?",
    "load_prev_ref": "Load the previous turn (memory)",
    "build_ref": "Rebuild the conversation",
    "roster_ref": "Fetch the client list",
    "question_ref": "Prepare the classifier question",
    "decide_ref": "Classify the message",
    "route_ref": "Decide what to do",
    "need_lookup_ref": "Is a lookup needed?",
    "lookup_ref": "Look up the portfolio (live prices)",
    "context_ref": "Add what was found",
    "chat_ref": "Write the answer (LLM)",
    "save_ref": "Save the conversation",
}
