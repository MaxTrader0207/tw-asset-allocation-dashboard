# 台股資產配置試算儀表板

三種資產配置方案（偏保守、平衡、偏成長）的權重、回測、標的對照與配息試算。前端放在 GitHub Pages，後端由 GitHub Actions 定期重算回測與殖利率。

## 架構

```
docs/                  前端（GitHub Pages 的發布資料夾）
  index.html           電腦版；螢幕寬度 700px 以下會自動轉到手機版
  m/index.html         手機版（由 frontend/build_mobile.py 產生，不要直接改）
  data/data.json       後端產生的資料：近 12 月殖利率、最新收盤價、更新時間（另含全期間回測結果，供後端檢核用）
  data/daily.json      後端產生的每日資料：各資產不含息的價格指數與配息紀錄，前端用它即時回測
backend/
  update_data.py       抓 FinMind 資料、重算回測與殖利率、寫入 docs/data/data.json
  requirements.txt
config/
  backtest.json        方案權重、交易成本、再平衡門檻、替代資料、下跌期間、重大事件按鈕、檢核門檻
frontend/
  build_mobile.py      由電腦版加上 m.css、m.html、m.js 產生手機版
  sync_etf.py          把 config/etf.json 同步到頁面內的 ETF 備份（build.yml 自動執行）
  m.css  m.html  m.js  手機版專用的樣式、元件與程式
tests/
  test_engine.js       回測引擎的檢查：前端與後端的結果一致、定期定額的計算、手機版與電腦版同一份引擎
  test_yield.py        殖利率算法的檢查
  test_config.py       設定檔格式與維護提醒的檢查
  ui_smoke.py          瀏覽器操作檢查（本機用）：電腦版與手機版三種寬度的回測操作、網址保存、輸出與導覽
  make_fixtures.py     產生假資料，沒有網路時用來測試後端流程
cloudflare/            選用：用 Cloudflare Worker 準時觸發資料更新（worker.js、wrangler.toml、設定步驟）
.github/workflows/
  update.yml           排程更新資料：先跑檢查，通過才提交；失敗時開 Issue
  build.yml            前端有變動時自動重建手機版並提交
```

## 資料怎麼更新

| 內容 | 更新方式 | 來源 |
|---|---|---|
| 三方案回測用的每日資料（價格、配息） | 自動，每個交易日的隔天清晨 06:15（台北時間，週二至週六）；另有 07:40 與 12:10 兩個備援時間，當天已更新過就自動略過 | FinMind：台股股價與除息、美股還原價、台銀美元即期匯率 |
| 各 ETF 近 12 月殖利率（配息試算的預設值） | 自動，同上 | FinMind：近 12 個月配息合計 ÷ 最新收盤價 |
| ETF 持股、費用率、規模、產業占比 | 人工，改 `docs/index.html` 裡的 `ETF` 與 `INST` | 各家投信官網 |
| 0050 的台積電權重（預設 59.6%） | 人工，改 `docs/index.html` 的 `#tsm` 預設值與說明文字 | 元大投信官網 |
| 稅務說明、投資警語、再平衡規則文字 | 人工 | — |

頁首的「資料更新日期」是後端最近一次成功執行的日期。

## 第一次部署

1. 在 GitHub 建立 repo 並把本專案 push 到 `main`。
2. Settings → Pages → Source 選 **Deploy from a branch**，Branch 選 `main`、資料夾選 `/docs`。
3. Settings → Actions → General → Workflow permissions 選 **Read and write permissions**。
4. Actions → *Update dashboard data* → **Run workflow** 手動跑第一次。
5. （選填）到 FinMind 註冊取得 token，放在 Settings → Secrets and variables → Actions 的 `FINMIND_TOKEN`，可提高每小時的請求上限。沒有 token 也能執行，每次約 40 個請求。

網址：`https://<帳號>.github.io/<repo 名稱>/`（手機版是後面加 `m/`；在手機上想看電腦版，網址後面加 `?desktop`）。

## 維護

- **改方案權重或回測參數**：編輯 `config/backtest.json`，push 後會自動重跑後端。權重另外也寫在 `docs/index.html` 的 `ASSETS`（畫面顯示用）與 `DIVS`（配息試算用），三處要一起改。
- **改前端**：編輯 `docs/index.html` 或 `frontend/` 裡的檔案後直接 push，`build.yml` 會自動重建 `docs/m/index.html` 並提交（之後記得 `git pull`）。想在本機先看手機版，執行 `python frontend/build_mobile.py`；`python frontend/build_mobile.py --check` 只檢查兩個版本有沒有同步。
- **新增或修改重大事件**：編輯 `config/backtest.json` 的 `events`，每筆是 `name`、`from`、`to`（`YYYY-MM`，`to` 可寫 `latest` 表示到最新資料）與 `desc`。push 後後端會把清單寫進 `daily.json`，回測的按鈕、事件表與新手指引裡的事件名稱都會跟著更新，不用改程式。
- **瀏覽器操作檢查**：`pip install playwright && playwright install chromium` 之後執行 `python tests/ui_smoke.py`，約一分鐘。它需要安裝瀏覽器，所以沒有放進 Actions，改前端後請在本機跑一次。
- **主畫面圖示**：`docs/manifest.webmanifest` 與 `docs/icons/`，讓手機可以把網頁加到主畫面、以全螢幕開啟。沒有離線快取，資料一律即時讀取。
- **測試失敗通知**：到 Actions 手動執行 Update dashboard data，把 `simulate_failure` 設為 true，會在檢查通過後故意失敗、不寫入資料，用來確認「資料自動更新失敗」的 Issue 與通知信；之後任何一次成功的更新會把它關閉。
- **執行檢查**：`python tests/test_yield.py && python tests/test_config.py && node tests/test_engine.js`。兩個工作流程在提交前都會跑，沒過就不提交。
- **ETF 有分割**：把「分割日: 分割後參考價」加到 `config/backtest.json` 的 `splits`。後端遇到單日漲跌超過四成而沒有登記的情況會停止，不會寫入錯的資料。
- **本機執行後端**：`pip install -r backend/requirements.txt && python backend/update_data.py`
- **本機看前端**：`python -m http.server -d docs`，開 http://localhost:8000 。直接用檔案總管開 `docs/index.html` 也能看，但會顯示內建的數字而不是 `data.json`。
- **沒有網路時測試後端**：`python tests/make_fixtures.py /tmp/fx && FINMIND_CACHE=/tmp/fx python backend/update_data.py --force`（結果是假資料，測完記得 `git checkout docs/data/data.json`）。

## 後端的檢核

後端在寫入前會做兩項檢查，任一項不過就停止並保留前一版 `data.json`，Actions 會顯示失敗：

1. 各 ETF 在 2021 到 2025 年的還原年度報酬，與 MoneyDJ 的含息報酬比對；差距超過 2 個百分點的筆數多於 3 筆就停止。
2. 任一方案的年化報酬與前一版相差超過 1 個百分點就停止。

確認資料無誤後，可在 Actions 手動執行時把 `force` 設為 `true`，或本機加 `--force`。

## 回測怎麼算

回測在瀏覽器裡即時計算：前端讀 `docs/data/daily.json`，依使用者選的起訖年月、方案與回測假設重跑，不需要後端重算。

- **區間**：可選起訖年月、常用區間或重大事件（清單在 `config/backtest.json` 的 `events`）。起始月從前一個月最後一個交易日的收盤價起算。
- **每月再投入（定期定額）**：預設 0。填入金額後，先投入期初那一筆（預設跟頁面最上方的投入金額相同，可在回測區塊另外設定，只影響回測），之後每個月最後一個交易日收盤再投入，優先補低於目標權重的資產；手續費低消以 1 元計，不到 100 元的零碎單併到其他標的。走勢圖與績效指標改用扣除新資金後的時間加權報酬，另外列出累計投入、期末資產與資金加權年化報酬。
- **每月提領**：把「每月再投入」切換成「提領」。月底先用當月入帳的配息支應，不夠的部分賣出高於目標權重的資產（賣出成本另計）；資產不夠時全部領完。提領金額預設固定，可選每年調高 1% 到 10%（每滿 12 次調一次，定期定額也適用）。提領方式也可以改成每年提領資產的 3% 到 8%（每月領當時資產的十二分之一比例，不會領完）。「換個時間開始會怎樣」會從每個可能的月份開始、各持續 5／10／15 年，一次統計三個方案與 0050（提領看沒有領完的比例，定期定額看期末獲利的比例與最深的帳面虧損），在背景分批計算；這些起始月份彼此高度重疊，只是這段歷史裡的參考。
- **自訂配置**：使用者可以自己設定七類資產的權重，每一類裡的標的組合比照方案 A、B 或 C。它在瀏覽器裡當成第五個組合 `X` 回測，不經過後端，所以沒有後端的驗算；存在 localStorage（`twalloc.custom.v1`），選用時寫進網址的 `x`。
- **一頁式報告**：回測區塊的「輸出一頁報告（PDF）」把目前的設定、主要結果、走勢圖與比較表整理成一頁 A4，交給瀏覽器的列印功能存成 PDF；內容太長時自動等比例縮小。
- **再平衡**：每年 6 月底與 12 月底檢視，超出門檻才調回目標權重。手續費 0.1425% 打六折，股票型與黃金 ETF 賣出課 0.1% 證交稅，債券 ETF 免稅。
- **回測假設**（預設「貼近實際」，定義在 `docs/index.html` 的 `REAL` 與 `IDEAL`）：
  - 配息在除息後約 20 個交易日入帳，入帳後買回同一檔並付手續費（有每月再投入時，低消超過買回金額 1% 的小額配息留到月底跟新資金一起買）；也可改成留在台幣現金，或除息當天立即再投入。
  - 每筆交易最低手續費 20 元、買賣價差 0.05%；金額取自頁面最上方的「投入金額」。
  - 台幣現金用歷年臺灣銀行一年期定儲利率（`config/backtest.json` 的 `cash_rates`，每年年中的牌告機動利率，**新的一年要手動補上**）。
  - 單次股利所得達 2 萬元扣 2.11% 補充保費；股利所得稅預設不計，可選合併計稅（5% 到 40% 級距，抵減股利的 8.5%、每戶每年上限 8 萬元，依投入金額判斷是否超過，5% 級距會退稅）或分離課稅 28%。只有 `tw_equity` 列出的台股 ETF 適用。
  - 「理想化」：配息在除息當天以參考價全數再投入、不計稅費與低消，現金固定年息 1.5%；結果等於後端 `data.json` 裡的全期間回測。
- **掛牌前的替代資料**：ETF 掛牌前用同類資產接續（0056、SPY、SHY、SHV、IEF、TLT、GLD），並逐年扣除與台灣掛牌 ETF 的報酬差距，屬於模擬結果。美國 ETF 用前一個美股交易日的還原收盤價乘上當天台灣銀行美元即期匯率，配息已內含在價格裡。
- **殖利率**：近 12 個月已經除息的配息合計除以最新收盤價，已公告但還沒除息的不算，所以在除息日前後會比 MoneyDJ 的數字低。開始配息未滿一年的 ETF 改用已配息的平均金額乘以每年配息次數（`data.json` 的 `yield_info.basis = annualized`，頁面標＊）。算法的檢查在 `tests/test_yield.py`。
- **沒有算到的部分**：海外所得的基本稅額、各家券商不同的手續費折扣、ETF 折溢價。

## 資料維護

大部分資料每天自動更新；下面三項需要人工補登。該補的時候，資料更新流程會自動開一個「資料維護提醒」的 Issue 列出待辦（GitHub 會寄信），補完並 push 後自動關閉。補登前網頁會用替代的數字繼續運作。

| 項目 | 檔案與欄位 | 多久一次 | 沒補的影響 |
|---|---|---|---|
| 台幣現金利率 | `config/backtest.json` 的 `cash_rates`，加一筆 `"年份": 利率`（臺灣銀行一年期定儲機動利率，%） | 每年一月 | 回測沿用前一年的利率 |
| 年度含息報酬的參考值 | `config/backtest.json` 的 `reference_annual`，各 ETF 加上前一年的數字（MoneyDJ 年度績效） | 每年一月下旬 | 新年度的資料少一道比對，其餘防呆照常 |
| ETF 的持股、費用與規模 | `config/etf.json` 的 `rows`，更新後把 `as_of` 改成整理的日期 | 建議每季；超過 `stale_days`（預設 100 天）會提醒 | 頁面顯示舊數字，表格下方有整理日期 |

- `config/etf.json` 的格式有錯（缺欄位、日期寫錯）時，後端會停下來並指出哪一列，不會把壞資料寫進頁面。
- 近 12 月殖利率由後端計算，`etf.json` 的 `yield` 只需要在不配息的標的填「不配息」。
- 即將除息的標記（殖利率旁的 †）取自證交所（上市）與櫃買中心（上櫃，債券 ETF）的除權息預告表；任何一邊抓不到時略過那一邊，不影響其他資料。預告表沒有配息金額，所以無法提前算出含下一次配息的殖利率。
- `docs/index.html` 裡還留著一份 ETF 表，只在讀不到資料（例如直接開啟檔案）時使用。改了 `config/etf.json` 並 push 後，`build.yml` 會用 `frontend/sync_etf.py` 自動把這份備份與整理日期同步，不需要手動維護。

## 回測設定與網址

回測的設定記在網址的 `#` 後面，可以加入書籤或分享；全部是預設值時不帶任何參數。手機版平常先顯示「總覽」，網址帶著回測設定時直接開「回測」分頁。

| 參數 | 意義 |
|---|---|
| `s` | 方案 A、B、C（預設 B），或 `X` 表示自訂配置 |
| `x` | 自訂配置：`比照的方案:七類資產的權重`，例如 `B:20,30,20,5,5,10,10`（順序是高股息、市值型、海外股、台幣現金、美元短債、美國公債、黃金，合計 100） |
| `amt` | 頁面最上方的投入金額 |
| `from`、`to` | 起訖年月 `YYYY-MM`；省略 `to` 表示到最新資料 |
| `init`、`mon`、`wd`、`grow`、`wdp` | 回測的期初投入、每月再投入、每月提領（元；`mon` 與 `wd` 擇一）、每月金額每年調高的比例（例如 `0.02`）、依比例提領時每年提領資產的比例（例如 `0.04`，有設定時不看 `wd`） |
| `div`、`lag`、`minFee`、`slip`、`tax`、`share`、`nhi`、`cash`、`band` | 與「貼近實際」不同的假設；`band` 是再平衡門檻的倍數 |

- 台幣現金的歷年利率在 `config/backtest.json` 的 `cash_rates`；新的一年還沒登記時，前端沿用最近一年的利率，補上後自動改用新數字。

## 更新時間不準時

GitHub Actions 的排程常延遲數小時。`.github/workflows/update.yml` 排了三個時間互相備援（當天已更新就略過）；想要準時，可以再用 Cloudflare Worker 定時觸發，程式與設定步驟在 [`cloudflare/`](cloudflare/README.md)。

## 更新失敗時

- 排程每次執行都會改寫 `data.json` 的 `updated_at`。頁面發現超過 100 小時沒有成功更新，會在頁首顯示紅字提醒。
- 工作流程失敗時會自動開一個標題為「資料自動更新失敗」的 Issue（已有未關閉的就只留言），GitHub 會寄信給 repo 擁有者；下一次成功時自動關閉。

本專案是資訊整理與試算工具，不構成投資建議。
