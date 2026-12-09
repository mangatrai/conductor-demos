// Market screen: a compact, trader-style summary of the market and the fund's holdings.
// Inputs: indexes (spark 1d/1m), holdings (spark 3mo/1d, holdings + SPY), positions (rows, with plan),
//         gainers / losers / actives (screener bodies), trending (body),
//         watchlist (the trader's list from its last check), readout (JOIN output of the per-ticker chart calls),
//         readout_map ([{symbol, tag, d, i}]: the refs of each ticker's daily and intraday chart calls)
(function () {
  var NAMES = { "^GSPC": "S&P 500", "^IXIC": "NASDAQ", "^DJI": "Dow Jones", "^RUT": "Russell 2000", "^VIX": "VIX (volatility)" };
  var lines = [], prices = {}, now = Date.now();

  // --- Indexes (1-minute bars of the latest session): now, previous close, open and gap,
  // the opening range (first 15 minutes) and the day's range so far.
  var idx = $.indexes || {}, levels = {};
  lines.push("### Indexes");
  function rng(v) { return U.round(Math.min.apply(null, v), 2) + " to " + U.round(Math.max.apply(null, v), 2); }
  ["^GSPC", "^IXIC", "^DJI", "^RUT", "^VIX"].forEach(function (s) {
    var se = idx[s]; if (!se) return;
    var ts = U.arr(se.timestamp), cl = U.arr(se.close), pts = [];
    for (var i = 0; i < ts.length; i++) {
      var v = U.num(cl[i]), t = U.num(ts[i]);
      if (v !== null && t !== null) pts.push({ t: t * 1000, v: v });
    }
    if (!pts.length) return;
    var last = pts[pts.length - 1].v, prev = U.num(se.chartPreviousClose);
    levels[s] = last;
    var ses = MKT.session(pts[pts.length - 1].t);
    var reg = ses ? pts.filter(function (p) { return p.t >= ses.open && p.t < ses.close; }) : pts;   // VIX also trades before the open
    if (!reg.length) reg = pts;
    var day = reg.map(function (p) { return p.v; });
    var first = reg.filter(function (p) { return !ses || p.t < ses.open + 15 * 60000; }).map(function (p) { return p.v; });
    var open = day[0];
    var line = "- " + NAMES[s] + ": " + U.round(last, 2) + " (" + U.pct(prev ? (last / prev - 1) * 100 : null) + " today)" +
               " | previous close " + (prev ? U.round(prev, 2) : "n/a") +
               ", opened " + U.round(open, 2) + " (gap " + U.pct(prev ? (open / prev - 1) * 100 : null) + ")";
    if (first.length) line += " | first 15 min " + rng(first);
    if (first.length < day.length) line += " | day range " + rng(day);   // past the first 15 minutes
    lines.push(line);
  });

  // --- Technical readout per ticker (holdings, watchlist, SPY), computed by readout.js
  var RJ = $.readout || {}, RO = {}, RN = {};
  U.arr($.readout_map).forEach(function (m) {
    function body(ref) { var o = RJ[ref]; return o && o.response ? o.response.body : null; }
    var r = null;
    try { r = RD.build(String(m.symbol), body(m.d), body(m.i), now); } catch (e) { r = null; }
    if (r) { RO[m.symbol] = r; RN[m.symbol] = r.nums; }
  });

  function txt(x) { var t = U.text(x); return t === null ? null : t; }
  function planLine(p) {
    var pl = p.plan; if (typeof pl === "string") { try { pl = JSON.parse(pl); } catch (e) { pl = null; } }
    if (!pl || !U.keys(pl).length) return "  Your plan: none on record for this position.";
    var opened = p.opened_at ? Date.parse(p.opened_at) : null, held = opened ? MKT.tradingDays(opened, now) : null;
    var bits = [];
    if (opened) bits.push("held since " + MKT.fmt(opened).replace(/, \d{4} \d\d:\d\d ET$/, "") + " (" + held + " trading day" + (held === 1 ? ")" : "s)"));
    if (U.num(pl.horizon_days) !== null) bits.push("horizon " + U.num(pl.horizon_days) + " trading days");
    if (txt(pl.target)) bits.push("target " + txt(pl.target));
    if (txt(pl.stop)) bits.push("stop " + txt(pl.stop));
    if (txt(pl.invalidation)) bits.push("wrong if " + txt(pl.invalidation));
    if (txt(pl.thesis)) bits.push("thesis: " + txt(pl.thesis));
    if (U.num(pl.confidence) !== null) bits.push("confidence " + U.num(pl.confidence));
    if (txt(pl.role)) bits.push("role: " + txt(pl.role));
    return "  Your plan: " + bits.join(" | ");
  }

  var hs = $.holdings || {}, pos = U.arr($.positions);
  lines.push("", "### Your holdings");
  if (!pos.length) lines.push("- None (all cash).");
  pos.forEach(function (p) {
    var s = p.symbol, c = U.closes(hs[s]), qty = U.num(p.quantity), avg = U.num(p.avg_cost);
    var last = c.length ? c[c.length - 1] : null;
    if (RN[s] && RN[s].price !== null) last = RN[s].price;
    if (last !== null) prices[s] = last;
    var day = RN[s] ? RN[s].day_change : (c.length > 1 ? (c[c.length - 1] / c[c.length - 2] - 1) * 100 : null);
    var pnl = last !== null ? (last - avg) * qty : null;
    lines.push("- " + s + ": " + qty + " shares, avg cost " + U.price(avg) + ", now " + U.price(last) +
               " (" + U.pct(day) + " today), unrealized P&L " + U.money(pnl) +
               " (" + U.pct(last !== null ? (last / avg - 1) * 100 : null) + ")");
    lines.push(planLine(p));
  });

  // --- The trader's watchlist from its last check
  var wl = U.arr($.watchlist);
  lines.push("", "### Your watchlist (from your last check)");
  if (!wl.length) lines.push("- Empty.");
  wl.forEach(function (w) {
    if (!w || !w.symbol) return;
    var bits = [];
    if (txt(w.why)) bits.push("why: " + txt(w.why));
    if (txt(w.buy_trigger)) bits.push("buy trigger: " + txt(w.buy_trigger));
    if (txt(w.planned_size)) bits.push("planned size: " + txt(w.planned_size));
    if (U.num(w.horizon_days) !== null) bits.push("horizon " + U.num(w.horizon_days) + " trading days");
    lines.push("- " + w.symbol + (RN[w.symbol] ? " " + U.price(RN[w.symbol].price) : "") + ": " + bits.join(" | "));
  });

  // --- Readout section
  var asof = null;
  U.arr($.readout_map).forEach(function (m) { if (RN[m.symbol] && !asof) asof = RN[m.symbol].asof; });
  lines.push("", "### Technical readout (your holdings, your watchlist and SPY)",
             "Daily indicators use completed daily closes (last: " + (asof || "n/a") + "); the brackets give the live price minus the indicator, in $ and %.");
  U.arr($.readout_map).forEach(function (m) {
    var r = RO[m.symbol];
    if (!r) { lines.push("- " + m.symbol + ": no data from Yahoo Finance this check."); return; }
    var L = r.lines.slice(); L[0] = L[0].replace("- " + m.symbol + " ", "- " + m.symbol + " [" + m.tag + "] ");
    lines.push(L.join("\n"));
  });

  // --- Screeners
  function quotes(body) {
    try { return U.arr(body.finance.result[0].quotes); } catch (e) { return []; }
  }
  function row(x) {
    var vol = U.num(x.regularMarketVolume), avgv = U.num(x.averageDailyVolume3Month);
    return "- " + x.symbol + " " + (x.shortName || "") + ": " + U.price(U.num(x.regularMarketPrice)) + " " +
           U.pct(U.num(x.regularMarketChangePercent)) +
           (vol && avgv ? ", volume " + (vol / avgv).toFixed(1) + "x avg" : "") +
           ", mkt cap " + U.big(U.num(x.marketCap));
  }
  [["Top gainers", $.gainers], ["Top losers", $.losers], ["Most active", $.actives]].forEach(function (g) {
    var qs = quotes(g[1]);
    if (!qs.length) return;
    lines.push("", "### " + g[0]);
    qs.forEach(function (x) { lines.push(row(x)); });
  });
  var tr = [];
  try { tr = U.arr($.trending.finance.result[0].quotes).map(function (x) { return x.symbol; }).filter(function (s) { return s.charAt(0) !== "^"; }); } catch (e) {}
  if (tr.length) lines.push("", "### Trending on Yahoo Finance", tr.join(", "));

  return { text: lines.join("\n"), prices: prices, readout: RN,
           spx: levels["^GSPC"] || null, ndx: levels["^IXIC"] || null };
})();
