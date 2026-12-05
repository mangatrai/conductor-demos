// Market screen: a compact, trader-style summary of the market and the fund's holdings.
// Inputs: indexes (spark 1d/15m), holdings (spark 3mo/1d, holdings + SPY), positions (rows),
//         gainers / losers / actives (screener bodies), trending (body)
(function () {
  var NAMES = { "^GSPC": "S&P 500", "^IXIC": "NASDAQ", "^DJI": "Dow Jones", "^RUT": "Russell 2000", "^VIX": "VIX (volatility)" };
  var lines = [], prices = {}, now = Date.now();

  // --- Indexes
  var idx = $.indexes || {}, levels = {};
  lines.push("### Indexes");
  ["^GSPC", "^IXIC", "^DJI", "^RUT", "^VIX"].forEach(function (s) {
    var se = idx[s]; var c = U.closes(se);
    if (!c.length) return;
    var last = c[c.length - 1], prev = U.num(se.chartPreviousClose);
    levels[s] = last;
    var hi = Math.max.apply(null, c), lo = Math.min.apply(null, c);
    lines.push("- " + NAMES[s] + ": " + U.round(last, 2) + " (" + U.pct(prev ? (last / prev - 1) * 100 : null) +
               " today, intraday range " + U.round(lo, 2) + " to " + U.round(hi, 2) + ")");
  });

  // --- Holdings with signals
  function sma(c, n) { if (c.length < n) return null; var s = 0; for (var i = c.length - n; i < c.length; i++) s += c[i]; return s / n; }
  function rsi(c, n) {
    if (c.length <= n) return null; var g = 0, l = 0;
    for (var i = c.length - n; i < c.length; i++) { var d = c[i] - c[i - 1]; if (d > 0) g += d; else l -= d; }
    if (l === 0) return 100; var rs = (g / n) / (l / n); return 100 - 100 / (1 + rs);
  }
  function chg(c, back) { return c.length > back ? (c[c.length - 1] / c[c.length - 1 - back] - 1) * 100 : null; }
  function signals(c) {
    var s20 = sma(c, 20), s50 = sma(c, 50), r = rsi(c, 14);
    return "5d " + U.pct(chg(c, 5)) + ", 1mo " + U.pct(chg(c, 21)) + ", 3mo " + U.pct(chg(c, c.length - 1)) +
           " | SMA20 " + (s20 ? U.round(s20, 2) : "n/a") + ", SMA50 " + (s50 ? U.round(s50, 2) : "n/a") +
           " | RSI14 " + (r === null ? "n/a" : Math.round(r)) +
           " | 3mo range " + U.round(Math.min.apply(null, c), 2) + " to " + U.round(Math.max.apply(null, c), 2);
  }
  var hs = $.holdings || {}, pos = U.arr($.positions);
  lines.push("", "### Your holdings");
  if (!pos.length) lines.push("- None (all cash).");
  pos.forEach(function (p) {
    var s = p.symbol, c = U.closes(hs[s]), qty = U.num(p.quantity), avg = U.num(p.avg_cost);
    var last = c.length ? c[c.length - 1] : null;
    if (last !== null) prices[s] = last;
    var day = c.length > 1 ? (last / c[c.length - 2] - 1) * 100 : null;
    var pnl = last !== null ? (last - avg) * qty : null;
    lines.push("- " + s + ": " + qty + " shares, avg cost " + U.price(avg) + ", now " + U.price(last) +
               " (" + U.pct(day) + " today), unrealized P&L " + U.money(pnl) +
               " (" + U.pct(last !== null ? (last / avg - 1) * 100 : null) + ")" +
               (c.length > 5 ? "\n  " + signals(c) : ""));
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

  return { text: lines.join("\n"), prices: prices,
           spx: levels["^GSPC"] || null, ndx: levels["^IXIC"] || null };
})();
