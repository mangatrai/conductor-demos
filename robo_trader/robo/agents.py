"""The AI traders: one agent per model, identical prompt and tools.

The system prompt is the Orkes AI Prompt `robo_trader_instructions` (rules plus the
layout of each check, filled from the check's data). Edit it in the Orkes UI and the
next check of every fund uses it; no redeploy, no restart.

Tools are plain HTTP calls that Orkes makes to Yahoo Finance (prices, ticker news) and Tavily
(free-text news search, key from the Orkes secret TAVILY_API_KEY), so no worker process is
needed: the agents run entirely on Orkes.
"""
from typing import List, Literal, Optional

from pydantic import BaseModel, Field

from . import config


class Order(BaseModel):
    side: Literal["buy", "sell"]
    symbol: str
    quantity: int
    reason: str


class Decision(BaseModel):
    orders: List[Order] = Field(default_factory=list)
    next_check_minutes: int
    market_view: str
    notes: str
    policy: Optional[str] = None


def _tools():
    from conductor.ai.agents.tool import ToolDef

    def http(name, description, path, params, schema):
        return ToolDef(name=name, description=description, tool_type="http", input_schema=schema,
                       config={"url": config.YAHOO, "method": "GET", "pathTemplate": path,
                               "queryParams": params, "headers": config.YAHOO_HEADERS,
                               "accept": ["application/json"], "contentType": "application/json"})

    return [
        http("robo_price_history",
             "Closing prices for up to 10 comma-separated tickers. "
             "range: 1d, 5d, 1mo, 3mo, 6mo, 1y, 2y, 5y. interval: 5m, 15m, 1h (for 1d/5d), 1d, 1wk.",
             "/v8/finance/spark", ["symbols", "range", "interval"],
             {"type": "object", "properties": {
                 "symbols": {"type": "string"}, "range": {"type": "string"},
                 "interval": {"type": "string"}}, "required": ["symbols", "range", "interval"]}),
        http("robo_price_bars",
             "Open/high/low/close/volume bars for one ticker, with its day range, 52-week range and volume. "
             "range: 1d, 5d, 1mo, 3mo, 6mo, 1y. interval: 1m, 5m, 15m, 1h (intraday ranges), 1d, 1wk.",
             "/v8/finance/chart/{symbol}", ["range", "interval"],
             {"type": "object", "properties": {
                 "symbol": {"type": "string"}, "range": {"type": "string"},
                 "interval": {"type": "string"}}, "required": ["symbol", "range", "interval"]}),
        http("robo_ticker_news",
             "Yahoo Finance news headlines for ONE ticker symbol or company name, e.g. q=\"NVDA\" or q=\"Nvidia\". "
             "It matches tickers and names only, not sentences: a query like \"why is the market down\" "
             "returns nothing (use robo_market_news for that). newsCount: number of articles.",
             "/v1/finance/search?quotesCount=3&listsCount=0&enableFuzzyQuery=false&enableNavLinks=false"
             "&enableResearchReports=false&enableCulturalAssets=false&enableCb=false",
             ["q", "newsCount"],
             {"type": "object", "properties": {
                 "q": {"type": "string"}, "newsCount": {"type": "integer"}}, "required": ["q"]}),
        ToolDef(name="robo_market_news", tool_type="http",
                description=(
                    "Web news search (Tavily) for a free-text question about the market, a sector, the economy "
                    "or an event, e.g. \"why are semiconductor stocks falling today\". Returns up to 5 recent "
                    "articles with a short excerpt each. Use it for questions a ticker lookup can't answer; "
                    "for news on one company use robo_ticker_news. topic is always \"news\"; time_range is "
                    "\"day\" (last 24 hours) or \"week\"."),
                input_schema={"type": "object", "properties": {
                    "query": {"type": "string", "description": "The question, in plain words."},
                    "topic": {"type": "string", "enum": ["news"]},
                    "time_range": {"type": "string", "enum": ["day", "week"]}},
                    "required": ["query", "topic", "time_range"]},
                config={"url": config.TAVILY_SEARCH, "method": "POST",
                        "headers": {"Authorization": "Bearer #{%s}" % config.TAVILY_SECRET},
                        "accept": ["application/json"], "contentType": "application/json"}),
    ]


def build(fund: dict):
    from conductor.ai.agents import Agent
    from conductor.ai.agents.agent import PromptTemplate
    variables = {k: "${workflow.input.%s}" % k for k in config.PROMPT_VARIABLES}
    return Agent(name=fund["agent"], model=fund["model"],
                 instructions=PromptTemplate(config.PROMPT_NAME, variables=variables),
                 tools=_tools(), output_type=Decision, max_turns=config.AGENT_MAX_TURNS,
                 timeout_seconds=900)


def all_agents() -> list:
    return [build(f) for f in config.FUNDS]
