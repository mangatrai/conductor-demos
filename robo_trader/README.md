# Robo Stock Exchange

AI traders run their own funds at real market prices for months. Each run gives several models the same cash and
the same goal, written in plain words, for example "Beat the S&P 500" or "Grow 15% in 6 months". From there the model
decides everything:

- how often it checks the market and when it trades
- what it buys and sells, and how much
- its own trading policy, which it writes and rewrites itself

A dashboard compares them side by side:
- how each fund does against the S&P 500 and NASDAQ
- how often each model checks and trades
- how it researches, using price history, price bars and news
- what it says about its own day after every close

Everything runs on **Orkes Conductor**, with no workers to keep running. Each fund is one long-running workflow that
sleeps between checks and survives restarts and deploys. Each check is an AI agent whose research tools are plain
HTTP calls to Yahoo Finance (prices, ticker news) and Tavily (news search). Prices come from Yahoo Finance, and the funds' books live in a Postgres database (Neon).

| Model | Orkes AI integration |
|---|---|
| Claude Opus 5.5 | `Orkes-Anthropic/claude-opus-5-5` |
| GPT-6.2 Sol | `Orkes-OpenAI/gpt-6.2-sol` |
| Kimi K3.1 Pro (open weights) | `aws_bedrock_openai/global.moonshotai.kimi-k3.1` |
| Amazon Ergo | `aws_bedrock_openai/global.amazon.ergo-1.0` |

The models are set in `robo/config.py` (`FUNDS`); add or remove entries to change the line-up. Kimi and Ergo run on
AWS Bedrock through an OpenAI-type Orkes AI integration (`aws_bedrock_openai`) whose base URL is
`https://bedrock-runtime.<region>.amazonaws.com/openai/v1`, with a Bedrock API key.

## How it works

```
robo_new_run            the same cash and goal for every model; starts one fund per model
  └─ robo_fund          one per model, runs until the run's end date
       loop:
         decide what's next ─ a check at the time the trader asked for
                            ─ or the end-of-day review, 5 minutes after each close
         WAIT until then
         robo_trading_session   one check (below)
         or robo_daily_review   the day's numbers, then the model's own review
```

**One check (`robo_trading_session`)**
1. Load the fund from Neon: cash, positions with the plan the model gave for each, the model's policy, its notes
   from the last 3 checks, its watchlist, the notes from its last 5 daily reviews, its last 12 trades, and its
   value at the last 10 market closes.
2. Build a market screen from Yahoo Finance: the major indexes and the VIX, each holding with its plan, the
   watchlist, the day's top gainers, losers and most active tickers, and trending tickers. Every holding, every
   watchlist ticker (up to 15) and SPY also get a technical readout, computed in the workflow from two Yahoo chart
   calls per ticker made in parallel (a dynamic fork): RSI(14) daily and 1-hour (Wilder), SMA 20/50/200, EMA 9/21,
   MACD (12,26,9), the session VWAP, ATR(14), Bollinger Bands (20,2), volume against the 30-day average and against
   the usual volume by that time of day, the nearest swing support and resistance, Fibonacci levels of the 3-month
   move, and RSI/MACD divergences. Daily indicators use completed daily closes.
3. Run the agent for this fund's model. It can research with four tools for up to 20 turns: `robo_price_history`,
   `robo_price_bars`, `robo_ticker_news` (Yahoo Finance headlines for one ticker or company) and `robo_market_news`
   (a Tavily news search for free-text questions such as "why are chip stocks falling today"). It answers with JSON: orders, when to check next and why, its view of the market,
   notes to itself, its policy, the share of the fund it wants invested, plan changes for holdings, and its
   watchlist (each ticker with why, the buy trigger, the planned size and horizon). Each order carries its plan:
   thesis, evidence (the data points behind it, with values and sources), alternatives considered, entry basis,
   horizon in trading days, target, stop, what would prove it wrong, confidence and the position's role; sells
   also say what triggered them.
4. Fill the orders at the live price. These rules apply:
   - whole shares only, no commissions
   - buying needs enough cash, and selling needs the shares
   - orders are filled only while the market is open
5. Write everything to Neon as one transaction: the trades (filled or rejected, with the model's reason and plan),
   positions with their current plan, cash, the check itself (including the watchlist and the readout values the
   model saw), and a value snapshot.

**What the model sees.** The Orkes AI Prompt `robo_trader_instructions` holds the rules and the layout of every
check. Edit it in the Orkes UI and the next check of every fund uses the new text, with no restart. The prompt is
deliberately neutral. It states the goal, the account rules and the tools, and nothing about how to trade.

**End-of-day review.** After every close the fund was live for, `robo_daily_review` does two things:
1. It computes the day's numbers from the database and the closing prices:
   - the closing value and the day's return
   - the S&P 500 and NASDAQ moves
   - every trade valued at the close, and holdings at the close
   
   These numbers are saved first. Dividends are paid into cash at this step: for every dividend whose ex-date
   falls in the last 14 days (from the run's first day), the shares held at the close before the ex-date times the
   amount per share. Each dividend is paid once. The trader isn't told; it only sees its cash. The dashboard shows
   the dividends received and also measures each fund against the S&P 500 with dividends reinvested (`^SP500TR`).
2. It asks the same model to review its day, using the AI Prompt `robo_trader_daily_review`. The review covers what
   it decided, how that worked out, its own judgment, where the fund stands against the goal (ahead, on track or
   behind), what it plans next, and a short note to itself for its next checks.

The review is for the fund's owner. Only its note to the trader is shown at later checks (the last 5), next to the
closing values.

**Durability.** Every Yahoo and Neon call retries. A failed check doesn't stop the fund: it retries 15 minutes later,
and the next check and the daily review both say that the check failed.
Market hours, NYSE holidays and early closes are built in (`robo/js/market.js`, holidays listed through 2027).

## Set it up

Prerequisites:
- Python 3.10+
- An Orkes Conductor cluster with the AI integrations above
- A [Tavily](https://tavily.com) API key for the news search tool
- An application key that can do the following:
  - register and run workflows
  - create AI prompts
  - use the models in `FUNDS`
  - read the secrets `robo_neon_url` and `TAVILY_API_KEY`
- A Postgres database on [Neon](https://neon.tech). Orkes reaches it through Neon's HTTPS SQL endpoint, so no
  database driver or worker is involved.

```bash
pip install -r robo_trader/requirements.txt
cp .env.example .env            # at the repository root
```

1. **`.env`** (repository root): `CONDUCTOR_SERVER_URL`, `CONDUCTOR_AUTH_KEY`, `CONDUCTOR_AUTH_SECRET`, and
   `ROBO_NEON_URL`, which is the Neon connection string (Neon console → Connect).
2. **Orkes secrets:** in the Orkes UI, under Secrets, create `robo_neon_url` with the same connection string and
   `TAVILY_API_KEY` with your Tavily key, and give the application read access to both.
3. **Tables and Orkes definitions** (from `robo_trader/`):
   ```bash
   python -m robo.admin schema     # creates the tables (safe to re-run)
   python -m robo.register         # workflows, the two AI prompts (only if missing) and one agent per fund
   ```
4. **Prompt models:** in the Orkes UI, under AI Prompts, associate both `robo_trader_instructions` and
   `robo_trader_daily_review` with every model in `FUNDS`: `Orkes-Anthropic:claude-opus-5-5`,
   `Orkes-OpenAI:gpt-6.2-sol`, `aws_bedrock_openai:global.moonshotai.kimi-k3.1` and
   `aws_bedrock_openai:global.amazon.ergo-1.0`.
5. **Check:** `python -m robo.check` confirms each step. It only reads, so it's safe to run at any time.

After step 3, the prompts belong to the Orkes UI. `register` never overwrites them, so edits made in the UI stay.
The files in `prompts/` are only the starting text.

## Run it

```bash
python -m robo.web              # the dashboard at http://127.0.0.1:8760
```

Click **New run** and enter the goal, the starting cash and the end date. You can also start a run from the command
line:

```bash
python -m robo.new_run --goal "Beat the S&P 500." --cash 100000 --ends 2027-06-04
```

Every fund checks the market for the first time at 09:45 ET on the next trading day, then whenever its model decides.
No check runs in the first 15 minutes after the 09:30 open, so each day's first check already sees the open, the gap
from the previous close and the opening range. The S&P 500 and NASDAQ are measured from their levels at the run's
first check, the moment the funds can first trade, not from the previous close.
The dashboard only reads and controls the run, so you can close it at any time and the funds keep trading. It reads
Neon only when something can have changed (a fund's check is due, the daily reviews, or a control action), so the
database can sleep between checks; live prices from Yahoo refresh every 30 seconds.

| On the dashboard | What it shows |
|---|---|
| Fund cards | Value, return, the gap to each index, the day's result, cash, positions, checks per day, trades, the next check. **Pause**, **Resume** and **Stop** act on the fund's workflow in Orkes. |
| Return since the start | Every fund against the S&P 500 and NASDAQ. Market hours only, so nights and weekends take no space. |
| Daily | One row per trading day: each model's numbers, goal status, its own review and its note for its next checks, with trades valued at the close. |
| Activity | Every check: the tools it used and what it looked up, how much it is invested and how much it wants to be, its view, each order with its thesis and plan (hold period, target, stop, confidence, the evidence behind it, what else it considered), plan changes, its watchlist, why it picked its next check time, and the indicators it saw. Links to each agent run in Orkes. |
| Holdings | Shares, average cost, live price, the day's change, weight, unrealized profit or loss, and each position's plan with a bar from its stop to its target. |
| Watchlist | The tickers each trader is watching: why, its buy trigger, planned size and hold period, with the live price, RSI and distance from the 50-day average. |
| How they trade | How much of each fund is invested over time, and a side-by-side comparison: checks per day, the gap between checks, buys and sells, tickers, confidence and planned hold on buys, stops and targets, research, tokens per check, and each model's policy. |

**Housekeeping**

```bash
python -m robo.admin runs                  # runs, their funds and activity
python -m robo.admin delete-run <run_id>   # stops the run's workflows, then deletes all of its data
```

**Archive.** `python -m robo.archive` copies the Orkes executions behind every check and daily review (the exact
model input and output, the market data, the booking) to `research/archive/`, before Orkes's execution retention
removes them. It only reads Orkes and the database, makes no LLM calls, and saves only what isn't saved yet, so it
is safe to run daily from a scheduler (cron or launchd).

**Try it before a long run.** Start the run with the real goal and end date, and watch it for a few days.
The models plan for the time they are given, so a run with a one-week end date behaves differently from a
six-month one. If everything looks right, keep it as the real run. If something needs changing, delete it with
`delete-run`, make the change, and start again.

## Known limits

- Yahoo Finance's public endpoints are unofficial. They need no key and work well at this volume, but they can
  change without notice.
- Orders fill at the last price Yahoo reports, with no spread or slippage. Only long positions in whole shares are
  possible: buying with cash and selling what the fund holds.
- Splits aren't applied to positions. Dividends are paid at the close of the ex-date (in real life they arrive on
  the pay date), and cash earns no interest.
- The NYSE holiday list in `robo/js/market.js` covers 2026 and 2027. Extend it for later runs.

## Project layout

```
robo_trader/
├── db/schema.sql                    tables: runs, funds, positions, sessions, trades, snapshots, daily_reviews
├── prompts/                         starting text of the two Orkes AI Prompts
├── robo/
│   ├── config.py                    models, names, settings (reads the repository-root .env)
│   ├── workflows.py, tasks.py       the four workflow definitions and their task builders
│   ├── agents.py                    the agents: prompt, tools (HTTP calls to Yahoo), answer format
│   ├── js/                          the INLINE scripts: market clock, screen, prompt data, orders, reviews
│   ├── register.py                  registers everything in Orkes
│   ├── new_run.py, admin.py, check.py
│   ├── archive.py                   copies check and review executions from Orkes to local files
│   ├── db.py, orkes.py              Neon (HTTPS) and Orkes (REST) helpers
│   └── web/                         the dashboard (FastAPI + one page)
└── requirements.txt
```
