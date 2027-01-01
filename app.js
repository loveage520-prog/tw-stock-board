/* 全站 App 化：個股卡片（底部滑出）、全站搜尋、自選股、今日摘要、更多選單、長清單收合、白話說明
 * 依賴：stock.js 提供的 window.WS（資料與圖表）、kchart.js 的 window.KChart（完整技術線圖）
 * 自選股只存在這台裝置的瀏覽器（localStorage），不會上傳
 */
(function () {
  "use strict";
  var $ = function (s, r) { return (r || document).querySelector(s); };
  var $$ = function (s, r) { return Array.prototype.slice.call((r || document).querySelectorAll(s)); };
  var esc = function (s) { return String(s == null ? "" : s).replace(/[&<>"]/g, function (c) { return {"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;"}[c]; }); };
  var store = {
    get: function (k, d) { try { var v = localStorage.getItem(k); return v ? JSON.parse(v) : d; } catch (e) { return d; } },
    set: function (k, v) { try { localStorage.setItem(k, JSON.stringify(v)); } catch (e) { /* 私密瀏覽等情況：略過 */ } }
  };
  var reduce = matchMedia("(prefers-reduced-motion: reduce)").matches;
  var W = function () { return window.WS; };
  var ready = function () { return W() ? W().ready() : Promise.resolve(); };
  var SAFE = /^(?:[0-9]{4,6}[A-Z]?|TAIEX|OTC|(?:US|JP|KR):[A-Z0-9.\-^=]{1,12})$/;

  /* ================= 自選股 ================= */
  var WKEY = "tw_watch_v1";
  var watch = {
    list: function () { return store.get(WKEY, []).filter(function (c) { return SAFE.test(c); }); },
    has: function (c) { return watch.list().indexOf(c) >= 0; },
    toggle: function (c) {
      var l = watch.list(), i = l.indexOf(c);
      if (i >= 0) l.splice(i, 1); else l.unshift(c);
      store.set(WKEY, l.slice(0, 60));
      toast(i >= 0 ? "已從自選移除" : "已加入自選");
      document.dispatchEvent(new CustomEvent("watchchange"));
      return i < 0;
    },
    remove: function (c) { store.set(WKEY, watch.list().filter(function (x) { return x !== c; })); document.dispatchEvent(new CustomEvent("watchchange")); }
  };
  var STAR = '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 3.5l2.6 5.3 5.9.9-4.2 4.1 1 5.8L12 16.9l-5.3 2.7 1-5.8-4.2-4.1 5.9-.9z"/></svg>';
  function starBtn(c) { var on = watch.has(c); return '<button class="ap-star' + (on ? " on" : "") + '" data-star="' + esc(c) + '" aria-pressed="' + on + '" aria-label="' + (on ? "從自選移除" : "加入自選") + '">' + STAR + "</button>"; }

  /* ================= 提示 ================= */
  var toastT;
  function toast(msg) {
    var t = $("#apToast");
    if (!t) { t = document.createElement("div"); t.id = "apToast"; t.className = "ap-toast"; t.setAttribute("role", "status"); document.body.appendChild(t); }
    t.textContent = msg; t.classList.add("on"); clearTimeout(toastT); toastT = setTimeout(function () { t.classList.remove("on"); }, 1600);
  }

  /* ================= 底部滑出卡片 ================= */
  var sheet, body, lastFocus, sheetOpen = false, pushed = false;
  function ensureSheet() {
    if (sheet) return;
    sheet = document.createElement("div");
    sheet.className = "ap-wrap"; sheet.hidden = true;
    sheet.innerHTML = '<div class="ap-scrim" data-close></div><div class="ap-sheet" role="dialog" aria-modal="true" tabindex="-1"><div class="ap-grab" aria-hidden="true"><i></i></div><div class="ap-body"></div></div>';
    document.body.appendChild(sheet);
    body = $(".ap-body", sheet);
    // 往下拖曳關閉
    var panel = $(".ap-sheet", sheet), y0 = null, dy = 0;
    panel.addEventListener("pointerdown", function (e) {
      if (!e.target.closest(".ap-grab, .ap-head") || e.target.closest("button, a, input")) return;  // 按鈕照常點，不當成拖曳
      y0 = e.clientY; dy = 0; panel.style.transition = "none"; panel.setPointerCapture(e.pointerId);
    });
    panel.addEventListener("pointermove", function (e) { if (y0 == null) return; dy = Math.max(0, e.clientY - y0); panel.style.transform = "translateY(" + dy + "px)"; });
    var end = function () { if (y0 == null) return; y0 = null; panel.style.transition = ""; panel.style.transform = ""; if (dy > 110) closeSheet(); };
    panel.addEventListener("pointerup", end); panel.addEventListener("pointercancel", end);
    addEventListener("popstate", function () { if (sheetOpen && !(history.state && history.state.apSheet)) { pushed = false; closeSheet(true); } });
  }
  function openSheet(html, opts) {
    ensureSheet(); opts = opts || {};
    body.innerHTML = html;
    sheet.className = "ap-wrap" + (opts.full ? " full" : "");
    if (!sheetOpen) {
      lastFocus = document.activeElement;
      sheet.hidden = false;
      document.documentElement.classList.add("ap-lock");
      requestAnimationFrame(function () { sheet.classList.add("on"); });
      sheetOpen = true;
      try { history.pushState({apSheet: 1}, ""); pushed = true; } catch (e) { pushed = false; }
    } else sheet.classList.add("on");
    var f = $("[autofocus]", body) || $(".ap-sheet", sheet);
    setTimeout(function () { f.focus({preventScroll: true}); }, reduce ? 0 : 60);
    return body;
  }
  function closeSheet(fromPop) {
    if (!sheetOpen) return;
    sheetOpen = false;
    sheet.classList.remove("on");
    document.documentElement.classList.remove("ap-lock");
    setTimeout(function () { if (!sheetOpen) { sheet.hidden = true; body.innerHTML = ""; } }, reduce ? 0 : 280);
    if (!fromPop && pushed) { pushed = false; try { history.back(); } catch (e) { /* 略過 */ } }
    if (lastFocus && lastFocus.focus) lastFocus.focus({preventScroll: true});
  }
  function head(title, sub, right) {
    return '<div class="ap-head"><div class="ap-ht"><b>' + title + "</b>" + (sub ? "<span>" + sub + "</span>" : "") + '</div><div class="ap-hr">' + (right || "") +
      '<button class="ap-x" data-close aria-label="關閉"><svg viewBox="0 0 24 24" aria-hidden="true"><path d="M6 6l12 12M18 6L6 18"/></svg></button></div></div>';
  }

  /* ================= 個股卡片 ================= */
  var skel = '<div class="ap-skel"><i></i><i></i><i style="width:60%"></i></div>';
  function marketOf(c) { return c === "TAIEX" || c === "OTC" ? "ix" : c.indexOf(":") > 0 ? c.split(":")[0].toLowerCase() : "tw"; }
  var ODD = 100;  // 本益比超過這個倍數＝近四季幾乎沒獲利，位階不具參考性
  function valScale(p, v) { // 位階：一條低調的刻度，只在標記點用顏色
    if (p == null) return '<div class="ap-val na">本益比位階：無法計算（虧損或資料不足）</div>';
    if (v > ODD) return '<div class="ap-val na">近四季獲利很低，本益比 ' + W().fmt(v, 0) + ' 倍已失真，建議改看淨值比</div>';
    var b = W().band(p), x = Math.max(0, Math.min(100, (p + 3) / 6 * 100));
    return '<div class="ap-val"><div class="ap-vtop"><span data-term="位階">本益比位階（5 年）</span><b class="vt-' + b[0] + '">' + b[1] + " " + (p > 0 ? "+" : "") + p.toFixed(2) + '</b></div><div class="ap-vbar"><i style="left:' + x.toFixed(1) + '%" class="vt-' + b[0] + '"></i></div><div class="ap-vlab"><span>便宜</span><span>合理</span><span>昂貴</span></div></div>';
  }
  function openStock(code, name) {
    if (!SAFE.test(code)) return;
    var mk = marketOf(code);
    openSheet(head(esc(name || code), esc(code.replace(/^(US|JP|KR):/, "")), starBtn(code)) + '<div class="ap-stock">' + skel + "</div>");
    body.scrollTop = 0; body.parentNode.scrollTop = 0;
    if (backTo) $(".ap-ht", body).insertAdjacentHTML("afterbegin", '<button type="button" class="ap-back" data-back aria-label="返回清單"><svg viewBox="0 0 24 24" aria-hidden="true"><path d="M15 5l-7 7 7 7"/></svg></button>');
    ready().then(function () {
      var S = W(), box = $(".ap-stock", body);
      if (!box || !sheetOpen) return;
      var q = S.q(code) || {}, pe = S.pe(code) || [], nm = name || S.nameOf(code), ix = (S.D.idx || {})[code];
      $(".ap-ht b", body).textContent = mk === "ix" ? (code === "TAIEX" ? "加權指數" : "櫃買指數") : nm;
      var price = mk === "tw" ? q.p : mk === "ix" && ix ? ix[0] : null, ch = mk === "tw" ? q.ch : mk === "ix" && ix ? ix[1] : null;
      var etf = q.m === "ETF", us = mk === "us" && q.p != null;
      if (us) { price = q.p; ch = q.ch; }
      var tabs = etf ? [["k", "走勢"], ["news", "新聞"]] : mk === "tw" ? [["k", "走勢"], ["pe", "位階"], ["rev", "營收"], ["news", "新聞"]] : mk === "ix" ? [["k", "走勢"], ["pe", "位階"], ["news", "新聞"]] : us ? [["k", "走勢"], ["peer", "同產業"]] : [["k", "走勢"]];
      var stats = us ? '<div class="ap-stats"><div><span>成交值</span><b>' + S.fmt(q.a, q.a < 10 ? 1 : 0) + ' 億</b></div><div><span data-term="量比">量比</span><b>' + (q.vr == null ? "—" : q.vr.toFixed(1) + " 倍") + "</b></div><div><span>近 5 日</span><b class=\"" + S.cls(q.r5) + '">' + S.pct(q.r5, 1) + '</b></div><div><span>近 20 日</span><b class="' + S.cls(q.r20) + '">' + S.pct(q.r20, 1) + '</b></div></div><div class="ap-val" id="ap52"><div class="ap-vtop"><span>52 週位置</span><b>…</b></div></div>' : etf ? '<div class="ap-stats ap-s2"><div><span data-term="ETF">類型</span><b>ETF</b></div><div><span>成交值</span><b>' + (q.a != null ? S.fmt(q.a, 1) + " 億" : "—") + "</b></div><div><span>今日最高</span><b>" + S.fmt(q.h, 2) + "</b></div><div><span>今日最低</span><b>" + S.fmt(q.l, 2) + "</b></div></div>" : mk === "tw" ? '<div class="ap-stats"><div><span data-term="本益比">本益比</span><b>' + (pe[0] != null ? S.fmt(pe[0], 1) : pe.length ? "虧損" : "—") + "</b></div><div><span data-term=\"淨值比\">淨值比</span><b>" + S.fmt(pe[1], 2) +
        "</b></div><div><span data-term=\"殖利率\">殖利率</span><b>" + (pe[2] != null ? S.fmt(pe[2], 2) + "%" : "—") + "</b></div><div><span>成交值</span><b>" + (q.a != null ? S.fmt(q.a, 1) + " 億" : "—") + "</b></div></div>" + valScale(pe[3], pe[0]) : "";
      box.innerHTML = '<div class="ap-price"><span class="p ' + S.cls(ch) + '" id="apP">' + (price != null ? S.fmt(price, S.pd(price)) : "—") + '</span><span class="c ' + S.cls(ch) + '">' +
        (ch != null ? (mk === "tw" ? S.fmt(S.chgAmt(price, ch), price >= 1000 ? 0 : 2) + "　" : us ? S.fmt(price - price / (1 + ch), 2) + "　" : "") + S.pct(ch) : "") + '</span><span class="t">' + esc(us ? usT_() : mk === "tw" && S.D.live ? S.liveT() : ix ? ix[2] : "") + "</span></div>" +
        stats +
        '<div class="ap-tabs" role="tablist">' + tabs.map(function (t, i) { return '<button role="tab" data-atab="' + t[0] + '" class="' + (i ? "" : "on") + '" aria-selected="' + !i + '">' + t[1] + "</button>"; }).join("") + "</div>" +
        (etf ? '<p class="ap-note">ETF 是一籃子股票，沒有自己的月營收和本益比位階</p>' : "") +
        '<div class="ap-pane" id="apPane"></div>' +
        '<div class="ap-acts"><button class="ap-btn pri" data-kfull="' + esc(code) + '" data-kname="' + esc(nm) + '">完整技術線圖</button>' +
        (mk === "tw" || mk === "ix" ? '<a class="ap-btn" href="pulse.html#stock-' + esc(code) + '">個股看盤頁</a>' : "") +
        '<a class="ap-btn" target="_blank" rel="noopener" href="' + yahoo(code) + '">Yahoo</a></div>';
      box.dataset.code = code;
      spark(code);
      pane(code, "k");
    });
  }
  function yahoo(c) {
    var m = marketOf(c), s = c.replace(/^(US|JP|KR):/, "");
    return m === "ix" ? "https://tw.stock.yahoo.com/quote/" + (c === "TAIEX" ? "%5ETWII" : "%5ETWOII") : m === "us" ? "https://finance.yahoo.com/quote/" + s : m === "jp" ? "https://finance.yahoo.com/quote/" + s + ".T" : m === "kr" ? "https://finance.yahoo.com/quote/" + s + ".KS" : "https://tw.stock.yahoo.com/quote/" + s;
  }
  function sparkSvg(c, w, h) {
    if (!c || c.length < 2) return "";
    var lo = Math.min.apply(null, c), hi = Math.max.apply(null, c), r = hi - lo || 1, up = c[c.length - 1] >= c[0];
    var pts = c.map(function (v, i) { return (i / (c.length - 1) * w).toFixed(1) + "," + (h - 2 - (v - lo) / r * (h - 4)).toFixed(1); }).join(" ");
    return '<svg viewBox="0 0 ' + w + " " + h + '" preserveAspectRatio="none" class="ap-sp ' + (up ? "up" : "dn") + '" aria-hidden="true"><polyline points="' + pts + '"/></svg>';
  }
  function spark(code) {
    W().load(code).then(function (j) {
      var mk = marketOf(code), S = W(), p = $("#apP"), hb = $(".ap-ht b", body);
      if (j.n && hb && (mk === "us" || mk === "jp" || mk === "kr") && hb.textContent === code.replace(/^(US|JP|KR):/, "")) hb.textContent = j.n;
      if (mk === "us" && S.q(code)) { range52(j, S.q(code)); return; }
      if (mk !== "tw" && mk !== "ix" && p) { // 美日韓：用最後兩根日 K 顯示收盤與漲跌
        var a = j.c_[j.c_.length - 1], b = j.c_[j.c_.length - 2], chg = a / b - 1;
        p.textContent = S.fmt(a, S.pd(a)); p.className = "p " + S.cls(chg);
        p.nextElementSibling.textContent = S.pct(chg); p.nextElementSibling.className = "c " + S.cls(chg);
        p.parentNode.querySelector(".t").textContent = "收盤 " + j.d[j.d.length - 1];
      }
    }).catch(function () { var r = $("#ap52"); if (r) r.remove(); });
  }
  function usT_() { var u = W().D.us; return !u ? "" : u.st === "盤中" ? "延遲約 15 分・" + u.tw.slice(-5) : u.d.slice(5).replace("-", "/") + " 收盤"; }
  // 52 週位置：一年日 K 的最高、最低（含今天），標出現在在哪裡
  function range52(j, q) {
    var el = $("#ap52"), S = W(); if (!el) return;
    var hi = Math.max.apply(null, j.h.slice(-252).concat([q.h || q.p])), lo = Math.min.apply(null, j.l.slice(-252).concat([q.l || q.p])), x = hi > lo ? (q.p - lo) / (hi - lo) * 100 : 50;
    el.innerHTML = '<div class="ap-vtop"><span>一年內的位置' + (j.d.length < 240 ? "（上市未滿一年）" : "（52 週）") + "</span><b>距高點 " + S.pct(q.p / hi - 1, 1) + '</b></div><div class="ap-vbar us52"><i style="left:' + Math.max(0, Math.min(100, x)).toFixed(1) + '%"></i></div><div class="ap-vlab"><span>最低 ' + S.fmt(lo, 2) + "</span><span>最高 " + S.fmt(hi, 2) + "</span></div>";
  }
  function usRow(c, i) {
    var S = W(), x = S.q(c);
    return '<button type="button" class="us-r" data-open="' + esc(c) + '" data-kn="' + esc(x.n) + '"><span class="i">' + (i + 1) + '</span><span class="nm"><b>' + esc(c.slice(3)) + "</b><small>" + esc(x.n) + '</small></span><span class="m"><b>' + S.fmt(x.p, 2) + '</b><small class="' + (x.vr >= 1.5 ? "hot" : "") + '">' + (x.vr == null ? "" : "量 " + x.vr.toFixed(1) + " 倍") + '</small></span><span class="r"><b class="' + S.cls(x.ch) + '">' + S.pct(x.ch) + "</b><small>" + S.fmt(x.a, x.a < 10 ? 1 : 0) + " 億</small></span></button>";
  }
  // 美股產業／題材：滑出全部個股，可換排序
  var USORT = {dv: ["成交值", function (a, b) { return b.a - a.a; }], up: ["漲幅", function (a, b) { return b.ch - a.ch; }], dn: ["跌幅", function (a, b) { return a.ch - b.ch; }], vr: ["量比", function (a, b) { return (b.vr || 0) - (a.vr || 0); }]};
  function openUsGroup(name, sort) {
    ready().then(function () {
      var S = W(), l = S.usGroup(name).map(function (c) { return S.q(c); });
      if (!l.length) { toast("目前沒有這個產業的資料"); return; }
      sort = USORT[sort] ? sort : "dv";
      var up = l.filter(function (x) { return x.ch > 0; }).length, dn = l.filter(function (x) { return x.ch < 0; }).length, dv = l.reduce(function (s, x) { return s + x.a; }, 0);
      var chs = l.map(function (x) { return x.ch; }).sort(function (a, b) { return a - b; }), h = chs.length >> 1, md = chs.length % 2 ? chs[h] : (chs[h - 1] + chs[h]) / 2;
      var wa = dv ? l.reduce(function (s, x) { return s + x.ch * x.a; }, 0) / dv : null;
      l.sort(USORT[sort][1]);
      openSheet(head(esc(name), l.length + " 檔・" + esc(usT_())) + '<div class="us-gp" data-usname="' + esc(name) + '"><div class="ap-stats ap-s3"><div><span>漲跌（中位數）</span><b class="' + S.cls(md) + '">' + S.pct(md) + '</b></div><div><span>成交值加權</span><b class="' + S.cls(wa) + '">' + S.pct(wa) + "</b></div><div><span>總成交值</span><b>" + S.fmt(dv, 0) + ' 億</b></div></div><div class="td-br"><i class="up" style="flex:' + up + '"></i><i class="dn" style="flex:' + dn + '"></i></div><p class="ap-note"><b class="up">漲 ' + up + '</b>　<b class="dn">跌 ' + dn + "</b>" +
        (md != null && wa != null && Math.abs(wa - md) >= 0.01 ? "　" + (wa > md ? "大型股比多數股票強" : "大型股比多數股票弱") : "") + "　金額單位：億美元</p>" +
        '<div class="us-seg" role="group" aria-label="排序">' + Object.keys(USORT).map(function (k) { return '<button type="button" data-ussort="' + k + '" class="' + (k === sort ? "on" : "") + '" aria-pressed="' + (k === sort) + '">' + USORT[k][0] + "</button>"; }).join("") + '</div><div class="ap-list us-rl">' + l.map(function (x, i) { return usRow(x.c, i); }).join("") + "</div></div>");
    });
  }
  // 從清單點進個股：記住清單，卡片左上角可以返回
  var backTo = null;
  function rememberList() { var l = $(".ap-list", body); if (l) backTo = {html: body.innerHTML, top: body.scrollTop, top2: body.parentNode.scrollTop}; else if (!$(".ap-stock", body)) backTo = null; }
  function goBack() { var b = backTo; backTo = null; if (!b) return; openSheet(b.html); body.scrollTop = b.top; body.parentNode.scrollTop = b.top2; }
  function pane(code, t) {
    var P = $("#apPane"), S = W(), mk = marketOf(code);
    if (!P) return;
    $$("[data-atab]", body).forEach(function (b) { var on = b.dataset.atab === t; b.classList.toggle("on", on); b.setAttribute("aria-selected", on); });
    if (t === "k") {
      var kr = Number(store.get("tw_kspan", 120)) || 120, two = mk === "tw" || mk === "ix";
      P.innerHTML = segOf("kspan", two ? [[60, "3 個月"], [120, "6 個月"], [245, "1 年"], [490, "2 年"]] : [[60, "3 個月"], [120, "6 個月"], [245, "1 年"]], !two && kr > 245 ? 245 : kr) + '<div class="kleg ap-kleg" id="apKl"></div><div id="apK">' + skel + "</div>";
      var live = S.q(code), ix = (S.D.idx || {})[code];
      S.load(code).then(function (j) { if ($("#apK")) S.kdraw($("#apK"), j, live || S.ixLive(code), $("#apKl"), kr); })
        .catch(function () { P.innerHTML = '<p class="ap-empty">這檔還沒有日 K 資料</p>'; });
    } else if (t === "peer") {
      var me = S.q(code) || {}, pl = S.usGroup(me.i), pr = pl.filter(function (c) { return c !== code; }).slice(0, 8);
      P.innerHTML = pr.length ? '<p class="ap-note">' + esc(me.i) + "・成交值最大的 " + pr.length + ' 檔</p><div class="us-rl">' + pr.map(usRow).join("") + '</div><button type="button" class="ap-btn us-more" data-usgrp="' + esc(me.i) + '">看' + esc(me.i) + "全部 " + pl.length + " 檔</button>" : '<p class="ap-empty">沒有同產業資料</p>';
    } else if (t === "pe") {
      if (mk === "ix") {
        var m = S.D.pe && code === "TAIEX" ? S.D.pe.mkt : null;
        if (!m) { P.innerHTML = '<p class="ap-empty">目前只計算加權指數（上市）的本益比</p>'; return; }
        P.innerHTML = '<p class="ap-note">大盤本益比 <b>' + S.fmt(m.now, 2) + "</b> 倍，5 年平均 " + S.fmt(m.st5 && m.st5[0], 2) + '</p><div class="rv-tip" id="apTip"></div><div id="apRv"></div>' + S.legend();
        S.river($("#apRv"), m.d, m.pe, m.st5, "pe", $("#apTip"));
        return;
      }
      P.innerHTML = skel;
      S.load("f_" + code).then(function (f) {
        if (!$("#apPane")) return;
        var py = Number(store.get("tw_peyr", 2)) || 2, k = Math.min(f.d.length, py === 2 ? 104 : 9999), s2 = f.pe.slice(-k).filter(function (x) { return x != null && x > 0; });
        var mx = s2.length ? Math.max.apply(null, s2) : null, mn = s2.length ? Math.min.apply(null, s2) : null, nw = f.pe[f.pe.length - 1], yr = py === 2 ? "近 2 年" : "近 5 年";
        var fd = f.d[f.d.length - 1], ld = (S.D.live || {}).d, old = ld && (Date.parse(ld) - Date.parse(fd.slice(0, 4) + "-" + fd.slice(4, 6) + "-" + fd.slice(6))) / 864e5 > 10;
        P.innerHTML = segOf("peyr", [[2, "2 年"], [5, "5 年"]], py) + (old ? '<p class="ap-warn">這檔的本益比只更新到 ' + fd.slice(0, 4) + "/" + fd.slice(4, 6) + "/" + fd.slice(6) + "，不是最新</p>" : "") + (!(nw > 0) ? '<p class="ap-warn">近四季虧損，無法用本益比判斷，建議改看淨值比</p>' : nw > ODD ? '<p class="ap-warn">近四季獲利很低，本益比失真，建議改看淨值比</p>' : "") + (s2.length ? '<div class="ap-stats ap-s3"><div><span>現在</span><b>' + (nw > 0 ? S.fmt(nw, 1) : "虧損") + "</b></div><div><span>" + yr + "最高</span><b>" + S.fmt(mx, 1) + "</b></div><div><span>" + yr + "最低</span><b>" + S.fmt(mn, 1) + "</b></div></div>" : "") + '<div class="rv-tip" id="apTip">在圖上移動可查看每一週</div><div id="apRv"></div>' + S.legend() + '<p class="ap-note">本益比用近四季 EPS；五色帶不管選 2 年或 5 年，都用近 5 年平均 ±0.5、±1.5 個標準差。' + (mx > 300 ? "超過 300 倍的部分畫在圖的最上緣。" : "") + "</p>";
        S.river($("#apRv"), f.d.slice(-k), f.pe.slice(-k), f.st.pe5, "pe", $("#apTip"));
      }).catch(function () { P.innerHTML = '<p class="ap-empty">還沒有本益比資料</p>'; });
    } else if (t === "rev") {
      P.innerHTML = skel;
      S.load("f_" + code).then(function (f) {
        if (!$("#apPane")) return;
        var rv = f.rev || [];
        if (!rv.length) { P.innerHTML = '<p class="ap-empty">沒有月營收資料</p>'; return; }
        var L = rv[rv.length - 1];
        P.innerHTML = '<p class="ap-note">' + L[0].replace("-", " 年 ") + " 月營收 <b>" + S.fmt(L[1] / 1e5, 2) + ' 億</b>，年增 <b class="' + S.cls(L[2]) + '">' + (L[2] == null ? "—" : (L[2] > 0 ? "+" : "") + L[2].toFixed(1) + "%") + '</b></p><div id="apRc"></div><p class="ap-note">長條＝月營收，金線＝年增率（跟去年同月比）</p>' +
          '<table class="ap-rt"><thead><tr><th>月份</th><th>營收（億）</th><th>月增</th><th>年增</th></tr></thead><tbody>' + rv.slice(-24).reverse().map(function (x) {
            var p = rv[rv.indexOf(x) - 1], mm = p && p[1] ? (x[1] / p[1] - 1) * 100 : null, c1 = function (z) { return '<td class="' + S.cls(z) + '">' + (z == null ? "—" : (z > 0 ? "+" : "") + z.toFixed(1) + "%") + "</td>"; };
            return "<tr><td>" + x[0].replace("-", "/") + "</td><td>" + S.fmt(x[1] / 1e5, x[1] < 1e5 ? 3 : 2) + "</td>" + c1(mm) + c1(x[2]) + "</tr>"; }).join("") + "</tbody></table>";
        S.revChart($("#apRc"), rv);
      }).catch(function () { P.innerHTML = '<p class="ap-empty">沒有月營收資料</p>'; });
    } else if (t === "news") {
      var N = S.D.news || {news: {}, s: {}, mkt: []}, ids = mk === "ix" ? N.mkt : (N.s[code] || []);
      var li = ids.slice(0, 12).map(function (id) {
        var x = N.news[id]; if (!x) return "";
        var tm = new Intl.DateTimeFormat("zh-TW", {timeZone: "Asia/Taipei", month: "numeric", day: "numeric", hour: "2-digit", minute: "2-digit", hour12: false}).format(new Date(x[0] * 1000));
        return '<li><a href="https://news.cnyes.com/news/id/' + encodeURIComponent(id) + '" target="_blank" rel="noopener">' + esc(x[1]) + "</a><span>" + tm + "</span></li>";
      }).join("");
      P.innerHTML = li ? '<ul class="ap-news">' + li + "</ul>" : '<p class="ap-empty">最近 10 天沒有標註這檔的新聞</p>';
    }
  }

  function segOf(key, opts, cur) {
    return '<div class="ap-seg2" role="group" aria-label="期間">' + opts.map(function (o) { return '<button type="button" data-seg="' + key + '" data-v="' + o[0] + '" class="' + (o[0] === cur ? "on" : "") + '" aria-pressed="' + (o[0] === cur) + '">' + o[1] + "</button>"; }).join("") + "</div>";
  }

  /* ================= 全站搜尋 ================= */
  var PAGES = [["今日・盤中脈動", "pulse.html#tw"], ["本益比位階", "pulse.html#pe"], ["個股・大盤", "pulse.html#stock"], ["美股盤中", "pulse.html#us"],
    ["市場・資金流向", "index.html#tw"], ["美股板塊資金", "index.html#us"], ["自選股", "watch.html"], ["產業鏈地圖", "chain.html", "供應鏈 上游 下游"], ["AI 營收", "ai.html"], ["趨勢篩選", "trend.html", "選股 均線 停損"], ["小哥招式篩網", "xiaoge.html", "權證小哥 投信媽媽 布林 軋空 籌碼"], ["五大師篩網", "guru.html", "巴菲特 許洛斯 坦伯頓 彼得林區 霍恩 價值投資"], ["下周大事懶人包", "week.html", "法說會 除權息 休市 行事曆 財報"], ["美股財報・台股法說", "week.html#next"]];
  // 美股代號要先確認真的有資料才列出來（以前打 ZZZZ 也能加自選，點開是空的）
  var US_OK = {}, usT = 0;
  function usCheck() {
    var b = $("#apUs"); clearTimeout(usT);
    if (!b || US_OK[b.dataset.q]) return;
    usT = setTimeout(function () {
      var q = b.dataset.q;
      W().load("US:" + q).then(function (j) { US_OK[q] = j.n || q; if (b.isConnected) { b.innerHTML = "<h4>美股</h4>" + row("US:" + q, US_OK[q]); var n = $("#apR > .ap-empty"); if (n) n.remove(); } })
        .catch(function () { if (b.isConnected && !$("#apR .ap-row")) b.innerHTML = '<p class="ap-empty">查不到「' + esc(q) + "」。美股只收錄成交較大的約 600 檔。</p>"; });
    }, 250);
  }
  function openSearch() {
    openSheet(head("搜尋", "股票、族群、頁面") + '<div class="ap-search"><input type="search" id="apQ" placeholder="代號或名稱，例如 2330、台積電、NVDA" autocomplete="off" enterkeyhint="search" autofocus><div id="apR"></div></div>', {full: true});
    var inp = $("#apQ"), R = $("#apR");
    var run = function () {
      var q = inp.value.trim();
      ready().then(function () { R.innerHTML = results(q); usCheck(); });
    };
    inp.addEventListener("input", run);
    inp.addEventListener("keydown", function (e) { if (e.key === "Enter") { var f = $("[data-open]", R); if (f) f.click(); } });
    run();
  }
  function row(c, nm) {
    var S = W(), q = S.q(c) || {}, p = (S.pe(c) || [])[3];
    return '<div class="ap-row" data-open="' + esc(c) + '" data-kn="' + esc(nm) + '" role="button" tabindex="0"><div class="nm"><b>' + esc(nm) + "</b><span>" + esc(c.replace(/^US:/, "美股 ")) + '</span></div><div class="px">' +
      (q.p != null ? "<b>" + S.fmt(q.p, S.pd(q.p)) + '</b><span class="' + S.cls(q.ch) + '">' + S.pct(q.ch) + "</span>" : "") + "</div>" + (p != null ? '<span class="ap-dot vt-' + S.band(p)[0] + '" title="' + S.band(p)[1] + '"></span>' : '<span class="ap-dot"></span>') + starBtn(c) + "</div>";
  }
  function results(q) {
    var S = W(), all = S.all(), out = "";
    if (!q) {
      var wl = watch.list(), rec = store.get("tw_recent", []).filter(function (c) { return SAFE.test(c) && wl.indexOf(c) < 0; }).slice(0, 6);
      var hot = Object.keys(all).filter(function (c) { return S.q(c) && S.q(c).m !== "ETF"; }).sort(function (a, b) { return S.q(b).a - S.q(a).a; }).slice(0, 8);
      if (wl.length) out += "<h4>自選</h4>" + wl.slice(0, 12).map(function (c) { return row(c, S.nameOf(c)); }).join("");
      if (rec.length) out += "<h4>最近看過</h4>" + rec.map(function (c) { return row(c, S.nameOf(c)); }).join("");
      out += "<h4>今日成交最熱</h4>" + hot.map(function (c) { return row(c, S.nameOf(c)); }).join("");
      return out;
    }
    var Q = q.toUpperCase();
    var st = Object.keys(all).filter(function (c) { return c.indexOf(Q) === 0 || S.nameOf(c).toUpperCase().indexOf(Q) >= 0; })
      .sort(function (a, b) { return (a.indexOf(Q) === 0 ? 0 : 1) - (b.indexOf(Q) === 0 ? 0 : 1) || ((S.q(b) || {}).a || 0) - ((S.q(a) || {}).a || 0); }).slice(0, 30);
    if (st.length) out += "<h4>台股</h4>" + st.map(function (c) { return row(c, S.nameOf(c)); }).join("");
    var UA = S.us(), ul = Object.keys(UA).filter(function (c) { return c.slice(3).indexOf(Q) === 0 || UA[c].n.toUpperCase().indexOf(Q) >= 0; })
      .sort(function (a, b) { return (b.slice(3) === Q) - (a.slice(3) === Q) || UA[b].a - UA[a].a; }).slice(0, 12);
    if (ul.length) out += "<h4>美股</h4>" + ul.map(function (c) { return row(c, UA[c].n); }).join("");
    else if (/^[A-Z][A-Z.]{0,5}$/.test(Q)) out += '<div id="apUs" data-q="' + Q + '">' + (US_OK[Q] ? "<h4>美股</h4>" + row("US:" + Q, US_OK[Q]) : "") + "</div>";
    var g = S.groups(), gs = g.grp.concat(g.ind).filter(function (x) { return x.name.toUpperCase().indexOf(Q) >= 0; }).slice(0, 8);
    if (gs.length) out += "<h4>族群・產業</h4>" + gs.map(function (x) { return '<div class="ap-row" data-grp="' + esc(x.name) + '" role="button" tabindex="0"><div class="nm"><b>' + esc(x.name) + "</b><span>" + x.codes.length + ' 檔</span></div><div class="px"><span class="' + S.cls(x.ch) + '">' + S.pct(x.ch) + "</span></div></div>"; }).join("");
    var ug = Object.keys(UA).reduce(function (s, c) { if (s.indexOf(UA[c].i) < 0) s.push(UA[c].i); return s; }, []).concat(((S.D.us || {}).th || []).map(function (x) { return x[1]; })).filter(function (n) { return n.toUpperCase().indexOf(Q) >= 0; }).slice(0, 6);
    if (ug.length) out += "<h4>美股產業・題材</h4>" + ug.map(function (n) { return '<div class="ap-row" data-usgrp="' + esc(n) + '" role="button" tabindex="0"><div class="nm"><b>' + esc(n) + "</b><span>美股 " + S.usGroup(n).length + " 檔</span></div></div>"; }).join("");
    var pg = PAGES.filter(function (p) { return (p[0] + " " + (p[2] || "")).toUpperCase().indexOf(Q) >= 0; });
    if (pg.length) out += "<h4>頁面</h4>" + pg.map(function (p) { return '<a class="ap-row" href="' + p[1] + '"><div class="nm"><b>' + p[0] + "</b></div></a>"; }).join("");
    return out || '<p class="ap-empty">找不到「' + esc(q) + "」</p>";
  }
  function openGroup(name) {
    var S = W(), g = S.groups(), x = g.grp.concat(g.ind).filter(function (y) { return y.name === name; })[0];
    if (!x) return;
    var codes = x.codes.slice().sort(function (a, b) { return ((S.q(b) || {}).a || 0) - ((S.q(a) || {}).a || 0); });
    openSheet(head(esc(name), x.codes.length + " 檔・平均 " + S.pct(x.ch)) + '<div class="ap-list">' + codes.map(function (c) { return row(c, S.nameOf(c)); }).join("") + "</div>");
  }

  /* ================= 更多選單 ================= */
  // 「更多」：一列一頁、附一句說明；底色設定也放這裡，頂部只留最常用的
  var MORE = [
    ["研究", [["下周大事懶人包", "經濟數據、財報、法說會、除權息", "week.html", "week"], ["趨勢篩選", "低波動、法人持續買的股票", "trend.html", "trend"], ["小哥招式篩網", "用籌碼、技術條件選股", "xiaoge.html", "xiaoge"], ["五大師篩網", "巴菲特等五人的選股規則，台股＋美股", "guru.html", "guru"], ["本益比位階", "大盤與個股現在貴不貴", "pulse.html#pe", "pe"], ["產業鏈地圖", "上下游與台美日韓關係", "chain.html", "chain"], ["AI 營收", "AI 公司月營收、毛利、EPS", "ai.html", "ai"]]],
    ["看盤", [["個股・大盤", "K 線、五檔、相關新聞", "pulse.html#stock", "stock"], ["美股板塊資金", "23 個美股板塊輪動", "index.html#us", "usflow"]]]];
  function openMore() {
    var now = themeNow(), here = (location.pathname.split("/").pop() || "index.html") + location.hash;
    openSheet(head("更多") + MORE.map(function (g) {
      return '<h3 class="ap-mg">' + g[0] + '</h3><div class="ap-mlist">' + g[1].map(function (m) {
        return '<a href="' + m[2] + '"' + (here.indexOf(m[2]) === 0 ? ' aria-current="page"' : "") + "><b>" + m[0] + "</b><span>" + m[1] + '</span><svg viewBox="0 0 24 24" aria-hidden="true"><path d="M9 5l7 7-7 7"/></svg></a>'; }).join("") + "</div>";
    }).join("") + '<h3 class="ap-mg">底色</h3><div class="ap-seg" role="group" aria-label="底色">' + THEMES.map(function (t) {
      return '<button data-theme-set="' + t[0] + '" aria-pressed="' + (t[0] === now) + '">' + ({"": "自動", light: "日間", dark: "夜間"})[t[0]] + "</button>"; }).join("") + '</div><p class="ap-note">清單往左滑可以直接加入自選；電腦上按 <kbd>/</kbd> 搜尋。</p><button type="button" class="ap-btn ap-fresh" data-fresh>重新載入最新版</button><p class="ap-note ap-ver">版本 ' + esc(((document.querySelector('meta[name="code"]') || {}).content || "—")) + "・網頁產生 " + esc(((document.querySelector('meta[name="built"]') || {}).content || "").slice(5, 16).replace("-", "/").replace("T", " ")) + "</p>");
  }

  /* ================= 自選股頁 ================= */
  function renderWatch() {
    var root = $("#watchApp");
    if (!root) return;
    ready().then(function () {
      var S = W(), l = watch.list();
      var prev = store.get("tw_watch_prev", {}), now = {};
      if (!l.length) {
        var hot = Object.keys(S.all()).filter(function (c) { return S.q(c); }).sort(function (a, b) { return S.q(b).a - S.q(a).a; }).slice(0, 8);
        root.innerHTML = '<div class="wl-empty"><div class="ic">' + STAR + '</div><h2>還沒有自選股</h2><p>在任何股票的卡片上點 ☆，就會出現在這裡。<br>先從今天成交最熱的挑幾檔吧：</p><div class="wl-sug">' +
          hot.map(function (c) { return '<button data-star="' + c + '">＋ ' + esc(S.nameOf(c)) + "</button>"; }).join("") + '</div><button class="ap-btn pri" data-search>搜尋股票</button></div>';
        return;
      }
      var tw = l.filter(function (c) { return S.q(c); }), up = tw.filter(function (c) { return S.q(c).ch > 0; }).length, dn = tw.filter(function (c) { return S.q(c).ch < 0; }).length;
      var avg = tw.length ? tw.reduce(function (s, c) { return s + S.q(c).ch; }, 0) / tw.length : null;
      root.innerHTML = '<div class="wl-head"><div><h1>自選股</h1><p>' + l.length + " 檔・" + (tw.length ? '<b class="up">' + up + ' 漲</b>　<b class="dn">' + dn + " 跌</b>　平均 <b class=\"" + S.cls(avg) + '">' + S.pct(avg) + "</b>" : "") +
        '</p></div><button class="ap-btn" data-wedit aria-pressed="false">編輯</button></div><p class="wl-hint">向左滑可以移除；點一下看詳細</p><div class="wl-list">' + l.map(function (c) {
          var q = S.q(c) || {}, p = (S.pe(c) || [])[3], nm = c === "TAIEX" ? "加權指數" : c === "OTC" ? "櫃買指數" : S.nameOf(c);
          if (q.p != null) now[c] = q.p;
          var fl = prev[c] != null && q.p != null && prev[c] !== q.p ? (q.p > prev[c] ? " fl-up" : " fl-dn") : "";
          return '<div class="wl-row" data-open="' + esc(c) + '" data-kn="' + esc(nm) + '" role="button" tabindex="0"><div class="wl-in"><div class="nm"><b>' + esc(nm) + "</b><span>" + esc(c.replace(/^US:/, "美股 ")) +
            (p != null ? ' ・ <i class="vt-' + S.band(p)[0] + '">' + S.band(p)[1] + "</i>" : "") + '</span></div><div class="sp" data-sp="' + esc(c) + '"></div><div class="px' + fl + '"><b>' + (q.p != null ? S.fmt(q.p, S.pd(q.p)) : "—") +
            '</b><span class="pill ' + S.cls(q.ch) + '">' + (q.ch != null ? S.pct(q.ch) : "—") + '</span></div><button class="wl-del" data-wdel="' + esc(c) + '" aria-label="移除 ' + esc(nm) + '">移除</button></div></div>';
        }).join("") + "</div>" + (S.D.live ? '<p class="ap-note">報價 ' + esc(S.liveT()) + "，自選清單只存在這台裝置的瀏覽器。</p>" : "");
      store.set("tw_watch_prev", now);
      $$("[data-sp]", root).forEach(function (el) {
        S.load(el.dataset.sp).then(function (j) {
          var c = j.c_.slice(-40), q = S.q(el.dataset.sp);
          if (q && q.p && D0(j, q) && Math.abs(q.p / c[c.length - 1] - 1) < 0.25) c.push(q.p);
          el.innerHTML = sparkSvg(c, 90, 30);
          var row = el.closest(".wl-row"), px = $(".px b", row);
          if (!q && px && px.textContent === "—") { // 美股、指數：用日 K 收盤
            var a = j.c_[j.c_.length - 1], b = j.c_[j.c_.length - 2], ch = a / b - 1, ix = (S.D.idx || {})[el.dataset.sp];
            px.textContent = S.fmt(ix ? ix[0] : a, S.pd(a)); var pl = $(".pill", row); pl.textContent = S.pct(ix ? ix[1] : ch); pl.className = "pill " + S.cls(ix ? ix[1] : ch);
          }
        }).catch(function () { /* 沒有日 K：不畫走勢線 */ });
      });
      swipe(root);
    });
  }
  function D0(j, q) { if (q && q.us) return j && j.d && j.d[j.d.length - 1] < q.day; return j && j.d && W().D.live && j.d[j.d.length - 1] < W().D.live.d; }
  function swipe(root) {
    $$(".wl-row", root).forEach(function (r) {
      var inn = $(".wl-in", r), x0 = null, dx = 0, moved = false;
      r.addEventListener("pointerdown", function (e) { if (e.pointerType === "mouse" && e.button) return; x0 = e.clientX; dx = 0; moved = false; inn.style.transition = "none"; });
      r.addEventListener("pointermove", function (e) { if (x0 == null) return; dx = Math.min(0, e.clientX - x0); if (dx < -8) { moved = true; inn.style.transform = "translateX(" + Math.max(dx, -120) + "px)"; } });
      var end = function () {
        if (x0 == null) return; x0 = null; inn.style.transition = "";
        if (dx < -90) { r.classList.add("gone"); setTimeout(function () { watch.remove(r.dataset.open); toast("已從自選移除"); }, reduce ? 0 : 220); } else inn.style.transform = "";
        if (moved) r.dataset.swiped = "1";
      };
      r.addEventListener("pointerup", end); r.addEventListener("pointercancel", end); r.addEventListener("pointerleave", end);
    });
  }

  /* ================= 今日摘要（盤中頁台股畫面最上方） ================= */
  function renderToday() {
    var main = $('[data-twview="pulse"] main');
    if (!main || $(".td", main)) return;
    var verdict = $(".verdict", main), tiles = $(".tiles", main), hdr = $(":scope > header", main);
    ready().then(function () {
      var S = W(), ix = (S.D.idx || {}), t = ix.TAIEX || [], o = ix.OTC || [];
      var L = S.D.live ? S.D.live.r.filter(function (r) { return r[2] !== "ETF"; }) : [], up = L.filter(function (r) { return r[5] > 0; }).length, dn = L.filter(function (r) { return r[5] < 0; }).length;
      var lu = num($("#mb-tiles .mb-tile.up")), ld = num($("#mb-tiles .mb-tile.dn"));
      var vl = verdict ? $(".l", verdict).firstChild : null, vText = vl ? vl.textContent.replace(/[\u{1F300}-\u{1FAFF}☀-➿]/gu, "").trim() : "";
      var vd = verdict && $(".d", verdict) ? $(".d", verdict).textContent : "";
      var pace = tileVal("推估量能"), paceTxt = "—";
      if (pace && /x$/.test(pace)) { var pv = parseFloat(pace); paceTxt = pv >= 1 ? "比平常多 " + Math.round((pv - 1) * 100) + "%" : "比平常少 " + Math.round((1 - pv) * 100) + "%"; }
      var flow = $$("section").filter(function (s) { var h = $("h2", s); return h && h.textContent.indexOf("族群資金流向") === 0; })[0];
      // 資金流向：量放大「而且」平均上漲的族群才算流入；量放大但下跌＝出逃，分開寫
      var gr = flow ? $$("tbody tr", flow).map(function (r) { return {n: r.cells[0].textContent.trim(), ch: parseFloat(r.cells[4].textContent), m: parseFloat(r.cells[6].textContent)}; }) : [];
      var hot = gr.filter(function (g) { return g.ch > 0 && g.m >= 1; }).slice(0, 3), cold = gr.filter(function (g) { return g.ch <= -1 && g.m >= 1.2; }).slice(0, 3);
      var gn = {}; S.groups().grp.forEach(function (x) { gn[x.name] = x.codes.length; });
      var big = hot.filter(function (g) { return !gn[g.n] || gn[g.n] >= 3; });  // 只有 1～2 檔的族群不代表「錢的方向」
      var wl = watch.list().filter(function (c) { return S.q(c) && !/^US:/.test(c); }), wu = wl.filter(function (c) { return S.q(c).ch > 0; }).length, wd = wl.filter(function (c) { return S.q(c).ch < 0; }).length;
      var word = t[1] == null ? "" : (t[1] >= 0.01 ? "大漲" : t[1] > 0.002 ? "上漲" : t[1] > 0 ? "小漲" : t[1] > -0.002 ? "小跌" : t[1] > -0.01 ? "下跌" : t[1] > -0.02 ? "大跌" : "重挫") + " " + Math.abs(t[1] * 100).toFixed(2) + "%";
      if (t[1] <= -0.02 && /觀望|整理/.test(vText)) { vText = "大盤重挫"; vd = "指數跌超過 2%，成交量" + (parseFloat(pace) >= 1 ? "放大" : "沒有同步放大"); }
      var line = ["大盤" + word, vText === "大盤重挫" ? "" : vText, big.length ? "成交最熱 " + big.slice(0, 2).map(function (g) { return g.n; }).join("、") : cold.length ? "多數族群資金撤出" : ""].filter(Boolean).join(" ・ ");
      // 指數和多數股票方向相反時，說明原因：台積電權重最大，常是它在拉或拖
      var ts = S.q("2330"), why = "";
      if (ts && t[1] != null && Math.abs(t[1]) >= 0.001 && ts.ch * t[1] > 0 && (t[1] < 0 ? up > dn * 1.15 : dn > up * 1.15))
        why = '<span class="td-why">' + (t[1] < 0 ? "多數股票上漲，指數卻下跌：" : "多數股票下跌，指數卻上漲：") + "權重最大的台積電 <b class=\"" + S.cls(ts.ch) + '">' + S.pct(ts.ch) + "</b>" + (t[1] < 0 ? "，把指數拉低。" : "，把指數撐高。") + "</span>";
      // 走勢圖直接放進指數卡片，不用往下找
      var cs = $$("section", main).filter(function (x) { var h = $("h2", x); return h && h.textContent.indexOf("加權指數盤中走勢") === 0; })[0], cg = cs && $("svg.chart", cs), spk = "";
      if (cg && $("polyline", cg)) {
        var rl = $(".refline", cg), ry = rl ? rl.getAttribute("y1") : null;
        spk = '<svg class="td-ch ' + S.cls(t[1]) + '" viewBox="100 6 526 172" preserveAspectRatio="none" role="img" aria-label="加權指數今日走勢">' + (ry ? '<line x1="100" x2="626" y1="' + ry + '" y2="' + ry + '"/>' : "") +
          '<polyline points="' + $("polyline", cg).getAttribute("points") + '"/></svg><span class="td-ax"><i>09:00</i><i>虛線＝昨收</i><i>13:30</i></span>';
        cs.classList.add("ap-dup");
      }
      var chip = function (g, c) { return '<button data-grp="' + esc(g.n) + '" class="' + c + '">' + esc(g.n) + (gn[g.n] ? "<small>" + gn[g.n] + " 檔</small>" : "") + " <i>" + (g.ch > 0 ? "+" : "") + g.ch.toFixed(1) + "%</i></button>"; };
      var mine = '<div class="td-c td-wide td-w' + (wl.length ? " has" : "") + '"><span class="td-l">我的自選 <a href="watch.html">全部 ›</a></span>' + (wl.length ? '<div class="td-wl">' + wl.slice(0, 6).map(function (c) { var q = S.q(c);
        return '<button data-open="' + c + '" data-kn="' + esc(S.nameOf(c)) + '"><b>' + esc(S.nameOf(c)) + "</b><span>" + S.fmt(q.p, S.pd(q.p)) + '</span><i class="' + S.cls(q.ch) + '">' + S.pct(q.ch) + "</i></button>"; }).join("") + "</div>"
        : '<span class="td-sub">把常看的股票加進來，每天打開第一眼就看到。</span><button class="ap-btn" data-search>搜尋股票加入</button>') + "</div>";
      var box = document.createElement("div");
      box.className = "td";
      box.innerHTML = '<p class="td-line">' + esc(line) + "</p>" +
        '<div class="td-grid">' +
        '<button class="td-c td-big" data-open="TAIEX" data-kn="加權指數"><span class="td-l">加權指數</span><b class="td-n ' + S.cls(t[1]) + '" data-roll="' + (t[0] || "") + '">' + S.fmt(t[0], 2) + '</b><span class="td-s ' + S.cls(t[1]) + '">' + S.pct(t[1]) +
        '</span><span class="td-sub">櫃買 ' + S.fmt(o[0], 2) + ' <i class="' + S.cls(o[1]) + '">' + S.pct(o[1]) + "</i>　" + esc(t[2] || "") + "</span>" + spk + "</button>" + (wl.length ? mine : "") +
        '<div class="td-c"><span class="td-l">行情判斷</span><b class="td-m">' + esc(vText || "—") + '</b><span class="td-sub">' + esc(vd) + "</span></div>" +
        '<div class="td-c"><span class="td-l">成交量</span><b class="td-m">' + paceTxt + '</b><span class="td-sub">推估全天成交量和近 20 日平均相比</span></div>' +
        '<div class="td-c td-wide"><span class="td-l">漲跌家數</span><div class="td-br"><i class="up" style="flex:' + up + '"></i><i class="dn" style="flex:' + dn + '"></i></div><span class="td-sub"><b class="up">漲 ' + up + '</b>　<b class="dn">跌 ' + dn + "</b>" + (lu != null ? "　漲停 " + lu + "／跌停 " + ld : "") + "</span>" + why + "</div>" +
        '<div class="td-c td-wide"><span class="td-l">今天哪裡特別熱 <small>成交比平常多；點一下看是哪些股票</small></span>' + (hot.length ? '<div class="td-fl"><span>放量漲</span><div class="td-chips">' + hot.map(function (g) { return chip(g, "up"); }).join("") + "</div></div>" : '<span class="td-sub">今天沒有放量上漲的族群</span>') +
        (cold.length ? '<div class="td-fl"><span>放量跌</span><div class="td-chips">' + cold.map(function (g) { return chip(g, "dn"); }).join("") + "</div></div>" : "") + "</div>" + (wl.length ? "" : mine) +
        "</div>";
      main.insertBefore(box, hdr ? hdr.nextSibling : main.firstChild);
      document.documentElement.classList.add("ap-today");
      // 原本的指標收進「所有指標」
      if (verdict && tiles) {
        var d = document.createElement("details"); d.className = "td-all";
        d.innerHTML = "<summary>所有指標</summary>";
        box.after(d); d.appendChild(verdict); d.appendChild(tiles);
      }
      // 「所有指標」裡的家數原本是抽樣估計，和上面全市場的數字對不起來：統一用全市場
      if (up + dn > 500) $$(".tile", main).forEach(function (x) {
        var k = x.dataset.t0 || ($(".t", x) || {}).textContent || "", v = $(".v", x), s = $(".s", x), fx = null;
        if (k.indexOf("上漲比例") === 0 || k.indexOf("上漲家數比例") === 0) fx = Math.round(up / (up + dn) * 100) + "%";
        else if (k.indexOf("漲停") === 0 && lu != null) fx = lu + "／" + ld;
        if (fx && v) { v.textContent = fx; if (s) s.textContent = "全市場（上市＋上櫃）"; }
      });
      roll($(".td-n", box));
      // 標題列精簡成一行
      var meta = hdr && $(".meta", hdr);
      if (meta) { var shut = /已收盤/.test(meta.textContent); meta.textContent = (shut ? "已收盤" : "盤中") + "・" + ((meta.textContent.match(/更新 (\d\d:\d\d)/) || [])[1] || "") + " 更新"; }
      // 族群表：點一列就看成分股
      if (flow) { var ft = $("table", flow); if (ft) ft.classList.add("ap-grp"); $("h2", flow).textContent = "族群資金流向"; var mh = $$("th", flow)[6]; if (mh) mh.textContent = "資金倍數"; var known = S.groups().grp.map(function (g) { return g.name; });
        $$("tbody tr", flow).forEach(function (r) { var n = r.cells[0].textContent.trim(); if (known.indexOf(n) >= 0) r.dataset.grp = n; }); }
      // 事件：推播紀錄不是行情，不顯示
      $$(".ev li", main).forEach(function (li) { if (/已推播/.test(li.textContent)) li.remove(); });
      $$(".ev", main).forEach(function (u) { if (!u.children.length) u.closest("section").classList.add("ap-dup"); });
      // 手機：泡泡圖預設收起，要看再點開（下面的族群表是同一份資料）
      var mp = $$("section", main).filter(function (x) { var h = $("h2", x); return h && h.textContent.indexOf("盤中資金地圖") === 0; })[0];
      if (mp) { var h2 = $("h2", mp), open = !matchMedia("(max-width:760px)").matches;
        mp.classList.add("ap-map"); mp.classList.toggle("shut", !open);
        var tb = document.createElement("button"); tb.type = "button"; tb.className = "ap-tg"; tb.textContent = "展開"; tb.setAttribute("aria-expanded", open);
        tb.addEventListener("click", function () { var sh = mp.classList.toggle("shut"); tb.textContent = sh ? "展開" : "收起"; tb.setAttribute("aria-expanded", !sh); }); h2.appendChild(tb); }
    });
  }
  function num(el) { if (!el) return null; var m = el.textContent.match(/\d+/); return m ? +m[0] : null; }
  function tileVal(t) { var x = $$(".tile").filter(function (e) { var tt = $(".t", e); return tt && (e.dataset.t0 || tt.textContent).indexOf(t) === 0; })[0]; return x ? $(".v", x).textContent.trim() : null; }
  function roll(el) { // 指數從上次看到的數字滾到最新
    if (!el) return;
    var to = parseFloat(el.dataset.roll), from = store.get("tw_last_taiex", null);
    store.set("tw_last_taiex", to);
    if (reduce || !from || !to || from === to) return;
    var t0 = performance.now(), D = 700;
    (function f(now) { var k = Math.min(1, (now - t0) / D), e = 1 - Math.pow(1 - k, 3); el.textContent = W().fmt(from + (to - from) * e, 2); if (k < 1) requestAnimationFrame(f); })(t0);
    el.classList.add(to > from ? "fl-up" : "fl-dn");
  }

  /* ================= 白話標籤與 ⓘ 說明 ================= */
  var PLAIN = {"推估量能": "成交量（比平常）", "上漲比例": "上漲家數比例", "等權平均漲跌": "一般股平均漲跌", "指數位置": "今日高低位置", "台指期價差": "期貨比現貨"};
  function plainTiles() {
    $$(".tile").forEach(function (t) {
      var tt = $(".t", t), s = $(".s", t);
      if (!tt || t.dataset.ap) return;
      t.dataset.ap = "1"; t.dataset.t0 = tt.textContent.trim();
      Object.keys(PLAIN).forEach(function (k) { if (tt.textContent.indexOf(k) === 0) tt.textContent = PLAIN[k]; });
      tt.textContent = tt.textContent.replace(/\s*[\u{1F300}-\u{1FAFF}]/gu, "");
      if (s && !t.hasAttribute("data-k") && s.textContent.length > 8) {
        s.classList.add("ap-tip"); s.hidden = true;
        var b = document.createElement("button"); b.className = "ap-i"; b.type = "button"; b.setAttribute("aria-label", "說明"); b.textContent = "i";
        b.addEventListener("click", function (e) { e.stopPropagation(); s.hidden = !s.hidden; b.setAttribute("aria-expanded", !s.hidden); });
        tt.appendChild(b);
      }
    });
    $$(".verdict .badge").forEach(function (b) {  // 只有真的要改時才改（每改一次都會觸發重新檢查，避免無限循環拖慢頁面）
      if (b.textContent.indexOf("方向分數") >= 0) b.textContent = b.textContent.replace("方向分數", "多空力道");
    });
  }

  /* ================= 長清單收合：先顯示前 10 筆，按「展開全部」就在原地展開，照常上下滑動 ================= */
  var LIMIT = 10;
  function collapseTables() {
    $$("main table, #mb table, .ds-main table").forEach(function (tb) {
      if (tb.closest(".ws, .ap-wrap, .td-all")) return;
      var rows = $$(":scope > tbody > tr", tb), box = tb.parentNode;
      var btn = box.nextElementSibling && box.nextElementSibling.classList.contains("ap-more-btn") ? box.nextElementSibling : null;
      if (rows.length <= LIMIT + 3) { rows.forEach(function (r) { if (r.classList.contains("ap-hide")) r.classList.remove("ap-hide"); }); if (btn) btn.remove(); return; }
      var open = box.dataset.apOpen === "1";  // 狀態記在外框：表格重新產生（切換漲停／跌停等分頁）也不會失效
      rows.forEach(function (r, i) { var h = !open && i >= LIMIT; if (r.classList.contains("ap-hide") !== h) r.classList.toggle("ap-hide", h); });
      if (!btn) {
        btn = document.createElement("button"); btn.className = "ap-more-btn"; btn.type = "button";
        box.after(btn);
        btn.addEventListener("click", function () {
          var wasOpen = box.dataset.apOpen === "1";
          box.dataset.apOpen = wasOpen ? "" : "1";
          collapseTables();
          if (wasOpen) { var r = box.getBoundingClientRect(); if (r.top < 0) scrollBy({top: r.top - 140, behavior: reduce ? "auto" : "smooth"}); }
        });
      }
      var label = open ? "收合，只顯示前 " + LIMIT + " 筆" : "展開全部 " + rows.length + " 筆";
      if (btn.textContent !== label) btn.textContent = label;
      btn.setAttribute("aria-expanded", open);
    });
  }

  // 本益比排行（便宜／昂貴／殖利率…各 30 檔）：不用框內捲動，改成前 10 檔＋展開全部
  function collapseLists() {
    $$(".pe-rank .rkl").forEach(function (l) {
      var items = $$(":scope > .rk", l), box = l.parentNode;
      var btn = l.nextElementSibling && l.nextElementSibling.classList.contains("ap-more-btn") ? l.nextElementSibling : null;
      if (!l.classList.contains("ap-flat")) l.classList.add("ap-flat");
      if (items.length <= LIMIT + 3) { if (btn) btn.remove(); return; }
      var open = box.dataset.apOpen === "1";
      items.forEach(function (r, i) { var h = !open && i >= LIMIT; if (r.classList.contains("ap-hide") !== h) r.classList.toggle("ap-hide", h); });
      if (!btn) {
        btn = document.createElement("button"); btn.className = "ap-more-btn"; btn.type = "button";
        l.after(btn);
        btn.addEventListener("click", function () { box.dataset.apOpen = box.dataset.apOpen === "1" ? "" : "1"; collapseLists(); });
      }
      var label = open ? "收合，只顯示前 " + LIMIT + " 檔" : "展開全部 " + items.length + " 檔";
      if (btn.textContent !== label) btn.textContent = label;
    });
  }

  // 市場頁法人買賣超：先看前 5 名
  function collapseSide() {
    $$("#topBuy, #topSell").forEach(function (l) {
      if (l.dataset.ap || l.children.length <= 6) return;
      l.dataset.ap = "1"; l.classList.add("ap-top5");
      var b = document.createElement("button"); b.type = "button"; b.className = "ap-more-btn"; b.textContent = "展開前 " + l.children.length + " 名"; l.after(b);
      b.addEventListener("click", function () { var o = !l.classList.toggle("ap-top5"); b.textContent = o ? "收合" : "展開前 " + l.children.length + " 名"; });
    });
  }
  // 本益比排行四張表：手機一次看一張，用上面的按鈕切換
  function rankSeg() {
    var g = $(".pe-rank");
    if (!g || g.dataset.ap) return;
    g.dataset.ap = "1"; g.dataset.v = peV;
    var names = ["最便宜", "最昂貴", "殖利率", "成交熱門"], bar = document.createElement("div");
    bar.className = "ap-seg pe-seg"; bar.setAttribute("role", "group");
    bar.innerHTML = names.map(function (n, i) { return '<button aria-pressed="' + (i === peV) + '">' + n + "</button>"; }).join("");
    g.before(bar);
    $$("button", bar).forEach(function (b, i) { b.addEventListener("click", function () { peV = i; g.dataset.v = i; $$("button", bar).forEach(function (x, k) { x.setAttribute("aria-pressed", k === i); }); }); });
  }
  var peV = 0;

  /* ================= 說明文字收合：各區塊底下的長段說明、資料來源，預設收起來，按「說明」才展開 ================= */
  function foldNotes() {
    $$(".note, .mb-note, .ch-note, .af-note, .xg-note, .ub-note, .uf-note").forEach(function (n) {
      if (n.closest("details.ap-fold, .ap-wrap, .ws-sheet") || n.textContent.trim().length < 60) return;
      var d = document.createElement("details");
      d.className = "ap-fold";
      d.innerHTML = "<summary>說明與資料來源</summary>";
      n.before(d);
      d.appendChild(n);
    });
  }

  /* ================= 市場（盤後）頁：一句話總結＋摘要卡片、白話用詞、分頁精簡 ================= */
  var QP = {"漲潮": ["加速流入", "法人淨買超、而且越買越多"], "輪動": ["流入放緩", "法人淨買超，但買的力道變小"],
            "觀望": ["流出放緩", "法人淨賣超，但賣的力道變小"], "退潮": ["加速流出", "法人淨賣超、而且越賣越多"]};
  function flowData() { try { return typeof D !== "undefined" && D && D.frames ? D : null; } catch (e) { return null; } }  // 盤後頁內嵌的資料
  function renderMarket() {
    var wrap = $("#mkTw > .wrap"), FD = flowData();
    if (!wrap || !FD || $(".td", wrap)) return;
    document.documentElement.classList.add("ap-market");
    var f = FD.frames[FD.frames.length - 1], secs = f.sectors, tx = FD.meta.taiex[f.date];
    var cnt = function (q) { return secs.filter(function (x) { return x.q === q; }).length; };
    var inds = secs.filter(function (x) { return x.k === "產業"; });
    var pool = inds.length >= 6 ? inds : secs;
    var inn = pool.slice().sort(function (a, b) { return b.x - a.x; }).slice(0, 3), out = pool.slice().sort(function (a, b) { return a.x - b.x; }).slice(0, 3);
    var buy = (FD.stocks.buy || []).slice(0, 3), sell = (FD.stocks.sell || []).slice(0, 3);
    var flowIn = secs.filter(function (x) { return x.x > 0; }).length, ratio = secs.length ? flowIn / secs.length : 0;
    var md = f.date.slice(5).replace("-", "/");
    var pct = function (v) { return v == null ? "—" : (v > 0 ? "+" : "") + (v * 100).toFixed(2) + "%"; };
    var cl = function (v) { return v > 0 ? "up" : v < 0 ? "dn" : ""; };
    var yi = function (v) { return (v > 0 ? "+" : "") + v.toFixed(1) + " 億"; };
    var line = [inn.length ? "近 5 日法人買最多：" + inn.slice(0, 2).map(function (x) { return x.n; }).join("、") : "", out.length ? "賣最多：" + out[0].n : ""].filter(Boolean).join(" ・ ");
    var box = document.createElement("div");
    box.className = "td td-mk";
    box.innerHTML = '<p class="td-line">' + esc(line) + "</p>" +
      '<div class="td-grid">' +
      '<button class="td-c td-big" data-open="TAIEX" data-kn="加權指數"><span class="td-l">' + md + ' 加權指數</span><b class="td-n ' + cl(tx) + '">' + pct(tx) + '</b><span class="td-sub">法人資金流入的板塊</span>' +
      '<div class="td-br"><i class="up" style="flex:' + flowIn + '"></i><i class="dn" style="flex:' + (secs.length - flowIn) + '"></i></div><span class="td-sub"><b class="up">流入 ' + Math.round(ratio * 100) + '%</b>　<b class="dn">流出 ' + (100 - Math.round(ratio * 100)) + "%</b>　共 " + secs.length + " 個板塊</span></button>" +
      '<div class="td-c"><span class="td-l">資金流入最多</span><div class="td-chips">' + inn.map(function (x) { return '<button data-flt="' + esc(x.n) + '">' + esc(x.n) + "</button>"; }).join("") + '</div><span class="td-sub">近 5 日法人淨買超：' + inn.map(function (x) { return yi(x.x); }).join("、") + "</span></div>" +
      '<div class="td-c"><span class="td-l">資金流出最多</span><div class="td-chips out">' + out.map(function (x) { return '<button data-flt="' + esc(x.n) + '">' + esc(x.n) + "</button>"; }).join("") + '</div><span class="td-sub">近 5 日法人淨賣超：' + out.map(function (x) { return yi(x.x); }).join("、") + "</span></div>" +
      '<div class="td-c td-wide"><span class="td-l">板塊狀態 <small>點一下在資金地圖上只看這一類</small></span><div class="td-q">' +
      ["漲潮", "輪動", "觀望", "退潮"].map(function (q) { return '<button data-q="' + q + '" title="' + QP[q][1] + '"><b>' + cnt(q) + "</b><span>" + QP[q][0] + "</span><i>" + q + "</i></button>"; }).join("") + "</div></div>" +
      "</div>";
    var hdr = $(":scope > header", wrap);
    wrap.insertBefore(box, hdr ? hdr.nextSibling : wrap.firstChild);
    // 摘要卡片的操作：板塊狀態 → 地圖篩選；板塊名稱 → 搜尋該板塊
    box.addEventListener("click", function (e) {
      var qb = e.target.closest("[data-q]"), fb = e.target.closest("[data-flt]");
      if (qb) { var k = $('.kpi[data-q="' + qb.dataset.q + '"]'); if (k) { k.click(); $$(".td-q button", box).forEach(function (b) { b.classList.toggle("on", b === qb && !b.classList.contains("on")); }); toMap(); } }
      if (fb) { var q = $("#q"); if (q) { q.value = fb.dataset.flt; q.dispatchEvent(new Event("input", {bubbles: true})); } var t = $('#mTabs [data-v="chart"]'); if (t) t.click(); toMap(); }
    });
    simplifyTabs();
  }
  function toMap() { var m = $("#mTabs"); if (m) m.scrollIntoView({behavior: reduce ? "auto" : "smooth", block: "start"}); }
  // 分頁精簡：常用 4 個放外面，其餘收進「更多」
  var PRIMARY = {chart: "資金地圖", rank: "板塊排行", board: "成交排行", morning: "晨報"};
  function simplifyTabs() {
    var bar = $("#mTabs");
    if (!bar || bar.dataset.ap) return;
    bar.dataset.ap = "1";
    var hidden = [];
    $$(":scope > .tab", bar).forEach(function (b) {
      var v = b.dataset.v;
      if (PRIMARY[v]) b.textContent = PRIMARY[v]; else { hidden.push(b); b.classList.add("ap-tabhide"); }
    });
    if (!hidden.length) return;
    var more = document.createElement("button");
    more.className = "tab ap-tabmore"; more.type = "button";
    bar.appendChild(more);
    var label = function () {
      var on = hidden.filter(function (b) { return b.classList.contains("on"); })[0];
      more.textContent = on ? on.textContent + " ▾" : "更多 ▾";
      more.classList.toggle("on", !!on);
    };
    label();
    new MutationObserver(label).observe(bar, {attributes: true, subtree: true, attributeFilter: ["class"]});
    more.addEventListener("click", function () {
      openSheet(head("更多分頁") + '<div class="ap-more">' + hidden.map(function (b, i) { return '<button class="ap-mi" data-tabi="' + i + '"><b>' + esc(b.textContent) + "</b><span>" + (TABDESC[b.dataset.v] || "") + "</span></button>"; }).join("") + "</div>");
      $$("[data-tabi]", body).forEach(function (x) { x.addEventListener("click", function () { closeSheet(); hidden[+x.dataset.tabi].click(); label(); }); });
    });
  }
  var TABDESC = {markets: "美股、日韓、匯率、原物料", etf: "00981A 等主動式 ETF 持股變化", extra: "融資券、借券、月營收、期貨選擇權", post: "外資投信 15 日、美股收盤", us: "美股板塊資金"};

  /* ================= 清單：迷你走勢線、☆ 按鈕、向左滑加入自選 ================= */
  var SPK = null;
  function sparkData() { if (!SPK) SPK = window["fe" + "tch"]("ws/spark.json", {cache: "no-cache"}).then(function (r) { return r.ok ? r.json() : {s: {}}; }).catch(function () { return {s: {}}; }); return SPK; }
  function decorateRows() {
    var rows = $$("tr[data-k], .li[data-c]").filter(function (r) { return !r.dataset.apd && !r.closest(".ws, .ap-wrap, .kc-ov"); });
    if (!rows.length) return;
    sparkData().then(function (sp) {
      var S = W(), live = S && S.q ? S : null;
      rows.forEach(function (r) {
        if (r.dataset.apd) return;
        r.dataset.apd = "1";
        var c = r.dataset.k || r.dataset.c;
        if (!/^\d{4,6}[A-Z]?$/.test(c)) return;
        var cell = r.tagName === "TR" ? nameCell(r) : $(".a > div", r);
        if (!cell) return;
        var arr = (sp.s || {})[c];
        var q = live && live.q(c);
        if (arr && q && q.p && sp.d && S.D.live && S.D.live.d > sp.d) arr = arr.concat([q.p]);
        var span = document.createElement("span"); span.className = "ap-rs";
        var slot = $(".spc", r); if (slot) cell = slot;
        span.innerHTML = (arr ? sparkSvg(arr, 46, 16) : "") + starBtn(c).replace('class="ap-star', 'class="ap-star ap-rstar');
        cell.appendChild(span);
        rowSwipe(r, c);
      });
    });
  }
  function nameCell(tr) {
    var kn = tr.dataset.kn || "", cells = Array.prototype.slice.call(tr.cells);
    return cells.filter(function (td) { return kn && td.textContent.indexOf(kn) >= 0; })[0] || cells[1] || cells[0];
  }
  function rowSwipe(r, c) {
    var sc = r.closest(".mb-tw, .tw, .tblw");
    if (sc && sc.scrollWidth > sc.clientWidth + 4) return;  // 表格本身可以左右捲動時不搶手勢，改用 ☆ 按鈕
    r.classList.add("ap-sw");
    var x0 = null, y0 = 0, dx = 0, lock = null;
    r.addEventListener("pointerdown", function (e) { if (e.pointerType !== "touch") return; x0 = e.clientX; y0 = e.clientY; dx = 0; lock = null; });
    r.addEventListener("pointermove", function (e) {
      if (x0 == null) return;
      var mx = e.clientX - x0, my = e.clientY - y0;
      if (lock == null && (Math.abs(mx) > 8 || Math.abs(my) > 8)) lock = Math.abs(mx) > Math.abs(my) ? "x" : "y";
      if (lock !== "x") return;
      dx = Math.max(-110, Math.min(0, mx));
      r.style.transform = "translateX(" + dx + "px)";
      r.classList.toggle("ap-swon", dx < -70);
    });
    var end = function () {
      if (x0 == null) return; x0 = null;
      r.style.transform = ""; r.classList.remove("ap-swon");
      if (lock === "x" && dx < -70) {
        r.dataset.swiped = "1"; setTimeout(function () { delete r.dataset.swiped; }, 400);
        var on = watch.toggle(c);
        $$('[data-star="' + c + '"]').forEach(function (b) { b.classList.toggle("on", on); b.setAttribute("aria-pressed", on); });
      }
    };
    r.addEventListener("pointerup", end); r.addEventListener("pointercancel", end);
  }

  /* ================= 頂部、分頁列、底部導覽 ================= */
  function chrome() {
    var html = document.documentElement, top = $("header.ds-top"), mq = matchMedia("(max-width:760px)");
    // 頂部高度：手機固定由 CSS 決定（報價帶會自然捲走、不佔位），電腦版才量實際高度
    var fix = function () { if (mq.matches || !top) html.style.removeProperty("--ds-top-h"); else html.style.setProperty("--ds-top-h", top.offsetHeight + "px"); };
    fix(); addEventListener("resize", fix);
    // 手機：往下滑時收起黏在頂部的分頁列，往上滑就出現。只做位移、不改高度，版面不會跳動
    var bars = $$(".tw-views, .tabs, .ch-tabs, .nw-themes"), y0 = scrollY, turn = scrollY, tick = false;
    var tuck = function (on) { bars.forEach(function (b) {
      if (!on) { b.classList.remove("ap-tuck"); return; }
      if (!b.classList.contains("ap-tuck") && b.offsetParent && b.getBoundingClientRect().top <= barH() + 1) b.classList.add("ap-tuck"); }); };
    var barH = function () { var b = $(".ds-bar"); return b ? b.offsetHeight : 48; };
    addEventListener("scroll", function () {
      if (tick || !mq.matches) return; tick = true;
      requestAnimationFrame(function () {
        tick = false;
        var y = Math.max(0, Math.min(scrollY, html.scrollHeight - innerHeight));  // iPhone 拉到底會回彈，超出的不算
        html.classList.toggle("ap-moved", y > 4);
        if ((y > y0) !== (y0 > turn)) turn = y0;
        if (y - turn > 10) tuck(true); else if (turn - y > 16 || y < 40) tuck(false);
        y0 = y;
      });
    }, {passive: true});
    document.addEventListener("focusin", function (e) { if (e.target.closest && e.target.closest(".ap-tuck")) tuck(false); });
    // 底部分頁：手指按下就先抓目的頁，放開時幾乎已經好了；點目前這一頁＝回到最上面
    $$(".ds-tabbar a").forEach(function (a) {
      a.addEventListener("pointerdown", function () {
        a.classList.add("tap");
        if (!a.classList.contains("on") && !a.dataset.pf) { a.dataset.pf = 1; var l = document.createElement("link"); l.rel = "prefetch"; l.href = a.href; document.head.appendChild(l); }
      });
      a.addEventListener("click", function (e) {
        if (a.getAttribute("aria-current") === "page" && scrollY > 10) { e.preventDefault(); e.stopPropagation(); scrollTo({top: 0, behavior: reduce ? "auto" : "smooth"}); }
      });
    });
    themeInit();
    layoutDesk();
    // 底部「更多」與搜尋按鈕
    $$(".ds-tabbar [data-more]").forEach(function (b) { b.addEventListener("click", function (e) { e.preventDefault(); openMore(); }); });
    var page = (location.pathname.split("/").pop() || "index.html").replace(".html", "");
    if (page === "chain" || page === "ai" || page === "trend" || page === "xiaoge" || page === "guru" || page === "week") $$(".ds-tabbar [data-more]").forEach(function (b) { b.classList.add("on"); });
  }

  /* ================= 日間／夜間開關：自動（跟手機）→ 日間 → 夜間 ================= */
  var THEMES = [["", "自動（跟著手機設定）"], ["light", "日間"], ["dark", "夜間"]];
  var ICON = {
    "": '<svg viewBox="0 0 24 24" aria-hidden="true"><circle cx="12" cy="12" r="8"/><path d="M12 4a8 8 0 0 1 0 16z" fill="currentColor" stroke="none"/></svg>',
    light: '<svg viewBox="0 0 24 24" aria-hidden="true"><circle cx="12" cy="12" r="4.5"/><path d="M12 2.5v2M12 19.5v2M4.6 4.6 6 6M18 18l1.4 1.4M2.5 12h2M19.5 12h2M4.6 19.4 6 18M18 6l1.4-1.4"/></svg>',
    dark: '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M20 14.5A8 8 0 0 1 9.5 4a8 8 0 1 0 10.5 10.5z"/></svg>'
  };
  function themeNow() { return store.get("tw_theme", ""); }
  function themeApply(t, say) {
    if (t) document.documentElement.setAttribute("data-theme", t); else document.documentElement.removeAttribute("data-theme");
    store.set("tw_theme", t);
    var dark = t === "dark" || (!t && matchMedia("(prefers-color-scheme:dark)").matches);
    $$('meta[name="theme-color"]').forEach(function (m) { m.removeAttribute("media"); m.content = dark ? "#141120" : "#F4F3F7"; });
    var name = THEMES.filter(function (x) { return x[0] === t; })[0][1];
    $$("[data-theme-btn]").forEach(function (b) { b.innerHTML = ICON[t]; b.setAttribute("aria-label", "底色：" + name + "（點一下切換）"); b.title = "底色：" + name; });
    if (say) toast("底色：" + name);
  }
  function themeInit() {
    var t = themeNow(); if (["", "light", "dark"].indexOf(t) < 0) t = "";
    themeApply(t, false);
    $$("[data-theme-btn]").forEach(function (b) {
      b.addEventListener("click", function () { var i = THEMES.map(function (x) { return x[0]; }).indexOf(themeNow()); themeApply(THEMES[(i + 1) % 3][0], true); });
    });
  }
  /* 電腦版兩欄：只讓小表格並排，寬的表格、資金地圖、走勢圖都佔整列 */
  function layoutDesk() {
    $$('[data-twview="pulse"] main section').forEach(function (sec) {
      var h = $("h2", sec), t = h ? h.textContent : "";
      if (/^成交值前 10 名/.test(t) && $("#mb")) { sec.classList.add("ap-dup"); sec.parentNode.classList.add("ap-one"); }  // 上面「成交值前 100」已經有，不重複
      else if (/^成交值前 10 名|^爆量股/.test(t)) sec.classList.add("ap-half");
      var th = $$("thead th", sec);  // 手機上名稱已經看得出是哪檔，代號欄先藏起來，讓漲跌幅不被擠掉
      if (th[1] && th[1].textContent.trim() === "代號") { var tb = $("table", sec); if (tb) tb.classList.add("ap-nocode"); }
    });
  }

  /* ================= 事件 ================= */
  document.addEventListener("click", function (e) {
    var t = e.target;
    if (t.closest("[data-close]")) { e.preventDefault(); closeSheet(); return; }
    var st = t.closest("[data-star]");
    if (st) { e.preventDefault(); e.stopPropagation(); var c = st.dataset.star, on = watch.toggle(c); $$('[data-star="' + c + '"]').forEach(function (b) { b.classList.toggle("on", on); b.setAttribute("aria-pressed", on); if (!reduce) { b.classList.remove("pop"); void b.offsetWidth; b.classList.add("pop"); } }); return; }
    if (t.closest("[data-search]")) { e.preventDefault(); openSearch(); return; }
    var del = t.closest("[data-wdel]");
    if (del) { e.preventDefault(); e.stopPropagation(); watch.remove(del.dataset.wdel); toast("已從自選移除"); return; }
    if (t.closest("[data-wedit]")) { var r = $("#watchApp"), ed = r.classList.toggle("editing"); t.closest("[data-wedit]").setAttribute("aria-pressed", ed); t.closest("[data-wedit]").textContent = ed ? "完成" : "編輯"; return; }
    var sg = t.closest("[data-seg]");
    if (sg) { store.set("tw_" + sg.dataset.seg, Number(sg.dataset.v)); var on = $("[data-atab].on", body); if (on) on.click(); return; }
    if (t.closest("[data-fresh]")) { location.replace(location.pathname + "?r=" + Date.now() + location.hash); return; }
    var ts = t.closest("[data-theme-set]");
    if (ts) { themeApply(ts.dataset.themeSet, false); $$("[data-theme-set]").forEach(function (b) { b.setAttribute("aria-pressed", b === ts); }); return; }
    var li = t.closest(".li[data-c]");
    if (li && SAFE.test(li.dataset.c)) { e.preventDefault(); e.stopImmediatePropagation(); if (!li.dataset.swiped) { remember(li.dataset.c); openStock(li.dataset.c); } return; }
    var gp = t.closest("[data-grp]");
    if (gp) { openGroup(gp.dataset.grp); return; }
    var ug = t.closest("[data-usgrp]");
    if (ug) { backTo = null; openUsGroup(ug.dataset.usgrp); return; }
    var us = t.closest("[data-ussort]");
    if (us) { openUsGroup(us.closest("[data-usname]").dataset.usname, us.dataset.ussort); return; }
    if (t.closest("[data-back]")) { goBack(); return; }
    var at = t.closest("[data-atab]");
    if (at) { var bx = $(".ap-stock", body); if (bx) pane(bx.dataset.code, at.dataset.atab); return; }
    var kf = t.closest("[data-kfull]");
    if (kf && kf.closest(".ap-wrap") && window.KChart) { var code = kf.dataset.kfull, q = W() && W().q(code); window.KChart.open(code, kf.dataset.kname, q && W().D.live ? {p: q.p, o: q.o, h: q.h, l: q.l, v: q.v, ch: q.ch, d: W().D.live.d} : null); return; }
    var op = t.closest("[data-open]");
    if (op) {
      if (op.dataset.swiped) { delete op.dataset.swiped; return; }
      e.preventDefault(); if (op.closest(".ap-wrap")) rememberList(); else backTo = null; remember(op.dataset.open); openStock(op.dataset.open, op.dataset.kn); return;
    }
    var sc = t.closest("#wsPE [data-sc]");  // 本益比排行：也用個股卡片
    if (sc && SAFE.test(sc.dataset.sc)) { e.preventDefault(); e.stopImmediatePropagation(); remember(sc.dataset.sc); openStock(sc.dataset.sc); return; }
    // 全站：點任何股票（原本開 K 線視窗）→ 改開個股卡片；卡片裡再選「完整技術線圖」
    var sw = t.closest("[data-swiped]");
    if (sw) { e.preventDefault(); e.stopImmediatePropagation(); return; }
    var k = t.closest("[data-k]");
    if (k && !t.closest(".kc-ov, a[href], button.kbtn, .ws [data-sc]") && SAFE.test(k.dataset.k)) {
      e.preventDefault(); e.stopImmediatePropagation(); remember(k.dataset.k); openStock(k.dataset.k, k.dataset.kn);
    }
  }, true);
  document.addEventListener("keydown", function (e) {
    if (e.key === "Escape" && sheetOpen && !$(".kc-ov")) { closeSheet(); return; }
    var a = document.activeElement, typing = a && (a.tagName === "INPUT" || a.tagName === "TEXTAREA" || a.isContentEditable);
    if (e.key === "/" && !typing && !sheetOpen) { e.preventDefault(); openSearch(); }
    if ((e.key === "Enter" || e.key === " ") && a && a.matches && a.matches('[role="button"][data-open], [role="button"][data-grp]')) { e.preventDefault(); a.click(); }
  });
  document.addEventListener("watchchange", function () { renderWatch(); });
  function remember(c) { if (!SAFE.test(c)) return; var r = store.get("tw_recent", []).filter(function (x) { return x !== c; }); r.unshift(c); store.set("tw_recent", r.slice(0, 12)); }

  function init() {
    chrome();
    plainTiles();
    renderToday();
    renderMarket();
    renderWatch();
    collapseTables();
    decorateRows();
    foldNotes();
    collapseLists();
    collapseSide();
    rankSeg();
    var mo = new MutationObserver(function () { clearTimeout(mo.t); mo.t = setTimeout(function () { collapseTables(); plainTiles(); decorateRows(); foldNotes(); collapseLists(); collapseSide(); rankSeg(); }, 120); });
    mo.observe(document.body, {childList: true, subtree: true});
  }
  window.APP = {openStock: openStock, openSearch: openSearch, watch: watch, openSheet: openSheet, head: head, esc: esc, store: store};
  // 放在頁尾同步執行（AP_NOW）時，內容都已讀完，馬上整理版面，讓第一次畫面就是排好的樣子
  if (window.AP_NOW || document.readyState !== "loading") init(); else document.addEventListener("DOMContentLoaded", init);
})();
