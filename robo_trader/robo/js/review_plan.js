// Symbols for the daily review: closing prices (one spark call: the indexes, the holdings, the day's fills) and
// dividends (one Yahoo chart call per symbol held now or traded in the dividend window; SPY always, so the
// dynamic fork is never empty). Inputs: positions, trades (the day's), recent (filled trades in the window), yahoo
(function () {
  var OK = /^[A-Z0-9.\-\^=]{1,12}$/;
  var s = { "%5EGSPC": 1, "%5EIXIC": 1, "%5ESP500TR": 1 };
  U.arr($.positions).forEach(function (p) { s[p.symbol] = 1; });
  U.arr($.trades).forEach(function (t) { if (t.status === "filled") s[t.symbol] = 1; });

  var d = {}, list = [];
  function add(sym) { sym = String(sym || ""); if (OK.test(sym) && !d[sym]) { d[sym] = 1; list.push(sym); } }
  U.arr($.positions).forEach(function (p) { add(p.symbol); });
  U.arr($.recent).forEach(function (t) { add(t.symbol); });
  add("SPY");
  var tasks = [], inputs = {}, map = [];
  list.forEach(function (sym, i) {
    var ref = "dv_" + i;
    map.push({ symbol: sym, ref: ref });
    tasks.push({ name: "robo_dividend_chart", taskReferenceName: ref, type: "HTTP", optional: true,
                 taskDefinition: { name: "robo_dividend_chart", retryCount: 2, retryLogic: "LINEAR_BACKOFF", retryDelaySeconds: 5,
                                   timeoutSeconds: 60, responseTimeoutSeconds: 60, timeoutPolicy: "RETRY" } });
    inputs[ref] = { http_request: { uri: $.yahoo + "/v8/finance/chart/" + encodeURIComponent(sym) + "?range=1mo&interval=1d&events=div",
                                    method: "GET", headers: { "User-Agent": "Mozilla/5.0" }, accept: "application/json",
                                    connectionTimeOut: 15000, readTimeOut: 30000 } };
  });
  return { symbols: U.keys(s).join(","), tasks: tasks, inputs: inputs, map: map };
})();
