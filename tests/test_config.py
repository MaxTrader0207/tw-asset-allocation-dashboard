"""設定檔與維護提醒的檢查：python tests/test_config.py"""
import json
import os
import sys

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
sys.path.insert(0, os.path.join(ROOT, "backend"))
import update_data as u  # noqa: E402

with open(os.path.join(ROOT, "config", "backtest.json"), encoding="utf-8") as f:
    cfg = json.load(f)

etf = u.load_etf()                                   # 格式有錯會直接丟出例外
print("通過 config/etf.json：%d 檔，整理日期 %s" % (len(etf["rows"]), etf["as_of"]))
events = u.check_events(cfg.get("events", []))
print("通過 重大事件 %d 筆" % len(events))

# 維護提醒：整理日期當天沒有 ETF 的提醒，超過門檻天數後要有；隔年二月應該提醒利率與參考報酬
same_day = u.maintenance(cfg, etf, etf["as_of"])
assert not any("etf.json" in x for x in same_day), same_day
y = int(max(cfg["cash_rates"])) + 1
later = u.maintenance(cfg, etf, "%d-02-01" % y)
assert any("cash_rates" in x for x in later), later
import datetime as dt  # noqa: E402
old = (dt.date.fromisoformat(etf["as_of"]) + dt.timedelta(days=etf["stale_days"] + 1)).isoformat()
assert any("etf.json" in x for x in u.maintenance(cfg, etf, old)), old
if any(str(y - 1) not in by for by in cfg["reference_annual"].values()):
    assert any("reference_annual" in x for x in later), later
print("通過 維護提醒：%d 年 2 月會列出 %d 項" % (y, len(later)))
print("全部通過")
