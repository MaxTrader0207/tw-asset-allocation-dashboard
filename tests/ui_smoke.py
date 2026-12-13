"""瀏覽器操作檢查（本機用，不在 Actions 裡跑）。

    pip install playwright && playwright install chromium
    python tests/ui_smoke.py            # 電腦版 + 手機版 320／360／390 寬度

會自己在 docs/ 開一個暫時的網頁伺服器，逐項操作回測區塊並檢查：沒有程式錯誤、頁面不會左右溢出、
事件按鈕、定期定額、每月提領、回測假設、網址保存、輸出與逐步導覽都正常。有任何一項失敗就以非 0 結束。
"""
import functools
import http.server
import os
import sys
import threading

from playwright.sync_api import sync_playwright

DOCS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "docs")
FAILS = []


def check(cond, msg):
    print(("通過 " if cond else "失敗 ") + msg)
    if not cond:
        FAILS.append(msg)


def serve():
    class Quiet(http.server.SimpleHTTPRequestHandler):
        def log_message(self, *a, **k):
            pass

    handler = functools.partial(Quiet, directory=DOCS)
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv, "http://127.0.0.1:%d" % srv.server_address[1]


def run(browser, base, width, mobile):
    tag = "手機 %d" % width if mobile else "電腦 %d" % width
    ctx = browser.new_context(viewport={"width": width, "height": 850}, has_touch=mobile, is_mobile=mobile, accept_downloads=True)
    pg = ctx.new_page()
    errs = []
    pg.on("pageerror", lambda e: errs.append(str(e)))
    pg.on("console", lambda m: errs.append(m.text) if m.type == "error" else None)
    pg.add_init_script("try{localStorage.setItem('twalloc.settings.v1',JSON.stringify({theme:null,custom:'#e6efe9',fs:1,seen:true}))}catch(e){}")
    url = base + ("/m/" if mobile else "/?desktop")
    scheme = "#schemeRow" if mobile else "#schemeSeg"

    def tab(name):
        if mobile:
            pg.tap('#mnav button[data-t="%s"]' % name)
            pg.wait_for_timeout(250)

    def overflow():
        return pg.evaluate("document.documentElement.scrollWidth - innerWidth")

    def title():
        return pg.inner_text("#btTitle")

    pg.goto(url)
    pg.wait_for_timeout(1500)
    if mobile:
        check(pg.evaluate("document.querySelector('#mnav button[aria-current=page], #mnav button.on, #mnav button[aria-pressed=true]')?.dataset.t") == "home", tag + "：開啟時停在總覽")
    check(pg.evaluate("document.querySelectorAll('#etfTable tbody tr').length") > 10 and "年" in pg.evaluate("document.querySelector('.etf-asof').textContent"), tag + "：ETF 表與整理日期")
    # ETF 類別篩選
    tab("etf")
    nb = pg.locator("#etfCats button").count()
    total = pg.evaluate("document.querySelectorAll('#etfTable tbody tr').length")
    part = 0
    for i in range(1, nb):
        pg.locator("#etfCats button").nth(i).click()
        pg.wait_for_timeout(120)
        part += pg.evaluate("document.querySelectorAll('#etfTable tbody tr').length")
    check(nb >= 4 and part == total and "檔" in pg.inner_text("#etfCount") and overflow() <= 0, tag + "：ETF 類別篩選（%d 個類別，合計 %d 檔）" % (nb - 1, total))
    pg.locator("#etfCats button").first.click()
    pg.wait_for_timeout(120)
    check(pg.evaluate("document.querySelectorAll('#etfTable tbody tr').length") == total, tag + "：回到全部")
    tab("bt")
    t0 = title()
    check("年化報酬" in t0 and overflow() <= 0, tag + "：回測預設畫面（%s）" % t0)

    # 重大事件與常用區間
    n = pg.locator("#bt_events button").count()
    seen = set()
    for i in range(n):
        pg.locator("#bt_events button").nth(i).click()
        pg.wait_for_timeout(120)
        seen.add(title())
    check(n >= 5 and len(seen) == n and overflow() <= 0, tag + "：%d 個重大事件各有不同結果" % n)
    pg.locator("#bt_presets button").first.click()
    pg.wait_for_timeout(200)
    check(title() == t0, tag + "：回到全部期間")

    # 定期定額
    pg.click('#bt_monQ button[data-v="10000"]')
    pg.wait_for_timeout(350)
    dca = pg.inner_text("#btDca")
    check(not pg.evaluate("document.getElementById('bt_dca').hidden") and "累計投入" in dca and "帳面虧損" in dca and overflow() <= 0, tag + "：定期定額結果")
    cols = pg.evaluate("document.querySelectorAll('#btDca thead th').length")
    check(cols == (3 if width < 380 else 5), tag + "：結果表 %d 欄" % cols)
    check(pg.evaluate("document.querySelectorAll('#btBars .bt-barhit').length") == 4 and pg.evaluate("document.getElementById('btBars').getBoundingClientRect().height") > 100, tag + "：期末資產長條圖")
    pg.click("#bt_survBtn")
    pg.wait_for_function("document.querySelectorAll('#btSurv tbody tr.grp').length === 3 && !document.getElementById('bt_survMsg').textContent.startsWith('計算中')", timeout=180000)
    sv = pg.inner_text("#btSurv")
    check("期末獲利" in sv and "帳面虧損" in sv and "計算中" not in sv and overflow() <= 0, tag + "：定期定額在不同起始年月的統計")

    # 每月提領
    pg.click('#bt_flowSeg button[data-f="out"]')
    pg.fill("#bt_mon", "3000")                       # 一年 3.6%
    pg.keyboard.press("Tab")
    pg.wait_for_timeout(450)
    wd = pg.inner_text("#btDca")
    check("累計提領" in wd and "沒有領完" in wd and "3.6%" in pg.inner_text("#bt_rate") and "wd=3000" in pg.evaluate("location.hash"), tag + "：每月提領 3,000 元（沒有領完）")
    # 每年調高與換起始年月的統計
    end0 = pg.evaluate("document.querySelector('#btDca tbody tr:nth-child(3)').innerText")
    pg.select_option("#bt_grow", "0.03")
    pg.wait_for_timeout(400)
    end1 = pg.evaluate("document.querySelector('#btDca tbody tr:nth-child(3)').innerText")
    check(end0 != end1 and "每年調高 3%" in pg.inner_text("#bt_rate") and "grow=0.03" in pg.evaluate("location.hash"), tag + "：提領金額每年調高 3%")
    pg.click("#bt_survBtn")
    pg.wait_for_function("!document.querySelector('#btSurv small') || ![...document.querySelectorAll('#btSurv td small')].some(e => e.textContent === '計算中')", timeout=180000)
    pg.wait_for_function("document.querySelectorAll('#btSurv tbody tr.grp').length === 3 && !document.getElementById('bt_survMsg').textContent.startsWith('計算中')", timeout=180000)
    surv = pg.inner_text("#btSurv")
    check("滿 5 年" in surv and "滿 15 年" in surv and "沒有領完" in surv and "計算中" not in surv and overflow() <= 0, tag + "：四個組合在不同起始年月的提領統計")
    pg.select_option("#bt_grow", "0")
    pg.wait_for_timeout(400)
    check(pg.evaluate("document.querySelectorAll('#btSurv tbody tr').length") == 0 and pg.is_visible("#bt_survBtn"), tag + "：設定改變後統計需要重新計算")

    # 依資產比例提領
    pg.select_option("#bt_wmode", "0.04")
    pg.wait_for_timeout(450)
    pc = pg.inner_text("#btDca")
    check("最低" in pc and "資產領完" not in pc and pg.is_disabled("#bt_mon") and "wdp=0.04" in pg.evaluate("location.hash") and "已領完" not in pg.inner_text("#bt_tiles"), tag + "：每年提領資產的 4%")
    pg.select_option("#bt_wmode", "0")
    pg.wait_for_timeout(300)

    pg.click('#bt_monQ button[data-v="100000"]')
    pg.wait_for_timeout(350)
    check("已領完" in pg.inner_text("#bt_tiles") and overflow() <= 0, tag + "：每月提領 10 萬會領完")

    # 回測假設、方案與網址保存
    pg.evaluate("document.getElementById('bt_asm').open = true")
    pg.select_option("#bt_oTax", "c20")
    pg.select_option("#bt_oBand", "2")
    pg.click('#bt_monQ button[data-v="5000"]')
    pg.click('%s button[data-s="C"]' % scheme)
    pg.wait_for_timeout(400)
    h, t1 = pg.evaluate("location.hash"), title()
    check(all(k in h for k in ("s=C", "wd=5000", "tax=c20", "band=2")), tag + "：設定寫進網址（%s）" % h)
    pg.reload()
    pg.wait_for_timeout(1500)
    if mobile:
        check(pg.is_visible("#btTitle"), tag + "：網址帶回測設定時直接開回測分頁")
    check(title() == t1 and pg.evaluate("location.hash") == h, tag + "：重新整理後結果相同")

    # 輸出
    pg.locator("#sec-bt .exp > button").scroll_into_view_if_needed()
    pg.click("#sec-bt .exp > button")
    with pg.expect_download() as d:
        pg.click('#sec-bt .exp .menu button[data-f="md"]')
    path = d.value.path()
    md = open(path, encoding="utf-8").read()
    check("每月提領的資產金額" in md and "累計提領" in md, tag + "：輸出包含提領的資料")

    # 恢復預設
    pg.click("#bt_reset")
    pg.click('%s button[data-s="B"]' % scheme)
    pg.wait_for_timeout(400)
    check(title() == t0 and pg.evaluate("location.hash") == "", tag + "：恢復預設")

    # 自訂配置：建立、調整權重、回測多一個組合、連結可重現、移除
    tab("home")
    pg.click('%s button[data-s="X"]' % scheme)
    pg.wait_for_timeout(500)
    check(pg.evaluate("cur") == "X" and pg.is_visible("#cwBox") and pg.evaluate("document.querySelectorAll('#bars .barrow').length") == 4, tag + "：建立自訂配置")
    box = pg.locator("#cwGrid input")
    box.nth(0).fill("0")
    pg.wait_for_timeout(250)
    check("還差" in pg.inner_text("#cwSum") and pg.evaluate("CUSTOM.w[0]") != 0, tag + "：合計不是 100% 時不套用")
    pg.click("#cwFix")
    pg.wait_for_timeout(450)
    check(pg.evaluate("CUSTOM.w[0] === 0 && Math.abs(CUSTOM.w.reduce((a, b) => a + b, 0) - 100) < 0.01") and overflow() <= 0, tag + "：按比例調整成 100%")
    tab("bt")
    heads = pg.evaluate("[...document.querySelectorAll('#btSum thead th')].map(t => t.textContent).join('|')")
    xt, xh = title(), pg.evaluate("location.hash")
    check("自訂" in heads and "自訂配置" in xt and "x=" in xh and overflow() <= 0, tag + "：回測多了自訂配置（%s）" % xt)
    c2 = browser.new_context(viewport={"width": width, "height": 850}, has_touch=mobile, is_mobile=mobile)
    p2 = c2.new_page()
    p2.goto(url.split("#")[0] + ("&" if False else "") + xh)
    p2.wait_for_timeout(1700)
    check(p2.inner_text("#btTitle") == xt, tag + "：自訂配置的連結在另一個瀏覽器得到相同結果")
    c2.close()

    # 一頁式報告
    pg.evaluate("(() => { window.__printed = 0; window.print = () => { window.__printed++; }; })()")
    pg.click("#bt_report")
    pg.wait_for_timeout(500)
    rp = pg.evaluate("document.getElementById('btReport').innerText")
    check(pg.evaluate("window.__printed") == 1 and "回測報告" in rp and "區間內的績效比較" in rp and "自訂配置" in rp and "不構成投資建議" in rp, tag + "：一頁式報告")
    pg.evaluate("BTM.buildReport(); document.body.classList.add('print-report')")
    if not mobile:
        import re
        pages = len(re.findall(rb"/Type\s*/Page[^s]", pg.pdf(format="A4", print_background=True)))
        check(pages == 1, tag + "：報告只有 %d 頁" % pages)
    pg.evaluate("document.body.classList.remove('print-report')")
    tab("home")
    pg.click('%s button[data-s="X"]' % scheme)
    pg.wait_for_timeout(300)
    pg.click("#cwDel")
    pg.wait_for_timeout(400)
    check(pg.evaluate("cur === 'B' && CUSTOM === null") and pg.evaluate("document.querySelectorAll('#bars .barrow').length") == 3, tag + "：移除自訂配置")
    tab("bt")

    # 逐步導覽
    pg.evaluate("document.querySelector('#btnGuide, [data-act=guide], #mGuide')?.click()")
    pg.wait_for_timeout(300)
    if not pg.evaluate("!!document.getElementById('btnTour').offsetParent"):
        pg.evaluate("[...document.querySelectorAll('button')].find(b => /指引/.test(b.textContent))?.click()")
        pg.wait_for_timeout(300)
    pg.click("#btnTour")
    pg.wait_for_timeout(500)
    steps, bad = 0, 0
    while steps < 30:
        steps += 1
        ok = pg.evaluate("(()=>{const p=document.getElementById('tourPop').getBoundingClientRect(),h=document.getElementById('tourHi').getBoundingClientRect();return p.top>=0&&p.bottom<=innerHeight+1&&p.left>=0&&p.right<=innerWidth+1&&h.width>10})()")
        bad += 0 if ok else 1
        last = pg.inner_text("#tourNext") == "完成"
        pg.click("#tourNext")
        pg.wait_for_timeout(450)
        if last:
            break
    check(steps >= 10 and bad == 0, tag + "：逐步導覽 %d 步都在畫面內" % steps)
    check(not errs and overflow() <= 0, tag + "：沒有程式錯誤" + ("" if not errs else "（%s）" % errs[:2]))
    ctx.close()


def main():
    srv, base = serve()
    with sync_playwright() as p:
        b = p.chromium.launch()
        run(b, base, 1280, False)
        for w in (320, 360, 390):
            run(b, base, w, True)
        b.close()
    srv.shutdown()
    if FAILS:
        sys.exit("\n%d 項失敗：\n- %s" % (len(FAILS), "\n- ".join(FAILS)))
    print("\n全部通過")


if __name__ == "__main__":
    main()
