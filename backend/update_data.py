# -*- coding: utf-8 -*-
"""台股資產配置試算儀表板：後端資料更新

從 FinMind 開放資料抓取股價、除息、美股還原價與美元匯率，重算三方案回測與近 12 月殖利率，
寫入 docs/data/data.json 給前端讀取。

用法：
    python backend/update_data.py            # 連線抓資料並更新
    python backend/update_data.py --force    # 結果與前次差距過大時仍然寫入
    FINMIND_CACHE=某資料夾 python backend/update_data.py   # 改讀資料夾內的 JSON（測試用）

環境變數：
    FINMIND_TOKEN   選填。FinMind 的 API token，可提高每小時的請求上限。
"""
import argparse
import re
import datetime as dt
import json
import math
import os
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CONFIG = os.path.join(ROOT, "config", "backtest.json")
OUT = os.path.join(ROOT, "docs", "data", "data.json")
API = "https://api.finmindtrade.com/api/v4/data"
TRADING_DAYS = 252
TPE = dt.timezone(dt.timedelta(hours=8))
PRICE_ONLY = {}      # {代號: ({日期: 不含息價格指數}, {除息日: 配息 ÷ 前一日收盤})}


# ------------------------------------------------------------------ 抓資料
def fetch(dataset, data_id, start):
    """回傳 FinMind 的 data 陣列。設定 FINMIND_CACHE 時改讀本機檔案。"""
    cache = os.environ.get("FINMIND_CACHE")
    if cache:
        path = os.path.join(cache, "%s_%s.json" % (dataset, data_id))
        if not os.path.exists(path):
            return []
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    import requests
    headers = {}
    token = os.environ.get("FINMIND_TOKEN")
    if token:
        headers["Authorization"] = "Bearer " + token
    params = {"dataset": dataset, "data_id": data_id, "start_date": start}
    last = None
    for attempt in range(4):
        try:
            r = requests.get(API, params=params, headers=headers, timeout=60)
            if r.status_code == 200:
                js = r.json()
                if js.get("status") == 200 or "data" in js:
                    return js.get("data") or []
                last = "API 回應 %s" % js.get("msg")
            else:
                last = "HTTP %s" % r.status_code
                if r.status_code in (402, 429):      # 超過請求上限，等久一點
                    time.sleep(60)
        except Exception as e:                        # noqa: BLE001
            last = repr(e)
        time.sleep(3 * (attempt + 1))
    raise RuntimeError("%s %s 抓取失敗：%s" % (dataset, data_id, last))


def num(v):
    try:
        f = float(v)
        return f if math.isfinite(f) else None
    except (TypeError, ValueError):
        return None


def tw_total_return(ticker, start, splits):
    """台股 ETF 的含息指數（起點 100）。回傳 ({日期: 指數}, {日期: 收盤}, [(除息日, 每單位配息)])。"""
    px = [(r["date"], num(r.get("close"))) for r in fetch("TaiwanStockPrice", ticker, start)]
    px = sorted((d, c) for d, c in px if c and c > 0)
    if not px:
        raise RuntimeError("%s 沒有股價資料" % ticker)
    divs = {}
    for r in fetch("TaiwanStockDividendResult", ticker, start):
        v = num(r.get("stock_and_cache_dividend"))
        if v and v > 0:
            divs[r["date"]] = divs.get(r["date"], 0.0) + v
    sp = dict(splits.get(ticker, {}))
    idx, out, close = 100.0, {px[0][0]: 100.0}, {px[0][0]: px[0][1]}
    pidx, pout, frac = 100.0, {px[0][0]: 100.0}, {}      # 不含息的價格指數、除息日的配息占前一日收盤比例
    for i in range(1, len(px)):
        d, c = px[i]
        prev = px[i - 1][1]
        if d in sp:
            base = sp[d]                      # 分割日：用分割後的參考價當基準
        elif d in divs:
            base = prev - divs[d]             # 除息日：前一日收盤扣掉配息
        else:
            base = prev
            if c / prev < 0.6 or c / prev > 1.6:
                raise RuntimeError("%s 在 %s 的股價跳動異常（%.2f → %.2f），可能有未登記的分割，請補到 config 的 splits" % (ticker, d, prev, c))
        if base <= 0:
            raise RuntimeError("%s 在 %s 的除息基準價不合理" % (ticker, d))
        idx *= c / base
        out[d] = idx
        close[d] = c
        pidx *= c / (sp[d] if d in sp else prev)
        pout[d] = pidx
        if d in divs and d not in sp:
            frac[d] = divs[d] / prev
    PRICE_ONLY[ticker] = (pout, frac)
    return out, close, sorted(divs.items())


def us_adjusted(ticker, start):
    rows = fetch("USStockPrice", ticker, start)
    out = {}
    for r in rows:
        v = num(r.get("Adj_Close", r.get("adj_close")))
        if v is None:
            v = num(r.get("Close", r.get("close")))
        if v and v > 0:
            out[r["date"]] = v
    if not out:
        raise RuntimeError("%s 沒有美股還原價資料" % ticker)
    return out


def usd_twd(start):
    out = {}
    for r in fetch("TaiwanExchangeRate", "USD", start):
        b, s = num(r.get("spot_buy")), num(r.get("spot_sell"))
        if b and s and b > 0 and s > 0:
            out[r["date"]] = (b + s) / 2.0
    if not out:
        raise RuntimeError("沒有美元匯率資料")
    return out


# ------------------------------------------------------------------ 組合價格
def on_dates(series, dates, strictly_before=False):
    """把 {日期: 值} 對齊到 dates；沒有資料的日子沿用前值，最早一筆之前為 None。"""
    keys = sorted(series)
    out, j, last = [], 0, None
    for d in dates:
        while j < len(keys) and (keys[j] < d if strictly_before else keys[j] <= d):
            last = series[keys[j]]
            j += 1
        out.append(last)
    return out


def splice(actual, proxy, drag):
    """掛牌前用替代資料接續：替代資料每年扣 drag，並在掛牌日對齊實際 ETF。"""
    n = len(actual)
    first = next((i for i, v in enumerate(actual) if v is not None), None)
    if first is None:
        raise RuntimeError("沒有實際資料可接續")
    if first == 0:
        return list(actual)
    if proxy[0] is None or proxy[first] is None:
        raise RuntimeError("替代資料的期間不夠長")
    daily = (1.0 - drag) ** (1.0 / TRADING_DAYS)
    adj = [None] * n
    f = 1.0
    for i in range(first + 1):
        adj[i] = proxy[i] * f if proxy[i] is not None else None
        f *= daily
    k = actual[first] / adj[first]
    return [adj[i] * k if i < first else actual[i] for i in range(n)]


# ------------------------------------------------------------------ 回測
def make_engine(dates, px, P, bond):
    n = len(dates)
    mon = [int(d[5:7]) for d in dates]
    yr = [int(d[0:4]) for d in dates]
    cash_daily = (1 + P["cash_rate"]) ** (1.0 / TRADING_DAYS) - 1

    def avail(i):
        return {t for t in px if px[t][i] is not None}

    def target(b, av):
        w = {}
        for _, (pct, mem) in b.items():
            ok = {m: s for m, s in mem.items() if m == "CASH" or m in av}
            if not ok:
                raise RuntimeError("類別內沒有可用標的：%s" % list(mem))
            tot = sum(ok.values())
            for m, s in ok.items():
                w[m] = w.get(m, 0.0) + pct / 100.0 * s / tot
        return w

    def out_of_band(b, val):
        tot = sum(val.values())
        for _, (pct, mem) in b.items():
            cur = sum(val.get(m, 0.0) for m in mem) / tot * 100
            band = P["band_abs"] if pct >= 20 else pct * P["band_rel"]
            if abs(cur - pct) > band + 1e-9:
                return True
        return False

    def rebalance(val, tgt):
        tot, cost = sum(val.values()), 0.0
        for m in set(val) | set(tgt):
            if m == "CASH":
                continue
            trade = tgt.get(m, 0.0) * tot - val.get(m, 0.0)
            cost += abs(trade) * P["fee"] * P["fee_discount"]
            if trade < 0:
                cost += -trade * (P["tax_bond"] if m in bond else P["tax_equity"])
        tot -= cost
        return {m: w * tot for m, w in tgt.items()}, cost

    def simulate(b, mode):
        val, c0 = rebalance({"CASH": 100.0}, target(b, avail(0)))
        eq, nreb, cost = [sum(val.values())], 0, c0
        for i in range(1, n):
            for m in val:
                if m == "CASH":
                    val[m] *= 1 + cash_daily
                else:
                    a, c = px[m][i - 1], px[m][i]
                    if a is not None and c is not None:
                        val[m] *= c / a
            last = i == n - 1
            month_end = (not last) and mon[i + 1] != mon[i]
            if month_end and mode != "none":
                go = False
                if mode == "rule" and mon[i] in (6, 12):
                    tgt = target(b, avail(i))
                    go = out_of_band(b, val) or set(tgt) != set(val)
                elif mode == "annual" and mon[i] == 12:
                    tgt = target(b, avail(i))
                    go = True
                if go:
                    val, c = rebalance(val, tgt)
                    nreb += 1
                    cost += c
            eq.append(sum(val.values()))
        return eq, nreb, cost

    def days(a, b):
        return (dt.date.fromisoformat(b) - dt.date.fromisoformat(a)).days

    def metrics(eq, nreb, cost):
        rets = [eq[i] / eq[i - 1] - 1 for i in range(1, n)]
        mean = sum(rets) / len(rets)
        sd = math.sqrt(sum((r - mean) ** 2 for r in rets) / (len(rets) - 1))
        years = days(dates[0], dates[-1]) / 365.25
        cagr = (eq[-1] / 100.0) ** (1 / years) - 1
        vol = sd * math.sqrt(TRADING_DAYS)
        peak, pi, mdd, mp, mt = -1.0, 0, 0.0, 0, 0
        for i, v in enumerate(eq):
            if v > peak:
                peak, pi = v, i
            dd = v / peak - 1
            if dd < mdd:
                mdd, mp, mt = dd, pi, i
        rec = next((i for i in range(mt, n) if eq[i] >= eq[mp]), None)
        recov = "約 %d 個月" % round(days(dates[mp], dates[rec]) / 30.4375) if rec is not None else "尚未回到前高"
        yearly, prev = [], 100.0
        for i in range(n):
            if i == n - 1 or yr[i + 1] != yr[i]:
                yearly.append(round((eq[i] / prev - 1) * 100, 2))
                prev = eq[i]
        monthly = [100.0]
        for i in range(n):
            if i == n - 1 or mon[i + 1] != mon[i]:
                monthly.append(round(eq[i], 1))
        return {"cagr": round(cagr * 100, 2), "vol": round(vol * 100, 2),
                "sharpe": round((cagr - P["cash_rate"]) / vol, 2) if vol > 0 else 0.0,
                "mdd": round(mdd * 100, 2), "recov": recov, "total": round(eq[-1] - 100.0, 1),
                "n": nreb, "cost": round(cost, 3), "yearly": yearly, "monthly": monthly}

    def episode_dd(eq, d0, d1):
        peak, worst, seen = None, 0.0, False
        for i, d in enumerate(dates):
            if d < d0 or d > d1:
                continue
            seen = True
            peak = eq[i] if peak is None or eq[i] > peak else peak
            worst = min(worst, eq[i] / peak - 1)
        return round(worst * 100, 2) if seen else None

    return simulate, metrics, episode_dd


def run_backtests(dates, px_spliced, px_actual, cfg, prev_series):
    P, bond = cfg, set(cfg["bond_tickers"])
    s0 = next(i for i, d in enumerate(dates) if d >= cfg["start"])
    D = dates[s0:]
    X = {t: v[s0:] for t, v in px_spliced.items()}
    simulate, metrics, episode_dd = make_engine(D, X, P, bond)
    r0 = next(i for i, d in enumerate(dates) if d >= cfg["recent_start"])
    D2 = dates[r0:]
    X2 = {t: v[r0:] for t, v in px_actual.items()}
    simulate2, metrics2, _ = make_engine(D2, X2, P, bond)

    series = {}
    for key, b in cfg["schemes"].items():
        main_mode = "none" if key == "R" else "rule"
        eq, nreb, cost = simulate(b, main_mode)
        m = metrics(eq, nreb, cost)
        dd = []
        for k, ep in enumerate(cfg["episodes"]):
            v = episode_dd(eq, ep["from"], ep["to"])
            if v is None:                                  # 該期間還沒有資料：沿用前次數字
                old = (prev_series.get(key) or {}).get("dd") or []
                v = old[k] if k < len(old) else 0.0
            dd.append(v)
        e2, n2, c2 = simulate2(b, main_mode)
        m2 = metrics2(e2, n2, c2)
        item = {"m": [m["cagr"], m["vol"], m["sharpe"], m["mdd"], m["recov"], m["total"], m["n"], m["cost"]],
                "yr": m["yearly"], "dd": dd, "r": [m2["cagr"], m2["vol"], m2["mdd"], m2["sharpe"]]}
        if key != "R":
            alt = []
            for mode in ("annual", "none"):
                ea, na, ca = simulate(b, mode)
                ma = metrics(ea, na, ca)
                alt.append([ma["cagr"], ma["mdd"], ma["n"], ma["cost"]])
            item["alt"] = alt
            item["g"] = m["monthly"]
        series[key] = item
    return {"start": D[0], "end": D[-1], "recent_start": D2[0],
            "episodes": [e["name"] for e in cfg["episodes"]], "series": series}


def validate(dates, px_actual, ref):
    """各 ETF 年度含息報酬與 MoneyDJ 參考值比對。"""
    rows = []
    for t, by_year in ref.items():
        ye = {}
        for d, v in zip(dates, px_actual[t]):
            if v is not None:
                ye[d[:4]] = v
        for y, r in by_year.items():
            p = str(int(y) - 1)
            if y in ye and p in ye:
                calc = (ye[y] / ye[p] - 1) * 100
                rows.append({"ticker": t, "year": int(y), "calc": round(calc, 2), "ref": r, "diff": round(calc - r, 2)})
    return rows


def trailing_yield(close, divs, end):
    """殖利率（%）。回傳 (殖利率, 最新收盤, 說明)。

    一般情況：近 12 個月「已經除息」的配息合計除以最新收盤價（basis = ttm）。
    已公告但還沒除息的配息不計入，所以在除息日前後會比部分網站的數字低。
    開始配息未滿一年：12 個月內的配息次數不足一整年，直接加總會低估，
    改用已配息的平均金額乘以推估的每年配息次數（basis = annualized）；
    只配過一次、無從推估頻率時維持加總並標記 partial。"""
    last_d = max(d for d in close if d <= end)
    last = dt.date.fromisoformat(last_d)
    since = (last - dt.timedelta(days=365)).isoformat()
    look = (last - dt.timedelta(days=760)).isoformat()
    cur = [(d, v) for d, v in divs if since < d <= last_d]
    older = [d for d, v in divs if look < d <= since]
    tot = sum(v for _, v in cur)
    info = {"basis": "ttm", "n": len(cur), "last": list(cur[-1]) if cur else None}
    # 再往前一年完全沒有配息紀錄：視為開始配息未滿一年（呼叫端要提供至少 760 天的資料）
    if cur and not older:
        gaps = sorted((dt.date.fromisoformat(cur[i][0]) - dt.date.fromisoformat(cur[i - 1][0])).days for i in range(1, len(cur)))
        first_gap = (dt.date.fromisoformat(cur[0][0]) - dt.date.fromisoformat(since)).days
        if gaps:
            gap = gaps[len(gaps) // 2]
            per_year = min(12, max(1, round(365 / gap)))
            if len(cur) < per_year and first_gap > gap * 1.5:      # 一年內配的次數確實少於應有次數
                tot = tot / len(cur) * per_year
                info.update(basis="annualized", per_year=per_year)
        elif first_gap > 200:
            info["basis"] = "partial"
    return round(tot / close[last_d] * 100, 2), close[last_d], info


def load_etf():
    """人工整理的 ETF 資料（config/etf.json）。格式不對就停下來，避免把壞資料寫進頁面。"""
    with open(os.path.join(ROOT, "config", "etf.json"), encoding="utf-8") as f:
        e = json.load(f)
    keys = ["category", "name", "schemes", "fee_total", "fee_mgmt", "aum_100m", "yield", "holdings", "top10", "sectors"]
    if not re.match(r"^\d{4}-\d{2}-\d{2}$", e.get("as_of", "")):
        raise RuntimeError("config/etf.json 的 as_of 要寫成 YYYY-MM-DD")
    dt.date.fromisoformat(e["as_of"])
    rows = e.get("rows") or []
    if not rows:
        raise RuntimeError("config/etf.json 沒有資料列")
    for r in rows:
        miss = [k for k in keys if not isinstance(r.get(k), str)]
        if miss or not re.match(r"^[0-9A-Z]{4,6} \S", r["name"]) or not re.match(r"^[ABC]{1,3}$", r["schemes"]):
            raise RuntimeError("config/etf.json 有一列格式不對：%s（缺少或不是文字的欄位：%s）" % (r.get("name"), "、".join(miss) or "無"))
    return {"as_of": e["as_of"], "stale_days": int(e.get("stale_days", 100)), "rows": [{k: r[k] for k in keys} for r in rows]}


def _roc_date(text):
    """民國日期轉成 YYYY-MM-DD：接受 1151216、115/12/16、115年12月16日；不是日期就回傳 None。"""
    t = str(text).strip()
    m = re.match(r"^(\d{3})(\d{2})(\d{2})$", t) or re.match(r"^(\d{2,3})[/.\-年](\d{1,2})[/.\-月](\d{1,2})日?$", t)
    if not m:
        return None
    try:
        d = dt.date(int(m.group(1)) + 1911, int(m.group(2)), int(m.group(3)))
    except ValueError:
        return None
    return d.isoformat() if 2020 <= d.year <= 2100 else None


def _notice_rows(url, tickers):
    """讀一張除權息預告表，挑出指定代號的除息日。兩個交易所的欄位名稱不同，所以不看欄位名稱：
    一筆資料裡有哪個值等於代號、哪個值是民國日期、有沒有「息」字，就夠判斷。"""
    import requests
    r = requests.get(url, timeout=20, headers={"Accept": "application/json", "User-Agent": "Mozilla/5.0 (tw-asset-allocation-dashboard)"})
    r.raise_for_status()
    rows = r.json()
    found = {}
    for x in rows if isinstance(rows, list) else []:
        vals = [str(v).strip() for v in x.values()]
        code = next((v for v in vals if v in tickers), None)
        if not code or not any("息" in v for v in vals):
            continue
        dates = [d for d in (_roc_date(v) for v in vals) if d]
        if dates:
            found[code] = min(dates + [found.get(code, "9999")])
    return found, (len(rows) if isinstance(rows, list) else 0), (list(rows[0].keys()) if isinstance(rows, list) and rows else [])


def upcoming_ex(tickers):
    """證交所（上市）與櫃買中心（上櫃，債券 ETF 在這裡）的除權息預告表：回傳 {代號: 除息日}。
    只是頁面上的提示，任何一邊抓不到就略過那一邊，不影響其他資料。"""
    out = {}
    for name, url in (("證交所", "https://openapi.twse.com.tw/v1/exchangeReport/TWT48U_ALL"),
                      ("櫃買中心", "https://www.tpex.org.tw/openapi/v1/tpex_exright_prepost")):
        try:
            found, n, keys = _notice_rows(url, tickers)
            out.update(found)
            print("%s除權息預告表：%d 筆，符合 %d 檔；欄位 %s" % (name, n, len(found), "、".join(keys[:6])))
        except Exception as e:                            # noqa: BLE001
            print("%s的除權息預告表沒有取得（%s），略過" % (name, e))
    return out


def maintenance(cfg, etf, data_end):
    """需要人工補登的項目。回傳文字清單；工作流程會把它整理成一個「資料維護提醒」Issue。"""
    todo, end = [], dt.date.fromisoformat(data_end)
    yrs = sorted(cfg.get("cash_rates", {}))
    if str(end.year) not in cfg.get("cash_rates", {}):
        todo.append("`config/backtest.json` 的 `cash_rates` 還沒有 %d 年的臺灣銀行一年期定儲利率，回測暫時沿用 %s 年的 %s%%。" % (end.year, yrs[-1], cfg["cash_rates"][yrs[-1]]))
    if end >= dt.date(end.year, 1, 20):                   # 一月下旬起，去年的全年報酬應該查得到了
        last = str(end.year - 1)
        miss = sorted(t for t, by in cfg["reference_annual"].items() if last not in by and str(end.year - 2) in by)
        if miss:
            todo.append("`config/backtest.json` 的 `reference_annual` 還沒有 %s 年的含息報酬（MoneyDJ 年度績效）：%s。沒補的話，%s 年的資料少一道比對。" % (last, "、".join(miss), last))
    age = (end - dt.date.fromisoformat(etf["as_of"])).days
    if age > etf["stale_days"]:
        todo.append("`config/etf.json` 的持股、費用與規模是 %s 整理的，已經 %d 天沒有更新（提醒門檻 %d 天）。更新數字後記得改 `as_of`。" % (etf["as_of"], age, etf["stale_days"]))
    return todo


def check_events(events):
    """回測區塊的「重大事件」按鈕。from、to 是 YYYY-MM，to 可以寫 latest 表示到最新資料。"""
    ym = re.compile(r"^\d{4}-(0[1-9]|1[0-2])$")
    out = []
    for e in events:
        name, f, t = e.get("name"), e.get("from"), e.get("to")
        if not name or not ym.match(f or "") or not (t == "latest" or ym.match(t or "")) or (t != "latest" and t < f):
            raise RuntimeError("config 的 events 有一筆格式不對：%s" % json.dumps(e, ensure_ascii=False))
        out.append({"name": name, "from": f, "to": t, "desc": e.get("desc", "")})
    return out


# ------------------------------------------------------------------ 主流程
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--force", action="store_true", help="結果與前次差距過大時仍然寫入")
    args = ap.parse_args()
    with open(CONFIG, encoding="utf-8") as f:
        cfg = json.load(f)
    prev = {}
    if os.path.exists(OUT):
        with open(OUT, encoding="utf-8") as f:
            prev = json.load(f)
    prev_series = (prev.get("bt") or {}).get("series") or {}
    warnings = []
    load_etf()                                            # 設定檔格式有錯就先停，不必抓資料

    fetch_from = (dt.date.fromisoformat(cfg["start"]) - dt.timedelta(days=45)).isoformat()
    core = sorted({m for b in cfg["schemes"].values() for _, mem in b.values() for m in mem if m != "CASH"})
    tw_proxy = sorted({p["proxy"] for p in cfg["proxies"].values() if p["market"] == "TW"})
    us_proxy = sorted({p["proxy"] for p in cfg["proxies"].values() if p["market"] == "US"})

    tr, close, divs = {}, {}, {}
    for t in sorted(set(core) | set(tw_proxy)):
        tr[t], close[t], divs[t] = tw_total_return(t, fetch_from, cfg["splits"])
        print("台股 %-7s %s ~ %s，%d 筆，除息 %d 次" % (t, min(tr[t]), max(tr[t]), len(tr[t]), len(divs[t])))
    us = {t: us_adjusted(t, fetch_from) for t in us_proxy}
    for t in us_proxy:
        print("美股 %-7s %s ~ %s，%d 筆" % (t, min(us[t]), max(us[t]), len(us[t])))
    fx = usd_twd(fetch_from)
    print("美元匯率 %s ~ %s，%d 筆" % (min(fx), max(fx), len(fx)))

    dates = sorted(d for d in tr["0050"] if d >= cfg["start"])      # 以 0050 的交易日為準
    px_actual = {t: on_dates(tr[t], dates) for t in core}
    fx_on = on_dates(fx, dates)
    px_spliced = {}
    for t in core:
        p = cfg["proxies"].get(t)
        if p is None:
            px_spliced[t] = px_actual[t]
        elif p["market"] == "TW":
            px_spliced[t] = splice(px_actual[t], on_dates(tr[p["proxy"]], dates), p["drag"])
        else:
            # 台股收盤時，美股最新的收盤價是前一個交易日的，乘上當天的台銀即期匯率換成新台幣
            usd = on_dates(us[p["proxy"]], dates, strictly_before=True)
            twd = [a * b if a is not None and b is not None else None for a, b in zip(usd, fx_on)]
            px_spliced[t] = splice(px_actual[t], twd, p["drag"])

    checks = validate(dates, px_actual, cfg["reference_annual"])
    g = cfg["guard"]
    flagged = [c for c in checks if abs(c["diff"]) > g["max_reference_diff"]]
    print("年度報酬比對 %d 筆，差距超過 %.1f 個百分點 %d 筆" % (len(checks), g["max_reference_diff"], len(flagged)))
    for c in flagged:
        print("  注意 %(ticker)s %(year)d：計算 %(calc).2f%%，參考 %(ref).2f%%" % c)
    if len(flagged) > g["max_reference_flags"] and not args.force:
        sys.exit("還原後的年度報酬與參考值差距過大，疑似資料有問題，未寫入。確認無誤後可加 --force。")

    bt = run_backtests(dates, px_spliced, px_actual, cfg, prev_series)

    # 日資料序列：給前端「自選起訖區間」用，前端依選定的起訖月份與各項假設重新回測。
    # p：不含息的價格指數（回測起始日 = 100）；d：[[交易日序號, 配息 ÷ 前一日收盤], ...]。
    # 掛牌前：台股替代標的沿用它的價格與配息；美股替代標的只有含息報酬，配息視為已內含。
    pos = {d: i for i, d in enumerate(dates)}
    assets = {}
    for t in core:
        own_p = on_dates(PRICE_ONLY[t][0], dates)
        first = next(i for i, v in enumerate(px_actual[t]) if v is not None)
        prox = cfg["proxies"].get(t)
        if prox and prox["market"] == "TW":
            alt_p, alt_f = on_dates(PRICE_ONLY[prox["proxy"]][0], dates), PRICE_ONLY[prox["proxy"]][1]
        else:
            alt_p, alt_f = None, {}
        p, level, dv = [100.0], 100.0, []
        for i in range(1, len(dates)):
            if i > first:
                level *= own_p[i] / own_p[i - 1]
                f = PRICE_ONLY[t][1].get(dates[i])
            elif alt_p is not None:
                level *= alt_p[i] / alt_p[i - 1]
                f = alt_f.get(dates[i])
            else:
                level *= px_spliced[t][i] / px_spliced[t][i - 1]
                f = None
            p.append(round(level, 3))
            if f:
                dv.append([i, round(f, 6)])
        assets[t] = {"p": p, "d": dv}
    daily = {
        "dates": dates,
        "events": check_events(cfg.get("events", [])),
        "assets": assets,
        "listed": {t: next(d for d, v in zip(dates, px_actual[t]) if v is not None) for t in core},
        "proxies": {t: p["proxy"] for t, p in cfg["proxies"].items()},
        "params": {k: cfg[k] for k in ("cash_rate", "cash_rates", "tw_equity", "fee", "fee_discount", "tax_equity", "tax_bond", "band_abs", "band_rel", "bond_tickers", "schemes")},
    }
    daily_path = os.path.join(os.path.dirname(OUT), "daily.json")
    with open(daily_path, "w", encoding="utf-8") as f:
        json.dump(daily, f, ensure_ascii=False, separators=(",", ":"))
    print("已寫入 %s（%d 個交易日，%d KB）" % (os.path.relpath(daily_path, ROOT), len(dates), os.path.getsize(daily_path) // 1024))
    for k in ("A", "B", "C", "R"):
        m = bt["series"][k]["m"]
        print("方案 %s：年化 %6.2f%%  波動 %5.2f%%  最大回撤 %7.2f%%  夏普 %.2f  調整 %d 次" % (k, m[0], m[1], m[3], m[2], m[6]))
        old = (prev_series.get(k) or {}).get("m")
        if old and abs(old[0] - m[0]) > g["max_cagr_shift"] and not args.force:
            sys.exit("方案 %s 的年化報酬與前次相差 %.2f 個百分點，超過門檻，未寫入。確認無誤後可加 --force。" % (k, m[0] - old[0]))

    yields = dict(prev.get("yields") or {})
    yield_info = dict(prev.get("yield_info") or {})
    prices = dict(prev.get("prices") or {})
    for t in cfg["yield_tickers"]:
        try:
            if t not in close:
                _, close[t], divs[t] = tw_total_return(t, (dt.date.fromisoformat(bt["end"]) - dt.timedelta(days=800)).isoformat(), cfg["splits"])
            y, c, info = trailing_yield(close[t], divs[t], bt["end"])
            yields[t], prices[t], yield_info[t] = y, c, info
        except Exception as e:                            # noqa: BLE001  單一標的失敗時沿用前次數字
            warnings.append("%s 殖利率沿用前次數字（%s）" % (t, e))
    for t in core:
        if t in close:
            prices[t] = close[t][max(close[t])]

    etf = load_etf()
    shown = {r["name"].split(" ")[0] for r in etf["rows"]}
    ex_soon = {} if os.environ.get("FINMIND_CACHE") else {t: d for t, d in upcoming_ex(shown).items() if d > bt["end"]}
    todo = maintenance(cfg, etf, bt["end"])
    out = {"updated_at": dt.datetime.now(TPE).isoformat(timespec="seconds"), "data_end": bt["end"],
           "source": "FinMind 開放資料（台股股價與除息、美股還原價、台灣銀行美元即期匯率）",
           "errors": [], "warnings": warnings, "bt": bt, "yields": yields, "yield_info": yield_info, "prices": prices,
           "ex_soon": ex_soon, "etf": {"as_of": etf["as_of"], "rows": etf["rows"]}, "maintenance": todo,
           "validation": {"rows": len(checks), "flagged": flagged}}
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT, "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, separators=(",", ":"))
    print("已寫入 %s（資料至 %s）" % (os.path.relpath(OUT, ROOT), bt["end"]))
    for w in warnings:
        print("提醒：" + w)
    for w in todo:
        print("待補登：" + w)
    if ex_soon:
        print("即將除息：" + "、".join("%s %s" % kv for kv in sorted(ex_soon.items())))


if __name__ == "__main__":
    main()
