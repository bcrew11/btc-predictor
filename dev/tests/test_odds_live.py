import os as _os
# The app under test: index.html at the repo root (override with BTC_APP=file:///path/to/index.html)
APP = _os.environ.get("BTC_APP", "file://" + _os.path.abspath(_os.path.join(_os.path.dirname(__file__), "..", "..", "index.html")))
for _d in ("/tmp/shots", "/tmp/sweep"): _os.makedirs(_d, exist_ok=True)
import asyncio
from playwright.async_api import async_playwright
INIT = """
window.__over = '1.85x'; window.__under = '−115'; window.__conf = 45;
navigator.mediaDevices.getDisplayMedia = async () => { const cv = document.createElement('canvas'); cv.width = 800; cv.height = 300; const g = cv.getContext('2d');
  (function loop() { g.fillStyle = '#fff'; g.fillRect(0, 0, 800, 300); g.fillStyle = '#16a34a'; g.fillRect(0, 0, 400, 300); g.fillStyle = '#dc2626'; g.fillRect(400, 0, 400, 300);
    g.fillStyle = '#fff'; g.font = 'bold 60px sans-serif'; g.fillText(window.__over, 60, 170); g.fillText(window.__under, 460, 170); requestAnimationFrame(loop); })();
  return cv.captureStream(30); };
"""
# fake engine: worker 0 = line, worker 1 = price/odds. It reports the binarised crop's white share, and returns the text for the box it was given.
TESS = """let wn = 0; window.__bin = []; window.Tesseract = {createWorker: async () => { const id = wn++; return {setParameters: async () => {}, recognize: async (c) => {
  const d = c.getContext('2d').getImageData(0, 0, c.width, c.height).data; let w = 0; for (let i = 0; i < d.length; i += 4) if (d[i] > 128) w++; window.__bin.push(w / (d.length / 4));
  const ar = c.width / c.height; return {data: {text: id === 0 ? '' : (window.__nextSide === 'under' ? window.__under : window.__over), confidence: window.__conf}}; }}; }};"""
async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch(); pg = await b.new_page(viewport={"width": 1500, "height": 1100}); errs = []
        pg.on("pageerror", lambda e: errs.append(str(e)))
        await pg.add_init_script(INIT)
        await pg.route("https://cdn.jsdelivr.net/**", lambda r: r.fulfill(status=200, content_type="text/javascript", body=TESS))
        await pg.route("**/*", lambda r: r.abort() if r.request.url.startswith("http") and "jsdelivr" not in r.request.url else r.fallback())
        await pg.goto(APP + "#Underdog"); await pg.wait_for_timeout(1200)
        units = await pg.evaluate("['−115', '1,85×', '+120', '52c'].map(s => { const q = __btc.parseOdds(s, 'auto'); return q && [s, q.kind, +q.dec.toFixed(4)]; })")
        print("normalised parsing:", units); assert [u[2] for u in units] == [1.8696, 1.85, 2.2, 1.9231]
        await pg.click("#ocr-start"); await pg.wait_for_timeout(1000)
        # boxes: left half = Over button, right half = Under button; tell the fake which side is being read
        await pg.evaluate("""(() => { const O = __btc.OCR; O.rects = {line: null, cd: null, price: null, over: {x: 0.05, y: 0.3, w: 0.4, h: 0.4}, under: {x: 0.55, y: 0.3, w: 0.4, h: 0.4}};
          const rd = O.read.bind(O); O.read = (fr, r, w) => { window.__nextSide = r === O.rects.under ? 'under' : 'over'; return rd(fr, r, w); }; })()""")
        await pg.click("nav >> text=Live"); await pg.wait_for_timeout(900)
        first = await pg.inner_text("#odds"); print("after 1 read (conf 45):", first.replace("\n", " | ")[:260])
        await pg.wait_for_timeout(2000)
        txt = await pg.inner_text("#odds"); print("after repeats:", txt.replace("\n", " | ")[:300])
        assert "1.85x" in txt and "-115" in txt, txt
        print("binarised white share (should be > 0.5, white background):", [round(x, 2) for x in (await pg.evaluate("window.__bin"))[-4:]])
        await pg.evaluate("window.__over = '2.10x'; window.__conf = 85"); await pg.wait_for_timeout(1800)
        txt2 = await pg.inner_text("#odds"); print("after odds change:", txt2.replace("\n", " | ")[:200]); assert "2.10x" in txt2
        print("errors:", errs); await b.close()
asyncio.run(main())
