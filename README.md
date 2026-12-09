# 台股資產配置試算儀表板

三種資產配置方案（偏保守、平衡、偏成長）的權重、回測、標的對照與配息試算。前端放在 GitHub Pages，後端由 GitHub Actions 定期重算回測與殖利率。

## 架構

```
docs/                  前端（GitHub Pages 的發布資料夾）
  index.html           電腦版；螢幕寬度 700px 以下會自動轉到手機版
  m/index.html         手機版（由 frontend/build_mobile.py 產生，不要直接改）
  data/data.json       後端產生的資料：回測結果、近 12 月殖利率、最新收盤價
backend/
  update_data.py       抓 FinMind 資料、重算回測與殖利率、寫入 docs/data/data.json
  requirements.txt
config/
  backtest.json        方案權重、交易成本、再平衡門檻、替代資料、下跌期間、檢核門檻
frontend/
  build_mobile.py      由電腦版加上 m.css、m.html、m.js 產生手機版
  m.css  m.html  m.js  手機版專用的樣式、元件與程式
tests/
  make_fixtures.py     產生假資料，沒有網路時用來測試後端流程
.github/workflows/update.yml   排程與自動提交
```

## 資料怎麼更新

| 內容 | 更新方式 | 來源 |
|---|---|---|
| 三方案回測（年化報酬、波動度、回撤、各年度報酬、走勢） | 自動，每個交易日 21:20（台北時間） | FinMind：台股股價與除息、美股還原價、台銀美元即期匯率 |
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
- **改前端**：編輯 `docs/index.html`，再執行 `python frontend/build_mobile.py` 產生手機版，兩個檔案一起提交。
- **ETF 有分割**：把「分割日: 分割後參考價」加到 `config/backtest.json` 的 `splits`。後端遇到單日漲跌超過四成而沒有登記的情況會停止，不會寫入錯的資料。
- **本機執行後端**：`pip install -r backend/requirements.txt && python backend/update_data.py`
- **本機看前端**：`python -m http.server -d docs`，開 http://localhost:8000 。直接用檔案總管開 `docs/index.html` 也能看，但會顯示內建的數字而不是 `data.json`。
- **沒有網路時測試後端**：`python tests/make_fixtures.py /tmp/fx && FINMIND_CACHE=/tmp/fx python backend/update_data.py --force`（結果是假資料，測完記得 `git checkout docs/data/data.json`）。

## 後端的檢核

後端在寫入前會做兩項檢查，任一項不過就停止並保留前一版 `data.json`，Actions 會顯示失敗：

1. 各 ETF 在 2021 到 2025 年的還原年度報酬，與 MoneyDJ 的含息報酬比對；差距超過 2 個百分點的筆數多於 3 筆就停止。
2. 任一方案的年化報酬與前一版相差超過 1 個百分點就停止。

確認資料無誤後，可在 Actions 手動執行時把 `force` 設為 `true`，或本機加 `--force`。

## 回測方法摘要

- 期間從 2008 年 1 月 2 日起。ETF 掛牌前的期間用同類資產接續（0056、SPY、SHY、SHV、IEF、TLT、GLD），並逐年扣除與台灣掛牌 ETF 的報酬差距，屬於模擬結果。
- 美國 ETF 用前一個美股交易日的還原收盤價，乘上當天台灣銀行美元即期匯率換算成新台幣。
- 每年 6 月底與 12 月底檢視，超出門檻才調回目標權重；手續費 0.1425% 打六折，股票型與黃金 ETF 賣出課 0.1% 證交稅，債券 ETF 免稅；台幣現金以年息 1.5% 的假設值計算。
- 未計入所得稅與二代健保補充保費。

本專案是資訊整理與試算工具，不構成投資建議。
