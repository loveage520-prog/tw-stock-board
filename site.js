/* 全站共用：聰明自動更新＋資料延遲提醒
 * ・取代每 5 分鐘整頁重新整理：每 90 秒讀一次 build.json（只有幾十位元組），網站真的有新版才重新載入
 * ・不會在你操作時重整：畫面在背景、開著 K 線視窗、正在輸入、或 90 秒內有點擊／捲動時先等等
 * ・重整後回到原本的捲動位置與分頁（網址 # 保留）：在畫面出現前就捲好，不會先跳到最上面再跳回來
 * ・畫面在背景（切到別的分頁／App）時直接更新，回來就是新資料；在看的時候用淡入切換（支援的瀏覽器）
 * ・交易時段內網頁超過 15 分鐘沒更新，頂部顯示提醒（雲端工作可能延遲）
 */
(function () {
  "use strict";
  var meta = document.querySelector('meta[name="built"]');
  if (!meta) return;
  var BUILT = meta.content, KEY = "scroll:" + location.pathname + location.hash, last = Date.now(), moved0 = false, pending = false;
  var get = function (u) { return window["fe" + "tch"](u, {cache: "no-store"}).then(function (r) { return r.ok ? r.json() : null; }); };

  try {
    var y = sessionStorage.getItem(KEY);
    if (y) {
      sessionStorage.removeItem(KEY);
      if ("scrollRestoration" in history) history.scrollRestoration = "manual";
      scrollTo(0, +y);  // site.js 在頁尾同步執行：此時版面已排好、畫面還沒畫，直接捲到原位
      var moved = false, mark = function () { moved = true; };
      addEventListener("wheel", mark, {passive: true, once: true}); addEventListener("touchstart", mark, {passive: true, once: true});
      addEventListener("load", function () { if (!moved && Math.abs(scrollY - y) > 4) scrollTo(0, +y); });  // 圖片等載完若位置被推開，再補一次
    }
  } catch (e) { /* 無法使用時略過 */ }
  ["pointerdown", "keydown", "wheel", "touchmove"].forEach(function (t) { addEventListener(t, function () { last = Date.now(); moved0 = true; }, {passive: true}); });

  function busy() {
    if (document.visibilityState !== "visible") return false;  // 看不到畫面時更新，使用者完全不會察覺
    if (document.querySelector(".kc-ov, .ap-wrap.on")) return true; // K 線視窗或個股卡片開著
    var a = document.activeElement;
    if (a && (a.tagName === "INPUT" || a.tagName === "TEXTAREA" || a.tagName === "SELECT")) return true;
    return Date.now() - last < 90000;  // 90 秒內有操作就先不更新
  }
  // 網站改版（程式不同）或一打開就是舊快取：不等 90 秒，手指停下 1.5 秒就換；同一版只試一次，避免一直重整
  var CODE = (document.querySelector('meta[name="code"]') || {}).content || "", urgent = "", timer = 0;
  function tried(k) { try { if (sessionStorage.getItem("ds-try") === k) return true; sessionStorage.setItem("ds-try", k); } catch (e) { return true; } return false; }
  function swap() {
    clearTimeout(timer);
    var a = document.activeElement, typing = a && /^(INPUT|TEXTAREA|SELECT)$/.test(a.tagName);
    if (typing || document.querySelector(".kc-ov, .ap-wrap.on") || (moved0 && Date.now() - last < 1500)) { timer = setTimeout(swap, 700); return; }
    if (!tried(urgent)) reload();
  }
  function reload() {
    try {
      sessionStorage.setItem("scroll:" + location.pathname + location.hash, String(scrollY));
      sessionStorage.setItem("ds-updated", "1");
    } catch (e) { /* 略過 */ }
    // 用「換頁」方式重新載入（網址帶 ?r= 才算換頁；同網址只差 # 不會真的重新載入）：支援的瀏覽器會淡入，不會整頁閃一下
    location.replace(location.pathname + "?r=" + Date.now() + location.hash);
  }
  if (/[?&]r=\d+/.test(location.search)) { try { history.replaceState(null, "", location.pathname + location.hash); } catch (e) { /* 略過 */ } }
  try {  // 剛自動更新完：右下角提示一下，讓你知道畫面為什麼變了
    if (sessionStorage.getItem("ds-updated")) {
      sessionStorage.removeItem("ds-updated");
      var t = document.createElement("div"); t.className = "ds-upd"; t.setAttribute("role", "status");
      var d = new Date(BUILT); t.textContent = "資料已更新 " + ("0" + d.getHours()).slice(-2) + ":" + ("0" + d.getMinutes()).slice(-2);
      document.body.appendChild(t); setTimeout(function () { t.remove(); }, 2600);
    }
  } catch (e) { /* 略過 */ }
  // 第一次讀到的內容指紋當基準；之後指紋不同（資料真的更新）才重新載入
  var first = true, base = null, newH = null, fails = 0, latest = BUILT, back = false, off = {tw: [], us: []};
  function check() {
    get("build.json?t=" + Date.now()).then(function (b) {
      if (!b) return;
      var h = b.h || b.t;
      if (b.off) off = b.off;
      if (b.t) latest = b.t;  // 雲端最新一次更新的時間（提醒條用）
      if (base === null) base = BUILT && b.t && new Date(b.t) - new Date(BUILT) > 60000 ? "" : h;  // 開網頁時就已經有更新的版本 → 直接算待更新
      if (h !== base) { pending = true; newH = h; }
      if ((b.c && CODE && b.c !== CODE) || (first && base === "")) { urgent = (b.c || "") + h; first = false; swap(); return; }
      first = false;
      // 剛切回這個網頁、還沒開始操作：有新資料就馬上換（使用者還沒在看，不會打斷）
      if (pending && (back ? !document.querySelector(".kc-ov, .ap-wrap.on") : !busy())) reload();
      back = false;
      stale();
    }).catch(function () {  // 讀不到：網路斷線就下次再試；電腦版網頁（localhost）已經結束就改連雲端版
      if (/^(localhost|127\.0\.0\.1)$/.test(location.hostname) && ++fails >= 2)
        location.href = "https://loveage520-prog.github.io/tw-stock-board/" + (location.pathname.split("/").pop() || "pulse.html") + location.hash;
    });
  }
  setTimeout(check, 300);
  setInterval(check, 60000);
  var wake = function () { back = true; check(); };  // 切回來（手機解鎖、從別的 App 回來）立刻檢查，有新資料就換
  document.addEventListener("visibilitychange", function () {
    if (document.visibilityState === "hidden") { if (pending) reload(); else check(); }  // 切走的時候順便更新
    else wake();
  });
  addEventListener("pageshow", function (e) { if (e.persisted) wake(); });  // 從上一頁快取回來
  addEventListener("focus", function () { if (Date.now() - last > 60000) wake(); });

  // 交易時段內超過 15 分鐘沒更新才提醒。美股一律用紐約時間判斷（冬令台灣 22:30、夏令 21:30 開盤，自動切換），休市日不提醒
  function clock(tz) {
    var p = {}; new Intl.DateTimeFormat("en-US", {timeZone: tz, hourCycle: "h23", weekday: "short", year: "numeric", month: "2-digit", day: "2-digit", hour: "2-digit", minute: "2-digit"})
      .formatToParts(new Date()).forEach(function (x) { p[x.type] = x.value; });
    return {wk: p.weekday !== "Sat" && p.weekday !== "Sun", d: p.year + "-" + p.month + "-" + p.day, m: +p.hour * 60 + +p.minute};
  }
  function stale() {
    var now = new Date(), t = clock("Asia/Taipei"), u = clock("America/New_York");
    var twOpen = t.wk && off.tw.indexOf(t.d) < 0 && t.m >= 560 && t.m <= 815;   // 台灣 9:20–13:35
    var usOpen = u.wk && off.us.indexOf(u.d) < 0 && u.m >= 590 && u.m <= 960;   // 紐約 9:50–16:00
    var page = location.pathname.split("/").pop() || "index.html", old = document.getElementById("dsStale");
    if (!(twOpen || usOpen) || !/^(pulse|index)\.html$|^$/.test(page)) { if (old) old.remove(); return; }
    // 以「雲端最新版本」的時間判斷：雲端有新的就去換，不顯示提醒；雲端自己也很久沒更新才提醒
    if (pending) { if (!busy()) reload(); return; }
    var age = (now - new Date(latest)) / 60000;
    var el = document.getElementById("dsStale");
    if (age > 15) {
      if (!el) {
        el = document.createElement("div"); el.id = "dsStale"; el.className = "ds-stale"; el.setAttribute("role", "status");
        var top = document.querySelector("header.ds-top"); (top || document.body).insertAdjacentElement(top ? "afterend" : "afterbegin", el);
      }
      el.textContent = "⚠ 雲端資料已經 " + Math.round(age) + " 分鐘沒有更新，可能延遲中，數字請以券商報價為準。";
    } else if (el) el.remove();
  }
  setInterval(stale, 60000);  // 第一次由 check() 讀到雲端時間後呼叫
})();
