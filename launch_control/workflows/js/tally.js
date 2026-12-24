// GO needs every station. A problem that can clear holds the count; one that cannot scrubs the launch.
(function () {
  var stations = [$.weather, $.range, $.propulsion, $.guidance, $.recovery];
  var reasons = [], fatal = false;
  var attempt = ($.previousAttempt || 0) + 1;
  for (var i = 0; i < stations.length; i++) {
    if (!stations[i] || stations[i].go !== true) {
      reasons.push(stations[i] && stations[i].reason ? stations[i].reason : 'A station did not report.');
      if (stations[i] && stations[i].permanent) { fatal = true; }
    }
  }
  var verdict = reasons.length === 0 ? 'GO' : (fatal || attempt >= $.maxAttempts ? 'SCRUB' : 'HOLD');
  return { verdict: verdict, reasons: reasons, attempt: attempt };
})()
