import os as _os
# The app under test: index.html at the repo root (override with BTC_APP=file:///path/to/index.html)
APP = _os.environ.get("BTC_APP", "file://" + _os.path.abspath(_os.path.join(_os.path.dirname(__file__), "..", "..", "index.html")))
for _d in ("/tmp/shots", "/tmp/sweep"): _os.makedirs(_d, exist_ok=True)
import asyncio
from playwright.async_api import async_playwright
INIT = """
window.__over = '1.62x'; window.__under = '2.25x'; window.__conf = 0; window.__delay = 2500; window.__hang = false; window.__calls = 0;
navigator.mediaDevices.getDisplayMedia = async () => { const cv = document.createElement('canvas'); cv.width = 800; cv.height = 300; const g = cv.getContext('2d');
  (function loop() { g.fillStyle = '#16a34a'; g.fillRect(0, 0, 400, 300); g.fillStyle = '#dc2626'; g.fillRect(400, 0, 400, 300); g.fillStyle = '#fff'; g.font = 'bold 60px sans-serif';
    g.fillText(window.__over, 60, 170); g.fillText(window.__under, 460, 170); requestAnimationFrame(loop); })();
  return cv.captureStream(30); };
"""
# slow fake engine: each call takes __delay ms; with __hang the next call never returns
TESS = """let wn = 0; window.__made = 0; window.Tesseract = {createWorker: async () => { const id = wn++; window.__made++; return {terminate: () => {}, setParameters: async () => {}, recognize: (c) => { window.__calls++;
  if (window.__hang) { window.__hang = false; return new Promise(() => {}); }
  return new Promise(res => setTimeout(() => res({data: {text: id % 3 === 0 ? '' : (id % 3 === 2 ? window.__under : window.__over), confidence: 0}}), window.__delay)); } }; }};"""
async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch(); pg = await b.new_page(viewport={"width": 1500, "height": 1100}); errs = []
        pg.on("pageerror", lambda e: errs.append(str(e)))
        await pg.add_init_script(INIT)
        await pg.route("https://cdn.jsdelivr.net/**", lambda r: r.fulfill(status=200, content_type="text/javascript", body=TESS))
        await pg.route("**/*", lambda r: r.abort() if r.request.url.startswith("http") and "jsdelivr" not in r.request.url else r.fallback())
        await pg.goto(APP + "#Underdog"); await pg.wait_for_timeout(1000)
        await pg.click("#ocr-start"); await pg.wait_for_timeout(800)
        await pg.evaluate("""(() => { const O = __btc.OCR; O.rects = {line: null, cd: null, price: null, over: {x: 0.05, y: 0.3, w: 0.4, h: 0.4}, under: {x: 0.55, y: 0.3, w: 0.4, h: 0.4}};
          const rd = O.read.bind(O); O.read = (fr, r, w) => { window.__nextSide = r === O.rects.under ? 'under' : 'over'; return rd(fr, r, w); }; })()""")
        await pg.click("nav >> text=Live"); await pg.wait_for_timeout(12000)
        txt = await pg.inner_text("#odds"); st = await pg.evaluate("({cyc: __btc.OCR.cycleMs, sp: __btc.OCR.speed, calls: window.__calls})")
        print("slow device:", st); print("widget:", txt.replace("\n", " | ")[:420])
        assert "1.62x" in txt and "2.25x" in txt and "stale" not in txt.split("over box")[0]
        assert st["sp"]["over"]["hit"] > 0, "unchanged box should skip recognition"
        # odds change -> picked up despite slowness (pixels differ, so a real read runs)
        await pg.evaluate("window.__over = '1.75x'"); await pg.wait_for_timeout(9000)
        txt = await pg.inner_text("#odds"); print("after change:", txt.split("\n")[2:5]); assert "1.75x" in txt
        # a hung recognition -> restart, then odds keep flowing
        await pg.evaluate("window.__delay = 300; window.__over = '1.80x'; window.__hang = true"); await pg.wait_for_timeout(16000)
        st = await pg.evaluate("({restarts: __btc.OCR.restarts, made: window.__made, over: __btc.OCR.odds.over && __btc.OCR.odds.over.raw, log: __btc.OCR.log.slice(0, 2).map(l => l.msg)})")
        print("after hang:", st); assert st["restarts"] >= 1 and st["made"] >= 6 and st["over"] == "1.80x"
        txt = await pg.inner_text("#odds"); print("widget:", txt.split("\n")[-3:])
        print("errors:", errs); assert not errs; await b.close()
asyncio.run(main())
