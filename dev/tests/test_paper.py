import os as _os
# The app under test: index.html at the repo root (override with BTC_APP=file:///path/to/index.html)
APP = _os.environ.get("BTC_APP", "file://" + _os.path.abspath(_os.path.join(_os.path.dirname(__file__), "..", "..", "index.html")))
for _d in ("/tmp/shots", "/tmp/sweep"): _os.makedirs(_d, exist_ok=True)
import asyncio, time
from playwright.async_api import async_playwright
INIT = """
window.__over = '2.50x'; window.__under = '1.60x'; window.__conf = 0;
navigator.mediaDevices.getDisplayMedia = async () => { const cv = document.createElement('canvas'); cv.width = 800; cv.height = 300; const g = cv.getContext('2d');
  (function loop() { g.fillStyle = '#16a34a'; g.fillRect(0, 0, 400, 300); g.fillStyle = '#dc2626'; g.fillRect(400, 0, 400, 300); g.fillStyle = '#fff'; g.font = 'bold 60px sans-serif'; g.fillText(window.__over, 60, 170); g.fillText(window.__under, 460, 170); requestAnimationFrame(loop); })();
  return cv.captureStream(30); };
"""
TESS = """let wn = 0; window.Tesseract = {createWorker: async () => { const id = wn++; return {setParameters: async () => {}, recognize: async (c) =>
  ({data: {text: id === 0 ? '' : (window.__nextSide === 'under' ? window.__under : window.__over), confidence: window.__conf}}) }; }};"""
async def main():
    s = time.time() % 300
    if s > 200: print(f"waiting {300 - s + 3:.0f} s for a fresh round"); await asyncio.sleep(300 - s + 3)
    async with async_playwright() as p:
        b = await p.chromium.launch(); ctx = await b.new_context(viewport={"width": 1500, "height": 1100}, accept_downloads=True); pg = await ctx.new_page(); errs = []
        pg.on("pageerror", lambda e: errs.append(str(e)))
        await pg.add_init_script(INIT)
        await pg.route("https://cdn.jsdelivr.net/**", lambda r: r.fulfill(status=200, content_type="text/javascript", body=TESS))
        await pg.route("**/*", lambda r: r.abort() if r.request.url.startswith("http") and "jsdelivr" not in r.request.url else r.fallback())
        await pg.goto(APP + "#Paper"); await pg.wait_for_timeout(1200)
        u = await pg.evaluate("""[['1.62x','multiplier'],['8','multiplier'],['','multiplier'],['$1.62x','multiplier'],['1.62x8','multiplier'],['-115','american'],['+120','american'],['52¢','cents'],['1.85','decimal'],['%','percent']].map(([t,k]) => __btc.oddsClean(t, k))""")
        print("strict reads:", u); assert u == [True, False, False, False, False, True, True, True, True, False]
        await pg.click("#pt-toggle"); assert await pg.evaluate("__btc.PT.on")
        await pg.click("nav >> text=Underdog"); await pg.wait_for_timeout(500); await pg.click("#ocr-start"); await pg.wait_for_timeout(800)
        await pg.evaluate("""(() => { const O = __btc.OCR; O.rects = {line: null, cd: null, price: null, over: {x: 0.05, y: 0.3, w: 0.4, h: 0.4}, under: {x: 0.55, y: 0.3, w: 0.4, h: 0.4}};
          const rd = O.read.bind(O); O.read = (fr, r, w) => { window.__nextSide = r === O.rects.under ? 'under' : 'over'; return rd(fr, r, w); }; })()""")
        # typed line; live price $25 above it -> model leans Over; Over pays 2.50x -> value on Over
        await pg.evaluate("""(async () => { const t = Date.now() / 1000, rt = Math.floor(t / 300) * 300; const r = __btc.Lines.get(rt) || {t: rt, end: rt + 300};
          Object.assign(r, {obs: '52000.00', obsSrc: 'MANUAL', obsAt: t}); await __btc.saveLine(r); setInterval(() => { __btc.OCR.livePx = {v: 52025.00, at: Date.now() / 1000}; }, 300); })()""")
        await pg.click("nav >> text=Live"); await pg.wait_for_timeout(8000)
        P = await pg.evaluate("(() => { const P = __btc.M.projNow; return {pc: P.pc, gate: P.gate, act: P.act && P.act.why, trades: __btc.PT.trades.length, bal: __btc.PT.bal}; })()")
        print("live:", P); assert P["trades"] >= 1 and P["bal"] < 1000 and "placed Over" in (await pg.evaluate("__btc.PT.trades[0].side === 'over' ? 'placed Over' : ''"))
        card = await pg.inner_text("#proj"); print("card:", card[card.find("PAPER") if "PAPER" in card else card.find("Paper"):][:160].replace("\n", " | "))
        # lock icon: over box reads blank / stray glyph -> paused, no new trades
        n0 = await pg.evaluate("__btc.PT.trades.length")
        await pg.evaluate("window.__over = '8'"); await pg.wait_for_timeout(7000)
        L = await pg.evaluate("({gate: __btc.M.projNow.gate, n: __btc.PT.trades.length, diag: __btc.OCR.oddsDiag.over.why, pk: __btc.M.projNow.pk, odds: __btc.OCR.odds.over})")
        print("locked:", L); assert L["gate"]["locked"] and L["n"] == n0 and L["pk"] is None and L["odds"] is None
        oc = await pg.inner_text("#odds"); assert "trading paused" in oc, oc
        rows = oc.split("\n"); print("locked widget:", [r for r in rows if r.startswith(("Over", "Under", "LIVE ODDS"))])
        assert any(r.startswith("Over") and "Locked" in r for r in rows) and "🔒 LOCKED" in oc and not any(r.startswith("Under") and "Locked" in r for r in rows)
        await pg.locator("#odds").screenshot(path="/tmp/sweep/odds_locked.png")
        await pg.evaluate("window.__over = ''"); await pg.wait_for_timeout(2000); print("blank:", await pg.evaluate("__btc.OCR.oddsDiag.over.why"))
        await pg.evaluate("window.__over = '2.50x'"); await pg.wait_for_timeout(3000)
        print("after clean reads, locked?", await pg.evaluate("__btc.oddsLocked(Date.now()/1000)")); assert not await pg.evaluate("__btc.oddsLocked(Date.now()/1000)")
        await pg.wait_for_timeout(3500); oc = await pg.inner_text("#odds"); assert "Locked" not in oc and "🔒 LOCKED" not in oc, oc[:200]
        # settlement + counterfactual memory on synthetic past rounds (Over wins in all)
        res = await pg.evaluate("""(async () => { const PT = __btc.PT, base = Math.floor(Date.now() / 1000 / 300) * 300 - 6000, bal0 = PT.bal;
          for (let i = 0; i < 8; i++) { const rt = base + i * 300, rows = []; for (let s = 10; s < 290; s += 5) rows.push([s, 0.6, 0.4, 0.5, 52010, 2.5, 1.6, 1]);
            __btc.Lines.set(rt, {t: rt, end: rt + 300, obs: '52000.00', obsSrc: 'OCR', evEst: '52010.00', proj: rows});
            PT.trades.push({id: 'x' + i, rt, sec: 60, at: rt + 60, side: 'over', dec: 2.5, raw: '2.50x', p: 0.5, ev: 0.25, stake: 10, k: '3|1', line: '52000.00', status: 'open', T: 240}); PT.bal -= 10;
            await __btc.projScore(rt); await PT.settle(rt); }
          const j = PT.judge('4|0'), c = PT.cells['4|0'] || PT.cells['3|0']; return {bal0, bal: PT.bal, won: PT.trades.filter(q => q.status === 'won').length, cells: Object.keys(PT.cells).length, j, c, eq: PT.equity()}; })()""")
        print("settle/learn:", res); assert res["won"] == 8 and res["bal"] > res["bal0"] and res["cells"] >= 1
        await pg.click("nav >> text=Paper"); await pg.wait_for_timeout(1500)
        txt = await pg.inner_text("#p-Paper"); print("paper tab:", txt[:500].replace("\n", " | ")); assert "STRATEGY MEMORY" in txt.upper() and "trade ×" in txt or "skip" in txt or "exploring" in txt
        async with pg.expect_download() as d: await pg.click("#pt-csv")
        print("csv:", (await d.value).suggested_filename)
        cells_before = await pg.evaluate("Object.keys(__btc.PT.cells).length"); await pg.fill("#pt-start", "500"); await pg.click("#pt-reset"); await pg.wait_for_timeout(300)
        # paper trading is still on, so the new run may already have placed a trade by now: the balance must be 500 minus its stakes
        r2 = await pg.evaluate("({bal: __btc.PT.bal, n: __btc.PT.cur().length, staked: __btc.PT.cur().reduce((a, q) => a + q.stake, 0), early: __btc.PT.cur().filter(q => q.at < __btc.PT.runAt).length, all: __btc.PT.trades.length, runs: __btc.PT.runs.length, cells: Object.keys(__btc.PT.cells).length})"); print("reset:", r2); assert abs(r2["bal"] + r2["staked"] - 500) < 0.005 and r2["early"] == 0 and r2["n"] <= 1 and r2["all"] > 0 and r2["runs"] == 1 and r2["cells"] == cells_before
        await pg.screenshot(path="/tmp/sweep/paper.png", full_page=True)
        await pg.reload(); await pg.wait_for_timeout(2000)
        r3 = await pg.evaluate("({on: __btc.PT.on, bal: __btc.PT.bal + __btc.PT.cur().reduce((a, q) => a + q.stake, 0), cells: Object.keys(__btc.PT.cells).length, w: __btc.BL.w})"); print("after reload:", r3); assert r3["on"] and r3["bal"] == 500 and r3["cells"] == cells_before
        print("errors:", errs); assert not errs; await b.close()
asyncio.run(main())
