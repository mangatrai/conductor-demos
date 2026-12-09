// Store the model's end-of-day review next to the day's numbers.
// Inputs: llm (LLM task output), fund_id, day, execution_id
(function () {
  var o = $.llm || {}, r = U.parseJson(o.result), err = null;
  if (!r) err = o.result ? "The review was not valid JSON." : "No review from the model.";
  r = r || {};
  function s(k) { return r[k] === undefined || r[k] === null ? null : String(r[k]); }
  var status = s("goal_status"); if (status) status = status.toLowerCase().trim();
  // Plain copy (the answer may arrive as a host object, which JSON.stringify drops).
  var plain = {}; ["summary", "outcomes", "self_assessment", "goal_status", "goal_assessment", "next", "note_to_trader"]
    .forEach(function (k) { plain[k] = s(k); });
  return { queries: [{
    query: "UPDATE daily_reviews SET summary=$3, outcomes=$4, self_assessment=$5, goal_status=$6, goal_assessment=$7, " +
           "next_steps=$8, review=$9::jsonb, review_error=$10, prompt_tokens=$11, completion_tokens=$12, " +
           "execution_id=$13, note_to_trader=$14, reviewed_at=now() WHERE fund_id=$1 AND trading_day=$2::date",
    params: [$.fund_id, $.day, s("summary"), s("outcomes"), s("self_assessment"), status, s("goal_assessment"),
             s("next"), JSON.stringify(plain), err, U.num(o.promptTokens), U.num(o.completionTokens), $.execution_id, s("note_to_trader")]
  }], goal_status: status, error: err };
})();
