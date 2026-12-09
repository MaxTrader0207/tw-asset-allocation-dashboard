# -*- coding: utf-8 -*-
"""產生假的 FinMind 資料（隨機漫步），用來在沒有網路時測試 backend/update_data.py 的流程。
用法：python tests/make_fixtures.py 輸出資料夾"""
import datetime as dt
import json
import math
import os
import random
import sys

out = sys.argv[1]
os.makedirs(out, exist_ok=True)
random.seed(7)
START, END = dt.date(2007, 11, 15), dt.date(2026, 12, 8)
days = [START + dt.timedelta(n) for n in range((END - START).days + 1)]
tw_days = [d for d in days if d.weekday() < 5 and not (d.month == 2 and 8 <= d.day <= 12)]
us_days = [d for d in days if d.weekday() < 5 and not (d.month == 7 and d.day == 4)]

def walk(n, mu, sig, p0):
    v, o = p0, []
    for _ in range(n):
        v *= math.exp(random.gauss(mu / 252, sig / math.sqrt(252)))
        o.append(v)
    return o

def dump(name, rows):
    with open(os.path.join(out, name + ".json"), "w", encoding="utf-8") as f:
        json.dump(rows, f)

TW = {  # 代號: (掛牌日, 年化報酬, 波動, 起始價, 每年除息月份, 殖利率)
    "0050": ("2003-06-30", 0.11, 0.21, 60, [1, 7], 0.03), "0056": ("2007-12-26", 0.03, 0.17, 25, [10], 0.055),
    "00713": ("2017-09-27", 0.06, 0.13, 30, [3, 6, 9, 12], 0.06), "00878": ("2020-07-20", 0.05, 0.15, 15, [2, 5, 8, 11], 0.06),
    "00646": ("2015-12-14", 0.11, 0.16, 20, [], 0), "00719B": ("2018-02-01", 0.0, 0.06, 40, [2, 5, 8, 11], 0.03),
    "00865B": ("2019-11-27", 0.02, 0.05, 40, [], 0), "00697B": ("2017-06-23", -0.01, 0.09, 40, [2, 5, 8, 11], 0.03),
    "00679B": ("2017-01-17", -0.02, 0.14, 40, [2, 5, 8, 11], 0.04), "00635U": ("2015-04-15", 0.06, 0.15, 20, [], 0),
    "00919": ("2022-10-20", 0.05, 0.15, 15, [3, 6, 9, 12], 0.1), "006208": ("2012-07-17", 0.11, 0.21, 30, [7, 11], 0.03),
    "00922": ("2023-03-27", 0.1, 0.2, 15, [4, 10], 0.05), "00923": ("2023-03-27", 0.1, 0.2, 15, [2, 8], 0.05),
    "009814": ("2026-03-10", 0.1, 0.16, 10, [9], 0.015),
}
for t, (lst, mu, sig, p0, months, yld) in TW.items():
    ds = [d for d in tw_days if d.isoformat() >= lst]
    rows, divs, price, seen = [], [], p0, set()
    for i, d in enumerate(ds):
        r = math.exp(random.gauss(mu / 252, sig / math.sqrt(252)))
        key = (d.year, d.month)
        if i > 0 and d.month in months and d.day >= 16 and key not in seen:
            seen.add(key)
            dv = round(price * yld / len(months), 2)
            divs.append({"date": d.isoformat(), "stock_id": t, "before_price": round(price, 2), "after_price": round(price - dv, 2),
                         "stock_and_cache_dividend": dv, "stock_or_cache_dividend": "息"})
            price = (price - dv) * r
        else:
            price *= r
        rows.append({"date": d.isoformat(), "stock_id": t, "close": round(price, 2)})
    if t == "0050":                      # 模擬 2025/6/18 的一拆四：分割前一日收盤 188.64，參考價 47.16
        f = 188.64 / next(r["close"] for r in rows if r["date"] == "2025-06-17")
        for r in rows:
            r["close"] = round(r["close"] * f / (4 if r["date"] >= "2025-06-18" else 1), 2)
        for r in divs:
            k = f / (4 if r["date"] >= "2025-06-18" else 1)
            for key in ("before_price", "after_price", "stock_and_cache_dividend"):
                r[key] = round(r[key] * k, 2)
    dump("TaiwanStockPrice_" + t, rows)
    dump("TaiwanStockDividendResult_" + t, divs)
for t, (mu, sig) in {"SPY": (0.11, 0.17), "SHY": (0.015, 0.015), "SHV": (0.012, 0.004), "IEF": (0.03, 0.07), "TLT": (0.03, 0.14), "GLD": (0.07, 0.16)}.items():
    w = walk(len(us_days), mu, sig, 100)
    dump("USStockPrice_" + t, [{"date": d.isoformat(), "stock_id": t, "Close": round(v * 1.2, 2), "Adj_Close": round(v, 4)} for d, v in zip(us_days, w)])
w = walk(len(tw_days), 0.0, 0.05, 32.4)
dump("TaiwanExchangeRate_USD", [{"date": d.isoformat(), "currency": "USD", "spot_buy": round(v - 0.05, 3), "spot_sell": round(v + 0.05, 3), "cash_buy": -1, "cash_sell": -1} for d, v in zip(tw_days, w)])
print("已產生假資料：", out)
