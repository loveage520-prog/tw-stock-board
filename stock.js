/* 盤中頁「本益比位階」「個股・大盤」分頁
 * 資料：ws/live.json（全市場報價＋五檔，每 5 分鐘）、ws/pe.json（本益比位階，每天盤後）、ws/news.json（個股新聞）、
 *      ws/groups.json（自訂族群）、ws/idx.json（加權、櫃買）；
 *      點個股時再讀 kline 分支的 f_<代號>.json（本益比週線、EPS、月營收）與 <代號>.json（日 K）
 * 網址：#pe、#stock、#stock-2330、#stock-TAIEX
 */
(function () {
  "use strict";
  var SRC = "https://raw.githubusercontent.com/loveage520-prog/tw-stock-board/kline/k/";
  var NS = "http://www.w3.org/2000/svg";
  var BANDS = [[-1.5, "v1", "便宜"], [-0.5, "v2", "偏低"], [0.5, "v3", "合理"], [1.5, "v4", "偏高"], [Infinity, "v5", "昂貴"]];
  var D = {live: null, pe: null, news: null, groups: null, idx: null}, Q = {}, PE = {}, GRP = [], EXT = [], IND = [];
  var S = {view: "pulse", code: "TAIEX", tab: "k", rng: 5, metric: "pe", mode: "grp", open: null, q: "", peRng: 5, peMode: "grp"};
  var cache = {};
  var RANK_N = 30;  // 本益比排行每張卡片列幾檔
  var $ = function (s, r) { return (r || document).querySelector(s); };
  var get = function (u) { return window["fe" + "tch"](u, {cache: "no-cache"}).then(function (r) { if (!r.ok) throw r.status; return r.json(); }); };
  var esc = function (s) { return String(s == null ? "" : s).replace(/[&<>"]/g, function (c) { return {"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;"}[c]; }); };
  var fmt = function (v, d) { if (v == null || v !== v) return "—"; return Number(v).toLocaleString("en-US", {minimumFractionDigits: d, maximumFractionDigits: d}); };
  var pd = function (v) { return v >= 1000 ? 0 : v >= 100 ? 1 : 2; };
  var pct = function (v, d) { return v == null ? "—" : (v > 0 ? "+" : "") + (v * 100).toFixed(d == null ? 2 : d) + "%"; };
  var cls = function (v) { return v > 0.00005 ? "up" : v < -0.00005 ? "dn" : ""; };
  var arrow = function (v) { return v > 0.00005 ? "▲" : v < -0.00005 ? "▼" : ""; };
  // 台股升降單位：漲跌金額用它取整，避免由四捨五入後的漲跌幅倒推出 -9.99 這種數字
  function tick(p) { return p < 10 ? 0.01 : p < 50 ? 0.05 : p < 100 ? 0.1 : p < 500 ? 0.5 : p < 1000 ? 1 : 5; }
  function chgAmt(p, ch) { if (p == null || ch == null) return null; var t = tick(p), d = p - p / (1 + ch); return Math.round(d / t) * t; }
  // 報價時間：盤中寫幾點幾分，收盤後寫哪一天（程式整理資料的時間對使用者沒有意義）
  function liveT() { var L = D.live; return !L ? "尚無" : L.mode === "收盤" ? L.d.slice(5).replace("-", "/") + " 收盤" : L.mode + " " + L.t; }
  function band(p) { if (p == null) return ["v0", "無法計算"]; for (var i = 0; i < BANDS.length; i++) if (p < BANDS[i][0]) return [BANDS[i][1], BANDS[i][2]]; return ["v5", "昂貴"]; }
  function badge(p, short) { var b = band(p); return '<span class="vb ' + b[0] + '"><b>' + b[1] + "</b>" + (p == null || short ? "" : "<i>" + (p > 0 ? "+" : "") + p.toFixed(2) + "</i>") + "</span>"; }
  function med(a) { a = a.filter(function (x) { return x != null; }).sort(function (x, y) { return x - y; }); if (!a.length) return null; var m = a.length >> 1; return a.length % 2 ? a[m] : (a[m - 1] + a[m]) / 2; }
  function avg(a) { a = a.filter(function (x) { return x != null; }); return a.length ? a.reduce(function (s, x) { return s + x; }, 0) / a.length : null; }
  function svg(tag, at, parent) { var e = document.createElementNS(NS, tag); for (var k in at) e.setAttribute(k, at[k]); if (parent) parent.appendChild(e); return e; }
  function posOf(c, m, r) { var x = PE[c]; if (!x) return null; return m === "pb" ? (r === 3 ? x[6] : x[5]) : (r === 3 ? x[4] : x[3]); }
  var US = {};  // 美股報價（鍵值 US:NVDA）；不混進 Q，台股的家數、平均才不會算進美股
  // 美股產業或題材的成分股（依成交值排序）
  function usGroup(name) {
    var t = ((D.us || {}).th || []).filter(function (x) { return x[1] === name; })[0];
    return (t ? t[2].map(function (s) { return "US:" + s; }) : Object.keys(US).filter(function (c) { return US[c].i === name; }))
      .filter(function (c) { return US[c]; }).sort(function (a, b) { return US[b].a - US[a].a; });
  }
  function nameOf(c) { return (Q[c] && Q[c].n) || (US[c] && US[c].n) || (PE[c] && PE[c][7]) || (c === "TAIEX" ? "加權指數" : c === "OTC" ? "櫃買指數" : c.replace(/^(US|JP|KR):/, "")); }
  function fname(c) { // 跟 kchart.js 同一套檔名：US:NVDA → us_NVDA、JP:8035 → jp_8035
    if (/^US:/.test(c)) return "us_" + c.slice(3).replace("^", "_").replace("/", "-");
    if (/^(JP|KR):/.test(c)) return c.slice(0, 2).toLowerCase() + "_" + c.slice(3);
    return c;
  }
  function file(c) { return SRC + encodeURIComponent(fname(c)) + ".json?v=" + new Date().toISOString().slice(0, 13); }
  function load(name) { if (!cache[name]) cache[name] = get(file(name)).catch(function (e) { delete cache[name]; throw e; }); return cache[name]; }
  function css(n) { return getComputedStyle(document.documentElement).getPropertyValue(n).trim() || "#888"; }

  /* ---------------- 資料 ---------------- */
  function boot() {
    var opt = function (p) { return get(p).catch(function () { return null; }); };
    return Promise.all([opt("ws/live.json"), opt("ws/pe.json"), opt("ws/news.json"), opt("ws/groups.json"), opt("ws/idx.json"), opt("ws/us.json")]).then(function (r) {
      D.live = r[0]; D.pe = r[1]; D.news = r[2]; D.groups = r[3] || {}; D.idx = r[4] || {}; D.us = r[5];
      if (D.us) D.us.r.forEach(function (x) { US["US:" + x[0]] = {c: "US:" + x[0], n: x[1], m: "US", i: x[2], p: x[3], ch: x[4], a: x[5], vr: x[6], r5: x[7], r20: x[8], o: x[9], h: x[10], l: x[11], day: D.us.d, us: 1}; });
      if (D.live && D.live.mode === "盤中" && D.live.t >= "13:30") D.live.mode = "收盤";
      if (D.live) D.live.r.forEach(function (x) { Q[x[0]] = {c: x[0], n: x[1], m: x[2], i: x[3], p: x[4], ch: x[5], o: x[6], h: x[7], l: x[8], v: x[9], a: x[10]}; });
      if (D.pe) PE = D.pe.s;
      var mk = function (name, codes) {
        codes = codes.filter(function (c) { return Q[c] || PE[c]; });
        return {name: name, codes: codes, ch: avg(codes.map(function (c) { return Q[c] && Q[c].ch; })), pos: med(codes.map(function (c) { return posOf(c, "pe", 5); })),
                a: codes.reduce(function (s, c) { return s + ((Q[c] && Q[c].a) || 0); }, 0)};
      };
      GRP = Object.keys(D.groups.custom || {}).map(function (k) { return mk(k, D.groups.custom[k]); });
      EXT = Object.keys(D.groups.more || {}).map(function (k) { return mk(k, D.groups.more[k]); });  // 只供查成分股，不列進位階比較
      var ind = {};
      Object.keys(Q).forEach(function (c) { if (Q[c].m === "ETF") return; var i = Q[c].i || "其他"; (ind[i] = ind[i] || []).push(c); });
      IND = Object.keys(ind).map(function (k) { return mk(k, ind[k]); }).sort(function (a, b) { return b.a - a.a; });
    });
  }

  /* ---------------- 儀表：五色半圓＋指針 ---------------- */
  function gauge(p, st, unit) {
    var W = 300, H = 186, cx = 150, cy = 164, R = 118, w = 20, lo = -3, hi = 3;
    var ang = function (v) { v = Math.max(lo, Math.min(hi, v)); return Math.PI * (1 - (v - lo) / (hi - lo)); };
    var pt = function (a, r) { return [cx + r * Math.cos(a), cy - r * Math.sin(a)]; };
    var arc = function (a0, a1, r) { var p0 = pt(a0, r), p1 = pt(a1, r); return "M" + p0[0].toFixed(1) + "," + p0[1].toFixed(1) + " A" + r + "," + r + " 0 0 1 " + p1[0].toFixed(1) + "," + p1[1].toFixed(1); };
    var edges = [lo, -1.5, -0.5, 0.5, 1.5, hi], s = '<svg class="gauge" viewBox="0 0 ' + W + " " + H + '" role="img" aria-label="本益比位階 ' + (p == null ? "無法計算" : p.toFixed(2)) + '">';
    for (var i = 0; i < 5; i++) s += '<path d="' + arc(ang(edges[i]) - 0.012 * (i > 0), ang(edges[i + 1]) + 0.012 * (i < 4), R) + '" stroke="var(--v' + (i + 1) + ')" stroke-width="' + w + '" fill="none" stroke-linecap="butt"/>';
    if (st) [-1.5, -0.5, 0, 0.5, 1.5].forEach(function (k) {
      var a = ang(k), q = pt(a, R + w / 2 + 12), t = st[0] + k * st[1];
      s += '<text x="' + q[0].toFixed(1) + '" y="' + q[1].toFixed(1) + '" font-size="11" text-anchor="middle" fill="var(--ds-muted)" font-weight="' + (k ? 500 : 700) + '">' + (unit === "pb" ? t.toFixed(2) : t.toFixed(1)) + "</text>";
    });
    s += '<text x="18" y="' + (cy + 16) + '" font-size="13" font-weight="700" fill="var(--v1)">便宜</text><text x="' + (W - 18) + '" y="' + (cy + 16) + '" font-size="13" font-weight="700" fill="var(--v5)" text-anchor="end">昂貴</text>';
    if (p != null) {
      var deg = 90 - (ang(p) * 180 / Math.PI);
      s += '<g class="needle" style="transform-origin:' + cx + "px " + cy + "px;transform:rotate(" + deg.toFixed(1) + 'deg)"><path d="M' + (cx - 5) + "," + cy + " L" + cx + "," + (cy - R + 14) + " L" + (cx + 5) + "," + cy + ' Z" fill="var(--ds-fg)"/></g>';
    }
    s += '<circle cx="' + cx + '" cy="' + cy + '" r="9" fill="var(--ds-fg)"/><circle cx="' + cx + '" cy="' + cy + '" r="4" fill="var(--ds-card)"/></svg>';
    var b = band(p);
    return s + '<div class="gv"><div class="n" style="color:var(--' + (b[0] === "v0" ? "ds-muted" : b[0]) + ')">' + (p == null ? "—" : (p > 0 ? "+" : "") + p.toFixed(2)) + '</div><div class="l" style="color:var(--' + (b[0] === "v0" ? "ds-muted" : b[0]) + ')">' + b[1] + "</div>";
  }

  /* ---------------- 河流圖：本益比（或淨值比）＋五色帶 ---------------- */
  function river(box, dates, vals, st, unit, tipEl) {
    box.innerHTML = "";
    var n = dates.length, W = Math.max(320, box.clientWidth || 600), H = Math.round(Math.min(320, Math.max(220, W * 0.42)));
    var PL = 8, PR = 44, PT = 10, PB = 24, w = W - PL - PR, h = H - PT - PB;
    var xs = vals.filter(function (v) { return v != null && v > 0 && v <= 300; });
    if (!xs.length) { box.innerHTML = '<div class="loading">沒有可以畫的資料（可能長期虧損）</div>'; return; }
    var lo = Math.min.apply(null, xs), hi = Math.max.apply(null, xs);
    if (st) { lo = Math.min(lo, st[0] - 2 * st[1]); hi = Math.max(hi, st[0] + 2 * st[1]); }
    lo = Math.max(0, lo - (hi - lo) * 0.04); hi += (hi - lo) * 0.04;
    var X = function (i) { return PL + (n > 1 ? i / (n - 1) : 0.5) * w; }, Y = function (v) { return PT + (hi - Math.min(hi, Math.max(lo, v))) / (hi - lo) * h; };
    var g = svg("svg", {viewBox: "0 0 " + W + " " + H, class: "river", role: "img", "aria-label": (unit === "pb" ? "股價淨值比" : "本益比") + "河流圖"});
    if (st) {
      var e = [hi, st[0] + 1.5 * st[1], st[0] + 0.5 * st[1], st[0] - 0.5 * st[1], st[0] - 1.5 * st[1], lo];
      for (var i = 0; i < 5; i++) {
        var y0 = Y(e[i]), y1 = Y(e[i + 1]);
        if (y1 > y0) svg("rect", {x: PL, y: y0, width: w, height: y1 - y0, fill: "var(--v" + (5 - i) + ")", style: "fill-opacity:var(--ws-band)"}, g);
      }
      svg("line", {x1: PL, x2: PL + w, y1: Y(st[0]), y2: Y(st[0]), stroke: "var(--ds-fg)", "stroke-dasharray": "4 4", "stroke-opacity": 0.45}, g);
      [1.5, 0.5, 0, -0.5, -1.5].forEach(function (k) { var v = st[0] + k * st[1]; if (v > lo && v < hi) { var t = svg("text", {x: W - PR + 6, y: Y(v) + 4}, g); t.textContent = unit === "pb" ? v.toFixed(2) : v.toFixed(1); } });
    }
    var last = "";
    dates.forEach(function (d, i) { var y = d.slice(0, 4); if (y !== last && i > 0) { svg("line", {x1: X(i), x2: X(i), y1: PT, y2: PT + h, stroke: "var(--ds-line)"}, g); var t = svg("text", {x: X(i) + 3, y: H - 6}, g); t.textContent = y; } last = y; });
    var path = "", pen = false;
    vals.forEach(function (v, i) { if (v == null || v <= 0) { pen = false; return; } path += (pen ? "L" : "M") + X(i).toFixed(1) + "," + Y(v).toFixed(1); pen = true; });
    svg("path", {d: path, fill: "none", stroke: "var(--ds-fg)", "stroke-width": 1.8, "stroke-linejoin": "round"}, g);
    var li = vals.length - 1; while (li > 0 && vals[li] == null) li--;
    if (vals[li] != null) svg("circle", {cx: X(li), cy: Y(vals[li]), r: 4.5, fill: "var(--ds-gold)", stroke: "var(--ds-card)", "stroke-width": 2}, g);
    var cur = svg("line", {y1: PT, y2: PT + h, stroke: "var(--ds-accent)", opacity: 0}, g), dot = svg("circle", {r: 4, fill: "var(--ds-accent)", opacity: 0}, g);
    var move = function (ev) {
      var r = g.getBoundingClientRect(), x = (ev.clientX - r.left) / r.width * W, i = Math.round((x - PL) / w * (n - 1));
      i = Math.max(0, Math.min(n - 1, i)); var v = vals[i];
      cur.setAttribute("x1", X(i)); cur.setAttribute("x2", X(i)); cur.setAttribute("opacity", 0.6);
      if (v != null) { dot.setAttribute("cx", X(i)); dot.setAttribute("cy", Y(v)); dot.setAttribute("opacity", 1); } else dot.setAttribute("opacity", 0);
      if (tipEl) { var p = st && v != null ? (v - st[0]) / st[1] : null, d = dates[i]; tipEl.innerHTML = d.slice(0, 4) + "/" + d.slice(4, 6) + "/" + d.slice(6) + "　" + (unit === "pb" ? "淨值比" : "本益比") + " <b>" + (v == null ? "虧損／無資料" : fmt(v, unit === "pb" ? 2 : 1)) + "</b>　" + (p == null ? "" : badge(Math.round(p * 100) / 100)); }
    };
    g.addEventListener("pointermove", move); g.addEventListener("pointerdown", move);
    g.addEventListener("pointerleave", function () { cur.setAttribute("opacity", 0); dot.setAttribute("opacity", 0); });
    box.appendChild(g);
  }
  function legend() { return '<div class="rv-leg">' + BANDS.map(function (b) { return '<span><i style="background:var(--' + b[1] + ')"></i>' + b[2] + "</span>"; }).join("") + '<span><i style="background:var(--ds-fg)"></i>實際值</span><span><i style="background:var(--ds-gold)"></i>最新</span></div>'; }

  function ixLive(c) { var x = (D.idx || {})[c]; return x ? {p: x[0], ch: x[1], day: x[3], o: x[4], h: x[5], l: x[6]} : null; }

  /* ---------------- 日 K ---------------- */
  // span＝顯示幾個交易日；超過一年改成每週一根，手機上才看得清楚，均線也改用週線算
  function kdraw(box, j, live, leg, span) {
    box.innerHTML = "";
    var d = j.d.slice(), o = j.o.slice(), h = j.h.slice(), l = j.l.slice(), c = j.c_.slice(), v = j.v.slice();
    var added = false, today = new Intl.DateTimeFormat("en-CA", {timeZone: "Asia/Taipei", year: "numeric", month: "2-digit", day: "2-digit"}).format(new Date());
    if (live && live.us) {  // 美股：報價日期比日 K 新才補一根（美東日期，不能拿台灣今天比）
      if (live.p && live.day > d[d.length - 1]) { d.push(live.day); c.push(live.p); o.push(live.o || live.p); h.push(Math.max(live.h || live.p, live.p)); l.push(Math.min(live.l || live.p, live.p)); v.push(live.a ? live.a * 1e8 / live.p / 1e4 : 0); added = true; }
    } else if (live && live.p && ((live.day || (D.live && D.live.d)) === today) && d[d.length - 1] < today && Math.abs(live.p / c[c.length - 1] - 1) < 0.25) {
      d.push(today); c.push(live.p); o.push(live.o || live.p); h.push(Math.max(live.h || live.p, live.p)); l.push(Math.min(live.l || live.p, live.p)); v.push(live.v || 0); added = true;
    }
    var sma = function (n) { var r = [], s = 0; for (var i = 0; i < c.length; i++) { s += c[i]; if (i >= n) s -= c[i - n]; r.push(i >= n - 1 ? s / n : null); } return r; };
    var MA = [[5, "#D9A441"], [20, "#5B4BB7"], [60, "#3C9C94"]].map(function (m) { return [m[0], m[1], sma(m[0])]; });
    span = span || 120;
    var wk = span > 250 && c.length > 250;
    if (wk) {
      var dayN = c.length, from = 0, shown, G = [], key = function (s) { var t = new Date(s + "T00:00:00Z"); return Math.floor((t / 864e5 + 3) / 7); };
      for (var q0 = from; q0 < dayN; q0++) { var kk = key(d[q0]), g0 = G[G.length - 1]; if (!g0 || g0.k !== kk) G.push({k: kk, a: q0, b: q0}); else g0.b = q0; }
      var pick = function (f) { return G.map(f); }, rng = function (arr, x, fn) { return fn.apply(null, arr.slice(x.a, x.b + 1)); };
      var d2 = pick(function (x) { return d[x.b]; }), o2 = pick(function (x) { return o[x.a]; }), c2 = pick(function (x) { return c[x.b]; }),
        h2 = pick(function (x) { return rng(h, x, Math.max); }), l2 = pick(function (x) { return rng(l, x, Math.min); }), v2 = pick(function (x) { return v.slice(x.a, x.b + 1).reduce(function (s, y) { return s + y; }, 0); });
      shown = G.filter(function (x) { return x.b >= dayN - span; }).length;
      var d1 = pick(function (x) { return d[x.a]; });
      d = d2; o = o2; c = c2; h = h2; l = l2; v = v2; added = false;
      MA = [[5, "#D9A441"], [10, "#5B4BB7"], [20, "#3C9C94"]].map(function (m) { return [m[0], m[1], sma(m[0])]; });
    }
    var N = c.length, K = Math.min(wk ? shown : span, N), st = N - K;
    var W = Math.max(320, box.clientWidth || 600), H = Math.round(Math.min(360, Math.max(240, W * 0.5)));
    var PL = 4, PR = 52, PT = 8, H1 = Math.round(H * 0.72) - PT, GAP = 14, H2 = H - PT - H1 - GAP - 18, cw = (W - PL - PR) / K;
    var hi = -Infinity, lo = Infinity, vm = 0;
    for (var i = st; i < N; i++) { hi = Math.max(hi, h[i]); lo = Math.min(lo, l[i]); vm = Math.max(vm, v[i]); MA.forEach(function (m) { if (m[2][i] != null) { hi = Math.max(hi, m[2][i]); lo = Math.min(lo, m[2][i]); } }); }
    var pad = (hi - lo) * 0.06 || 1; hi += pad; lo -= pad;
    var X = function (i) { return PL + (i - st + 0.5) * cw; }, Y = function (x) { return PT + (hi - x) / (hi - lo) * H1; }, y2 = PT + H1 + GAP, VY = function (x) { return y2 + H2 - (vm ? x / vm * H2 : 0); };
    var g = svg("svg", {viewBox: "0 0 " + W + " " + H, class: "kch", role: "img", "aria-label": "日K線圖"});
    for (var k = 0; k <= 4; k++) { var yv = lo + (hi - lo) * k / 4; svg("line", {x1: PL, x2: W - PR, y1: Y(yv), y2: Y(yv), stroke: "var(--ds-line)"}, g); var t = svg("text", {x: W - PR + 6, y: Y(yv) + 4}, g); t.textContent = fmt(yv, pd(yv)); }
    var lastM = "", long = span > 130;
    for (i = st; i < N; i++) {
      var m = d[i].slice(0, 7); if (m !== lastM && i > st + 2 && i < N - 1 && (!long || (Number(d[i].slice(5, 7)) % (span > 250 ? 6 : 3)) === 1)) { var tx = svg("text", {x: X(i), y: H - 4, "text-anchor": "middle"}, g); tx.textContent = long ? d[i].slice(2, 4) + "/" + d[i].slice(5, 7) : d[i].slice(5, 7) + "月"; } lastM = m;
      var upc = c[i] >= o[i], col = upc ? "var(--ds-up)" : "var(--ds-down)", bw = Math.max(1, cw * 0.66);
      svg("line", {x1: X(i), x2: X(i), y1: Y(h[i]), y2: Y(l[i]), stroke: col}, g);
      svg("rect", {x: X(i) - bw / 2, y: Y(Math.max(o[i], c[i])), width: bw, height: Math.max(1, Math.abs(Y(o[i]) - Y(c[i]))), fill: col}, g);
      svg("rect", {x: X(i) - bw / 2, y: VY(v[i]), width: bw, height: y2 + H2 - VY(v[i]), fill: col, opacity: 0.55}, g);
    }
    MA.forEach(function (mm) { var p = "", pen = false; for (var i = st; i < N; i++) { var x = mm[2][i]; if (x == null) { pen = false; continue; } p += (pen ? "L" : "M") + X(i).toFixed(1) + "," + Y(x).toFixed(1); pen = true; } svg("path", {d: p, fill: "none", stroke: mm[1], "stroke-width": 1.3}, g); });
    var cur = svg("line", {y1: PT, y2: y2 + H2, stroke: "var(--ds-muted)", "stroke-dasharray": "3 3", opacity: 0}, g);
    var info = function (i) {
      var pc = added && i === N - 1 && live.ch != null ? live.ch : i > 0 ? c[i] / c[i - 1] - 1 : null, nd = pd(c[i]);
      leg.innerHTML = '<span class="mu">' + (wk ? "週K " + d1[i].slice(2).replace(/-/g, "/") + "–" + d[i].slice(5).replace("-", "/") : d[i]) + '</span><span>開 ' + fmt(o[i], nd) + '</span><span>高 ' + fmt(h[i], nd) + '</span><span>低 ' + fmt(l[i], nd) + '</span><span>收 <b class="' + cls(pc) + '">' + fmt(c[i], nd) + " " + pct(pc) + "</b></span>" + (v[i] ? "<span>量 " + fmt(v[i], 0) + (j.vu || "張") + "</span>" : "") +
        MA.map(function (mm) { return '<span style="color:' + mm[1] + '">' + (wk ? "週MA" : "MA") + mm[0] + " " + fmt(mm[2][i], nd) + "</span>"; }).join("");
    };
    var move = function (ev) { var r = g.getBoundingClientRect(), x = (ev.clientX - r.left) / r.width * W, i = st + Math.floor((x - PL) / cw); i = Math.max(st, Math.min(N - 1, i)); cur.setAttribute("x1", X(i)); cur.setAttribute("x2", X(i)); cur.setAttribute("opacity", 1); info(i); };
    g.addEventListener("pointermove", move); g.addEventListener("pointerdown", move);
    g.addEventListener("pointerleave", function () { cur.setAttribute("opacity", 0); info(N - 1); });
    box.appendChild(g); info(N - 1);
  }

  /* ---------------- 營收長條＋年增率 ---------------- */
  function revChart(box, rev) {
    box.innerHTML = "";
    var n = rev.length, W = Math.max(320, box.clientWidth || 600), H = Math.round(Math.min(300, Math.max(210, W * 0.4)));
    var PL = 46, PR = 42, PT = 22, PB = 24, w = W - PL - PR, h = H - PT - PB, bw = w / n;
    var vm = Math.max.apply(null, rev.map(function (r) { return r[1]; })) / 1e5, ys = rev.map(function (r) { return r[2]; }).filter(function (x) { return x != null; });
    var ylo = Math.min(0, Math.min.apply(null, ys.concat([0]))), yhi = Math.max(10, Math.max.apply(null, ys.concat([0])));
    var g = svg("svg", {viewBox: "0 0 " + W + " " + H, class: "kch", role: "img", "aria-label": "月營收"});
    var Y = function (x) { return PT + h - x / vm * h; }, YY = function (x) { return PT + (yhi - x) / (yhi - ylo) * h; };
    for (var k = 0; k <= 3; k++) { var v = vm * k / 3; svg("line", {x1: PL, x2: PL + w, y1: Y(v), y2: Y(v), stroke: "var(--ds-line)"}, g); var t = svg("text", {x: PL - 6, y: Y(v) + 4, "text-anchor": "end"}, g); t.textContent = fmt(v, v >= 100 ? 0 : 1); }
    var t2 = svg("text", {x: PL - 6, y: 10, "text-anchor": "end"}, g); t2.textContent = "億元";
    rev.forEach(function (r, i) {
      svg("rect", {x: PL + i * bw + bw * 0.15, y: Y(r[1] / 1e5), width: bw * 0.7, height: PT + h - Y(r[1] / 1e5), fill: "var(--ds-accent)", opacity: i === n - 1 ? 0.95 : 0.55, rx: 2}, g);
      if (r[0].slice(5) === "01" || r[0].slice(5) === "07") { var tx = svg("text", {x: PL + i * bw + bw / 2, y: H - 6, "text-anchor": "middle"}, g); tx.textContent = r[0].slice(2, 4) + "/" + r[0].slice(5); }
    });
    var p = "", pen = false;
    rev.forEach(function (r, i) { if (r[2] == null) { pen = false; return; } p += (pen ? "L" : "M") + (PL + i * bw + bw / 2).toFixed(1) + "," + YY(r[2]).toFixed(1); pen = true; });
    svg("line", {x1: PL, x2: PL + w, y1: YY(0), y2: YY(0), stroke: "var(--ds-gold)", "stroke-dasharray": "3 3", opacity: 0.6}, g);
    svg("path", {d: p, fill: "none", stroke: "var(--ds-gold)", "stroke-width": 2}, g);
    [ylo, 0, yhi].forEach(function (x) { var t = svg("text", {x: PL + w + 6, y: YY(x) + 4}, g); t.textContent = Math.round(x) + "%"; });
    box.appendChild(g);
  }
  function lineChart(box, dates, vals, label, color) {
    box.innerHTML = "";
    var xs = vals.filter(function (v) { return v != null; });
    if (!xs.length) { box.innerHTML = '<div class="loading">沒有資料</div>'; return; }
    var n = dates.length, W = Math.max(320, box.clientWidth || 600), H = Math.round(Math.min(280, Math.max(200, W * 0.38)));
    var PL = 8, PR = 48, PT = 10, PB = 24, w = W - PL - PR, h = H - PT - PB, lo = Math.min.apply(null, xs.concat([0])), hi = Math.max.apply(null, xs);
    var pad = (hi - lo) * 0.08 || 1; hi += pad; lo = lo < 0 ? lo - pad : lo;
    var X = function (i) { return PL + i / Math.max(1, n - 1) * w; }, Y = function (v) { return PT + (hi - v) / (hi - lo) * h; };
    var g = svg("svg", {viewBox: "0 0 " + W + " " + H, class: "kch", role: "img", "aria-label": label});
    for (var k = 0; k <= 3; k++) { var v = lo + (hi - lo) * k / 3; svg("line", {x1: PL, x2: PL + w, y1: Y(v), y2: Y(v), stroke: "var(--ds-line)"}, g); var t = svg("text", {x: PL + w + 6, y: Y(v) + 4}, g); t.textContent = fmt(v, 2); }
    if (lo < 0) svg("line", {x1: PL, x2: PL + w, y1: Y(0), y2: Y(0), stroke: "var(--ds-fg)", opacity: 0.4}, g);
    var last = "";
    dates.forEach(function (d, i) { var y = d.slice(0, 4); if (y !== last && i > 0) { var t = svg("text", {x: X(i) + 3, y: H - 6}, g); t.textContent = y; svg("line", {x1: X(i), x2: X(i), y1: PT, y2: PT + h, stroke: "var(--ds-line)"}, g); } last = y; });
    var p = "", pen = false;
    vals.forEach(function (v, i) { if (v == null) { pen = false; return; } p += (pen ? "L" : "M") + X(i).toFixed(1) + "," + Y(v).toFixed(1); pen = true; });
    svg("path", {d: p, fill: "none", stroke: color || "var(--ds-accent)", "stroke-width": 2, "stroke-linejoin": "round"}, g);
    box.appendChild(g);
  }

  /* ================= 本益比位階分頁 ================= */
  function renderPE(root) {
    var P = D.pe;
    if (!P) { root.innerHTML = '<div class="ws"><div class="card loading">本益比資料還在建立中（每天盤後更新），請稍後再看。</div></div>'; return; }
    var m = P.mkt, r = S.peRng, st = r === 3 ? m.st3 : m.st5, p = r === 3 ? m.pos3 : m.pos5;
    var dd = r === 3 ? m.d.slice(-157) : m.d, vv = r === 3 ? m.pe.slice(-157) : m.pe;
    var segR = '<div class="seg" role="group" aria-label="期間">' + [5, 3].map(function (y) { return '<button data-perng="' + y + '" class="' + (r === y ? "on" : "") + '">' + y + " 年</button>"; }).join("") + "</div>";
    var html = '<div class="ws"><div class="pe-hero"><div class="card"><h2>大盤本益比位階 <small>上市・' + r + ' 年</small></h2>' + gauge(p, st, "pe") +
      '<div class="s">目前本益比 <b>' + fmt(m.now, 2) + "</b> 倍" + (st ? "・" + r + " 年平均 " + fmt(st[0], 2) : "") + "</div></div></div>" +
      '<div class="card"><div class="rv-head"><h2>大盤本益比河流圖 <small>每週一點，' + P.date.slice(0, 4) + "/" + P.date.slice(4, 6) + "/" + P.date.slice(6) + ' 資料</small></h2><span class="sp"></span>' + segR + "</div>" +
      '<div class="rv-tip" id="peTip">在圖上移動可查看每一週的數值</div><div id="peMk"></div>' + legend() + "</div></div>";
    // 選股排行
    var all = Object.keys(PE).filter(function (c) { return PE[c][0] != null && PE[c][0] <= 100; }), liq = function (c) { return Q[c] && Q[c].a >= 0.5; };
    var pos = function (c) { var p = posOf(c, "pe", r); return p != null && Math.abs(p) <= 5 ? p : null; };  // 位階超過 ±5 多半是獲利驟變，不列入排行
    var lists = [
      ["位階最便宜", "有獲利、本益比 100 倍以下、成交值 0.5 億以上", all.filter(function (c) { return liq(c) && pos(c) != null; }).sort(function (a, b) { return pos(a) - pos(b); })],
      ["位階最昂貴", "有獲利、本益比 100 倍以下、成交值 0.5 億以上", all.filter(function (c) { return liq(c) && pos(c) != null; }).sort(function (a, b) { return pos(b) - pos(a); })],
      ["殖利率最高", "有獲利、成交值 0.5 億以上（排除 15% 以上的特殊配息）", all.filter(function (c) { return liq(c) && PE[c][2] != null && PE[c][2] <= 15; }).sort(function (a, b) { return PE[b][2] - PE[a][2]; })],
      ["成交值排行的位階", "今日資金最集中的股票", Object.keys(Q).sort(function (a, b) { return Q[b].a - Q[a].a; })]
    ];
    html += '<div class="pe-rank">' + lists.map(function (L, li) {
      return '<div class="card"><h3>' + L[0] + ' <small>前 ' + Math.min(RANK_N, L[2].length) + ' 檔</small></h3><div class="sub">' + L[1] + '</div><div class="rkl">' + L[2].slice(0, RANK_N).map(function (c, i) {
        var q = Q[c] || {}, right = li === 2 ? '<span class="vb v0"><b>' + fmt(PE[c][2], 2) + "%</b></span>" : badge(pos(c));
        return '<div class="rk" data-sc="' + c + '"><span class="i">' + (i + 1) + '</span><span class="nm">' + esc(nameOf(c)) + "<small>" + c + '</small></span><span class="px"><b>' + fmt(q.p, pd(q.p || 0)) + '</b><br><span class="' + cls(q.ch) + '">' + pct(q.ch) + "</span></span>" + right + "</div>";
      }).join("") + "</div></div>";
    }).join("") + "</div>";
    // 族群位階
    var gl = (S.peMode === "ind" ? IND : GRP).filter(function (g) { return g.pos != null; }).slice().sort(function (a, b) { return a.pos - b.pos; });
    html += '<div class="card pe-grp"><div class="rv-head"><h2>族群位階 <small>族群內個股 5 年位階的中位數，由便宜排到昂貴；點一下看成分股</small></h2><span class="sp"></span>' +
      '<div class="seg">' + [["grp", "自訂族群"], ["ind", "產業"]].map(function (x) { return '<button data-pemode="' + x[0] + '" class="' + (S.peMode === x[0] ? "on" : "") + '">' + x[1] + "</button>"; }).join("") + "</div></div>" +
      '<div class="gl">' + gl.map(function (g) { return '<button class="gi" data-og="' + esc((S.peMode === "ind" ? "i:" : "g:") + g.name) + '"><span class="nm">' + esc(g.name) + "<small>" + g.codes.length + ' 檔・<span class="' + cls(g.ch) + '">' + pct(g.ch) + "</span></small></span>" + badge(g.pos) + "</button>"; }).join("") + "</div></div>";
    html += '<p class="note">本益比＝收盤價 ÷ 近四季 EPS（證交所、櫃買中心每日公布，不是預估值）。位階＝（目前本益比 − 期間平均）÷ 標準差；五色帶為平均 ±0.5、±1.5 個標準差。大盤本益比是上市公司總市值 ÷ 總獲利自行計算（股數用目前實收資本額估算、虧損公司不計），和官方數字會有些微差距。位階只表示和自己過去比貴或便宜，不是買賣建議；景氣循環股獲利高峰時本益比反而偏低，要搭配營收與獲利趨勢判斷。</p></div>';
    root.innerHTML = html;
    river($("#peMk", root), dd, vv, st, "pe", $("#peTip", root));
  }

  /* ================= 個股・大盤分頁 ================= */
  function groupRows(codes, gch) {
    codes = codes.slice().sort(function (a, b) { return ((Q[b] && Q[b].a) || 0) - ((Q[a] && Q[a].a) || 0); });
    return '<table class="mt"><thead><tr><th>股票</th><th>股價</th><th>漲跌幅</th>' + (gch != null ? "<th>相對</th>" : "") + "<th>位階</th></tr></thead><tbody>" + codes.map(function (c) {
      var q = Q[c] || {}, rel = gch != null && q.ch != null ? q.ch - gch : null;
      return '<tr data-sc="' + c + '" class="' + (S.code === c ? "on" : "") + '"><td><b>' + esc(nameOf(c)) + "</b><small>" + c + "</small></td><td>" + fmt(q.p, pd(q.p || 0)) + '</td><td class="' + cls(q.ch) + '">' + pct(q.ch) + "</td>" +
        (gch != null ? '<td class="' + cls(rel) + '">' + pct(rel) + "</td>" : "") + "<td>" + badge(posOf(c, "pe", 5), true) + "</td></tr>";
    }).join("") + "</tbody></table>";
  }
  function leftList() {
    var q = S.q.trim();
    if (q) {
      var hit = Object.keys(Object.assign({}, PE, Q)).filter(function (c) { return c.indexOf(q) === 0 || nameOf(c).indexOf(q) >= 0; }).slice(0, 60);
      return hit.length ? groupRows(hit, null) : '<div class="loading">找不到「' + esc(q) + "」</div>";
    }
    if (S.mode === "amt") return groupRows(Object.keys(Q).sort(function (a, b) { return Q[b].a - Q[a].a; }).slice(0, 60), null);
    var gl = S.mode === "ind" ? IND : GRP, pre = S.mode === "ind" ? "i:" : "g:";
    return gl.map(function (g) {
      var open = S.open === pre + g.name;
      return '<button class="gh' + (open ? " open" : "") + '" data-og="' + esc(pre + g.name) + '" aria-expanded="' + open + '"><span class="nm">' + esc(g.name) + "<small>" + g.codes.length + " 檔・成交 " + fmt(g.a, 0) + ' 億</small></span><span class="ch ' + cls(g.ch) + '">' + pct(g.ch) + "</span>" + badge(g.pos, true) + "</button>" + (open ? groupRows(g.codes, g.ch) : "");
    }).join("");
  }
  function renderStockShell(root) {
    var ix = D.idx || {};
    var ixRow = function (k, n) { var x = ix[k] || []; return '<div class="ix' + (S.code === k ? " on" : "") + '" data-sc="' + k + '"><b style="flex:1">' + n + '</b><span>' + fmt(x[0], 2) + '</span><span class="' + cls(x[1]) + '" style="width:64px;text-align:right">' + pct(x[1]) + "</span></div>"; };
    root.innerHTML = '<div class="ws"><div class="wsg">' +
      '<aside class="card wsl" aria-label="選股"><div class="hd"><input id="wsQ" type="search" placeholder="搜尋代號或名稱，例如 2330、台積電" value="' + esc(S.q) + '" autocomplete="off">' +
      '<div class="seg" role="group">' + [["grp", "自訂族群"], ["ind", "產業"], ["amt", "成交值"]].map(function (x) { return '<button data-mode="' + x[0] + '" class="' + (S.mode === x[0] ? "on" : "") + '">' + x[1] + "</button>"; }).join("") + "</div></div>" +
      '<div class="lst">' + ixRow("TAIEX", "加權指數") + ixRow("OTC", "櫃買指數") + '<div id="wsL">' + leftList() + "</div></div></aside>" +
      '<section class="card wsm" id="wsM" aria-live="polite"></section><aside class="card wsr" id="wsR"></aside></div>' +
      '<p class="note">報價每 5 分鐘更新（' + esc(D.live ? liveT() : "尚無") + "）；五檔是更新當下的快照。本益比位階每天盤後更新。新聞來源：鉅亨網。</p></div>";
    var inp = $("#wsQ", root);
    inp.addEventListener("input", function () { S.q = inp.value; $("#wsL", root).innerHTML = leftList(); });
    renderDetail();
  }

  function renderDetail() {
    var M = $("#wsM"), R = $("#wsR");
    if (!M) return;
    var c = S.code, isIx = c === "TAIEX" || c === "OTC";
    document.querySelectorAll(".wsl [data-sc]").forEach(function (e) { e.classList.toggle("on", e.dataset.sc === c); });
    var tabs = isIx ? [["k", "K 線"], ["pe", "本益比位階"], ["news", "市場新聞"]] : [["k", "K 線"], ["pe", "本益比位階"], ["rev", "營收"], ["eps", "盈餘"], ["news", "新聞"]];
    if (!tabs.some(function (t) { return t[0] === S.tab; })) S.tab = "k";
    var head;
    if (isIx) {
      var x = (D.idx || {})[c] || [], L = D.live ? D.live.r.filter(function (r) { return c === "TAIEX" ? r[2] === "上市" : r[2] === "上櫃"; }) : [];
      var up = L.filter(function (r) { return r[5] > 0; }).length, dn = L.filter(function (r) { return r[5] < 0; }).length, amt = L.reduce(function (s, r) { return s + r[10]; }, 0);
      head = '<div class="top"><div class="idn"><b>' + (c === "TAIEX" ? "加權指數" : "櫃買指數") + '</b><span class="cd">' + (c === "TAIEX" ? "上市" : "上櫃") + "</span></div>" +
        '<div class="pxl"><span class="p ' + cls(x[1]) + '">' + fmt(x[0], 2) + '</span><span class="c ' + cls(x[1]) + '">' + arrow(x[1]) + pct(x[1]) + '</span><span class="mu">' + esc(x[2] || "") + "</span></div>" +
        '<div class="stats"><div><span>上漲家數</span><b class="up">' + up + '</b></div><div><span>下跌家數</span><b class="dn">' + dn + "</b></div><div><span>成交值（估）</span><b>" + fmt(amt, 0) + " 億</b></div><div><span>大盤本益比</span><b>" + (c === "TAIEX" && D.pe ? fmt(D.pe.mkt.now, 2) : "—") + "</b></div></div></div>";
    } else {
      var q = Q[c] || {}, pe = PE[c] || [];
      head = '<div class="top"><div class="idn"><b>' + esc(nameOf(c)) + '</b><span class="cd">' + c + "</span></div>" +
        '<div class="tags">' + [q.m, q.i].filter(Boolean).map(function (t) { return '<span class="tag">' + esc(t) + "</span>"; }).join("") + (pe.length ? badge(pe[3]) : "") + "</div>" +
        '<div class="pxl"><span class="p ' + cls(q.ch) + '">' + fmt(q.p, pd(q.p || 0)) + '</span><span class="c ' + cls(q.ch) + '">' + arrow(q.ch) + (q.p != null && q.ch != null ? fmt(chgAmt(q.p, q.ch), q.p >= 1000 ? 0 : 2) + "（" + pct(q.ch) + "）" : "—") + '</span><span class="mu">' + esc(D.live ? D.live.t : "") + "</span></div>" +
        '<div class="stats"><div><span>本益比</span><b>' + (pe[0] != null ? fmt(pe[0], 2) : pe.length ? "虧損" : "—") + "</b></div><div><span>股價淨值比</span><b>" + fmt(pe[1], 2) + "</b></div><div><span>殖利率</span><b>" + (pe[2] != null ? fmt(pe[2], 2) + "%" : "—") + "</b></div><div><span>成交值</span><b>" + (q.a != null ? fmt(q.a, 2) + " 億" : "—") + "</b></div></div></div>";
    }
    M.innerHTML = head + '<div class="tabs2" role="tablist">' + tabs.map(function (t) { return '<button role="tab" data-tab="' + t[0] + '" class="' + (S.tab === t[0] ? "on" : "") + '" aria-selected="' + (S.tab === t[0]) + '">' + t[1] + "</button>"; }).join("") + '</div><div class="pane" id="wsP"></div>';
    renderPane();
    renderRight();
  }

  function renderPane() {
    var P = $("#wsP"), c = S.code, isIx = c === "TAIEX" || c === "OTC";
    if (!P) return;
    var t = S.tab;
    if (t === "k") {
      P.innerHTML = '<div class="kleg" id="wsKl"></div><div id="wsK"><div class="loading">讀取日 K…</div></div><div class="lk" style="margin-top:10px"><button class="pri" data-kfull="1">完整技術線圖（KD・MACD・RSI）</button></div>';
      load(c).then(function (j) { if (S.code === c && S.tab === "k") kdraw($("#wsK"), j, Q[c] || (isIx && (D.idx || {})[c] ? ixLive(c) : null), $("#wsKl")); }).catch(function () { $("#wsK").innerHTML = '<div class="loading">這檔還沒有日 K 資料</div>'; });
      return;
    }
    if (t === "news") {
      var N = D.news || {news: {}, s: {}, mkt: []}, ids = isIx ? N.mkt : (N.s[c] || []);
      var lis = ids.map(function (id) {
        var x = N.news[id]; if (!x) return "";
        var tm = new Intl.DateTimeFormat("zh-TW", {timeZone: "Asia/Taipei", month: "2-digit", day: "2-digit", hour: "2-digit", minute: "2-digit", hour12: false}).format(new Date(x[0] * 1000));
        var rel = (x[3] || []).filter(function (k) { return k !== c && (Q[k] || PE[k]); }).slice(0, 4);
        return '<li><span class="tm">' + tm + '</span><a href="https://news.cnyes.com/news/id/' + id + '" target="_blank" rel="noopener">' + esc(x[1]) + "</a>" +
          (rel.length ? '<span class="rel">' + rel.map(function (k) { return '<button data-sc="' + k + '">' + esc(nameOf(k)) + "</button>"; }).join("") + "</span>" : "") + (x[2] ? "<p>" + esc(x[2]) + "</p>" : "") + "</li>";
      }).join("");
      P.innerHTML = (lis ? '<ul class="nl">' + lis + "</ul>" : '<div class="loading">最近 10 天鉅亨網沒有標註這檔的新聞</div>') +
        (isIx ? "" : '<div class="lk" style="margin-top:12px"><a href="https://tw.stock.yahoo.com/quote/' + c + '/news" target="_blank" rel="noopener">Yahoo 股市新聞</a><a href="https://www.cnyes.com/twstock/' + c + '" target="_blank" rel="noopener">鉅亨網個股頁</a></div>');
      return;
    }
    if (t === "pe" && isIx) {
      if (c !== "TAIEX" || !D.pe) { P.innerHTML = '<div class="loading">目前只計算上市（加權指數）的大盤本益比</div>'; return; }
      var m = D.pe.mkt, r = S.rng, st = r === 3 ? m.st3 : m.st5;
      P.innerHTML = peHead(r === 3 ? m.pos3 : m.pos5, m.now, st, "pe", false) + '<div class="rv-tip" id="wsTip">在圖上移動可查看每一週的數值</div><div id="wsRv"></div>' + legend();
      river($("#wsRv"), r === 3 ? m.d.slice(-157) : m.d, r === 3 ? m.pe.slice(-157) : m.pe, st, "pe", $("#wsTip"));
      return;
    }
    P.innerHTML = '<div class="loading">讀取資料…</div>';
    load("f_" + c).then(function (f) {
      if (S.code !== c || S.tab !== t) return;
      if (t === "pe") {
        var r = S.rng, mt = S.metric, k = mt + r, st = f.st[k], cut = r === 3 ? -157 : 0;
        var vals = (mt === "pb" ? f.pb : f.pe).slice(cut), dates = f.d.slice(cut), now = (PE[c] || [])[mt === "pb" ? 1 : 0];
        P.innerHTML = peHead(st && now != null ? (now - st[0]) / st[1] : null, now, st, mt, true) + '<div class="rv-tip" id="wsTip">在圖上移動可查看每一週的數值</div><div id="wsRv"></div>' + legend() +
          '<p class="note">' + (mt === "pb" ? "淨值比適合虧損、金融或景氣循環股；" : "本益比用近四季 EPS 計算，虧損期間沒有數值（圖上斷開）；") + "五色帶＝" + r + " 年平均 ±0.5、±1.5 個標準差。</p>";
        river($("#wsRv"), dates, vals, st, mt, $("#wsTip"));
      } else if (t === "rev") {
        var rv = f.rev || [];
        if (!rv.length) { P.innerHTML = '<div class="loading">沒有月營收資料</div>'; return; }
        var lastR = rv[rv.length - 1];
        P.innerHTML = '<div class="rv-now"><span>' + lastR[0].replace("-", " 年 ") + ' 月營收</span><b>' + fmt(lastR[1] / 1e5, 2) + ' 億</b><span class="' + cls(lastR[2]) + '">年增 ' + (lastR[2] == null ? "—" : (lastR[2] > 0 ? "+" : "") + lastR[2].toFixed(1) + "%") + "</span></div>" +
          '<div id="wsRc"></div><div class="rv-leg"><span><i style="background:var(--ds-accent)"></i>月營收（億元，左軸）</span><span><i style="background:var(--ds-gold)"></i>年增率（右軸）</span></div>' +
          '<div class="tw-scroll"><table class="tbl"><thead><tr><th>月份</th><th>營收（億）</th><th>月增</th><th>年增</th></tr></thead><tbody>' +
          rv.slice().reverse().slice(0, 13).map(function (x, i, a) { var pv = a[i + 1], mom = pv ? x[1] / pv[1] - 1 : null; return "<tr><td>" + x[0] + "</td><td>" + fmt(x[1] / 1e5, 2) + '</td><td class="' + cls(mom) + '">' + pct(mom, 1) + '</td><td class="' + cls(x[2]) + '">' + (x[2] == null ? "—" : (x[2] > 0 ? "+" : "") + x[2].toFixed(1) + "%") + "</td></tr>"; }).join("") +
          '</tbody></table></div><p class="note">資料來源：公開資訊觀測站每月營收（每月 10 日前公布上個月）。</p>';
        revChart($("#wsRc"), rv);
      } else if (t === "eps") {
        var eps = f.eps || [], ok = eps.filter(function (x) { return x != null; });
        if (!ok.length) { P.innerHTML = '<div class="loading">無法計算（沒有本益比資料或長期虧損）</div>'; return; }
        var steps = [], prev = null;
        f.d.forEach(function (d, i) { var e = eps[i]; if (e != null && (prev == null || Math.abs(e / prev - 1) > 0.04)) { steps.push([d, e]); prev = e; } });
        P.innerHTML = '<div class="rv-now"><span>近四季 EPS（最新）</span><b>' + fmt(ok[ok.length - 1], 2) + " 元</b>" + (ok.length > 52 ? '<span class="' + cls(ok[ok.length - 1] / ok[ok.length - 53] - 1) + '">一年前 ' + fmt(ok[ok.length - 53], 2) + "</span>" : "") + "</div>" +
          '<div id="wsEc"></div><div class="tw-scroll"><table class="tbl"><thead><tr><th>開始日期（約）</th><th>近四季 EPS</th><th>變化</th></tr></thead><tbody>' +
          steps.slice().reverse().slice(0, 10).map(function (s, i, a) { var pv = a[i + 1], ch = pv ? s[1] / pv[1] - 1 : null; return "<tr><td>" + s[0].slice(0, 4) + "/" + s[0].slice(4, 6) + "/" + s[0].slice(6) + "</td><td>" + fmt(s[1], 2) + '</td><td class="' + cls(ch) + '">' + pct(ch, 1) + "</td></tr>"; }).join("") +
          '</tbody></table></div><p class="note">近四季 EPS 由「收盤價 ÷ 本益比」回推（上櫃股用每股股利 ÷ 殖利率回推股價），每次公布新財報後跳一階；只供看獲利趨勢，精確數字請以財報為準。</p>';
        lineChart($("#wsEc"), f.d, eps, "近四季 EPS", "var(--ds-gold)");
      }
    }).catch(function () { P.innerHTML = '<div class="loading">這檔還沒有本益比與營收資料（每天盤後建立）</div>'; });
  }
  function peHead(p, now, st, mt, sw) {
    var seg = function (key, opts, cur) { return '<div class="seg">' + opts.map(function (o) { return '<button data-' + key + '="' + o[0] + '" class="' + (String(cur) === String(o[0]) ? "on" : "") + '">' + o[1] + "</button>"; }).join("") + "</div>"; };
    return '<div class="rv-head">' + (sw ? seg("metric", [["pe", "本益比"], ["pb", "淨值比"]], S.metric) : "") + seg("rng", [[5, "5 年"], [3, "3 年"]], S.rng) + '<span class="sp"></span></div>' +
      '<div class="rv-now"><span>' + (mt === "pb" ? "淨值比" : "本益比") + "</span><b>" + (now == null ? (mt === "pe" ? "虧損" : "—") : fmt(now, 2) + " 倍") + "</b>" + (st ? '<span class="mu">平均 ' + fmt(st[0], 2) + "・標準差 " + fmt(st[1], 2) + "</span>" : '<span class="mu">歷史資料不足，無法計算位階</span>') + badge(p == null ? null : Math.round(p * 100) / 100) + "</div>";
  }

  function renderRight() {
    var R = $("#wsR"), c = S.code, isIx = c === "TAIEX" || c === "OTC";
    if (!R) return;
    var g;
    if (isIx) {
      var m = D.pe && c === "TAIEX" ? D.pe.mkt : null, L = D.live ? D.live.r.filter(function (r) { return c === "TAIEX" ? r[2] === "上市" : r[2] === "上櫃"; }) : [];
      var up = L.filter(function (r) { return r[5] > 0; }).length, dn = L.filter(function (r) { return r[5] < 0; }).length, fl = L.length - up - dn;
      g = '<div class="sec"><h3>大盤評價 <small>5 年本益比位階</small></h3>' + (m ? gauge(m.pos5, m.st5, "pe") + '<div class="s">本益比 ' + fmt(m.now, 2) + " 倍・平均 " + fmt(m.st5 && m.st5[0], 2) + "</div></div>" : '<div class="loading">只計算上市大盤</div>') + "</div>" +
        '<div class="sec"><h3>漲跌家數 <small>' + esc(D.live ? D.live.t : "") + "</small></h3>" + (L.length ? '<div class="ratio"><div style="background:var(--ds-up);flex:' + up + '">漲 ' + up + '</div><div style="background:var(--ds-muted);flex:' + Math.max(fl, 1) + '">平 ' + fl + '</div><div style="background:var(--ds-down);flex:' + dn + '">跌 ' + dn + "</div></div>" : '<div class="mu">尚無資料</div>') + "</div>" +
        '<div class="sec"><h3>連結</h3><div class="lk"><button class="pri" data-kfull="1">完整技術線圖</button><a href="https://tw.stock.yahoo.com/quote/' + (c === "TAIEX" ? "%5ETWII" : "%5ETWOII") + '" target="_blank" rel="noopener">Yahoo 股市</a></div></div>';
    } else {
      var q = Q[c] || {}, pe = PE[c] || [], ref = q.p != null && q.ch != null ? q.p / (1 + q.ch) : null, nd = pd(q.p || 0), bk = D.live && D.live.book && D.live.book[c];
      var usePb = pe.length && pe[0] == null && pe[5] != null;
      g = '<div class="sec"><h3>' + (usePb ? "淨值比位階" : "本益比位階") + " <small>5 年" + (usePb ? "（虧損改看淨值比）" : "") + "</small></h3>" + gauge(usePb ? pe[5] : pe[3], null, usePb ? "pb" : "pe") + '<div class="s">' + (pe.length ? (usePb ? "淨值比 " + fmt(pe[1], 2) : "本益比 " + fmt(pe[0], 2) + " 倍") : "沒有本益比資料") + "</div></div></div>" +
        '<div class="sec"><h3>即時 <small>' + esc(D.live ? liveT() : "") + '</small></h3><div class="kv">' +
        [["開盤", q.o], ["最高", q.h], ["最低", q.l], ["昨收", ref]].map(function (x) { return "<div><span>" + x[0] + '</span><b class="' + (x[1] != null && ref ? cls(x[1] / ref - 1) : "") + '">' + fmt(x[1], nd) + "</b></div>"; }).join("") +
        "<div><span>成交量</span><b>" + fmt(q.v, 0) + " 張</b></div><div><span>成交值</span><b>" + (q.a != null ? fmt(q.a, 2) + " 億" : "—") + "</b></div></div></div>";
      if (bk && bk[0].length + bk[2].length) {
        var mx = Math.max.apply(null, bk[1].concat(bk[3]).concat([1])), sa = bk[1].reduce(function (s, x) { return s + x; }, 0), sb = bk[3].reduce(function (s, x) { return s + x; }, 0), rows = "";
        for (var i = 0; i < 5; i++) {
          var bv = bk[3][i], bp = bk[2][i], av = bk[1][i], ap = bk[0][i];
          rows += '<tr><td class="bv">' + (bv != null ? '<span class="bar" style="right:0;width:' + (bv / mx * 100).toFixed(0) + '%;background:var(--ds-up)"></span>' + fmt(bv, 0) : "") + '</td><td class="bp ' + (bp && ref ? cls(bp / ref - 1) : "") + '">' + (bp ? fmt(bp, nd) : "") + '</td><td class="bp ' + (ap && ref ? cls(ap / ref - 1) : "") + '">' + (ap ? fmt(ap, nd) : "") + '</td><td class="bv" style="text-align:left">' + (av != null ? '<span class="bar" style="left:0;width:' + (av / mx * 100).toFixed(0) + '%;background:var(--ds-down)"></span>' + fmt(av, 0) : "") + "</td></tr>";
        }
        var tot = sa + sb || 1;
        g += '<div class="sec"><h3>最佳五檔 <small>買｜賣（張）</small></h3><table class="bk"><tbody>' + rows + '</tbody></table><div class="ratio"><div style="background:var(--ds-up);flex:' + sb + '">委買 ' + Math.round(sb / tot * 100) + '%</div><div style="background:var(--ds-down);flex:' + sa + '">委賣 ' + Math.round(sa / tot * 100) + "%</div></div></div>";
      }
      g += '<div class="sec"><h3>連結</h3><div class="lk"><button class="pri" data-kfull="1">完整技術線圖</button><a href="https://tw.stock.yahoo.com/quote/' + c + '" target="_blank" rel="noopener">Yahoo 股市</a><a href="https://www.cnyes.com/twstock/' + c + '" target="_blank" rel="noopener">鉅亨網</a></div></div>';
    }
    R.innerHTML = g;
  }

  /* ================= 分頁切換與事件 ================= */
  var rendered = {};
  // 切分頁、選股票都留下紀錄：按返回會回到上一個畫面，不會直接離開網站
  function setHash(h) { if (location.hash === "#" + h) return; try { history[location.hash ? "pushState" : "replaceState"](null, "", "#" + h); } catch (e) { /* 忽略 */ } }
  function show(v, keepHash) {
    S.view = v;
    document.querySelectorAll(".tw-vin button").forEach(function (b) { var on = b.dataset.twv === v; b.classList.toggle("on", on); b.setAttribute("aria-selected", on); });
    document.querySelectorAll("[data-twview]").forEach(function (d) { d.hidden = d.dataset.twview !== v; });
    if (v === "pulse") { dispatchEvent(new Event("resize")); if (!keepHash) setHash("tw"); return; }
    if (!keepHash) setHash(v === "stock" ? "stock-" + S.code : v);
    var root = document.getElementById(v === "pe" ? "wsPE" : "wsStock");
    ready.then(function () { if (!rendered[v]) { rendered[v] = 1; (v === "pe" ? renderPE : renderStockShell)(root); } });
  }
  // 網址 # 可以被任何人改：代號只接受英數字，避免把惡意字串塞進畫面（XSS）
  function safeCode(c) { return /^[A-Za-z0-9]{2,8}$/.test(c || "") ? c.toUpperCase() : "TAIEX"; }
  function select(code) {
    S.code = safeCode(code); setHash("stock-" + S.code);
    if (S.view !== "stock") { show("stock", true); return; }
    renderDetail();
    var M = $("#wsM"); if (M && window.innerWidth <= 760) M.scrollIntoView({behavior: "smooth", block: "start"});
  }
  var ready = Promise.resolve(), booted = null;
  function ensure() { return booted || (booted = boot()); }
  function init() {
    var bar = document.querySelector(".tw-vin");
    if (!bar) return;
    ready = ensure();
    var route = function () {
      var h = location.hash.slice(1);
      if (h.indexOf("stock-") === 0) { var raw = h.slice(6); try { raw = decodeURIComponent(raw); } catch (e) { /* 格式錯誤 */ } S.code = safeCode(raw); show("stock", true); if (rendered.stock) renderDetail(); }
      else if (h === "stock" || h === "pe") show(h, true);
      else if (h === "" || h === "tw" || h === "pulse") show("pulse", true);
    };
    route();
    addEventListener("popstate", function () { if (!document.querySelector(".kc-ov, .ap-wrap.on")) route(); });
    addEventListener("hashchange", route);  // 上一頁／書籤／連結改了 # 也會切到對的分頁
    document.addEventListener("click", function (e) {
      var t = e.target.closest("[data-twv],[data-sc],[data-og],[data-mode],[data-tab],[data-rng],[data-metric],[data-perng],[data-pemode],[data-kfull]");
      if (!t || !t.closest(".tw-views, .ws")) return;
      var ds = t.dataset;
      if (ds.twv) { show(ds.twv); scrollTo(0, 0); }
      else if (ds.sc) { e.preventDefault(); select(ds.sc); }
      else if (ds.og) {
        var inPe = !!t.closest("#wsPE");
        S.open = S.open === ds.og && !inPe ? null : ds.og; S.mode = ds.og.slice(0, 2) === "i:" ? "ind" : "grp"; S.q = "";
        if (inPe) { rendered.stock = 0; show("stock"); scrollTo(0, 0); } else { var L = $("#wsL"); if (L) L.innerHTML = leftList(); }
      }
      else if (ds.mode) { S.mode = ds.mode; S.q = ""; var inp = $("#wsQ"); if (inp) inp.value = ""; document.querySelectorAll("[data-mode]").forEach(function (b) { b.classList.toggle("on", b.dataset.mode === S.mode); }); $("#wsL").innerHTML = leftList(); }
      else if (ds.tab) { S.tab = ds.tab; document.querySelectorAll("[data-tab]").forEach(function (b) { b.classList.toggle("on", b.dataset.tab === S.tab); b.setAttribute("aria-selected", b.dataset.tab === S.tab); }); renderPane(); }
      else if (ds.rng) { S.rng = Number(ds.rng); renderPane(); }
      else if (ds.metric) { S.metric = ds.metric; renderPane(); }
      else if (ds.perng) { S.peRng = Number(ds.perng); renderPE($("#wsPE")); }
      else if (ds.pemode) { S.peMode = ds.pemode; renderPE($("#wsPE")); }
      else if (ds.kfull && window.KChart) {
        var c = S.code, q = Q[c];
        window.KChart.open(c, c === "TAIEX" ? "加權指數" : c === "OTC" ? "櫃買指數" : nameOf(c), q && D.live ? {p: q.p, o: q.o, h: q.h, l: q.l, v: q.v, ch: q.ch, d: D.live.d} : null);
      }
    });
    var rz; addEventListener("resize", function () { clearTimeout(rz); rz = setTimeout(function () { if (S.view === "pe" && rendered.pe) renderPE($("#wsPE")); else if (S.view === "stock" && (S.tab !== "news")) renderPane(); }, 250); });
  }
  // 給 app.js（個股卡片、搜尋、自選股）用的共用介面
  window.WS = {ixLive: ixLive, 
    ready: ensure, D: D, liveT: liveT, q: function (c) { return Q[c] || US[c]; }, us: function () { return US; }, usGroup: usGroup, pe: function (c) { return PE[c]; }, all: function () { return Object.assign({}, PE, Q); },
    groups: function () { return {grp: GRP.concat(EXT), ind: IND}; }, nameOf: nameOf, posOf: posOf, band: band, badge: badge, gauge: gauge,
    river: river, legend: legend, kdraw: kdraw, revChart: revChart, lineChart: lineChart, load: load, fmt: fmt, pct: pct, pd: pd,
    cls: cls, esc: esc, chgAmt: chgAmt, open: function (c) { location.href = "pulse.html#stock-" + c; }
  };
  // 放在頁尾同步執行（AP_NOW）時，內容都已讀完，馬上整理版面，讓第一次畫面就是排好的樣子
  if (window.AP_NOW || document.readyState !== "loading") init(); else document.addEventListener("DOMContentLoaded", init);
})();
