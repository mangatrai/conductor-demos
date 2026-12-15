"""Settings for the Robo Trader demo. Values come from the repo-root .env."""
import os
import pathlib
from urllib.parse import urlparse

REPO = pathlib.Path(__file__).resolve().parents[2]


def load_env() -> None:
    path = REPO / ".env"
    if not path.exists():
        return
    for line in path.read_text().splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            key, value = line.split("=", 1)
            os.environ.setdefault(key.strip(), value.strip())


load_env()

# Neon Postgres, reached over HTTPS (Neon's SQL endpoint is https://<host>/sql).
# Orkes sends the connection string from the secret below; the dashboard reads ROBO_NEON_URL.
NEON_URL = os.environ.get("ROBO_NEON_URL", "")
NEON_SQL_URL = os.environ.get("ROBO_NEON_SQL_URL", "") or (
    "https://%s/sql" % urlparse(NEON_URL).hostname if NEON_URL else "")
NEON_SECRET = "robo_neon_url"

YAHOO = "https://query1.finance.yahoo.com"
YAHOO_HEADERS = {"User-Agent": "Mozilla/5.0"}

# Free-text news search for the agents (robo_market_news). The API key is the Orkes secret below.
TAVILY_SEARCH = "https://api.tavily.com/search"
TAVILY_SECRET = "TAVILY_API_KEY"

# Workflow names
WF_NEW_RUN = "robo_new_run"
WF_FUND = "robo_fund"
WF_SESSION = "robo_trading_session"
WF_REVIEW = "robo_daily_review"

# The funds every new run starts with: same cash, same goal, different model.
FUNDS = [
    {"key": "claude", "label": "Claude Opus 5.5",
     "model": "Orkes-Anthropic/claude-opus-5-5", "agent": "robo_trader_claude"},
    {"key": "openai", "label": "GPT-6.2 Sol",
     "model": "Orkes-OpenAI/gpt-6.2-sol", "agent": "robo_trader_openai"},
    # Open-weight models on AWS Bedrock, through an OpenAI-type Orkes integration
    # (base URL https://bedrock-runtime.<region>.amazonaws.com/openai/v1, Bedrock API key).
    {"key": "kimi", "label": "Kimi K3.1 Pro",
     "model": "aws_bedrock_openai/global.moonshotai.kimi-k3.1", "agent": "robo_trader_kimi"},
    {"key": "ergo", "label": "Amazon Ergo",
     "model": "aws_bedrock_openai/global.amazon.ergo-1.0", "agent": "robo_trader_ergo"},
]

# Central prompt (Orkes AI Prompt): the rules plus the layout of each check.
# Edit it in the Orkes UI; the next check of every fund uses the new text.
PROMPT_NAME = "robo_trader_instructions"
PROMPT_VARIABLES = ("clock", "fund", "history", "reviews", "policy", "notes", "trades", "screen")

# End-of-day review (one LLM call per fund after each close), for the owner and the dashboard.
# Only its note_to_trader is shown to the trader, at later checks (the last REVIEW_NOTES of them).
REVIEW_PROMPT_NAME = "robo_trader_daily_review"
REVIEW_VARIABLES = ("day", "fund", "today", "checks", "trades", "holdings")
HISTORY_DAYS = 10         # recent closes shown to the trader at each check
REVIEW_NOTES = 5          # recent review notes (note_to_trader) shown to the trader at each check
WATCHLIST_MAX = 15        # tickers on a trader's watchlist that get a technical readout
DIVIDEND_LOOKBACK_DAYS = 14   # the daily review pays dividends with an ex-date this far back (catches missed reviews)

MIN_CHECK_MINUTES = 5      # shortest gap between two checks
AGENT_MAX_TURNS = 20       # LLM turns per check (each tool round is one turn)
