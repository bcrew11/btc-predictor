import os as _os
# The app under test: index.html at the repo root (override with BTC_APP=file:///path/to/index.html)
APP = _os.environ.get("BTC_APP", "file://" + _os.path.abspath(_os.path.join(_os.path.dirname(__file__), "..", "..", "index.html")))
for _d in ("/tmp/shots", "/tmp/sweep"): _os.makedirs(_d, exist_ok=True)
import asyncio
from playwright.async_api import async_playwright
INIT = """
window.__over = '10.4x'; window.__under = '1.08x'; window.__conf = 0;
navigator.mediaDevices.getDisplayMedia = async () => { const cv = document.createElement('canvas'); cv.width = 800; cv.height = 300; const g = cv.getContext('2d');
  (function loop() { g.fillStyle = '#16a34a'; g.fillRect(0, 0, 400, 300); g.fillStyle = '#dc2626'; g.fillRect(400, 0, 400, 300); g.fillStyle = '#fff'; g.font = 'bold 60px sans-serif'; g.fillText(window.__over, 60, 170); g.fillText(window.__under, 460, 170); requestAnimationFrame(loop); })();
  return cv.captureStream(30); };
"""
TESS = """let wn = 0; window.Tesseract = {createWorker: async () => { const id = wn++; return {setParameters: async () => {}, recognize: async (c) =>
  ({data: {text: id === 0 ? '' : (window.__nextSide === 'under' ? window.__under : window.__over), confidence: window.__conf}}) }; }};"""
async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch(); pg = await b.new_page(viewport={"width": 1500, "height": 1100}); errs = []
        pg.on("pageerror", lambda e: errs.append(str(e)))
        await pg.add_init_script(INIT)
        await pg.route("https://cdn.jsdelivr.net/**", lambda r: r.fulfill(status=200, content_type="text/javascript", body=TESS))
        await pg.route("**/*", lambda r: r.abort() if r.request.url.startswith("http") and "jsdelivr" not in r.request.url else r.fallback())
        await pg.goto(APP + "#Underdog"); await pg.wait_for_timeout(1200)
        await pg.click("#ocr-start"); await pg.wait_for_timeout(800)
        await pg.evaluate("""(() => { const O = __btc.OCR; O.rects = {line: null, cd: null, price: null, over: {x: 0.05, y: 0.3, w: 0.4, h: 0.4}, under: {x: 0.55, y: 0.3, w: 0.4, h: 0.4}};
          const rd = O.read.bind(O); O.read = (fr, r, w) => { window.__nextSide = r === O.rects.under ? 'under' : 'over'; return rd(fr, r, w); }; })()""")
        # this round's line (typed) and a live price $40 below it, kept fresh
        await pg.evaluate("""(async () => { const t = Date.now() / 1000, rt = Math.floor(t / 300) * 300; const r = __btc.Lines.get(rt) || {t: rt, end: rt + 300};
          Object.assign(r, {obs: '52462.27', obsSrc: 'MANUAL', obsAt: t}); await __btc.saveLine(r);
          setInterval(() => { __btc.OCR.livePx = {v: 52422.27, at: Date.now() / 1000}; }, 300); })()""")
        await pg.click("nav >> text=Live"); await pg.wait_for_timeout(2500)
        odds = await pg.inner_text("#odds"); print("odds widget (conf 0):", odds.replace("\n", " | ")[:220]); assert "10.4x" in odds and "1.08x" in odds
        await pg.wait_for_timeout(6000)
        pr = await pg.inner_text("#proj"); print("projection card:", pr.replace("\n", " | ")[:400])
        P = await pg.evaluate("(() => { const P = __btc.M.projNow; return [P.pm, P.pk, P.pc, P.both]; })()"); print("model / market / combined:", P)
        assert P[3] and abs(P[1] - (1/10.4)/((1/10.4)+(1/1.08))) < 1e-6 and "UNDER" in pr
        n = await pg.evaluate("(() => { const t = Date.now() / 1000; return __btc.Lines.get(Math.floor(t / 300) * 300).proj.length; })()"); print("projections recorded (~11 s):", n); assert 2 <= n <= 3
        # misread pair: 10.4x + 10.8x doesn't add up -> model only
        await pg.evaluate("window.__under = '10.8x'"); await pg.wait_for_timeout(6500)
        P2 = await pg.evaluate("[__btc.M.projNow.pk, __btc.M.projNow.why]"); print("bad pair ->", P2); assert P2[0] is None and "add up" in P2[1]
        # scoring + learning on a settled synthetic round: market right (Under), model fooled
        res = await pg.evaluate("""(async () => { const rt = Math.floor(Date.now() / 1000 / 300) * 300 - 3000, W0 = [...__btc.BL.w];
          const rows = []; for (let s = 5; s < 300; s += 5) rows.push([s, 0.6, 0.15, __btc.BL.pred(0.6, 0.15), 52400]);
          __btc.Lines.set(rt, {t: rt, end: rt + 300, obs: '52462.27', obsSrc: 'OCR', evEst: '52450.00', proj: rows}); await __btc.projScore(rt);
          return {W0, W1: __btc.BL.w, rounds: __btc.BL.rounds, y: __btc.Lines.get(rt).projY, done: __btc.Lines.get(rt).projDone}; })()""")
        print("learn:", res); assert res["y"] == 0 and res["W1"][1] > res["W0"][1] and res["W1"][0] < res["W0"][0] and res["rounds"] == 1
        await pg.click("nav >> text=Underdog"); await pg.wait_for_timeout(800)
        ud = await pg.inner_text("#ud-ou"); print("underdog tab:", ud[ud.find("5-second"):][:300].replace("\n", " | ")); assert "combined" in ud.lower()
        await pg.click("nav >> text=Live"); await pg.wait_for_timeout(500); await pg.screenshot(path="proj.png", clip={"x": 1000, "y": 60, "width": 500, "height": 700})
        print("errors:", errs); assert not [e for e in errs if "Kalshi" not in e]; await b.close()
asyncio.run(main())
