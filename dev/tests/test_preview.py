import os as _os
# The app under test: index.html at the repo root (override with BTC_APP=file:///path/to/index.html)
APP = _os.environ.get("BTC_APP", "file://" + _os.path.abspath(_os.path.join(_os.path.dirname(__file__), "..", "..", "index.html")))
for _d in ("/tmp/shots", "/tmp/sweep"): _os.makedirs(_d, exist_ok=True)
import asyncio
from playwright.async_api import async_playwright
INIT = """
window.__ocrText = '$90,004.00';
navigator.mediaDevices.getDisplayMedia = async (c) => { window.__req = c; const cv = document.createElement('canvas'); cv.width = 1200; cv.height = 700; const g = cv.getContext('2d'); let k = 0;
  (function loop() { g.fillStyle = '#fff'; g.fillRect(0, 0, 1200, 700); g.fillStyle = '#000'; g.font = '60px sans-serif'; g.fillText('Over/Under $90,004.00  frame ' + (k++), 40, 200); requestAnimationFrame(loop); })();
  return cv.captureStream(30); };
"""
TESS = "window.Tesseract = {createWorker: async () => ({setParameters: async () => {}, recognize: async (c) => { window.__ocrCalls = (window.__ocrCalls || 0) + 1; return {data: {text: window.__ocrText, confidence: 90}}; }})};"
async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch(); pg = await b.new_page(viewport={"width": 1500, "height": 1200}); errs = []
        pg.on("pageerror", lambda e: errs.append(str(e)))
        await pg.add_init_script(INIT)
        await pg.route("https://cdn.jsdelivr.net/**", lambda r: r.fulfill(status=200, content_type="text/javascript", body=TESS))
        await pg.route("**/*", lambda r: r.abort() if r.request.url.startswith("http") and "jsdelivr" not in r.request.url else r.fallback())
        await pg.goto(APP + "#Underdog"); await pg.wait_for_timeout(1500)
        await pg.click("#ocr-start"); await pg.wait_for_timeout(1500)
        st = await pg.evaluate("(() => { const v = document.getElementById('ocr-vid'); return {req: window.__req, ready: v.readyState, w: v.videoWidth, playing: !v.paused, shown: getComputedStyle(v).display}; })()")
        print("video preview:", st); assert st["ready"] >= 2 and st["playing"] and st["shown"] != "none"
        # measure preview smoothness: count distinct frames the <video> presents in 1 s
        fps = await pg.evaluate("new Promise(r => { const v = document.getElementById('ocr-vid'); let n = 0; const t0 = performance.now(); const f = () => { n++; if (performance.now() - t0 < 1000) v.requestVideoFrameCallback(f); else r(n); }; v.requestVideoFrameCallback(f); })")
        print("preview frames presented per second:", fps); assert fps >= 15
        # draw a box with the mouse
        await pg.click("button[data-m='line']")
        box = await pg.locator("#ocr-ovl").bounding_box()
        await pg.mouse.move(box["x"] + 30, box["y"] + 40); await pg.mouse.down(); await pg.mouse.move(box["x"] + 500, box["y"] + 120, steps=8); await pg.mouse.up()
        await pg.wait_for_timeout(300)
        print("line box:", await pg.evaluate("__btc.OCR.rects.line"))
        await pg.wait_for_timeout(4000)
        print("recognition calls in 4 s:", await pg.evaluate("window.__ocrCalls"), "| line read:", await pg.evaluate("__btc.OCR.lastText"))
        await pg.screenshot(path="/tmp/shots/preview.png", clip={"x": 740, "y": 100, "width": 760, "height": 700})
        print("errors:", errs); await b.close()
asyncio.run(main())
