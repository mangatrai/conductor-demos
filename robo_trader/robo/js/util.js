// Small helpers shared by the INLINE scripts.
var U = (function () {
  function num(x) { if (x === null || x === undefined || x === "") return null; var n = Number(x); return isNaN(n) ? null : n; }
  function arr(x) { if (x === null || x === undefined) return []; var o = []; for (var i = 0; i < x.length; i++) o.push(x[i]); return o; }
  function keys(x) { var o = []; if (x === null || x === undefined) return o; for (var k in x) o.push(k); return o; }
  function round(n, d) { var f = Math.pow(10, d === undefined ? 2 : d); return Math.round(n * f) / f; }
  function commas(s) { return s.replace(/\B(?=(\d{3})+(?!\d))/g, ","); }
  function money(n) {
    if (n === null) return "n/a";
    var s = Math.abs(n).toFixed(2).split(".");
    return (n < 0 ? "-$" : "$") + commas(s[0]) + "." + s[1];
  }
  function price(n) { return n === null ? "n/a" : "$" + (n >= 1000 ? commas(n.toFixed(2)) : n.toFixed(2)); }
  function pct(n) { return n === null ? "n/a" : (n >= 0 ? "+" : "") + n.toFixed(2) + "%"; }
  function big(n) {
    if (n === null) return "n/a";
    if (n >= 1e12) return "$" + (n / 1e12).toFixed(2) + "T";
    if (n >= 1e9) return "$" + (n / 1e9).toFixed(1) + "B";
    if (n >= 1e6) return "$" + (n / 1e6).toFixed(0) + "M";
    return "$" + n.toFixed(0);
  }
  // Non-null closes from a spark/chart series.
  function closes(series) {
    var out = [], c = series ? arr(series.close) : [];
    for (var i = 0; i < c.length; i++) { var v = num(c[i]); if (v !== null) out.push(v); }
    return out;
  }
  function lastTime(series) {
    var t = series ? arr(series.timestamp) : [];
    return t.length ? num(t[t.length - 1]) * 1000 : null;
  }
  // Rows of a Neon result: results[i].rows
  function rows(results, i) {
    var r = arr(results);
    return r[i] ? arr(r[i].rows) : [];
  }
  // A model's JSON answer: plain JSON, a ```json block, or JSON after some prose. null if none.
  function parseJson(text) {
    if (text && typeof text === "object") return text;
    if (typeof text !== "string") return null;
    var cands = [], m, fence = /```(?:json)?\s*([\s\S]*?)```/gi;
    while ((m = fence.exec(text)) !== null) cands.push(m[1]);
    cands.push(text);
    var a = text.indexOf("{"), b = text.lastIndexOf("}");
    if (a >= 0 && b > a) cands.push(text.substring(a, b + 1));
    for (var i = 0; i < cands.length; i++) {
      try { var v = JSON.parse(cands[i].trim()); if (v && typeof v === "object") return v; } catch (e) {}
    }
    return null;
  }
  // Deep plain copy: values from an earlier task (or a parsed answer) may be host objects that JSON.stringify drops.
  function plain(x, depth) {
    depth = depth || 0;
    if (x === null || x === undefined || depth > 8) return null;
    var t = typeof x;
    if (t === "string" || t === "number" || t === "boolean") return x;
    if (t === "function") return null;
    if (typeof x.length === "number") { var a = []; for (var i = 0; i < x.length; i++) a.push(plain(x[i], depth + 1)); return a; }
    var o = {}; for (var k in x) o[k] = plain(x[k], depth + 1); return o;
  }
  // Text field from a model answer: strings as is, numbers as text, lists joined; empty -> null.
  function text(x) {
    if (x === null || x === undefined) return null;
    if (typeof x === "object") { var p = plain(x); x = typeof p.length === "number" ? p.join("; ") : JSON.stringify(p); }
    var s = String(x).trim();
    return s ? s : null;
  }
  return { parseJson: parseJson, plain: plain, text: text, num: num, arr: arr, keys: keys, round: round, money: money, price: price, pct: pct,
           big: big, closes: closes, lastTime: lastTime, rows: rows };
})();
