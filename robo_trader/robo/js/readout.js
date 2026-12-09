// Technical readout for one ticker, computed here from Yahoo chart data (never by the model).
// Daily indicators use completed daily closes; "price vs" uses the live price.
// RD.build(symbol, daily chart body (1y/1d), intraday chart body (5d/5m), now ms) -> {nums, lines} or null
var RD = (function () {
  var MON = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];

  function bars(body) {
    var r; try { r = body.chart.result[0]; } catch (e) { return null; }
    if (!r) return null;
    var ts = U.arr(r.timestamp), q = {}; try { q = r.indicators.quote[0] || {}; } catch (e) {}
    var o = U.arr(q.open), h = U.arr(q.high), l = U.arr(q.low), c = U.arr(q.close), v = U.arr(q.volume), out = [];
    for (var i = 0; i < ts.length; i++) {
      var cc = U.num(c[i]); if (cc === null) continue;
      var hh = U.num(h[i]), ll = U.num(l[i]);
      out.push({ t: U.num(ts[i]) * 1000, o: U.num(o[i]), h: hh === null ? cc : hh, l: ll === null ? cc : ll, c: cc, v: U.num(v[i]) || 0 });
    }
    return { bars: out, meta: r.meta || {} };
  }
  function date(ms) { var e = MKT.et(ms); return MON[e.m] + " " + e.d; }
  function r2(x) { return x === null || x === undefined || isNaN(x) ? null : U.round(x, 2); }
  function last(a) { return a.length ? a[a.length - 1] : null; }

  function sma(a, n) { if (a.length < n) return null; var s = 0; for (var i = a.length - n; i < a.length; i++) s += a[i]; return s / n; }
  function emaSeries(a, n) {
    var out = [], k = 2 / (n + 1), e = null;
    for (var i = 0; i < a.length; i++) {
      if (i === n - 1) { var s = 0; for (var j = 0; j < n; j++) s += a[j]; e = s / n; }
      else if (i >= n) e = a[i] * k + e * (1 - k);
      out.push(i >= n - 1 ? e : null);
    }
    return out;
  }
  // Wilder RSI, as a series aligned with the closes (null until enough data).
  function rsiSeries(a, n) {
    var out = [], g = 0, l = 0;
    for (var i = 0; i < a.length; i++) {
      if (i === 0) { out.push(null); continue; }
      var d = a[i] - a[i - 1], up = d > 0 ? d : 0, dn = d < 0 ? -d : 0;
      if (i <= n) { g += up; l += dn; if (i < n) { out.push(null); continue; } g /= n; l /= n; }
      else { g = (g * (n - 1) + up) / n; l = (l * (n - 1) + dn) / n; }
      out.push(l === 0 ? 100 : 100 - 100 / (1 + g / l));
    }
    return out;
  }
  function atr(b, n) {
    if (b.length <= n) return null;
    var a = null, s = 0;
    for (var i = 1; i < b.length; i++) {
      var tr = Math.max(b[i].h - b[i].l, Math.abs(b[i].h - b[i - 1].c), Math.abs(b[i].l - b[i - 1].c));
      if (i <= n) { s += tr; if (i === n) a = s / n; }
      else a = (a * (n - 1) + tr) / n;
    }
    return a;
  }
  // Swing points: a high (low) that is the highest (lowest) of the k bars on each side.
  function pivots(b, k, from) {
    var hi = [], lo = [];
    for (var i = Math.max(k, from); i < b.length - k; i++) {
      var isH = true, isL = true;
      for (var j = i - k; j <= i + k; j++) {
        if (j === i) continue;
        if (b[j].h >= b[i].h) isH = false;
        if (b[j].l <= b[i].l) isL = false;
      }
      if (isH) hi.push(i);
      if (isL) lo.push(i);
    }
    return { hi: hi, lo: lo };
  }
  function vs(price, ind) {
    if (price === null || ind === null) return "";
    var d = price - ind;
    return " (" + (d >= 0 ? "+" : "") + d.toFixed(2) + ", " + U.pct((price / ind - 1) * 100) + ")";
  }
  function lvl(name, x, price) { return x === null ? name + " n/a" : name + " " + r2(x) + vs(price, x); }
  function vol(n) {
    if (n === null) return "n/a";
    if (n >= 1e9) return (n / 1e9).toFixed(2) + "B";
    if (n >= 1e6) return (n / 1e6).toFixed(1) + "M";
    if (n >= 1e3) return (n / 1e3).toFixed(0) + "K";
    return String(Math.round(n));
  }

  function build(sym, dailyBody, intraBody, now) {
    var D = bars(dailyBody), I = bars(intraBody);
    if (!D || D.bars.length < 2) return null;
    var open = MKT.isOpen(now), db = D.bars.slice();
    // "Today" is the current session while the market is open, otherwise the latest finished session.
    var lastIsToday = MKT.et(db[db.length - 1].t).date === MKT.et(now).date;
    var todayBar = (open && lastIsToday) || !open ? db[db.length - 1] : null;
    // Today's daily bar is unfinished while the market is open: leave it out of the daily indicators.
    if (open && lastIsToday) db.pop();
    var C = db.map(function (b) { return b.c; });
    var ib = I ? I.bars : [];
    var price = ib.length ? ib[ib.length - 1].c : (U.num(D.meta.regularMarketPrice) || last(C));
    var prevClose = open ? last(C) : (C.length > 1 ? C[C.length - 2] : null);
    var n = { symbol: sym, price: r2(price), asof: date(db[db.length - 1].t),
              day_change: prevClose ? U.round((price / prevClose - 1) * 100, 2) : null };

    var rs = rsiSeries(C, 14), e9 = emaSeries(C, 9), e21 = emaSeries(C, 21), e12 = emaSeries(C, 12), e26 = emaSeries(C, 26);
    n.rsi_d = r2(last(rs)); n.sma20 = r2(sma(C, 20)); n.sma50 = r2(sma(C, 50)); n.sma200 = r2(sma(C, 200));
    n.ema9 = r2(last(e9)); n.ema21 = r2(last(e21));
    var macd = [], mi = [];
    for (var i = 0; i < C.length; i++) if (e12[i] !== null && e26[i] !== null) { macd.push(e12[i] - e26[i]); mi.push(i); }
    var sig = emaSeries(macd, 9), macdAt = {};
    for (i = 0; i < mi.length; i++) macdAt[mi[i]] = macd[i];
    n.macd = r2(last(macd)); n.macd_signal = r2(last(sig));
    n.macd_hist = n.macd !== null && n.macd_signal !== null ? r2(n.macd - n.macd_signal) : null;
    n.atr = r2(atr(db, 14));
    if (C.length >= 20) {
      var m = sma(C, 20), sd = 0;
      for (i = C.length - 20; i < C.length; i++) sd += (C[i] - m) * (C[i] - m);
      sd = Math.sqrt(sd / 20);
      n.bb_mid = r2(m); n.bb_hi = r2(m + 2 * sd); n.bb_lo = r2(m - 2 * sd);
      n.bb_pos = sd > 0 ? Math.round((price - (m - 2 * sd)) / (4 * sd) * 100) : null;
    }
    var hi52 = U.num(D.meta.fiftyTwoWeekHigh), lo52 = U.num(D.meta.fiftyTwoWeekLow);
    n.hi52 = r2(hi52); n.lo52 = r2(lo52);

    // Volume: the 30-day average day, today so far, and today vs the usual volume by this time of day.
    if (open && !todayBar) n.vol_today = null; else n.vol_today = todayBar ? todayBar.v : null;   // daily bar: Yahoo's intraday volumes don't add up to it
    var vols = (open || !todayBar ? db : db.slice(0, -1)).slice(-30).map(function (b) { return b.v; }).filter(function (v) { return v > 0; });
    n.vol_avg30 = vols.length ? Math.round(vols.reduce(function (a, b) { return a + b; }, 0) / vols.length) : null;
    var byDay = {}, days = [];
    ib.forEach(function (b) {
      var e = MKT.et(b.t), k = e.date;
      if (!byDay[k]) { byDay[k] = []; days.push(k); }
      byDay[k].push(b);
    });
    var tDay = days.length ? days[days.length - 1] : null, tb = tDay ? byDay[tDay] : [];
    if (tb.length) {
      var pv = 0, vv = 0, tot = 0;
      tb.forEach(function (b) { tot += b.v; if (b.v > 0) { pv += (b.h + b.l + b.c) / 3 * b.v; vv += b.v; } });
      n.vwap = vv > 0 ? r2(pv / vv) : null;
      n.vwap_day = date(tb[0].t);
      var mins = function (t) { var e = MKT.et(t); return e.hh * 60 + e.mm; };
      // Share of a day's volume usually done by this time (from earlier days' 5-minute bars), applied to the
      // 30-day average day: today's volume vs what is normal by now.
      var cut = mins(tb[tb.length - 1].t), fr = [];
      days.slice(0, -1).forEach(function (k) {
        var s = 0, all = 0; byDay[k].forEach(function (b) { all += b.v; if (mins(b.t) <= cut) s += b.v; });
        if (all > 0) fr.push(s / all);
      });
      var frac = fr.length ? fr.reduce(function (a, b) { return a + b; }, 0) / fr.length : null;
      if (open && frac && n.vol_today && n.vol_avg30) n.vol_rel_time = U.round(n.vol_today / (n.vol_avg30 * frac), 2);
    }
    // 1-hour RSI from the 5-minute bars, grouped into hours of each session (9:30-10:30, ...).
    var hc = [], hk = null;
    ib.forEach(function (b) {
      var e = MKT.et(b.t), k = e.date + "-" + Math.floor((e.hh * 60 + e.mm - 570) / 60);
      if (k !== hk) { hc.push(b.c); hk = k; } else hc[hc.length - 1] = b.c;
    });
    n.vol_ratio = n.vol_today && n.vol_avg30 ? U.round(n.vol_today / n.vol_avg30, 2) : null;
    n.rsi_h = hc.length > 15 ? r2(last(rsiSeries(hc, 14))) : null;

    // Support / resistance: swing lows below and swing highs above the price, last 6 months.
    var pv6 = pivots(db, 3, db.length - 126);
    n.support = pv6.lo.filter(function (i) { return db[i].l < price; })
      .sort(function (a, b) { return db[b].l - db[a].l; }).slice(0, 2)
      .map(function (i) { return { price: r2(db[i].l), date: date(db[i].t) }; });
    n.resistance = pv6.hi.filter(function (i) { return db[i].h > price; })
      .sort(function (a, b) { return db[a].h - db[b].h; }).slice(0, 2)
      .map(function (i) { return { price: r2(db[i].h), date: date(db[i].t) }; });

    // Fibonacci retracement of the 3-month swing (highest high and lowest low of the last 63 days).
    var w = db.slice(-63), hiI = 0, loI = 0;
    for (i = 1; i < w.length; i++) { if (w[i].h > w[hiI].h) hiI = i; if (w[i].l < w[loI].l) loI = i; }
    var H = w[hiI].h, L = w[loI].l, down = loI > hiI, f = [];
    [0.236, 0.382, 0.5, 0.618, 0.786].forEach(function (r) { f.push({ ratio: (r * 100).toFixed(1).replace(/\.0$/, "") + "%", price: r2(down ? L + r * (H - L) : H - r * (H - L)) }); });
    n.fib = { high: r2(H), high_date: date(w[hiI].t), low: r2(L), low_date: date(w[loI].t),
              move: down ? "down" : "up", levels: f };

    // Divergence between price and RSI / MACD at the last two swing lows and highs (last 40 days).
    var pv40 = pivots(db, 3, db.length - 40), div = [];
    function check(idx, isLow) {
      if (idx.length < 2) return;
      var a = idx[idx.length - 2], b = idx[idx.length - 1];
      var pa = isLow ? db[a].l : db[a].h, pb = isLow ? db[b].l : db[b].h;
      [["RSI", rs], ["MACD", null]].forEach(function (x) {
        var va = x[1] ? x[1][a] : macdAt[a], vb = x[1] ? x[1][b] : macdAt[b];
        if (va === null || vb === null || va === undefined || vb === undefined) return;
        if (isLow && pb < pa && vb > va) div.push("bullish " + x[0] + ": price lower low " + date(db[b].t) + " vs " + date(db[a].t) + ", " + x[0] + " higher low");
        if (!isLow && pb > pa && vb < va) div.push("bearish " + x[0] + ": price higher high " + date(db[b].t) + " vs " + date(db[a].t) + ", " + x[0] + " lower high");
      });
    }
    check(pv40.lo, true); check(pv40.hi, false);
    n.divergence = div;

    var P = price, L1 = [], fl = [];
    L1.push("- " + sym + " " + U.price(P) + " (" + U.pct(n.day_change) + " today) | RSI(14) daily " + (n.rsi_d === null ? "n/a" : n.rsi_d) +
            ", 1-hour " + (n.rsi_h === null ? "n/a" : n.rsi_h) + " | ATR(14) " + (n.atr === null ? "n/a" : n.atr + " (" + (n.atr / P * 100).toFixed(1) + "% of price)") +
            " | 52-week " + (lo52 === null ? "n/a" : r2(lo52) + " to " + r2(hi52)));
    L1.push("  " + [lvl("SMA20", n.sma20, P), lvl("SMA50", n.sma50, P), lvl("SMA200", n.sma200, P), lvl("EMA9", n.ema9, P), lvl("EMA21", n.ema21, P)].join(" · "));
    L1.push("  MACD " + (n.macd === null ? "n/a" : n.macd + ", signal " + n.macd_signal + ", histogram " + n.macd_hist) +
            " · Bollinger(20,2) " + (n.bb_lo === null ? "n/a" : n.bb_lo + " / " + n.bb_mid + " / " + n.bb_hi + " (price at " + n.bb_pos + "% of the band)") +
            " · VWAP " + (n.vwap ? (n.vwap_day + " ") : "") + (n.vwap ? lvl("", n.vwap, P).trim() : "n/a"));
    L1.push("  Volume " + (todayBar ? date(todayBar.t) + " " : "today ") + (open ? "so far " : "") + vol(n.vol_today) +
            (n.vol_ratio !== null && n.vol_ratio !== undefined ? " = " + n.vol_ratio + "x the 30-day average day (" + vol(n.vol_avg30) + ")" : "") +
            (n.vol_rel_time ? ", " + n.vol_rel_time + "x the usual volume by this time of day" : ""));
    L1.push("  Support " + (n.support.length ? n.support.map(function (s) { return s.price + " (" + s.date + ")"; }).join(", ") : "none below in 6 months") +
            " · Resistance " + (n.resistance.length ? n.resistance.map(function (s) { return s.price + " (" + s.date + ")"; }).join(", ") : "none above in 6 months"));
    f.forEach(function (x) { fl.push(x.ratio + " " + x.price); });
    L1.push("  Fibonacci of the 3-month move " + (down ? "down from high " + n.fib.high + " (" + n.fib.high_date + ") to low " + n.fib.low + " (" + n.fib.low_date + "), retracements up: "
                                                   : "up from low " + n.fib.low + " (" + n.fib.low_date + ") to high " + n.fib.high + " (" + n.fib.high_date + "), retracements down: ") + fl.join(" · "));
    if (div.length) L1.push("  Divergence: " + div.join("; "));
    return { nums: n, lines: L1 };
  }
  return { build: build };
})();
