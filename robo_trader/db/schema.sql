-- Robo Trader schema (Postgres / Neon). Safe to re-run.

-- One competition: the same cash and goal given to every model.
CREATE TABLE IF NOT EXISTS runs (
    id              text PRIMARY KEY,
    goal            text NOT NULL,
    starting_cash   numeric(14,2) NOT NULL,
    starts_at       timestamptz NOT NULL,
    ends_at         timestamptz NOT NULL,
    benchmark_start jsonb,                      -- index levels at the start, e.g. {"^GSPC": 6800.1}
    created_at      timestamptz NOT NULL DEFAULT now()
);

-- One fund per model in a run.
CREATE TABLE IF NOT EXISTS funds (
    id            text PRIMARY KEY,
    run_id        text NOT NULL REFERENCES runs(id),
    label         text NOT NULL,                -- e.g. "Claude Opus 5.5"
    model         text NOT NULL,                -- Orkes integration/model
    cash          numeric(14,2) NOT NULL,
    policy        text,                         -- the trading policy the model wrote for itself
    status        text NOT NULL DEFAULT 'active', -- active | paused | stopped | finished
    workflow_id   text,                         -- Orkes execution running this fund
    next_check_at timestamptz,
    created_at    timestamptz NOT NULL DEFAULT now()
);

-- Current holdings.
CREATE TABLE IF NOT EXISTS positions (
    fund_id    text NOT NULL REFERENCES funds(id),
    symbol     text NOT NULL,
    quantity   numeric(18,6) NOT NULL,
    avg_cost   numeric(14,4) NOT NULL,
    opened_at  timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (fund_id, symbol)
);

-- Each time the agent looks at the market and decides.
CREATE TABLE IF NOT EXISTS sessions (
    id                 bigserial PRIMARY KEY,
    fund_id            text NOT NULL REFERENCES funds(id),
    started_at         timestamptz NOT NULL DEFAULT now(),
    finished_at        timestamptz,
    agent_execution_id text,
    market_view        text,
    notes              text,
    next_check_minutes integer,
    llm_calls          integer,
    tool_calls         integer,
    prompt_tokens      integer,
    completion_tokens  integer,
    decision           jsonb                    -- the full structured answer
);

-- Every order the agent placed, filled or rejected.
CREATE TABLE IF NOT EXISTS trades (
    id            bigserial PRIMARY KEY,
    fund_id       text NOT NULL REFERENCES funds(id),
    session_id    bigint REFERENCES sessions(id),
    side          text NOT NULL CHECK (side IN ('buy', 'sell')),
    symbol        text NOT NULL,
    quantity      numeric(18,6) NOT NULL,
    price         numeric(14,4),
    amount        numeric(14,2),
    status        text NOT NULL,                -- filled | rejected
    reject_reason text,
    reason        text,                         -- the model's reason
    realized_pnl  numeric(14,2),                -- on sells
    executed_at   timestamptz NOT NULL DEFAULT now()
);

-- Fund value over time, with the indexes at the same moment.
CREATE TABLE IF NOT EXISTS snapshots (
    id             bigserial PRIMARY KEY,
    fund_id        text NOT NULL REFERENCES funds(id),
    taken_at       timestamptz NOT NULL DEFAULT now(),
    cash           numeric(14,2) NOT NULL,
    holdings_value numeric(14,2) NOT NULL,
    total_value    numeric(14,2) NOT NULL,
    spx            numeric(12,2),
    ndx            numeric(12,2)
);

CREATE INDEX IF NOT EXISTS funds_run_idx       ON funds (run_id);
CREATE INDEX IF NOT EXISTS sessions_fund_idx   ON sessions (fund_id, started_at);
CREATE INDEX IF NOT EXISTS trades_fund_idx     ON trades (fund_id, executed_at);
CREATE INDEX IF NOT EXISTS snapshots_fund_idx  ON snapshots (fund_id, taken_at);

-- One row per fund per trading day, written after the close: the numbers first
-- (computed from the database and closing prices), then the model's own review.
CREATE TABLE IF NOT EXISTS daily_reviews (
    fund_id         text NOT NULL REFERENCES funds(id),
    trading_day     date NOT NULL,
    open_value      numeric(14,2),              -- previous close (or starting cash on day one)
    close_value     numeric(14,2) NOT NULL,
    cash            numeric(14,2) NOT NULL,
    holdings_value  numeric(14,2) NOT NULL,
    day_return      numeric(10,4),              -- percent
    total_return    numeric(10,4),              -- percent since the start
    spx             numeric(12,2),
    ndx             numeric(12,2),
    spx_day         numeric(10,4),
    ndx_day         numeric(10,4),
    spx_total       numeric(10,4),
    ndx_total       numeric(10,4),
    checks          integer NOT NULL DEFAULT 0,
    trades_filled   integer NOT NULL DEFAULT 0,
    trades_rejected integer NOT NULL DEFAULT 0,
    facts           jsonb,                      -- trades with outcomes, holdings at the close
    summary         text,                       -- the model's review (below)
    outcomes        text,
    self_assessment text,
    goal_status     text,                       -- ahead | on track | behind
    goal_assessment text,
    next_steps      text,
    review          jsonb,
    review_error    text,
    prompt_tokens   integer,
    completion_tokens integer,
    execution_id    text,
    created_at      timestamptz NOT NULL DEFAULT now(),
    reviewed_at     timestamptz,
    PRIMARY KEY (fund_id, trading_day)
);

-- Tools each check used ([{tool, detail}]), filled in from the agent execution by the dashboard.
ALTER TABLE sessions ADD COLUMN IF NOT EXISTS tools jsonb;
CREATE INDEX IF NOT EXISTS daily_reviews_day_idx ON daily_reviews (trading_day);

-- Why the models trade (2026-12-09): each order's plan, each holding's current plan, the watchlist,
-- the invested share the trader wants, the technical readout it saw, failed checks, and the review's
-- note to the trader (shown at later checks).
ALTER TABLE trades        ADD COLUMN IF NOT EXISTS plan jsonb;                 -- thesis, evidence[], alternatives[], horizon_days, target, stop, ...
ALTER TABLE positions     ADD COLUMN IF NOT EXISTS plan jsonb;                 -- the current plan (latest buy, plus holding_updates)
ALTER TABLE sessions      ADD COLUMN IF NOT EXISTS watchlist jsonb;            -- [{symbol, why, buy_trigger, planned_size, horizon_days}] (NULL = none given)
ALTER TABLE sessions      ADD COLUMN IF NOT EXISTS target_invested_pct numeric(6,2);
ALTER TABLE sessions      ADD COLUMN IF NOT EXISTS invested_pct numeric(6,2);  -- actual, after the check's trades
ALTER TABLE sessions      ADD COLUMN IF NOT EXISTS next_check_reason text;
ALTER TABLE sessions      ADD COLUMN IF NOT EXISTS readout jsonb;              -- indicator values per ticker, as shown to the model
ALTER TABLE sessions      ADD COLUMN IF NOT EXISTS error text;                 -- set when the model gave no usable answer
ALTER TABLE daily_reviews ADD COLUMN IF NOT EXISTS note_to_trader text;

-- Dividends (2026-12-15): paid into cash after the close, for shares held at the close before the ex-date.
-- Owner-only: the trader is not told (it only sees its cash). Also the S&P 500 total-return index (^SP500TR),
-- the fair benchmark once dividends are paid; recorded by the daily review, shown on the dashboard only.
CREATE TABLE IF NOT EXISTS dividends (
    fund_id     text NOT NULL REFERENCES funds(id),
    symbol      text NOT NULL,
    ex_date     date NOT NULL,
    shares      numeric(18,6) NOT NULL,          -- held at the close before the ex-date
    per_share   numeric(14,6) NOT NULL,
    amount      numeric(14,2) NOT NULL,
    trading_day date NOT NULL,                   -- the daily review that paid it
    credited_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (fund_id, symbol, ex_date)
);
ALTER TABLE daily_reviews ADD COLUMN IF NOT EXISTS dividends numeric(14,2);   -- paid at this review
ALTER TABLE daily_reviews ADD COLUMN IF NOT EXISTS spxtr numeric(12,2);
ALTER TABLE daily_reviews ADD COLUMN IF NOT EXISTS spxtr_day numeric(10,4);
ALTER TABLE daily_reviews ADD COLUMN IF NOT EXISTS spxtr_total numeric(10,4);
ALTER TABLE snapshots     ADD COLUMN IF NOT EXISTS spxtr numeric(12,2);
