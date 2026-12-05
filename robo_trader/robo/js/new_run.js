// Create a run: ids, SQL rows for the run and its funds, and one fund workflow per model.
// Inputs: goal, starting_cash, ends_at (optional ISO; default 6 months), funds (list),
//         indexes (spark), fund_workflow, test_wait_seconds, allow_closed
(function () {
  var now = Date.now(), p = MKT.et(now);
  function pad(n) { return (n < 10 ? "0" : "") + n; }
  var runId = "run-" + p.date.replace(/-/g, "") + "-" + pad(p.hh) + pad(p.mm);
  var cash = U.round(U.num($.starting_cash) || 100000, 2);
  var ends = $.ends_at ? Date.parse($.ends_at) : null;
  if (!ends || isNaN(ends)) { var e = new Date(now); e.setUTCMonth(e.getUTCMonth() + 6); ends = e.getTime(); }
  var bench = {};
  ["^GSPC", "^IXIC"].forEach(function (s) {
    var c = U.closes(($.indexes || {})[s]); if (c.length) bench[s] = c[c.length - 1];
  });
  var goal = String($.goal || "Beat the S&P 500.").trim();
  var Q = [{ query: "INSERT INTO runs (id, goal, starting_cash, starts_at, ends_at, benchmark_start) VALUES ($1,$2,$3,$4,$5,$6::jsonb)",
             params: [runId, goal, cash, new Date(now).toISOString(), new Date(ends).toISOString(), JSON.stringify(bench)] }];
  var tasks = [], inputs = {}, funds = [];
  U.arr($.funds).forEach(function (f) {
    var fid = runId + "-" + f.key;
    funds.push(fid);
    Q.push({ query: "INSERT INTO funds (id, run_id, label, model, cash) VALUES ($1,$2,$3,$4,$5)",
             params: [fid, runId, f.label, f.model, cash] });
    var ref = "start_" + f.key;
    tasks.push({ name: "start_fund", taskReferenceName: ref, type: "START_WORKFLOW" });
    inputs[ref] = { startWorkflow: { name: $.fund_workflow, correlationId: fid,
      input: { fund_id: fid, agent: f.agent, ends_at: new Date(ends).toISOString(),
               test_wait_seconds: U.num($.test_wait_seconds) || 0, allow_closed: $.allow_closed === true } } };
  });
  return { run_id: runId, funds: funds, queries: Q, tasks: tasks, inputs: inputs };
})();
