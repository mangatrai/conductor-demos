(function () {
  var flight = $.flight || {}, outcome, reason = null;
  if ($.launched) {
    outcome = flight.outcome;
  } else {
    outcome = 'SCRUBBED';
    if ($.verdict !== 'GO') { reason = ($.reasons || []).join(' '); }
    else if ($.decision !== 'GO') { reason = 'The flight director called it off.'; }
    else { reason = $.abortReason; }
  }
  return { outcome: outcome, reason: reason, orbit: flight.orbit || null, booster: flight.booster || null,
           pad: $.pad, payload_kg: $.payloadKg };
})()
