// US stock market clock (NYSE regular hours), shared by the INLINE scripts.
// Plain functions only: this file is prepended to other scripts.

var MKT = (function () {
  // NYSE full-day holidays (ET dates).
  var HOLIDAYS = {
    "2026-12-25": 1,
    "2027-01-01": 1, "2027-01-18": 1, "2027-02-15": 1, "2027-03-26": 1,
    "2027-05-31": 1, "2027-06-18": 1, "2027-07-05": 1, "2027-09-06": 1,
    "2027-11-25": 1, "2027-12-24": 1
  };
  // Early closes at 13:00 ET.
  var EARLY = { "2026-12-24": 1, "2027-11-26": 1 };

  function nthSunday(year, month, n) {           // month 0-based, returns day of month
    var d = new Date(Date.UTC(year, month, 1));
    var first = (7 - d.getUTCDay()) % 7 + 1;      // first Sunday
    return first + (n - 1) * 7;
  }
  // ET offset in hours (-4 summer, -5 winter) for a UTC instant.
  function offset(ms) {
    var y = new Date(ms).getUTCFullYear();
    var start = Date.UTC(y, 2, nthSunday(y, 2, 2), 7);   // 2am EST = 07:00 UTC
    var end = Date.UTC(y, 10, nthSunday(y, 10, 1), 6);   // 2am EDT = 06:00 UTC
    return (ms >= start && ms < end) ? -4 : -5;
  }
  function pad(n) { return (n < 10 ? "0" : "") + n; }
  // ET wall clock parts for a UTC instant.
  function et(ms) {
    var d = new Date(ms + offset(ms) * 3600000);
    return { y: d.getUTCFullYear(), m: d.getUTCMonth(), d: d.getUTCDate(), dow: d.getUTCDay(),
             hh: d.getUTCHours(), mm: d.getUTCMinutes(),
             date: d.getUTCFullYear() + "-" + pad(d.getUTCMonth() + 1) + "-" + pad(d.getUTCDate()) };
  }
  // UTC instant for an ET wall time on a given ET date.
  function etToUtc(y, m, d, hh, mm) {
    var guess = Date.UTC(y, m, d, hh, mm);
    return guess - offset(guess + 5 * 3600000) * 3600000;
  }
  function isTradingDay(p) {
    return p.dow !== 0 && p.dow !== 6 && !HOLIDAYS[p.date];
  }
  // Regular session for the ET day containing ms: {open, close} in UTC ms, or null.
  function session(ms) {
    var p = et(ms);
    if (!isTradingDay(p)) return null;
    return { open: etToUtc(p.y, p.m, p.d, 9, 30),
             close: etToUtc(p.y, p.m, p.d, EARLY[p.date] ? 13 : 16, 0),
             date: p.date, early: !!EARLY[p.date] };
  }
  // Is the market open at ms (regular hours)?
  function isOpen(ms) {
    var s = session(ms);
    return !!s && ms >= s.open && ms < s.close;
  }
  // No check in the first 15 minutes after the open (9:30): the first check of a day is at 9:45 ET.
  var FIRST_CHECK_MS = 15 * 60000;
  // First moment >= ms when a check may run: inside regular hours, at least
  // 15 minutes after the open and up to 5 minutes before the close.
  function nextCheckTime(ms) {
    var t = ms;
    for (var i = 0; i < 15; i++) {
      var s = session(t);
      if (s) {
        if (t < s.open + FIRST_CHECK_MS) return s.open + FIRST_CHECK_MS;
        if (t < s.close - 300000) return t;
        if (t <= s.close) return s.close - 300000;   // asked for the last minutes of the day: the last check is 5 min before the close
      }
      var p = et(t);
      t = etToUtc(p.y, p.m, p.d, 0, 0) + 36 * 3600000;   // some time on the next ET day
      var q = et(t);
      t = etToUtc(q.y, q.m, q.d, 0, 0);                    // its midnight
    }
    return t;
  }
  // Regular-session closes in (from, to], oldest first: [{date, close}]
  function closesBetween(from, to) {
    var out = [], t = from;
    for (var i = 0; i < 400 && t <= to; i++) {
      var s = session(t);
      if (s && s.close > from && s.close <= to) out.push({ date: s.date, close: s.close });
      var p = et(t);
      t = etToUtc(p.y, p.m, p.d, 0, 0) + 36 * 3600000;
      var q = et(t);
      t = etToUtc(q.y, q.m, q.d, 0, 0);
    }
    return out;
  }
  // Trading days whose close is in (from, to].
  function tradingDays(from, to) { return to > from ? closesBetween(from, to).length : 0; }
  function fmt(ms) {
    var p = et(ms);
    var days = ["Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat"];
    var months = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
    return days[p.dow] + " " + months[p.m] + " " + p.d + ", " + p.y + " " + pad(p.hh) + ":" + pad(p.mm) + " ET";
  }
  return { offset: offset, et: et, session: session, isOpen: isOpen,
           nextCheckTime: nextCheckTime, closesBetween: closesBetween, tradingDays: tradingDays,
           fmt: fmt };
})();
