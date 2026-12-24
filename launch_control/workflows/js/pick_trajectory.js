// Keep the trajectory that reaches orbit with the most propellant left.
(function () {
  var results = $.results, best = null, flown = 0, usable = 0;
  for (var ref in results) {
    var c = results[ref];
    if (!c || c.kick_deg === undefined) { continue; }
    flown++;
    if (c.usable) { usable++; }
    var better = !best || (c.usable && !best.usable) ||
                 (c.usable === best.usable && c.margin_kg > best.margin_kg);
    if (better) { best = c; }
  }
  return { flown: flown, usable: usable, kick_deg: best.kick_deg, reaches_orbit: best.usable,
           margin_kg: best.usable ? best.margin_kg : 0, ship_km: best.ship_km || 0,
           max_q_kpa: best.max_q_kpa };
})()
