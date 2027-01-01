/* 新手說明：每頁「？」按鈕 → 這頁看什麼、怎麼用、容易誤會的地方＋名詞解釋
   初稿：Gemini；名詞逐條對照網站程式的實際算法後修正 */
(function () {
  "use strict";
  var A = window.APP;
  if (!A || !A.openSheet) return;
  var HELP = {
    today: {n: "今日・盤中脈動", what: "今天台股整體好不好？錢往哪些族群跑？",
      how: ["先看最上面一句話，知道大盤漲跌和氣氛。", "點「資金流向」的族群，看裡面有哪些股票。", "點任何一檔股票，看走勢、貴不貴、新聞。"],
      note: "熱門族群隨時會反轉。這裡告訴你「現在錢在哪」，不是「現在該買什麼」。", t: ["漲停", "鎖死", "漲停打開", "資金倍數", "位階", "法人"]},
    pe: {n: "今日・本益比位階", what: "現在的股價，跟自己過去 5 年比，算便宜還是貴？",
      how: ["先看指針，知道整個大盤現在貴不貴。", "切換排行，看位階最便宜或最貴的股票。", "點族群，看同類股票裡誰比較便宜。"],
      note: "「便宜」常常是因為獲利要變差；「昂貴」也可能繼續漲。只跟自己的過去比，不能拿來比兩家公司。", t: ["本益比", "位階", "標準差", "河流圖", "殖利率", "淨值比"]},
    stock: {n: "今日・個股・大盤", what: "這檔股票最近怎麼走？有什麼新聞？",
      how: ["用搜尋框輸入代號或名稱，或點左邊清單。", "看 K 線：紅色是收盤比開盤高，綠色是低。", "往下看本益比位階、五檔和相關新聞。"],
      note: "報價約 5 分鐘更新一次，不是即時報價；要下單請看券商。", t: ["K 線", "MA5／MA20／MA60", "五檔", "本益比", "位階"]},
    today_us: {n: "今日・美股", what: "美股現在怎麼樣？對台股有什麼影響？",
      how: ["先看指數和期貨，盤前看期貨最準。", "看「收盤重點」：強弱族群、台積電 ADR。", "切到「台灣供應鏈」，看跟台股有關的公司。"],
      note: "美股沒有漲跌停。盤前時段的個股和指數，是前一個交易日的收盤。", t: ["ADR 溢價", "VIX", "期貨"]},
    market: {n: "市場・台股資金", what: "外資、投信最近把錢搬到哪些產業？",
      how: ["先看「流入最多」和「流出最多」的板塊。", "點四種狀態，在資金地圖上只看那一類。", "點圓圈，看這個板塊裡是哪些股票在被買。"],
      note: "這是收盤後的資料，看的是最近 5 天。法人買過，不代表明天還會買。", t: ["法人", "買超", "賣超", "漲潮", "輪動", "觀望", "退潮"]},
    market_us: {n: "市場・美股資金", what: "美股現在哪些產業比大盤強、哪些比較弱？",
      how: ["先看 💡💰💸 三行重點。", "看四組名單：「改善」是剛開始轉強的。", "點產業名稱，看走勢和成分股。"],
      note: "強弱是跟 S&P 500 比。大盤跌 5%、它跌 2%，也會被算成「比較強」。", t: ["領先／改善／轉弱／落後", "CMF"]},
    watch: {n: "自選股", what: "我關心的股票，今天怎麼樣？",
      how: ["在任何股票的卡片上點 ☆，就會加進來。", "點一下看走勢、位階和新聞。", "不想看了：向左滑，再點「移除」。"],
      note: "清單只存在這台裝置的瀏覽器。換手機、清除瀏覽資料，清單就會不見。", t: ["位階"]},
    chain: {n: "產業鏈地圖", what: "一個產品從材料到成品，中間有哪些公司？",
      how: ["先選主題，例如「AI 資料中心」。", "點一個方塊，看它在做什麼、上下游是誰。", "點公司名稱，看日 K 線。"],
      note: "在同一條產業鏈，不代表股價會一起漲。", t: ["上游／下游", "ADR 溢價"]},
    ai: {n: "AI 營收", what: "這些 AI 公司，生意有沒有真的變好？",
      how: ["先看「年增」：跟去年同月比，最不受淡旺季影響。", "再看毛利率、營益率，確認有沒有賺到錢。", "點欄位名稱可以排序，點公司看細節。"],
      note: "月營收每月 10 日前公布，獲利每季才公布一次。營收成長，股價可能早就漲過了。", t: ["月增", "年增", "累計年增", "毛利率", "營益率", "EPS"]},
    xiaoge: {n: "小哥招式篩網", what: "今天有哪些股票，符合權證小哥公開講過的觀察條件？",
      how: ["先挑一個招式，看它的條件是什麼。", "紅點是偏多，綠點是偏空，黃點是警示。", "看每檔的 ✓，知道符合哪幾個條件。"],
      note: "一年回測裡，沒有任何招式能穩定贏過大盤。「符合」只代表條件成立，不是推薦買進。", t: ["投信", "投量比", "乖離", "布林通道", "券資比", "軋空", "週轉率", "待確認"]},
    trend: {n: "趨勢篩選", what: "哪些股票成交夠大、走勢較穩，而且法人持續在買？",
      how: ["先看上方的大盤燈號，再看名單。", "「離均線遠」代表已經漲多，追高風險較大。", "填總資金和可承受虧損，算出最多買幾股。"],
      note: "「停損」和「最多買幾股」是用公式算的風險上限，不是建議你去買。", t: ["MA5／MA20／MA60", "法人買超佔量", "日波動", "停損", "乖離"]},
    guru: {n: "五大師篩網", what: "用五位投資大師各自的標準，現在有哪些公司過關？",
      how: ["先選一位大師，看他重視什麼。", "切換台股或美股，看結果是哪一種。", "點公司，看哪一關過、哪一關沒過。"],
      note: "五套規則各自獨立，不能加總。門檻還沒做過回測；每週更新一次。", t: ["符合／等價格／待你判斷／缺資料", "ROE", "業主盈餘殖利率", "股價／估值"]},
    week: {n: "下周大事", what: "接下來一週，有哪些事可能影響股價？",
      how: ["先看有沒有休市。", "看每天的法說會、除權息和重要數據。", "點「會後重點」，看公司說了什麼。"],
      note: "除息當天股價會自動扣掉股利，看起來像下跌，其實不是真的跌。", t: ["法說會", "除權息"]}
  };
  var TERMS = {
    "K 線": "一根代表一天。紅色＝收盤比開盤高，綠色＝收盤比開盤低；上下細線是當天最高和最低價。",
    "本益比": "股價 ÷ 一年的每股獲利。18 倍，可以想成照現在的獲利要 18 年賺回股價。",
    "位階": "現在的本益比，和自己過去 5 年平均差多少。本站分成便宜、偏低、合理、偏高、昂貴。",
    "標準差": "衡量「離平常多遠」的單位。位階 +2 代表比平常貴很多，很少見；0 代表跟平常差不多。",
    "河流圖": "把便宜到昂貴畫成一條條色帶，看現在的位置落在哪一條。",
    "殖利率": "一年配的現金股利 ÷ 股價。5% 代表花 100 元買，一年大約領 5 元。",
    "淨值比": "股價 ÷ 每股淨值（公司資產扣掉負債）。1 倍代表股價剛好等於帳面價值。",
    "ETF": "把一籃子股票或債券包成一檔來買賣。例如 0050 一次買進台灣最大的 50 家公司。名稱有「正2」「反1」的是槓桿型，不適合長期放著。",
    "法人": "專業機構：外資、投信、自營商。資金大，動向常影響股價。",
    "外資": "國外的機構投資人，資金最大，對台積電這類大型股影響最深。",
    "投信": "國內發行基金和 ETF 的公司。有時大買只是 ETF 換股，買完就停。",
    "買超": "當天買的比賣的多。",
    "賣超": "當天賣的比買的多。",
    "漲停": "台股一天最多漲約 10%，到頂就不能再漲。",
    "跌停": "台股一天最多跌約 10%，到底就不能再跌。",
    "鎖死": "漲停後還有很多人排隊要買、幾乎沒人賣，價格卡住不動（跌停則相反）。",
    "漲停打開": "碰過漲停，後來有人賣出，股價又掉下來。",
    "資金倍數": "這個族群今天佔全市場成交的比重，是平常（近 20 日）的幾倍。2 倍代表特別多人在交易，漲跌都算。",
    "漲潮": "法人近 5 天在買，而且越買越快。",
    "輪動": "法人近 5 天還在買，但速度變慢了。",
    "觀望": "法人近 5 天在賣，但賣得比之前少。",
    "退潮": "法人近 5 天在賣，而且越賣越快。",
    "MA5／MA20／MA60": "最近 5、20、60 天的平均收盤價，又叫週線、月線、季線。站上去代表近期偏強。",
    "乖離": "股價離均線有多遠。+20% 代表比平均價高兩成，漲多了比較容易拉回。",
    "布林通道": "在均線上下畫出的「正常波動範圍」。通道變窄，常是大波動之前的安靜期，但方向不一定。",
    "法人買超佔量": "近 10 天法人淨買的張數，佔總成交量幾 %。越高代表越靠法人在買。",
    "投量比": "投信當天買超的張數，佔成交量幾 %。",
    "週轉率": "當天成交的張數，佔公司全部股數幾 %。越高代表換手越頻繁。",
    "融資": "跟券商借錢買股票。跌太多時可能被強制賣出。",
    "融券": "跟券商借股票先賣，等跌了再買回來還，也就是看跌。",
    "券資比": "融券張數 ÷ 融資張數。越高，代表看跌的人相對越多。",
    "軋空": "看跌的人被迫買回股票認賠，反而把股價推得更高。",
    "日波動": "這檔股票平常一天大約會上下動幾 %。越大，風險越高。",
    "停損": "事先決定跌到多少就賣出，避免虧損越來越大。",
    "五檔": "目前排隊中，最接近成交價的 5 個買價和 5 個賣價。掛單隨時可以取消。",
    "除權息": "公司發股票（除權）或現金（除息）給股東，當天股價會自動往下調整。",
    "法說會": "公司對投資人說明業績和展望的會議。",
    "月增": "這個月營收，比上個月多多少。會受淡旺季影響。",
    "年增": "這個月營收，比去年同一個月多多少。",
    "累計年增": "今年 1 月到現在的總營收，比去年同期多多少。",
    "毛利率": "賣 100 元的東西，扣掉製造成本後剩幾元。",
    "營益率": "再扣掉人事、研發、行銷等費用後，本業真正賺幾元（每 100 元營收）。",
    "EPS": "每股盈餘：公司賺的錢平均分到每一股是幾元。",
    "ROE": "股東權益報酬率：股東每投入 100 元，公司一年賺幾元。",
    "業主盈餘殖利率": "公司一年真正能留給股東的現金 ÷ 市值。越高代表用現在的價格買越划算。",
    "股價／估值": "現在股價佔估算價值的幾 %。100% 代表剛好等於估值，越低越便宜。",
    "符合／等價格／待你判斷／缺資料": "符合＝全部過關。等價格＝公司合格但股價還太貴。待你判斷＝有條件電腦無法判斷。缺資料＝財報年數不夠。",
    "待確認": "目前看得到的條件都成立，但有條件缺資料，不能算真的符合。",
    "ADR 溢價": "台積電在美國掛牌的價格換算回台幣後，比台股貴多少。",
    "VIX": "美股恐慌指數。平常約 15～20，越高代表市場越緊張。",
    "期貨": "預先約定未來價格的合約。開盤前就在交易，常被用來猜開盤方向。",
    "領先／改善／轉弱／落後": "跟 S&P 500 比。領先＝強而且更強；轉弱＝強但力道減；落後＝弱而且更弱；改善＝弱但開始回升。",
    "CMF": "看成交量偏向買方還是賣方的指標。大於 0 偏買方，小於 0 偏賣方。",
    "上游／下游": "上游提供材料和零件，下游做成產品賣出去。"
  };
  var esc = A.esc, KEYS = Object.keys(TERMS);
  function keyNow() {
    var f = (location.pathname.split("/").pop() || "index.html").replace(".html", "");
    var us = document.getElementById("mkUs"), isUs = us && !us.hidden;
    if (f === "index") return isUs ? "market_us" : "market";
    if (f !== "pulse") return HELP[f] ? f : "today";
    if (isUs) return "today_us";
    var v = document.querySelector("[data-twview]:not([hidden])");
    return v && v.dataset.twview !== "pulse" && HELP[v.dataset.twview] ? v.dataset.twview : "today";
  }
  function list(ks) { return ks.map(function (k) { return "<div><dt>" + esc(k) + "</dt><dd>" + esc(TERMS[k]) + "</dd></div>"; }).join(""); }
  function find(q) {
    q = q.trim().toLowerCase();
    var a = KEYS.filter(function (k) { return k.toLowerCase().indexOf(q) >= 0; });
    return a.concat(KEYS.filter(function (k) { return a.indexOf(k) < 0 && TERMS[k].toLowerCase().indexOf(q) >= 0; }));
  }
  function open() {
    seen();
    var h = HELP[keyNow()], mine = h.t, rest = KEYS.filter(function (k) { return mine.indexOf(k) < 0; });
    A.openSheet(A.head(esc(h.n), "使用說明") + '<div class="hp"><p class="hp-what">' + esc(h.what) + '</p><ol class="hp-how">' + h.how.map(function (x) { return "<li>" + esc(x) + "</li>"; }).join("") +
      '</ol><p class="hp-note"><b>別誤會</b>' + esc(h.note) + '</p><h3>名詞解釋</h3><input type="search" id="hpQ" placeholder="查名詞，例如 融資" aria-label="查名詞" autocomplete="off">' +
      '<div id="hpL"><dl>' + list(mine) + '</dl><details><summary>看全部 ' + KEYS.length + ' 個名詞</summary><dl>' + list(rest) + "</dl></details></div></div>");
    var q = document.getElementById("hpQ"), L = document.getElementById("hpL"), html = L.innerHTML;
    q.addEventListener("input", function () {
      if (!q.value.trim()) { L.innerHTML = html; return; }
      var r = find(q.value);
      L.innerHTML = r.length ? "<dl>" + list(r) + "</dl>" : '<p class="hp-none">沒有這個名詞，換個說法試試，例如「本益比」。</p>';
    });
  }
  /* 第一次來才提醒一次（整個網站只有一次），10 秒後自己消失 */
  var tip = null;
  function seen() { A.store.set("tw_help_seen", 1); if (tip) { tip.remove(); tip = null; } }
  var bar = document.querySelector(".ds-bar");
  if (bar) {
    var b = document.createElement("button");
    b.type = "button"; b.className = "hp-btn"; b.setAttribute("aria-label", "這頁怎麼看（使用說明與名詞解釋）"); b.title = "這頁怎麼看"; b.innerHTML = "<span>?</span>";
    b.addEventListener("click", open);
    bar.insertBefore(b, bar.querySelector(".mk-seg") || bar.querySelector(".ds-sp").nextSibling);
    if (!A.store.get("tw_help_seen", 0)) {
      tip = document.createElement("div"); tip.className = "hp-tip"; tip.setAttribute("role", "status");
      tip.innerHTML = '<span>看不懂的地方，點上面的「?」</span><button type="button" aria-label="知道了">知道了</button>';
      tip.querySelector("button").addEventListener("click", seen);
      document.body.appendChild(tip);
      var r = b.getBoundingClientRect(), w = tip.offsetWidth;  // 對齊「?」的正下方
      tip.style.left = Math.max(12, Math.min(r.left + r.width / 2 - w / 2, innerWidth - w - 12)) + "px"; tip.style.right = "auto";
      setTimeout(function () { if (tip) seen(); }, 10000);
    }
  }
  /* 點虛線底線的名詞 → 就地跳一句解釋 */
  var pop = null;
  function hide() { if (pop) { pop.remove(); pop = null; } }
  document.addEventListener("click", function (e) {
    var t = e.target.closest && e.target.closest("[data-term]"), same = pop && t && pop.for === t;
    hide();
    if (!t || same || !TERMS[t.dataset.term]) return;
    e.stopPropagation(); e.preventDefault();
    pop = document.createElement("div"); pop.className = "hp-pop"; pop.for = t; pop.setAttribute("role", "status");
    pop.innerHTML = "<b>" + esc(t.dataset.term) + "</b>" + esc(TERMS[t.dataset.term]);
    document.body.appendChild(pop);
    var r = t.getBoundingClientRect(), w = pop.offsetWidth, h = pop.offsetHeight;
    pop.style.left = Math.max(12, Math.min(r.left, innerWidth - w - 12)) + "px";
    pop.style.top = (r.bottom + h + 12 < innerHeight ? r.bottom + 8 : r.top - h - 8) + "px";
  }, true);
  addEventListener("scroll", hide, {passive: true, capture: true});
  document.addEventListener("keydown", function (e) {
    if (e.key === "Escape") hide();
    var t = e.target.closest && e.target.closest("[data-term]");
    if (t && (e.key === "Enter" || e.key === " ")) { e.preventDefault(); t.click(); }
  });
  function mark() {
    // 表頭、指標名稱剛好就是名詞的，直接變成可點（排序用的表頭不動）
    document.querySelectorAll(".xg-scroll th, .af-k .t, .ub-k .t, .tr-cards th, #mb-tiles .t, .ap-grp th").forEach(function (x) {
      var k = MAP[x.textContent.trim()]; if (k && !x.dataset.term) x.dataset.term = k; });
    document.querySelectorAll("[data-term]:not([tabindex])").forEach(function (x) { x.tabIndex = 0; x.setAttribute("role", "button"); });
  }
  var MAP = {"年線乖離": "乖離", "券資比": "券資比", "資金倍數": "資金倍數", "法人 10 日買超佔量": "法人買超佔量", "日波動": "日波動", "停損": "停損", "本益比": "本益比", "VIX 恐慌": "VIX", "投量比": "投量比"};
  var mt = 0; new MutationObserver(function () { clearTimeout(mt); mt = setTimeout(mark, 150); }).observe(document.body, {childList: true, subtree: true}); mark();
  window.HELP_OPEN = open;
})();
