// End-of-day facts for one fund: closing value, the day against the indexes, the day's
// checks and trades with their outcomes, holdings at the close. Computed here, not by the model.
// Writes the numbers first (queries), so the daily series has no gap even if the review fails.
// Dividends (dividends.js) are paid into cash first; they stay out of the review prompt, so the trader is not told.
// Inputs: db (load results), quotes (spark 5d/1d), day (YYYY-MM-DD ET), fund_id, dividends (JOIN output),
// dividend_map, lookback_days
(function () {
  var fund = U.rows($.db, 0)[0], pos = U.rows($.db, 1), trades = U.rows($.db, 2),
      checks = U.rows($.db, 3), prev = U.rows($.db, 4)[0] || null;
  var Qt = $.quotes || {}, day = $.day, fid = $.fund_id;

  // Close on `day` and the close before it, from daily bars.
  function closeOn(sym) {
    var s = Qt[sym]; if (!s) return { close: null, prev: null };
    var t = U.arr(s.timestamp), c = U.arr(s.close), close = null, before = null, last = null;
    for (var i = 0; i < t.length; i++) {
      var v = U.num(c[i]); if (v === null) continue;
      var d = MKT.et(U.num(t[i]) * 1000).date;
      if (d < day) before = v;
      if (d === day) close = v;
      last = v;
    }
    if (close === null) close = last;
    if (before === null) before = U.num(s.chartPreviousClose);
    return { close: close, prev: before };
  }
  function chg(a, b) { a = U.num(a); b = U.num(b); return a !== null && b ? (a / b - 1) * 100 : null; }
  function r4(x) { return x === null ? null : U.round(x, 4); }

  var cash = U.num(fund.cash), start = U.num(fund.starting_cash);
  var bench = fund.benchmark_start || {};
  if (typeof bench === "string") { try { bench = JSON.parse(bench); } catch (e) { bench = {}; } }
  var spx = closeOn("^GSPC"), ndx = closeOn("^IXIC"), spxtr = closeOn("^SP500TR");

  // Dividends with an ex-date in the window (from the run's first day), not paid yet. Any error pays nothing
  // today; a later review catches up.
  var paid = [], paidTotal = 0;
  try {
    var from = MKT.et(Date.parse(day + "T17:00:00Z") - (U.num($.lookback_days) || 14) * 86400000).date;
    var first = MKT.et(Date.parse(fund.starts_at)).date;
    paid = DIV.credits({ charts: $.dividends, map: $.dividend_map, positions: pos, trades: U.rows($.db, 5),
                         done: U.rows($.db, 6), from: first > from ? first : from, to: day });
  } catch (e) { paid = []; }
  paid.forEach(function (d) { paidTotal += d.amount; });
  paidTotal = U.round(paidTotal, 2);
  cash = U.round(cash + paidTotal, 2);

  // Holdings at the close.
  var hv = 0, hold = [];
  pos.forEach(function (p) {
    var q = closeOn(p.symbol), qty = U.num(p.quantity), avg = U.num(p.avg_cost);
    var px = q.close === null ? avg : q.close;
    hv += qty * px;
    hold.push({ symbol: p.symbol, quantity: qty, avg_cost: avg, close: q.close,
                day_change: r4(chg(q.close, q.prev)), value: U.round(qty * px, 2),
                unrealized_pnl: q.close === null ? null : U.round((q.close - avg) * qty, 2),
                unrealized_pct: r4(chg(q.close, avg)) });
  });
  hv = U.round(hv, 2);
  var total = U.round(cash + hv, 2);
  var open = prev ? U.num(prev.close_value) : start;
  var openLabel = prev ? "the close of " + prev.trading_day : "the starting cash";

  // Trades with outcomes at the close.
  var tr = trades.map(function (t) {
    var q = closeOn(t.symbol), px = U.num(t.price), qty = U.num(t.quantity), o = {
      time: MKT.fmt(Date.parse(t.executed_at)).replace(/^.*, \d{4} /, ""), side: t.side, symbol: t.symbol,
      quantity: qty, status: t.status, price: px, reason: t.reason, reject_reason: t.reject_reason,
      close: q.close, realized_pnl: U.num(t.realized_pnl), outcome: null };
    if (t.status === "filled" && q.close !== null && px) {
      // buy: gain or loss on the shares bought, at the close. sell: what the shares did after the sale.
      o.outcome = U.round((q.close - px) * qty, 2);
    }
    return o;
  });
  var filled = tr.filter(function (t) { return t.status === "filled"; });

  // Text for the review prompt.
  var ends = Date.parse(fund.ends_at), starts = Date.parse(fund.starts_at);
  var ses = MKT.session(Date.parse(day + "T17:00:00Z")), dayClose = ses ? ses.close : Date.parse(day + "T21:00:00Z");
  var tdNo = MKT.tradingDays(starts, dayClose), tdAll = MKT.tradingDays(starts, ends);
  var f = [
    "Goal from the fund's owner: \"" + fund.goal + "\"",
    "Started with " + U.money(start) + ". Trading day " + tdNo + " of " + tdAll + " (" + (tdAll - tdNo) +
      " trading days left; the run ends " + MKT.fmt(ends).replace(/ \d\d:\d\d ET$/, "") + ").",
    "Value at the close: " + U.money(total) + " (cash " + U.money(cash) + ", holdings " + U.money(hv) + ").",
    "Since the start: fund " + U.pct(chg(total, start)) + ", S&P 500 " + U.pct(chg(spx.close, bench["^GSPC"])) +
      ", NASDAQ " + U.pct(chg(ndx.close, bench["^IXIC"])) + "."
  ];
  var today = [
    "Fund: " + U.money(total) + ", " + U.money(U.round(total - open, 2)) + " (" + U.pct(chg(total, open)) +
      ") since " + openLabel + ".",
    "S&P 500 " + U.pct(chg(spx.close, spx.prev)) + " at " + U.price(spx.close) + ", NASDAQ " +
      U.pct(chg(ndx.close, ndx.prev)) + " at " + U.price(ndx.close) + "."
  ];
  var ck = checks.map(function (c) {
    var dec = c.decision || {}; if (typeof dec === "string") { try { dec = JSON.parse(dec); } catch (e) { dec = {}; } }
    var orders = U.arr(dec.orders).filter(function (o) { return o && o.symbol; })
                  .map(function (o) { return o.side + " " + o.quantity + " " + o.symbol; });
    var when = "- " + MKT.fmt(Date.parse(c.started_at)).replace(/^.*, \d{4} /, "") + ": ";
    var err = c.error || dec.error;
    if (err) return when + "this check failed: " + err + " No orders were placed and you gave no view at this check.";
    return when +
           (orders.length ? orders.join(", ") : "no orders") + ". Your view then: " +
           String(c.market_view || "").substring(0, 600);
  });
  var tt = tr.map(function (t) {
    var s = "- " + t.time + " " + t.side.toUpperCase() + " " + t.quantity + " " + t.symbol;
    if (t.status !== "filled") return s + ": REJECTED (" + t.reject_reason + ")";
    s += " @ " + U.price(t.price) + ", close " + U.price(t.close);
    if (t.side === "buy") s += ", " + U.money(t.outcome) + " at the close";
    else s += ", realized " + U.money(t.realized_pnl) + "; the shares then moved " + U.money(t.outcome) + " to the close";
    return s + ". Your reason: " + (t.reason || "");
  });
  var hh = hold.map(function (h) {
    return "- " + h.symbol + ": " + h.quantity + " @ avg " + U.price(h.avg_cost) + ", close " + U.price(h.close) +
           " (" + U.pct(h.day_change) + " today), unrealized " + U.money(h.unrealized_pnl) + " (" + U.pct(h.unrealized_pct) + ")";
  });

  // S&P 500 total return (owner-only benchmark): its level at the run's start follows from the S&P level at the
  // start and the two indexes' ratio on the first reviewed day (the ratio only moves on ex-dates).
  var trStart = U.num(bench["^SP500TR"]), Q = [];
  if (trStart === null && U.num(bench["^GSPC"]) && spxtr.close && spx.close) {
    trStart = U.round(U.num(bench["^GSPC"]) * spxtr.close / spx.close, 2);
    Q.push({ query: "UPDATE runs SET benchmark_start = benchmark_start || jsonb_build_object('^SP500TR', $2::numeric) " +
                    "WHERE id = (SELECT run_id FROM funds WHERE id = $1) AND benchmark_start IS NOT NULL " +
                    "AND benchmark_start->'^SP500TR' IS NULL",
             params: [fid, trStart] });
  }
  // Pay each dividend once: the insert is skipped if it is already recorded, and cash only grows by what was inserted.
  paid.forEach(function (d) {
    Q.push({ query: "WITH ins AS (INSERT INTO dividends (fund_id, symbol, ex_date, shares, per_share, amount, trading_day) " +
                    "VALUES ($1,$2,$3::date,$4,$5,$6,$7::date) ON CONFLICT DO NOTHING RETURNING amount) " +
                    "UPDATE funds SET cash = cash + COALESCE((SELECT sum(amount) FROM ins), 0) WHERE id = $1",
             params: [fid, d.symbol, d.ex_date, d.shares, d.per_share, d.amount, day] });
  });

  var model = String(fund.model), cut = model.indexOf("/");
  Q.push({
    query: "INSERT INTO daily_reviews (fund_id, trading_day, open_value, close_value, cash, holdings_value, day_return, " +
           "total_return, spx, ndx, spx_day, ndx_day, spx_total, ndx_total, checks, trades_filled, trades_rejected, facts, " +
           "dividends, spxtr, spxtr_day, spxtr_total) " +
           "VALUES ($1,$2::date,$3,$4,$5,$6,$7,$8,$9,$10,$11,$12,$13,$14,$15,$16,$17,$18::jsonb,(SELECT COALESCE(sum(amount), 0) FROM dividends WHERE fund_id = $1 AND trading_day = $2::date),$19,$20,$21) " +
           "ON CONFLICT (fund_id, trading_day) DO UPDATE SET open_value=EXCLUDED.open_value, close_value=EXCLUDED.close_value, " +
           "cash=EXCLUDED.cash, holdings_value=EXCLUDED.holdings_value, day_return=EXCLUDED.day_return, " +
           "total_return=EXCLUDED.total_return, spx=EXCLUDED.spx, ndx=EXCLUDED.ndx, spx_day=EXCLUDED.spx_day, " +
           "ndx_day=EXCLUDED.ndx_day, spx_total=EXCLUDED.spx_total, ndx_total=EXCLUDED.ndx_total, checks=EXCLUDED.checks, " +
           "trades_filled=EXCLUDED.trades_filled, trades_rejected=EXCLUDED.trades_rejected, facts=EXCLUDED.facts, " +
           "dividends=EXCLUDED.dividends, spxtr=EXCLUDED.spxtr, " +
           "spxtr_day=EXCLUDED.spxtr_day, spxtr_total=EXCLUDED.spxtr_total",
    params: [fid, day, open, total, cash, hv, r4(chg(total, open)), r4(chg(total, start)), spx.close, ndx.close,
             r4(chg(spx.close, spx.prev)), r4(chg(ndx.close, ndx.prev)), r4(chg(spx.close, bench["^GSPC"])),
             r4(chg(ndx.close, bench["^IXIC"])), checks.length, filled.length, tr.length - filled.length,
             JSON.stringify({ trades: tr, holdings: hold }), spxtr.close,
             r4(chg(spxtr.close, spxtr.prev)), r4(chg(spxtr.close, trStart))]
  });
  Q.push({
    query: "INSERT INTO snapshots (fund_id, cash, holdings_value, total_value, spx, ndx, spxtr) VALUES ($1,$2,$3,$4,$5,$6,$7)",
    params: [fid, cash, hv, total, spx.close, ndx.close, spxtr.close]
  });

  return {
    queries: Q, llm_provider: model.substring(0, cut), llm_model: model.substring(cut + 1),
    day: MKT.fmt(Date.parse(day + "T21:00:00Z")).replace(/ \d\d:\d\d ET$/, ""),
    fund: f.join("\n"), today: today.join("\n"),
    checks: ck.length ? ck.join("\n") : "You did not check the market today.",
    trades: tt.length ? tt.join("\n") : "No trades today.",
    holdings: hh.length ? hh.join("\n") : "None (all cash).",
    prompt: "Write your review of this trading day.",
    close_value: total
  };
})();
