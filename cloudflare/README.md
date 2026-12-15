# 用 Cloudflare Worker 準時觸發資料更新

GitHub Actions 自己的排程不保證準時：這個專案實測延遲 8 到 20 小時，偶爾整次略過。
這支 Worker 用 Cloudflare 的排程在固定時間請 GitHub 執行 `update.yml`；GitHub 原本的三個排程留著當備援，
當天已經更新過時，後到的都會自動略過，不會重複更新。

整個設定約 10 分鐘，分三步。權杖只會出現在 GitHub 與 Cloudflare 兩個後台，不要貼到其他地方，也不要寫進程式或 repo。

## 一、在 GitHub 建立權杖

1. 登入 GitHub，右上角頭像 → **Settings** → 左側最下方 **Developer settings** → **Personal access tokens** → **Fine-grained tokens** → **Generate new token**。
2. 填寫：
   - **Token name**：例如 `tw-asset-allocation-cron`
   - **Expiration**：選一個期限（最長一年）。到期前 GitHub 會寄信提醒，屆時重做第一步、再到 Cloudflare 更新密鑰即可。
   - **Repository access**：選 **Only select repositories**，只勾 `tw-asset-allocation-dashboard`。
   - **Permissions** → **Repository permissions** → **Actions**：選 **Read and write**。其他都不用動（Metadata 會自動變成 Read-only）。
3. 按 **Generate token**，複製顯示的權杖（`github_pat_` 開頭，只會顯示這一次）。

這組權杖只能對這一個 repo 觸發或查看 Actions，不能讀寫程式碼。

## 二、在 Cloudflare 建立 Worker

1. 登入 Cloudflare 後台 → **Workers & Pages** → **Create** → 建立一個新的 Worker（選 Hello World 範本即可），名稱例如 `tw-asset-allocation-cron` → **Deploy**。
2. 進入這個 Worker → **Edit code**，把編輯器裡的內容全部刪掉，貼上本資料夾 [`worker.js`](worker.js) 的全部內容 → **Deploy**。
3. 回到 Worker 的 **Settings** → **Variables and Secrets** → **Add**：
   - Type 選 **Secret**，名稱 `GH_TOKEN`，值貼上第一步的權杖 → 儲存並部署。
   - （選用）再加一個 **Secret**，名稱 `RUN_KEY`，值自己取一串不好猜的英數字。有設才能用網址手動觸發，方便測試。
4. **Settings** → **Triggers** → **Cron Triggers** → 新增兩筆（Cloudflare 的排程是 UTC 時間）：

   | Cron | 台北時間 | 用途 |
   |---|---|---|
   | `15 22 * * mon-fri` | 週二到週六 06:15 | 主要 |
   | `40 23 * * mon-fri` | 週二到週六 07:40 | 備援，當天已更新就自動略過 |

   星期請照抄英文縮寫 `mon-fri`。Cloudflare 的數字是 1 = 星期日，跟 GitHub（1 = 星期一）不同，寫數字會差一天。
   新增或修改排程後，最多要等 15 分鐘才會生效。

習慣用指令的話，也可以在這個資料夾執行 `npx wrangler deploy`（排程已寫在 `wrangler.toml`），再用 `npx wrangler secret put GH_TOKEN` 設定權杖。兩種方式擇一，不要混用。

## 三、確認有沒有成功

- **馬上測試**（有設 `RUN_KEY` 才能用）：用瀏覽器開 `https://<你的 Worker 網址>/run?key=<RUN_KEY>`。
  看到「已請 GitHub 執行資料更新」後，到 repo 的 **Actions** 頁面，約一分鐘內會出現一筆 `workflow_dispatch` 觸發的 Update dashboard data。
  當天已經更新過時，這一筆會在 gate 階段就結束（update 顯示 skipped），這是正常的。
- **看排程紀錄**：Worker 的 **Logs**（或 **Observability**）可以看到每次排程有沒有執行、成功或失敗。
- **隔天早上**：頁面最上方的「資料更新」時間應該是當天 06:15 之後不久。

## 出問題時

| 現象 | 原因與處理 |
|---|---|
| Worker 紀錄出現 `GitHub 回應 401` | 權杖失效或過期：重做第一步，到 Cloudflare 更新 `GH_TOKEN` |
| `GitHub 回應 403` 或 `404` | 權杖沒有這個 repo 的 Actions 讀寫權限，或 Repository access 沒勾到這個 repo |
| `GitHub 回應 422` | `update.yml` 改名、分支不是 `main`，或工作流程拿掉了 `skip_if_fresh` 這個輸入：對照 `worker.js` 開頭的三個常數 |
| `還沒設定 GH_TOKEN 密鑰` | 第二步的第 3 點沒做，或名稱打錯（要全大寫 `GH_TOKEN`） |
| 開 `/run` 顯示「手動觸發的功能是關閉的」 | 沒有設 `RUN_KEY`；不需要手動觸發的話可以不理它 |

即使 Worker 完全失效，GitHub 自己的排程仍會（比較晚地）更新資料；超過四天沒有更新時，網頁最上方會出現紅字提醒。

## 想停用

到 Cloudflare 刪掉這個 Worker（或只刪掉 Cron Triggers），並到 GitHub 的 Fine-grained tokens 頁面把權杖刪除（Revoke）。repo 不需要任何修改。
