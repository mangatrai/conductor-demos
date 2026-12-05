// Fund loop clock: what the fund does next, and when.
//   session: the trader's next check (the time it asked for, kept in funds.next_check_at)
//   review:  the end-of-day review, 5 minutes after a close the fund was live for
//   done:    the run has ended
// Inputs: iteration, state (Neon: next_check_at, last_session_at, last_review_day, created_at), ends_at,
//         min_gap, test_wait_seconds (>0: a check every N seconds, ignoring market hours)
(function () {
  var now = Date.now(), it = U.num($.iteration) || 1, ends = Date.parse($.ends_at);
  var test = U.num($.test_wait_seconds) || 0;
  var st = U.rows($.state, 0)[0] || {};
  var next = st.next_check_at ? Date.parse(st.next_check_at) : null;
  var created = st.created_at ? Date.parse(st.created_at) : now;

  var last = st.last_session_at ? Date.parse(st.last_session_at) : null;
  var sessionAt;
  if (test > 0) {
    sessionAt = it === 1 ? now : now + test * 1000;
  } else if (next !== null && next > now) {
    sessionAt = next;                                   // the time the trader asked for
  } else if (last !== null && now - last < 15 * 60000) {
    sessionAt = MKT.nextCheckTime(last + 15 * 60000);   // the last check failed: retry in 15 minutes
  } else {
    sessionAt = MKT.nextCheckTime(now);                 // first check, or resumed after a pause
  }

  // A close between now and the next check that has no review yet? Review it first.
  // (Closes older than 12 hours are skipped: after a long pause there is no live close to review.)
  var from = Math.max(created, now - 12 * 3600000);
  var closes = MKT.closesBetween(from, Math.min(sessionAt, ends)).filter(function (c) {
    return !st.last_review_day || c.date > st.last_review_day;
  });
  var action, at, day = null;
  if (closes.length) {
    action = "review"; day = closes[0].date; at = Math.max(now, closes[0].close + 5 * 60000);
  } else if (sessionAt >= ends) {
    action = "done"; at = now;
  } else {
    action = "session"; at = sessionAt;
  }
  return { action: action, review_day: day, wait: Math.max(1, Math.round((at - now) / 1000)),
           wake_at: new Date(at).toISOString(), wake_et: MKT.fmt(at) };
})();
