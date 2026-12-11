"""殖利率算法的檢查：python tests/test_yield.py"""
import datetime as dt
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "backend"))
import update_data as u  # noqa: E402

END = "2026-12-10"


def closes(start, px):
    d, e, out = dt.date.fromisoformat(start), dt.date.fromisoformat(END), {}
    while d <= e:
        out[d.isoformat()] = px
        d += dt.timedelta(days=1)
    return out


def check(name, got, want_yield, want_basis):
    y, _, info = got
    assert abs(y - want_yield) < 0.005 and info["basis"] == want_basis, "%s：得到 %s %s" % (name, y, info)
    print("通過 %-22s %6.2f%%  %s" % (name, y, info["basis"]))


# 季配、配息超過一年：只加總近 12 個月已除息的四次（2025-09 那次已超過一年）
check("季配滿一年", u.trailing_yield(closes("2024-10-01", 27.31), [("2025-09-16", .54), ("2025-12-16", .54), ("2026-03-17", .78), ("2026-06-16", 1.0), ("2026-09-16", 1.1)], END), 12.52, "ttm")
# 季配、才配過兩次：平均乘以每年四次
check("季配未滿一年", u.trailing_yield(closes("2025-11-01", 11.08), [("2026-07-16", .042), ("2026-10-19", .043)], END), 1.53, "annualized")
# 半年配、配息超過一年：一年兩次是正常次數，不可換算
check("半年配滿一年", u.trailing_yield(closes("2024-10-01", 33.25), [("2025-03-18", 1.0), ("2025-10-20", 1.25), ("2026-03-17", 2.0), ("2026-10-19", 2.1)], END), 12.33, "ttm")
check("月配未滿一年", u.trailing_yield(closes("2026-05-01", 20), [("2026-08-16", .1), ("2026-09-16", .1), ("2026-10-16", .1), ("2026-11-16", .1)], END), 6.0, "annualized")
check("只配過一次", u.trailing_yield(closes("2025-11-01", 20), [("2026-07-16", 1.0)], END), 5.0, "partial")
check("年配滿一年", u.trailing_yield(closes("2020-01-01", 20), [("2025-07-16", 1.0), ("2026-07-16", 1.0)], END), 5.0, "ttm")
check("不配息", u.trailing_yield(closes("2020-01-01", 20), [], END), 0.0, "ttm")
print("全部通過")
