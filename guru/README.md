# 五大師篩網（台股＋美股）

五套規則各自獨立，不互相引用、不加總、不平均。心法依據在 claude.ai 專案「自動化程式交易」的五份「大師心法」文件。

| 資料夾 | 大師 | 單獨執行 | 只改這裡就能調門檻 |
|---|---|---|---|
| `buffett/` | 巴菲特 | `python -m guru.buffett TW` | `buffett/settings.yaml` |
| `schloss/` | 許洛斯 | `python -m guru.schloss TW` | `schloss/settings.yaml` |
| `templeton/` | 坦伯頓 | `python -m guru.templeton TW` | `templeton/settings.yaml` |
| `lynch/` | 彼得林區 | `python -m guru.lynch TW` | `lynch/settings.yaml` |
| `hohn/` | 霍恩 | `python -m guru.hohn TW` | `hohn/settings.yaml`、`hohn/moat.yaml`（人工壁壘） |

`TW` 換成 `US` 就是美股；不寫就兩個都跑。全部一起跑：`python -m guru.run_all`。

## 結果的意思
- **符合 hit**：條件全部符合
- **待你判斷 manual**：霍恩專用。財報全過，但壁壘要你在 `moat.yaml` 寫下至少兩種才算通過
- **等價格 wait**：品質全部符合，只差價格；附目標買價
- **缺資料 pending**：沒有不符合的項目，但有資料查不到。不補值、不當成符合

## 資料來源
- 台股：公開資訊觀測站近 10 年財報彙總、證交所與櫃買開放資料、FinMind（折舊、資本支出、有息負債、存貨）、Yahoo 週線
- 美股：優先用美國證交會 10-K／10-Q（約 10 年，不含 ADR、OTC）；抓不到時用 Yahoo 的 S&P 1500 財報（約 4 年），年數不足的條件一律標「缺資料」

## 網站怎麼讀
每位大師、每個市場一個檔，在 `guru-data` 分支的 `out/`：`buffett_tw.json`、`buffett_us.json`…；目錄是 `out/index.json`。
每列欄位：`c` 代號、`n` 名稱、`ind` 產業、`st` 結果、`lv` 等級或類別、`px` 股價、`tgt` 目標買價、`ck` 逐項檢查、`show` 主要數字、`flag` 提醒。

## 穩定度設計
- 資料抓不齊時**寧可保留上次的好結果**：公司家數比上次少兩成、能檢查的家數少三成就不覆蓋；確定是真的變少時用 `python -m guru.run_all --force`
- 新一季財報要等八成五以上公司都有資料才換季，之前沿用上一季
- 股價停在一個月以前（停牌、下市）的公司自動排除
- 每次跑完執行 `python -m guru.health`；有狀況會傳 Telegram，並把該次工作標成失敗
- 網頁結果超過 9 天沒更新會出現提醒
- 改規則或程式後先跑 `python -m pytest guru/tests`；其中會檢查「股價真的跌到目標買價時，篩網會判定符合」

## 已知限制
1. 門檻是依心法訂的假設，**沒有回測**。
2. 維持性資本支出沒有公司會揭露，用「折舊攤銷」和「五年平均資本支出」取大者。
3. 一美元測試用目前股數回推五年前市值，是近似值；市值用頭一年與最近一年的平均價。
4. 成長率用公司總獲利計算，沒有逐年調整股數變動。
5. 林區六大分類依書摘整理，待原書核對。
6. 股價的五年高低點有還原分割，沒有還原現金股利。
7. 在電腦上改的 `settings.yaml`、`moat.yaml` 只影響電腦版；網站讀的是 GitHub 上的那一份。
