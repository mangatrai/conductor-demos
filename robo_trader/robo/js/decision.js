// Read the agent's answer into a clean decision. Never throws: a broken answer
// becomes "no orders, check again in 15 minutes" with the problem in `error`.
// Everything the model gives is kept: per order its plan (thesis, evidence, horizon, target, stop ...),
// plan changes for holdings, the watchlist, the invested share it wants and why it picked the next check time.
// Inputs: agent (SUB_WORKFLOW output), min_gap, max_watch
(function () {
  var minGap = U.num($.min_gap) || 5, maxWatch = U.num($.max_watch) || 15;
  var out = { orders: [], next_check_minutes: 15, market_view: "", notes: "", policy: null,
              holding_updates: [], watchlist: null, target_invested_pct: null, next_check_reason: null,
              error: null, agent_execution_id: null };
  var a = $.agent || {};
  out.agent_execution_id = a.subWorkflowId || null;
  var r = U.parseJson(a.result);
  if (a.result && !r) out.error = "The answer was not valid JSON.";
  var T = U.text;
  function list(x) {                         // a list of short texts (evidence, alternatives)
    if (x === null || x === undefined) return [];
    var p = U.plain(x);
    if (typeof p === "string") return p.trim() ? [p.trim()] : [];
    if (typeof p !== "object") return [String(p)];
    if (typeof p.length !== "number") p = [p];
    return p.map(function (e) {
      if (e === null || e === undefined) return null;
      if (typeof e === "object") {             // e.g. {point, value, source}: keep it readable
        var parts = []; for (var k in e) if (e[k] !== null && e[k] !== "") parts.push(k + ": " + (typeof e[k] === "object" ? JSON.stringify(e[k]) : e[k]));
        return parts.join(", ");
      }
      return String(e).trim();
    }).filter(function (e) { return e; });
  }
  // The price in a stop or target: the number after a level word ("close below $448", "take profit near 535"),
  // else a bare leading price ("152.5 (daily close)"). Percentages are not prices.
  function price(x, words) {
    if (typeof x === "number") return x;
    var t = String(x === null || x === undefined ? "" : x), num = "\\$?\\s*([0-9][0-9,]*(?:\\.[0-9]+)?)(?![0-9.,]*\\s*%)";
    var m = new RegExp("\\b(?:" + words + ")\\s+(?:about\\s+|approximately\\s+|roughly\\s+|~)?" + num, "i").exec(t);
    if (!m) m = new RegExp("^\\s*" + num).exec(t);
    return m ? Number(m[1].replace(/,/g, "")) : null;
  }
  function plan(o) {                         // the plan fields of an order or a holding update; empty ones left out
    var p = { thesis: T(o.thesis), evidence: list(o.evidence), alternatives: list(o.alternatives),
              entry_basis: T(o.entry_basis), horizon_days: U.num(o.horizon_days), target: T(o.target), stop: T(o.stop),
              invalidation: T(o.invalidation), confidence: U.num(o.confidence), role: T(o.role), trigger: T(o.trigger),
              why: T(o.why) };
    p.target_price = p.target ? price(p.target, "above|near|to|toward|towards|around|at|of") : null;
    p.stop_price = p.stop ? price(p.stop, "below|under|beneath|at|to") : null;
    var c = {};
    for (var k in p) { var v = p[k]; if (v !== null && v !== undefined && !(typeof v === "object" && !v.length)) c[k] = v; }
    return c;
  }
  if (!r || typeof r !== "object") {
    out.error = out.error || ("No decision from the agent" + (a.finishReason ? " (" + a.finishReason + ")" : "") + ".");
  } else {
    U.arr(r.orders).forEach(function (o) {
      if (!o) return;
      out.orders.push({ side: String(o.side || "").toLowerCase().trim(),
                        symbol: String(o.symbol || "").toUpperCase().trim(),
                        quantity: U.num(o.quantity), reason: String(T(o.reason) || ""), plan: plan(o) });
    });
    U.arr(r.holding_updates).forEach(function (h) {
      if (!h || !h.symbol) return;
      out.holding_updates.push({ symbol: String(h.symbol).toUpperCase().trim(), plan: plan(h) });
    });
    if (r.watchlist !== undefined && r.watchlist !== null) {
      out.watchlist = [];
      U.arr(r.watchlist).forEach(function (w) {
        if (!w) return;
        var sym = String(typeof w === "string" ? w : (w.symbol || "")).toUpperCase().trim();
        if (!/^[A-Z0-9.\-\^=]{1,12}$/.test(sym) || out.watchlist.length >= maxWatch) return;
        out.watchlist.push({ symbol: sym, why: T(w.why), buy_trigger: T(w.buy_trigger), planned_size: T(w.planned_size),
                             horizon_days: U.num(w.horizon_days) });
      });
    }
    var n = U.num(r.next_check_minutes);
    out.next_check_minutes = n === null ? 30 : Math.max(minGap, Math.round(n));
    out.next_check_reason = T(r.next_check_reason);
    var tip = U.num(r.target_invested_pct);
    out.target_invested_pct = tip === null ? null : Math.max(0, Math.min(100, tip));
    out.market_view = String(T(r.market_view) || "");
    out.notes = String(T(r.notes) || "");
    out.policy = T(r.policy);
  }
  var syms = { "SPY": 1 };
  out.orders.forEach(function (o) { if (/^[A-Z0-9.\-]{1,12}$/.test(o.symbol)) syms[o.symbol] = 1; });
  out.quote_symbols = U.keys(syms).join(",");
  return out;
})();
