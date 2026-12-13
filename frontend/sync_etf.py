#!/usr/bin/env python3
"""把 config/etf.json 同步到 docs/index.html 裡的內建備份。

頁面平常讀 data.json 裡的 ETF 資料；讀不到時（例如直接開啟檔案）才用 HTML 裡的內建備份。
這支程式讓備份跟設定檔一致：改寫 const ETF 那一段、整理日期（ETF_ASOF 與頁面上的日期文字）。
殖利率欄用 docs/data/data.json 最近一次算出的數字，查不到就沿用原本備份裡的值。

    python frontend/sync_etf.py           # 同步
    python frontend/sync_etf.py --check   # 只檢查，不一致就以非 0 結束

build.yml 會在重建手機版之前自動執行，平常不需要手動跑。
"""
import json
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HTML = os.path.join(ROOT, "docs", "index.html")
KEYS = ["category", "name", "schemes", "fee_total", "fee_mgmt", "aum_100m", "yield", "holdings", "top10", "sectors"]


def js(v):
    return "'" + str(v).replace("\\", "\\\\").replace("'", "\\'") + "'"


def main():
    with open(os.path.join(ROOT, "config", "etf.json"), encoding="utf-8") as f:
        etf = json.load(f)
    try:
        with open(os.path.join(ROOT, "docs", "data", "data.json"), encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, ValueError):
        data = {}
    yields, info = data.get("yields") or {}, data.get("yield_info") or {}
    with open(HTML, encoding="utf-8") as f:
        src = f.read()

    m = re.search(r"(const ETF = \[\n  //[^\n]*\n)(.*?)(\n\];\n)", src, re.S)
    if not m:
        sys.exit("docs/index.html 裡找不到 const ETF 的內建備份")
    old = {}
    for line in m.group(2).split("\n"):
        cells = re.findall(r"'((?:[^'\\]|\\.)*)'", line)
        if len(cells) == len(KEYS):
            old[cells[1].split(" ")[0]] = cells[6]

    rows = []
    for r in etf["rows"]:
        t = r["name"].split(" ")[0]
        y = r.get("yield") or ""
        if not y:
            v = yields.get(t)
            y = ("%.2f%%" % v + ("＊" if (info.get(t) or {}).get("basis") == "annualized" else "")) if isinstance(v, (int, float)) and v > 0 else old.get(t, "—")
        rows.append("  [" + ",".join(js(y if k == "yield" else r[k]) for k in KEYS) + "]")
    new = src[:m.start(2)] + ",\n".join(rows) + src[m.end(2):]

    as_of = etf["as_of"]
    y, mo, d = (int(x) for x in as_of.split("-"))
    new, n1 = re.subn(r"let ETF_ASOF = '\d{4}-\d{2}-\d{2}'", "let ETF_ASOF = '%s'" % as_of, new)
    new, n2 = re.subn(r'(<span class="etf-asof">)[^<]*(</span>)', r"\g<1>%d 年 %d 月 %d 日\g<2>" % (y, mo, d), new)
    if n1 != 1 or n2 < 1:
        sys.exit("docs/index.html 裡找不到整理日期的位置（ETF_ASOF %d 處、頁面文字 %d 處）" % (n1, n2))

    if "--check" in sys.argv:
        if new != src:
            sys.exit("內建的 ETF 備份與 config/etf.json 不一致：請執行 python frontend/sync_etf.py")
        print("內建的 ETF 備份與設定檔一致")
        return
    if new != src:
        with open(HTML, "w", encoding="utf-8") as f:
            f.write(new)
        print("已同步 %d 檔 ETF 到 docs/index.html（整理日期 %s）" % (len(rows), as_of))
    else:
        print("內建的 ETF 備份已經是最新的")


if __name__ == "__main__":
    main()
