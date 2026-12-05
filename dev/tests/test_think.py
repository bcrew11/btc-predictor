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
        await pg.goto(APP + "#Live"); await pg.wait_for_timeout(1500)
        th0 = await pg.inner_text("#think"); print("think (no line):", th0.replace("\n", " | ")[:300]); assert "Waiting" in th0 and "line" in th0
        await pg.click("nav >> text=Underdog"); await pg.wait_for_timeout(1200)
        await pg.click("#ocr-start"); await pg.wait_for_timeout(800)
        await pg.evaluate("""(() => { const O = __btc.OCR; O.rects = {line: null, cd: null, price: null, over: {x: 0.05, y: 0.3, w: 0.4, h: 0.4}, under: {x: 0.55, y: 0.3, w: 0.4, h: 0.4}};
          const rd = O.read.bind(O); O.read = (fr, r, w) => { window.__nextSide = r === O.rects.under ? 'under' : 'over'; return rd(fr, r, w); }; })()""")
        # this round's line (typed) and a live price $40 below it, kept fresh
        await pg.evaluate("""(async () => { const t = Date.now() / 1000, rt = Math.floor(t / 300) * 300; const r = __btc.Lines.get(rt) || {t: rt, end: rt + 300};
          Object.assign(r, {obs: '52462.27', obsSrc: 'MANUAL', obsAt: t}); await __btc.saveLine(r);
          setInterval(() => { __btc.OCR.livePx = {v: 52422.27, at: Date.now() / 1000}; }, 300); })()""")
        await pg.evaluate("__btc.PT.on = true")
        await pg.click("nav >> text=Live"); await pg.wait_for_timeout(8500)
        th = await pg.inner_text("#think"); print("think:", th.replace("\n", " | ")[:1500])
        P = await pg.evaluate("(() => { const P = __btc.M.projNow; return {pc: P.pcc ?? P.pc, pm: P.pm, pk: P.pk, act: P.act && P.act.why}; })()"); print(P)
        assert "UNDER" in th and "below the line" in th and "typed in by you" in th and "not verified" not in th
        assert "worth more than it costs" in th and "Underdog's odds imply" in th and "My price model says" in th and "Calibration" in th and "Decision:" in th
        assert str(round((1 - P["pc"]) * 100)) + "%" in th and str(round(P["pm"] * 100)) + "% Over" in th
        assert P["act"] and P["act"][:20] in th.replace("\n", " ")
        # an estimated line is labeled as not verified
        await pg.evaluate("""(async () => { const t = Date.now() / 1000, rt = Math.floor(t / 300) * 300; const r = __btc.Lines.get(rt); delete r.obs; delete r.obsSrc; r.est = '52462.27'; await __btc.saveLine(r); })()""")
        await pg.wait_for_timeout(6000); th2 = await pg.inner_text("#think"); print("think (estimated line):", th2.replace("\n", " | ")[:400]); assert "not verified" in th2 and "Paper trade placed" not in th2
        await pg.screenshot(path="/tmp/shots/think.png", clip={"x": 1000, "y": 60, "width": 500, "height": 1000})
        print("errors:", errs); assert not [e for e in errs if "Kalshi" not in e]; await b.close()
asyncio.run(main())
