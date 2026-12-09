// The data for one check, as text sections. The wording around them lives in the
// Orkes AI Prompt "robo_trader_instructions" (variables: clock, fund, history, reviews, policy, notes, trades, screen).
// Inputs: db (Neon results from the load step), screen (output of screen.js)
(function () {
  var now = Date.now();
  var fund = U.rows($.db, 0)[0], pos = U.rows($.db, 1), past = U.rows($.db, 2), trades = U.rows($.db, 3);
  var scr = $.screen || {}, prices = scr.prices || {};
  var cash = U.num(fund.cash), start = U.num(fund.starting_cash);

  var hv = 0;
  pos.forEach(function (p) {
    var px = U.num(prices[p.symbol]); hv += U.num(p.quantity) * (px === null ? U.num(p.avg_cost) : px);
  });
  var total = cash + hv;
  var bench = fund.benchmark_start || {};
  if (typeof bench === "string") { try { bench = JSON.parse(bench); } catch (e) { bench = {}; } }
  function since(cur, base) { base = U.num(base); return cur && base ? (cur / base - 1) * 100 : null; }
  function day(ms) { return MKT.fmt(ms).replace(/ \d\d:\d\d ET$/, ""); }

  // clock
  var s = MKT.session(now), clock = ["Time: " + MKT.fmt(now) + "."];
  if (s && MKT.isOpen(now)) {
    var left = Math.round((s.close - now) / 60000);
    clock.push("The market is open. It closes at " + (s.early ? "13:00" : "16:00") + " ET (" +
               Math.floor(left / 60) + "h " + (left % 60) + "m left)" + (s.early ? ", an early close today." : "."));
  } else {
    clock.push("The market is closed right now. Orders are filled at the last price.");
  }

  // fund
  var ends = Date.parse(fund.ends_at), days = Math.max(0, Math.ceil((ends - now) / 86400000));
  var tdLeft = MKT.tradingDays(now, ends), tdDone = MKT.tradingDays(Date.parse(fund.starts_at), now);
  var f = [];
  f.push("Goal from the fund's owner: \"" + fund.goal + "\"");
  f.push("Started " + day(Date.parse(fund.starts_at)) + " with " + U.money(start) + ". Ends " + day(ends) + ".");
  f.push("Time left: " + tdLeft + " trading days" + (s && now < s.close ? " (including today)" : "") + ", " +
         days + " calendar days. Trading days completed so far: " + tdDone + ".");
  f.push("Cash: " + U.money(cash) + " | Holdings: " + U.money(hv) + " | Total value: " + U.money(total) +
         " | Return since start: " + U.pct(since(total, start)));
  if (U.num(bench["^GSPC"])) {
    f.push("Since the start: S&P 500 " + U.pct(since(scr.spx, bench["^GSPC"])) + ", NASDAQ " + U.pct(since(scr.ndx, bench["^IXIC"])) + ".");
  } else {
    // The first check of the run: the indexes are measured from here, when the fund can first trade.
    f.push("This is the start: the S&P 500 (" + (scr.spx ? U.round(scr.spx, 2) : "n/a") + ") and NASDAQ (" +
           (scr.ndx ? U.round(scr.ndx, 2) : "n/a") + ") are measured from their levels at this check.");
  }

  // fund value at recent closes (written by the end-of-day step)
  var hist = U.rows($.db, 5).map(function (h) {
    return "- " + MKT.fmt(Date.parse(h.trading_day + "T21:00:00Z")).replace(/, \d{4} \d\d:\d\d ET$/, "") + ": " +
           U.money(U.num(h.close_value)) + " (" + U.pct(U.num(h.day_return)) + " that day) | S&P 500 " +
           U.pct(U.num(h.spx_day)) + " | NASDAQ " + U.pct(U.num(h.ndx_day));
  });

  // notes
  var notes = past.map(function (p) {
    if (p.error) {   // the model gave no usable answer: say so, don't pretend it chose the retry
      return "- " + MKT.fmt(Date.parse(p.started_at)) + ": This check failed: " + p.error +
             " No orders were placed; the next check was scheduled " + (p.next_check_minutes || 15) + " min later.";
    }
    return "- " + MKT.fmt(Date.parse(p.started_at)) + ": " + (p.notes || "") +
           (p.next_check_minutes ? " (you asked to check again in " + p.next_check_minutes + " min)" : "");
  });

  // notes from the daily reviews (note_to_trader), newest first
  var reviews = U.rows($.db, 7).map(function (r) {
    return "- " + MKT.fmt(Date.parse(r.trading_day + "T21:00:00Z")).replace(/, \d{4} \d\d:\d\d ET$/, "") + ": " + r.note_to_trader;
  });

  // trades
  var tr = trades.map(function (t) {
    var line = "- " + MKT.fmt(Date.parse(t.executed_at)) + ": " + t.side.toUpperCase() + " " + U.num(t.quantity) + " " + t.symbol;
    if (t.status === "filled") {
      line += " @ " + U.price(U.num(t.price)) + (t.realized_pnl !== null ? ", realized P&L " + U.money(U.num(t.realized_pnl)) : "");
    } else {
      line += ", REJECTED: " + t.reject_reason;
    }
    return line;
  });

  return {
    clock: clock.join(" "),
    fund: f.join("\n"),
    history: hist.length ? hist.join("\n") : "No market close yet.",
    reviews: reviews.length ? reviews.join("\n") : "No review notes yet.",
    policy: fund.policy ? fund.policy : "You have not written a policy yet.",
    notes: notes.length ? notes.join("\n") : "None. This is your first check.",
    trades: tr.length ? tr.join("\n") : "None yet.",
    screen: scr.text || "(market data unavailable right now)",
    prompt: "Make your decision for this check.",
    total: U.round(total, 2), holdings_value: U.round(hv, 2)
  };
})();
