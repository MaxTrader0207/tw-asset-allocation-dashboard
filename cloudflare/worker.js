/**
 * 台股資產配置試算儀表板：準時觸發資料更新的 Cloudflare Worker
 *
 * GitHub Actions 自己的排程常常延遲好幾個小時，甚至整次略過。這支 Worker 用 Cloudflare 的排程
 * （Cron Triggers，準時）在固定時間呼叫 GitHub，請它執行 update.yml。GitHub 原本的排程留著當備援。
 *
 * 需要的設定（都在 Cloudflare 後台設定，不要寫進程式）：
 *   GH_TOKEN  密鑰（Secret）。GitHub 的 fine-grained token，只授權這個 repo、權限只給 Actions 的讀寫。
 *   RUN_KEY   密鑰，可不設。設了之後可以用 https://<worker 網址>/run?key=<RUN_KEY> 手動觸發一次，方便測試。
 *
 * 下面三個常數通常不用改。
 */
const REPO = "MaxTrader0207/tw-asset-allocation-dashboard";
const WORKFLOW = "update.yml";
const BRANCH = "main";

async function dispatch(env, reason) {
  if (!env.GH_TOKEN) throw new Error("還沒設定 GH_TOKEN 密鑰");
  const res = await fetch(`https://api.github.com/repos/${REPO}/actions/workflows/${WORKFLOW}/dispatches`, {
    method: "POST",
    headers: {
      "Authorization": `Bearer ${env.GH_TOKEN}`,
      "Accept": "application/vnd.github+json",
      "X-GitHub-Api-Version": "2022-11-28",
      "User-Agent": "tw-asset-allocation-dashboard-cron",   // GitHub 的 API 規定一定要帶
      "Content-Type": "application/json",
    },
    // skip_if_fresh：當天已經成功更新過就直接結束，所以排兩個時間也不會重複更新
    body: JSON.stringify({ ref: BRANCH, inputs: { skip_if_fresh: "true" } }),
  });
  if (res.status === 204 || res.status === 200) {
    console.log(`已請 GitHub 執行 ${WORKFLOW}（${reason}）`);
    return { ok: true, status: res.status };
  }
  const text = (await res.text()).slice(0, 300);
  // 401：權杖失效或過期；403/404：權杖沒有這個 repo 的 Actions 寫入權限；422：分支或輸入參數不對
  throw new Error(`GitHub 回應 ${res.status}（${reason}）：${text}`);
}

function sameKey(a, b) {                       // 長度與內容都比完才回傳，避免從回應時間猜出密鑰
  if (typeof a !== "string" || typeof b !== "string") return false;
  let diff = a.length ^ b.length;
  for (let i = 0; i < Math.max(a.length, b.length); i++) diff |= (a.charCodeAt(i) || 0) ^ (b.charCodeAt(i) || 0);
  return diff === 0;
}

export default {
  // Cloudflare 排程到點時會呼叫這裡；失敗時丟出錯誤，後台的紀錄會顯示為失敗
  async scheduled(controller, env, ctx) {
    await dispatch(env, `排程 ${controller.cron}`);
  },

  // 用瀏覽器開 Worker 網址時：只顯示說明；帶對 RUN_KEY 才會真的觸發
  async fetch(request, env) {
    const url = new URL(request.url);
    const text = (body, status = 200) => new Response(body + "\n", { status, headers: { "Content-Type": "text/plain; charset=utf-8", "Cache-Control": "no-store" } });
    if (url.pathname === "/run") {
      if (!env.RUN_KEY) return text("沒有設定 RUN_KEY，手動觸發的功能是關閉的。", 404);
      if (!sameKey(url.searchParams.get("key") || "", env.RUN_KEY)) return text("key 不正確。", 403);
      try {
        await dispatch(env, "手動觸發");
        return text("已請 GitHub 執行資料更新，約一分鐘後可以到 repo 的 Actions 頁面確認。");
      } catch (e) {
        return text("觸發失敗：" + e.message, 502);
      }
    }
    return text("這是台股資產配置試算儀表板的排程觸發器，會在固定時間請 GitHub 更新資料。");
  },
};
