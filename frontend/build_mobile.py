# -*- coding: utf-8 -*-
"""由 docs/index.html（電腦版）加上 frontend/m.css、m.html、m.js 產生 docs/m/index.html（手機版）。
修改電腦版或手機版樣式後執行：python frontend/build_mobile.py"""
import os
import sys
import re

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(ROOT, "docs", "index.html")
OUT = os.path.join(ROOT, "docs", "m", "index.html")
FE = os.path.join(ROOT, "frontend")


def read(p):
    with open(p, encoding="utf-8") as f:
        return f.read()


def main():
    s = read(SRC)

    def rep(old, new, cnt=1):
        nonlocal s
        assert s.count(old) == cnt, (old[:60], s.count(old))
        s = s.replace(old, new)

    rep('<html lang="zh-Hant">', '<html lang="zh-Hant" class="m">')
    rep("<title>台股資產配置試算儀表板</title>", "<title>台股資產配置試算儀表板（手機版）</title>")
    # 手機版不需要「窄螢幕轉址」那段，資料檔與互連的路徑也不同
    s, n = re.subn(r"<script>\nif \(/\^https\?:\$/\.test\(location\.protocol\) && !/\[\?&\]desktop.*?</script>\n", "", s, flags=re.S)
    assert n == 1, "redirect block not found"
    rep("const DATA_URL = 'data/data.json';", "const DATA_URL = '../data/data.json';")
    for f in ("manifest.webmanifest", "icons/icon-192.png", "icons/apple-touch-icon.png"):
        rep('href="%s"' % f, 'href="../%s"' % f)
    rep('<a href="m/">手機版</a>', '<a href="../?desktop">電腦版</a>')
    for a, b in [("滑鼠移到色塊上可看金額", "點一下色塊可看金額"), ("滑鼠移到色塊上會顯示金額", "點一下色塊會顯示金額"),
                 ("滑鼠移到走勢圖上可看各月數值", "點一下走勢圖可看各月數值")]:
        s = s.replace(a, b)
    rep("</style>\n</head>", read(os.path.join(FE, "m.css")) + "\n</style>\n</head>")
    rep('<div id="tip" role="status"></div>', read(os.path.join(FE, "m.html")) + '<div id="tip" role="status"></div>')
    i = s.rindex("</script>")
    s = s[:i] + read(os.path.join(FE, "m.js")) + "\n" + s[i:]
    if "--check" in sys.argv:          # 只檢查：docs/m/index.html 是否就是目前來源產生的結果
        old = read(OUT) if os.path.exists(OUT) else ""
        if old != s:
            sys.exit("手機版與來源不同步：改過 docs/index.html 或 frontend/ 之後，請執行 python frontend/build_mobile.py")
        print("手機版與來源一致")
        return
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT, "w", encoding="utf-8") as f:
        f.write(s)
    print("手機版已產生：%s（%d 位元組）" % (os.path.relpath(OUT, ROOT), len(s.encode("utf-8"))))


if __name__ == "__main__":
    main()
