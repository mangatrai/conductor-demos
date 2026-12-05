// Read the agent's answer into a clean decision. Never throws: a broken answer
// becomes "no orders, check again in 15 minutes" with the problem in `error`.
// Inputs: agent (SUB_WORKFLOW output), min_gap
(function () {
  var minGap = U.num($.min_gap) || 5;
  var out = { orders: [], next_check_minutes: 15, market_view: "", notes: "", policy: null,
              error: null, agent_execution_id: null };
  var a = $.agent || {};
  out.agent_execution_id = a.subWorkflowId || null;
  var r = U.parseJson(a.result);
  if (a.result && !r) out.error = "The answer was not valid JSON.";
  if (!r || typeof r !== "object") {
    out.error = out.error || ("No decision from the agent" + (a.finishReason ? " (" + a.finishReason + ")" : "") + ".");
  } else {
    U.arr(r.orders).forEach(function (o) {
      if (!o) return;
      out.orders.push({ side: String(o.side || "").toLowerCase().trim(),
                        symbol: String(o.symbol || "").toUpperCase().trim(),
                        quantity: U.num(o.quantity), reason: String(o.reason || "") });
    });
    var n = U.num(r.next_check_minutes);
    out.next_check_minutes = n === null ? 30 : Math.max(minGap, Math.round(n));
    out.market_view = String(r.market_view || "");
    out.notes = String(r.notes || "");
    out.policy = r.policy ? String(r.policy).trim() || null : null;
  }
  var syms = { "SPY": 1 };
  out.orders.forEach(function (o) { if (/^[A-Z0-9.\-]{1,12}$/.test(o.symbol)) syms[o.symbol] = 1; });
  out.quote_symbols = U.keys(syms).join(",");
  return out;
})();
