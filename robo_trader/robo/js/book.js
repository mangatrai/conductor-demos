// Fill the orders at live prices, enforce the account rules, and write everything
// (trades with their plans, positions and their current plans, cash, session, snapshot) as ONE Neon transaction.
// Inputs: db (load results), decision, quotes (spark 1d/1d for order symbols),
//         screen, session_id, fund_id, allow_closed
(function () {
  var now = Date.now();
  var fund = U.rows($.db, 0)[0], d = $.decision, scr = $.screen || {};
  var sid = U.num($.session_id), fid = $.fund_id, allowClosed = $.allow_closed === true || $.allow_closed === "true";
  var quotes = $.quotes || {};
  var cash = U.num(fund.cash);
  var pos = {};
  U.rows($.db, 1).forEach(function (p) { pos[p.symbol] = { q: U.num(p.quantity), cost: U.num(p.avg_cost), touched: false }; });

  function quote(sym) {
    var c = U.closes(quotes[sym]);
    if (!c.length) return null;
    return { price: c[c.length - 1], at: U.lastTime(quotes[sym]) };
  }
  var open = MKT.isOpen(now);
  // Copy into plain objects: values from an earlier task are host objects that JSON.stringify drops.
  var orders = U.arr(d.orders).map(function (o) {
    return { side: String(o.side), symbol: String(o.symbol), quantity: U.num(o.quantity), reason: String(o.reason || ""),
             plan: U.plain(o.plan) || {} };
  }), sells = [], buys = [];
  var updates = U.plain(d.holding_updates) || [], watchlist = U.plain(d.watchlist), readout = U.plain(scr.readout) || {};
  orders.forEach(function (o) { (o.side === "sell" ? sells : buys).push(o); });
  var trades = [];

  sells.concat(buys).forEach(function (o) {
    var t = { side: o.side, symbol: o.symbol, quantity: o.quantity, reason: o.reason, plan: o.plan,
              price: null, amount: null, status: "rejected", reject_reason: null, realized_pnl: null };
    trades.push(t);
    if (o.side !== "buy" && o.side !== "sell") { t.side = "buy"; t.reject_reason = "Unknown side '" + o.side + "'."; return; }
    if (!/^[A-Z0-9.\-]{1,12}$/.test(o.symbol)) { t.reject_reason = "Not a tradable ticker."; return; }
    if (o.quantity === null || o.quantity <= 0 || Math.floor(o.quantity) !== o.quantity) { t.reject_reason = "Quantity must be a whole number of shares above zero."; return; }
    if (!open && !allowClosed) { t.reject_reason = "The market is closed."; return; }
    var qt = quote(o.symbol);
    if (!qt) { t.reject_reason = "No live price for " + o.symbol + "."; return; }
    var px = qt.price, amt = U.round(px * o.quantity, 2);
    t.price = px; t.amount = amt;
    var p = pos[o.symbol];
    if (o.side === "sell") {
      var held = p ? p.q : 0;
      if (o.quantity > held) { t.reject_reason = "Only " + held + " shares held."; return; }
      t.realized_pnl = U.round((px - p.cost) * o.quantity, 2);
      cash = U.round(cash + amt, 2);
      p.q = p.q - o.quantity; p.touched = true;
    } else {
      if (amt > cash + 0.005) { t.reject_reason = "Not enough cash: needs " + U.money(amt) + ", has " + U.money(cash) + "."; return; }
      cash = U.round(cash - amt, 2);
      if (!p) { p = pos[o.symbol] = { q: 0, cost: 0, touched: true }; }
      p.plan = o.plan;   // the latest buy's plan becomes the position's plan (merged over the old one below)
      p.cost = (p.q * p.cost + o.quantity * px) / (p.q + o.quantity);
      p.q = p.q + o.quantity; p.touched = true;
    }
    t.status = "filled";
  });

  // Value after the trades.
  var hv = 0, prices = scr.prices || {};
  U.keys(pos).forEach(function (s) {
    var p = pos[s]; if (p.q <= 0) return;
    var qt = quote(s), px = qt ? qt.price : U.num(prices[s]);
    hv += p.q * (px === null ? p.cost : px);
  });
  hv = U.round(hv, 2);

  var Q = [];
  function add(sql, params) { Q.push({ query: sql, params: params }); }
  trades.forEach(function (t) {
    add("INSERT INTO trades (fund_id, session_id, side, symbol, quantity, price, amount, status, reject_reason, reason, realized_pnl, plan) " +
        "VALUES ($1,$2,$3,$4,$5,$6,$7,$8,$9,$10,$11,$12::jsonb)",
        [fid, sid, t.side, t.symbol, t.quantity === null ? 0 : t.quantity, t.price, t.amount, t.status, t.reject_reason, t.reason, t.realized_pnl,
         JSON.stringify(t.plan || {})]);
  });
  U.keys(pos).forEach(function (s) {
    var p = pos[s]; if (!p.touched) return;
    if (p.q <= 0) add("DELETE FROM positions WHERE fund_id = $1 AND symbol = $2", [fid, s]);
    else add("INSERT INTO positions (fund_id, symbol, quantity, avg_cost) VALUES ($1,$2,$3,$4) " +
             "ON CONFLICT (fund_id, symbol) DO UPDATE SET quantity = EXCLUDED.quantity, avg_cost = EXCLUDED.avg_cost, updated_at = now()",
             [fid, s, p.q, U.round(p.cost, 4)]);
    if (p.q > 0 && p.plan && U.keys(p.plan).length) {
      add("UPDATE positions SET plan = COALESCE(plan, '{}'::jsonb) || $3::jsonb WHERE fund_id = $1 AND symbol = $2",
          [fid, s, JSON.stringify(p.plan)]);
    }
  });
  // Plan changes for positions it keeps (after the trades; ignored for tickers not held).
  var applied = [];
  updates.forEach(function (u) {
    var p = pos[u.symbol]; if (!p || p.q <= 0 || !u.plan || !U.keys(u.plan).length) return;
    var pl = u.plan; pl.updated_at = new Date(now).toISOString();
    add("UPDATE positions SET plan = COALESCE(plan, '{}'::jsonb) || $3::jsonb WHERE fund_id = $1 AND symbol = $2",
        [fid, u.symbol, JSON.stringify(pl)]);
    applied.push(u.symbol);
  });
  var nextAt = new Date(MKT.nextCheckTime(now + d.next_check_minutes * 60000)).toISOString();
  add("UPDATE funds SET cash = $2, policy = COALESCE($3, policy), next_check_at = $4 WHERE id = $1",
      [fid, cash, d.policy, nextAt]);
  var total = U.round(cash + hv, 2);
  add("UPDATE sessions SET finished_at = now(), agent_execution_id = $2, market_view = $3, notes = $4, " +
      "next_check_minutes = $5, decision = $6::jsonb, watchlist = $7::jsonb, target_invested_pct = $8, " +
      "invested_pct = $9, next_check_reason = $10, readout = $11::jsonb, error = $12 WHERE id = $1",
      [sid, d.agent_execution_id, d.market_view, d.notes, d.next_check_minutes,
       JSON.stringify({ orders: orders, holding_updates: updates, holding_updates_applied: applied, watchlist: watchlist,
                        target_invested_pct: d.target_invested_pct, next_check_reason: d.next_check_reason,
                        policy: d.policy, error: d.error }),
       watchlist === null ? null : JSON.stringify(watchlist), d.target_invested_pct,
       total > 0 ? U.round(hv / total * 100, 2) : null, d.next_check_reason, JSON.stringify(readout), d.error]);
  add("INSERT INTO snapshots (fund_id, cash, holdings_value, total_value, spx, ndx) VALUES ($1,$2,$3,$4,$5,$6)",
      [fid, cash, hv, U.round(cash + hv, 2), scr.spx || null, scr.ndx || null]);
  // The run's benchmark starts at its first check (when the funds can first trade), not at the
  // previous close: the first check of any fund sets it, later ones leave it.
  if ((open || allowClosed) && scr.spx && scr.ndx) {
    add("UPDATE runs SET benchmark_start = $2::jsonb WHERE id = (SELECT run_id FROM funds WHERE id = $1) " +
        "AND (benchmark_start IS NULL OR benchmark_start = '{}'::jsonb)",
        [fid, JSON.stringify({ "^GSPC": scr.spx, "^IXIC": scr.ndx })]);
  }

  var filled = trades.filter(function (t) { return t.status === "filled"; }).length;
  return { queries: Q, trades: trades, cash: cash, holdings_value: hv, total_value: U.round(cash + hv, 2),
           summary: filled + " filled, " + (trades.length - filled) + " rejected; next check in " + d.next_check_minutes + " min" };
})();
