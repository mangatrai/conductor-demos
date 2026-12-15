"""The three Robo Trader workflows.

robo_new_run          creates a run (same cash + goal for every model) and starts one fund per model
robo_fund             one per model; loops for months: wait -> trading session, or the end-of-day review
robo_trading_session  one check: load the fund, build the market screen, ask the agent, book the trades
robo_daily_review     after each close: the day's numbers, then the model's own review of its day
"""
from . import config
from .tasks import http_get, inline, iso, q, screener, sql

Y = config.YAHOO
OWNER = "demo@example.com"


def _wf(name: str, description: str, tasks: list, **extra) -> dict:
    return {"name": name, "version": 1, "schemaVersion": 2, "ownerEmail": OWNER,
            "description": description, "tasks": tasks, "timeoutSeconds": 0,
            "restartable": True, **extra}


def trading_session() -> dict:
    fid = "${workflow.input.fund_id}"
    load = sql("load", [
        q(f"""SELECT f.id, f.label, f.model, f.cash, f.policy, r.goal, r.starting_cash,
              {iso('r.starts_at')}, {iso('r.ends_at')}, r.benchmark_start
              FROM funds f JOIN runs r ON r.id = f.run_id WHERE f.id = $1""", fid),
        q(f"""SELECT symbol, quantity, avg_cost, plan, {iso('opened_at')} FROM positions
              WHERE fund_id = $1 ORDER BY symbol""", fid),
        q(f"""SELECT {iso('started_at')}, notes, next_check_minutes, COALESCE(error, decision->>'error') AS error
              FROM sessions WHERE fund_id = $1 AND finished_at IS NOT NULL ORDER BY id DESC LIMIT 3""", fid),
        q(f"""SELECT {iso('executed_at')}, side, symbol, quantity, price, status, reject_reason, realized_pnl
              FROM trades WHERE fund_id = $1 ORDER BY id DESC LIMIT 12""", fid),
        q("INSERT INTO sessions (fund_id) VALUES ($1) RETURNING id", fid),
        q(f"""SELECT trading_day::text AS trading_day, close_value, day_return, spx_day, ndx_day
              FROM daily_reviews WHERE fund_id = $1 ORDER BY trading_day DESC LIMIT {config.HISTORY_DAYS}""", fid),
        # 6: the watchlist from the last check that gave one; 7: notes from the daily reviews
        q("""SELECT watchlist FROM sessions WHERE fund_id = $1 AND finished_at IS NOT NULL AND watchlist IS NOT NULL
             ORDER BY id DESC LIMIT 1""", fid),
        q(f"""SELECT trading_day::text AS trading_day, note_to_trader FROM daily_reviews
              WHERE fund_id = $1 AND note_to_trader IS NOT NULL ORDER BY trading_day DESC
              LIMIT {config.REVIEW_NOTES}""", fid),
    ])
    rows = "${load.output.response.body.results"
    plan = inline("plan", ["util", "readout_plan"], positions=rows + "[1].rows}",
                  watchlist=rows + "[6].rows[0].watchlist}", yahoo=Y, max_watch=config.WATCHLIST_MAX)
    market = {"name": "market", "taskReferenceName": "market", "type": "FORK_JOIN", "forkTasks": [
        [http_get("indexes", f"{Y}/v8/finance/spark?symbols=%5EGSPC,%5EIXIC,%5EDJI,%5ERUT,%5EVIX&range=1d&interval=1m", optional=True)],
        [http_get("holdings", f"{Y}/v8/finance/spark?symbols=${{plan.output.result.symbols}}&range=3mo&interval=1d", optional=True)],
        [screener("gainers", "day_gainers", 6)],
        [screener("losers", "day_losers", 6)],
        [screener("actives", "most_actives", 6)],
        [http_get("trending", f"{Y}/v1/finance/trending/US?count=12", optional=True)],
    ]}
    join = {"name": "market_join", "taskReferenceName": "market_join", "type": "JOIN",
            "joinOn": ["indexes", "holdings", "gainers", "losers", "actives", "trending"]}
    # Two Yahoo chart calls per ticker (1y daily, 5d of 5-minute bars), all in parallel, for the readout.
    readout = {"name": "readout", "taskReferenceName": "readout", "type": "FORK_JOIN_DYNAMIC",
               "inputParameters": {"dynamicTasks": "${plan.output.result.tasks}",
                                   "dynamicTasksInput": "${plan.output.result.inputs}"},
               "dynamicForkTasksParam": "dynamicTasks", "dynamicForkTasksInputParamName": "dynamicTasksInput"}
    readout_join = {"name": "readout_join", "taskReferenceName": "readout_join", "type": "JOIN"}
    screen = inline("screen", ["util", "market", "readout", "screen"],
                    indexes="${indexes.output.response.body}", holdings="${holdings.output.response.body}",
                    positions=rows + "[1].rows}", gainers="${gainers.output.response.body}",
                    losers="${losers.output.response.body}", actives="${actives.output.response.body}",
                    trending="${trending.output.response.body}",
                    watchlist=rows + "[6].rows[0].watchlist}", readout="${readout_join.output}",
                    readout_map="${plan.output.result.map}")
    prompt = inline("prompt", ["util", "market", "prompt"], db=rows + "}", screen="${screen.output.result}")
    agent = {"name": "agent", "taskReferenceName": "agent", "type": "SUB_WORKFLOW", "optional": True,
             "subWorkflowParam": {"name": "${workflow.input.agent}"},
             "inputParameters": {k: "${prompt.output.result.%s}" % k for k in ("prompt",) + config.PROMPT_VARIABLES}}
    decision = inline("decision", ["util", "decision"], agent="${agent.output}",
                      min_gap=config.MIN_CHECK_MINUTES, max_watch=config.WATCHLIST_MAX)
    quotes = http_get("quotes", f"{Y}/v8/finance/spark?symbols=${{decision.output.result.quote_symbols}}"
                                "&range=1d&interval=1d", optional=True)
    book = inline("book", ["util", "market", "book"], db=rows + "}",
                  decision="${decision.output.result}", quotes="${quotes.output.response.body}",
                  screen="${screen.output.result}", session_id=rows + "[4].rows[0].id}",
                  fund_id=fid, allow_closed="${workflow.input.allow_closed}")
    save = sql("save", "${book.output.result.queries}")
    return _wf(config.WF_SESSION,
               "One trading check: read the fund and the market, let the AI trader decide, book its trades.",
               [load, plan, market, join, readout, readout_join, screen, prompt, agent, decision, quotes, book, save],
               inputParameters=["fund_id", "agent", "allow_closed"],
               outputParameters={
                   "session_id": rows + "[4].rows[0].id}",
                   "next_check_minutes": "${decision.output.result.next_check_minutes}",
                   "summary": "${book.output.result.summary}",
                   "total_value": "${book.output.result.total_value}",
                   "error": "${decision.output.result.error}"})


def fund() -> dict:
    fid = "${workflow.input.fund_id}"
    start = sql("start", [q("UPDATE funds SET workflow_id = $2, status = 'active' WHERE id = $1",
                            fid, "${workflow.workflowId}")])
    state = sql("state", [q(f"""SELECT {iso('f.next_check_at')}, {iso('f.created_at')},
              (SELECT to_char(max(started_at) AT TIME ZONE 'UTC', 'YYYY-MM-DD"T"HH24:MI:SS"Z"')
                 FROM sessions WHERE fund_id = f.id) AS last_session_at,
              (SELECT max(trading_day)::text FROM daily_reviews WHERE fund_id = f.id) AS last_review_day
              FROM funds f WHERE f.id = $1""", fid)])
    clock = inline("clock", ["util", "market", "clock"],
                   iteration="${loop.output.iteration}", state="${state.output.response.body.results}",
                   ends_at="${workflow.input.ends_at}", min_gap=config.MIN_CHECK_MINUTES,
                   test_wait_seconds="${workflow.input.test_wait_seconds}")

    def wait(ref):
        return {"name": ref, "taskReferenceName": ref, "type": "WAIT",
                "inputParameters": {"duration": "${clock.output.result.wait} seconds",
                                    "until_et": "${clock.output.result.wake_et}"}}
    session = {"name": "session", "taskReferenceName": "session", "type": "SUB_WORKFLOW", "optional": True,
               "subWorkflowParam": {"name": config.WF_SESSION, "version": 1},
               "inputParameters": {"fund_id": fid, "agent": "${workflow.input.agent}",
                                   "allow_closed": "${workflow.input.allow_closed}"}}
    review = {"name": "review", "taskReferenceName": "review", "type": "SUB_WORKFLOW", "optional": True,
              "subWorkflowParam": {"name": config.WF_REVIEW, "version": 1},
              "inputParameters": {"fund_id": fid, "day": "${clock.output.result.review_day}"}}
    go = {"name": "go", "taskReferenceName": "go", "type": "SWITCH", "evaluatorType": "value-param",
          "expression": "action", "inputParameters": {"action": "${clock.output.result.action}"},
          "decisionCases": {"session": [wait("wait"), session], "review": [wait("wait_review"), review]},
          "defaultCase": []}
    loop = {"name": "loop", "taskReferenceName": "loop", "type": "DO_WHILE",
            "inputParameters": {"keepLastN": 3}, "evaluatorType": "graaljs",
            "loopCondition": "(function () { return $.clock['result']['action'] != 'done'; })()",
            "loopOver": [state, clock, go]}
    finish = sql("finish", [q("UPDATE funds SET status = 'finished' WHERE id = $1 AND status = 'active'", fid)])
    return _wf(config.WF_FUND,
               "An AI-run fund: checks the market whenever its trader decides, reviews each day after the close, "
               "until the run ends.",
               [start, loop, finish],
               inputParameters=["fund_id", "agent", "ends_at", "test_wait_seconds", "allow_closed"])


def daily_review() -> dict:
    fid, day = "${workflow.input.fund_id}", "${workflow.input.day}"
    on_day = "(%s AT TIME ZONE 'America/New_York')::date = $2::date"
    load = sql("load", [
        q(f"""SELECT f.id, f.model, f.cash, r.goal, r.starting_cash, {iso('r.starts_at')}, {iso('r.ends_at')},
              r.benchmark_start FROM funds f JOIN runs r ON r.id = f.run_id WHERE f.id = $1""", fid),
        q("SELECT symbol, quantity, avg_cost FROM positions WHERE fund_id = $1 ORDER BY symbol", fid),
        q(f"""SELECT {iso('executed_at')}, side, symbol, quantity, price, status, reject_reason, reason, realized_pnl
              FROM trades WHERE fund_id = $1 AND {on_day % 'executed_at'} ORDER BY id""", fid, day),
        q(f"""SELECT {iso('started_at')}, market_view, decision, error FROM sessions
              WHERE fund_id = $1 AND finished_at IS NOT NULL AND {on_day % 'started_at'} ORDER BY id""", fid, day),
        q("""SELECT trading_day::text AS trading_day, close_value FROM daily_reviews
             WHERE fund_id = $1 AND trading_day < $2::date ORDER BY trading_day DESC LIMIT 1""", fid, day),
        # 5: filled trades in the dividend window; 6: dividends already paid in it (owner-only, see dividends.js)
        q(f"""SELECT {iso('executed_at')}, side, symbol, quantity FROM trades
              WHERE fund_id = $1 AND status = 'filled'
              AND executed_at >= (($2::date - {config.DIVIDEND_LOOKBACK_DAYS})::timestamp AT TIME ZONE 'America/New_York')
              ORDER BY id""", fid, day),
        q(f"""SELECT symbol, ex_date::text AS ex_date FROM dividends
              WHERE fund_id = $1 AND ex_date >= $2::date - {config.DIVIDEND_LOOKBACK_DAYS}""", fid, day),
    ])
    rows = "${load.output.response.body.results"
    plan = inline("plan", ["util", "review_plan"], positions=rows + "[1].rows}", trades=rows + "[2].rows}",
                  recent=rows + "[5].rows}", yahoo=Y)
    # One Yahoo chart call per symbol (events=div), all in parallel; each is optional, so a Yahoo failure
    # only skips that dividend until a later review catches it.
    divs = {"name": "dividends", "taskReferenceName": "dividends", "type": "FORK_JOIN_DYNAMIC",
            "inputParameters": {"dynamicTasks": "${plan.output.result.tasks}",
                                "dynamicTasksInput": "${plan.output.result.inputs}"},
            "dynamicForkTasksParam": "dynamicTasks", "dynamicForkTasksInputParamName": "dynamicTasksInput"}
    divs_join = {"name": "dividends_join", "taskReferenceName": "dividends_join", "type": "JOIN"}
    quotes = http_get("quotes", f"{Y}/v8/finance/spark?symbols=${{plan.output.result.symbols}}&range=5d&interval=1d")
    facts = inline("facts", ["util", "market", "dividends", "review"], db=rows + "}",
                   quotes="${quotes.output.response.body}", day=day, fund_id=fid,
                   dividends="${dividends_join.output}", dividend_map="${plan.output.result.map}",
                   lookback_days=config.DIVIDEND_LOOKBACK_DAYS)
    save_close = sql("save_close", "${facts.output.result.queries}")
    llm = {"name": "review_llm", "taskReferenceName": "llm", "type": "LLM_CHAT_COMPLETE", "optional": True,
           "taskDefinition": {"name": "review_llm", "retryCount": 2, "retryLogic": "LINEAR_BACKOFF",
                              "retryDelaySeconds": 30, "timeoutSeconds": 600, "responseTimeoutSeconds": 600,
                              "timeoutPolicy": "RETRY"},
           "inputParameters": {
               "llmProvider": "${facts.output.result.llm_provider}",
               "model": "${facts.output.result.llm_model}",
               "instructions": config.REVIEW_PROMPT_NAME,
               "promptVariables": {k: "${facts.output.result.%s}" % k for k in config.REVIEW_VARIABLES},
               "messages": [{"role": "user", "message": "${facts.output.result.prompt}"}],
               "maxTokens": 8192}}
    parse = inline("parse", ["util", "review_save"], llm="${llm.output}", fund_id=fid, day=day,
                   execution_id="${workflow.workflowId}")
    save_review = sql("save_review", "${parse.output.result.queries}")
    return _wf(config.WF_REVIEW,
               "End of a trading day for one fund: the day's numbers, then the model's own review of its day.",
               [load, plan, divs, divs_join, quotes, facts, save_close, llm, parse, save_review],
               inputParameters=["fund_id", "day"],
               outputParameters={"close_value": "${facts.output.result.close_value}",
                                 "goal_status": "${parse.output.result.goal_status}",
                                 "error": "${parse.output.result.error}"})


def new_run() -> dict:
    make = inline("make", ["util", "market", "new_run"],
                  goal="${workflow.input.goal}", starting_cash="${workflow.input.starting_cash}",
                  ends_at="${workflow.input.ends_at}", funds="${workflow.input.funds}",
                  fund_workflow=config.WF_FUND,
                  test_wait_seconds="${workflow.input.test_wait_seconds}",
                  allow_closed="${workflow.input.allow_closed}")
    save = sql("save", "${make.output.result.queries}")
    fork = {"name": "start_funds", "taskReferenceName": "start_funds", "type": "FORK_JOIN_DYNAMIC",
            "inputParameters": {"dynamicTasks": "${make.output.result.tasks}",
                                "dynamicTasksInput": "${make.output.result.inputs}"},
            "dynamicForkTasksParam": "dynamicTasks", "dynamicForkTasksInputParamName": "dynamicTasksInput"}
    join = {"name": "start_funds_join", "taskReferenceName": "start_funds_join", "type": "JOIN"}
    return _wf(config.WF_NEW_RUN,
               "Start a new run: the same cash and goal for each AI trader, one fund per model.",
               [make, save, fork, join],
               inputParameters=["goal", "starting_cash", "ends_at", "funds", "test_wait_seconds", "allow_closed"],
               inputTemplate={"goal": "Beat the S&P 500.", "starting_cash": 100000, "ends_at": "",
                              "funds": config.FUNDS, "test_wait_seconds": 0, "allow_closed": False},
               outputParameters={"run_id": "${make.output.result.run_id}",
                                 "funds": "${make.output.result.funds}"})


def all_workflows() -> list:
    return [trading_session(), daily_review(), fund(), new_run()]
