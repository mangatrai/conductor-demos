// Choose the pad with the most room between today's weather and the launch limits.
(function () {
  var pads = $.pads, limits = $.limits, wanted = $.wantedPad, readings = $.weather || [];
  function round(n) { return Math.round(n * 100) / 100; }
  var considered = [];
  for (var i = 0; i < pads.length; i++) {
    var now = readings[i] && readings[i].current ? readings[i].current : null;
    // load = the limit that is closest to being broken, 1.0 = at the limit
    var load = now ? Math.max(now.wind_speed_10m / limits.wind, now.wind_gusts_10m / limits.gusts,
                              now.precipitation / limits.rain, now.weather_code >= 95 ? 2 : 0) : 99;
    considered.push({
      id: pads[i].id, name: pads[i].name, country: pads[i].country, lat: pads[i].lat, lon: pads[i].lon,
      go: load <= 1, load: round(load),
      wind: now ? now.wind_speed_10m : null, gusts: now ? now.wind_gusts_10m : null,
      rain: now ? now.precipitation : null, cloud: now ? now.cloud_cover : null,
      temp: now ? now.temperature_2m : null, code: now ? now.weather_code : null
    });
  }
  var best = considered[0], asked = false;
  for (var j = 0; j < considered.length; j++) {
    if (considered[j].id === wanted) { best = considered[j]; asked = true; break; }
    if (considered[j].load < best.load) { best = considered[j]; }
  }
  return { pad: best, asked: asked, considered: considered };
})()
