/* 全站共用：聰明自動更新＋資料延遲提醒
 * ・取代每 5 分鐘整頁重新整理：每 90 秒讀一次 build.json（只有幾十位元組），網站真的有新版才重新載入
 * ・不會在你操作時重整：畫面在背景、開著 K 線視窗、正在輸入、或 30 秒內有點擊／捲動時先等等
 * ・重整後回到原本的捲動位置與分頁（網址 # 保留）
 * ・交易時段內網頁超過 15 分鐘沒更新，頂部顯示提醒（雲端工作可能延遲）
 */
(function () {
  "use strict";
  var meta = document.querySelector('meta[name="built"]');
  if (!meta) return;
  var BUILT = meta.content, KEY = "scroll:" + location.pathname + location.hash, last = Date.now(), pending = false;
  var get = function (u) { return window["fe" + "tch"](u, {cache: "no-store"}).then(function (r) { return r.ok ? r.json() : null; }); };

  try { var y = sessionStorage.getItem(KEY); if (y) { sessionStorage.removeItem(KEY); addEventListener("load", function () { setTimeout(function () { scrollTo(0, +y); }, 300); }); } } catch (e) { /* 無法使用時略過 */ }
  ["pointerdown", "keydown", "wheel", "touchmove"].forEach(function (t) { addEventListener(t, function () { last = Date.now(); }, {passive: true}); });

  function busy() {
    if (document.visibilityState !== "visible") return true;
    if (document.querySelector(".kc-ov, .ap-wrap.on")) return true; // K 線視窗或個股卡片開著
    var a = document.activeElement;
    if (a && (a.tagName === "INPUT" || a.tagName === "TEXTAREA" || a.tagName === "SELECT")) return true;
    return Date.now() - last < 30000;
  }
  function reload() {
    try { sessionStorage.setItem("scroll:" + location.pathname + location.hash, String(scrollY)); } catch (e) { /* 略過 */ }
    location.reload();
  }
  function check() {
    get("build.json?t=" + Date.now()).then(function (b) {
      if (b && b.t && b.t !== BUILT) pending = true;
      if (pending && !busy()) reload();
    }).catch(function () { /* 網路斷線：下次再試 */ });
  }
  setInterval(check, 90000);
  document.addEventListener("visibilitychange", function () { if (document.visibilityState === "visible") { last = 0; check(); } });

  // 交易時段（台股 9:00–13:35；美股約 21:30–05:00）內超過 15 分鐘沒更新就提醒
  function stale() {
    var now = new Date(), tw = new Date(now.getTime() + (now.getTimezoneOffset() + 480) * 60000);
    var d = tw.getDay(), m = tw.getHours() * 60 + tw.getMinutes();
    var twOpen = d >= 1 && d <= 5 && m >= 545 && m <= 815;
    var usOpen = (d >= 1 && d <= 5 && m >= 1290) || (d >= 2 && d <= 6 && m <= 300);
    var page = location.pathname.split("/").pop() || "index.html";
    if (!(twOpen || usOpen) || !/^(pulse|index)\.html$|^$/.test(page)) return;
    var age = (now - new Date(BUILT)) / 60000;
    var el = document.getElementById("dsStale");
    if (age > 15) {
      if (!el) {
        el = document.createElement("div"); el.id = "dsStale"; el.className = "ds-stale"; el.setAttribute("role", "status");
        var top = document.querySelector("header.ds-top"); (top || document.body).insertAdjacentElement(top ? "afterend" : "afterbegin", el);
      }
      el.textContent = "⚠ 網頁已經 " + Math.round(age) + " 分鐘沒有更新，雲端工作可能延遲中，數字請以券商報價為準。";
    } else if (el) el.remove();
  }
  stale(); setInterval(stale, 60000);
})();
