// Dividends paid into cash after the close (owner-only: the trader is not told, it only sees its cash).
// For every dividend whose ex-date falls in the lookback window and is not recorded yet:
// shares held at the close before the ex-date x amount per share. Shares then = shares now, minus buys
// and plus sells filled on or after the ex-date. Prepended to review.js; plain functions only.
var DIV = (function () {
  // o.charts: JOIN output keyed by task ref (Yahoo chart with events=div); o.map: [{symbol, ref}]
  // o.positions: holdings now; o.trades: filled trades since the window start; o.done: [{symbol, ex_date}]
  // o.from, o.to: the window, ET dates (inclusive)
  function credits(o) {
    var held = {}, done = {}, out = [];
    U.arr(o.positions).forEach(function (p) { held[p.symbol] = U.num(p.quantity) || 0; });
    U.arr(o.done).forEach(function (d) { done[d.symbol + "|" + String(d.ex_date).substring(0, 10)] = 1; });
    U.arr(o.map).forEach(function (m) {
      var j = o.charts ? o.charts[m.ref] : null, body = j && j.response ? j.response.body : null;
      var r = body && body.chart && body.chart.result ? body.chart.result[0] : null;
      var ev = r && r.events ? r.events.dividends : null;
      if (!ev) return;
      U.keys(ev).forEach(function (k) {
        var d = ev[k] || {}, amt = U.num(d.amount), ts = U.num(d.date);
        if (!amt || amt <= 0 || !ts) return;
        var ex = MKT.et(ts * 1000).date, key = m.symbol + "|" + ex;
        if (ex < o.from || ex > o.to || done[key]) return;
        var sh = held[m.symbol] || 0;
        U.arr(o.trades).forEach(function (t) {
          if (t.symbol !== m.symbol || MKT.et(Date.parse(t.executed_at)).date < ex) return;
          var q = U.num(t.quantity) || 0;
          sh += t.side === "buy" ? -q : q;
        });
        sh = U.round(sh, 6);
        if (sh <= 0) return;
        done[key] = 1;
        out.push({ symbol: m.symbol, ex_date: ex, shares: sh, per_share: amt, amount: U.round(sh * amt, 2) });
      });
    });
    return out;
  }
  return { credits: credits };
})();
