// The tickers of this check: SPY and the holdings (for prices), and the readout list (holdings, the trader's
// watchlist up to max_watch, SPY) with two Yahoo chart calls each (1y of daily bars, 5d of 5-minute bars).
// Inputs: positions (rows), watchlist (from the last check), yahoo (base URL), max_watch
(function () {
  var OK = /^[A-Z0-9.\-\^=]{1,12}$/;
  var spark = { "SPY": 1 }, list = [], seen = {};
  function add(sym, tag) {
    sym = String(sym || "").toUpperCase().trim();
    if (!OK.test(sym) || seen[sym]) return;
    seen[sym] = 1; list.push({ symbol: sym, tag: tag });
  }
  U.arr($.positions).forEach(function (p) { spark[p.symbol] = 1; add(p.symbol, "holding"); });
  var wl = $.watchlist; if (typeof wl === "string") { try { wl = JSON.parse(wl); } catch (e) { wl = []; } }
  var maxW = U.num($.max_watch) || 15, nW = 0;
  U.arr(wl).forEach(function (w) { if (w && nW < maxW && !seen[String(w.symbol || "").toUpperCase().trim()]) { add(w.symbol, "watchlist"); nW++; } });
  add("SPY", "benchmark");
  var tasks = [], inputs = {}, map = [];
  list.forEach(function (x, i) {
    var m = { symbol: x.symbol, tag: x.tag };
    [["d", "1y", "1d"], ["i", "5d", "5m"]].forEach(function (k) {
      var ref = "rd_" + i + "_" + k[0];
      m[k[0]] = ref;
      tasks.push({ name: "robo_readout_chart", taskReferenceName: ref, type: "HTTP", optional: true,
                   taskDefinition: { name: "robo_readout_chart", retryCount: 2, retryLogic: "LINEAR_BACKOFF", retryDelaySeconds: 3,
                                     timeoutSeconds: 60, responseTimeoutSeconds: 60, timeoutPolicy: "RETRY" } });
      inputs[ref] = { http_request: { uri: $.yahoo + "/v8/finance/chart/" + encodeURIComponent(x.symbol) + "?range=" + k[1] + "&interval=" + k[2],
                                      method: "GET", headers: { "User-Agent": "Mozilla/5.0" }, accept: "application/json",
                                      connectionTimeOut: 15000, readTimeOut: 30000 } };
    });
    map.push(m);
  });
  return { symbols: U.keys(spark).join(","), tasks: tasks, inputs: inputs, map: map };
})();
