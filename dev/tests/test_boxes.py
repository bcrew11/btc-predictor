"""Screen-reading boxes survive a page reload; the thinking box also shows on the Underdog tab (fixture screen + mocked OCR)."""
import os as _os
APP = _os.environ.get("BTC_APP", "file://" + _os.path.abspath(_os.path.join(_os.path.dirname(__file__), "..", "..", "index.html")))
import asyncio
from playwright.async_api import async_playwright
INIT = """navigator.mediaDevices.getDisplayMedia = async () => { const cv = document.createElement('canvas'); cv.width = 800; cv.height = 300; const g = cv.getContext('2d');
  (function loop() { g.fillStyle = '#fff'; g.fillRect(0, 0, 800, 300); g.fillStyle = '#000'; g.font = 'bold 60px sans-serif'; g.fillText('FIXTURE', 60, 170); requestAnimationFrame(loop); })();
  return cv.captureStream(30); };"""
TESS = "window.Tesseract = {createWorker: async () => ({setParameters: async () => {}, recognize: async () => ({data: {text: '', confidence: 0}})})};"
async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch(); ctx = await b.new_context(viewport={"width": 1500, "height": 1100}); pg = await ctx.new_page(); errs = []
        pg.on("pageerror", lambda e: errs.append(str(e)))
        await pg.add_init_script(INIT)
        await pg.route("https://cdn.jsdelivr.net/**", lambda r: r.fulfill(status=200, content_type="text/javascript", body=TESS))
        await pg.route("**/*", lambda r: r.abort() if r.request.url.startswith("http") and "jsdelivr" not in r.request.url else r.fallback())
        await pg.goto(APP + "#Underdog"); await pg.wait_for_timeout(1500)
        th = await pg.inner_text("#ud-think"); print("underdog tab thinking box:", th.replace("\n", " | ")[:200]); assert "What BCBOT is thinking" in th.title() or "WHAT BCBOT IS THINKING" in th
        await pg.click("#ocr-start"); await pg.wait_for_timeout(1000)
        bb = await pg.locator("#ocr-ovl").bounding_box(); print("overlay:", bb)
        for mode, (x0, x1) in {"over": (0.05, 0.4), "under": (0.55, 0.9), "line": (0.3, 0.7)}.items():
            await pg.click(f'button[data-m="{mode}"]')
            await pg.mouse.move(bb["x"] + bb["width"] * x0, bb["y"] + bb["height"] * 0.3); await pg.mouse.down()
            await pg.mouse.move(bb["x"] + bb["width"] * x1, bb["y"] + bb["height"] * 0.7, steps=5); await pg.mouse.up(); await pg.wait_for_timeout(300)
        await pg.select_option("#ocr-fmt", "multiplier"); await pg.wait_for_timeout(300)
        before = await pg.evaluate("JSON.stringify(__btc.OCR.rects)"); print("drawn:", before)
        await pg.reload(); await pg.wait_for_timeout(2000)
        after = await pg.evaluate("JSON.stringify(__btc.OCR.rects)"); fmt = await pg.evaluate("__btc.OCR.fmt"); print("after reload:", after, "| odds format:", fmt)
        assert after == before and '"over":{' in after and '"under":{' in after and '"line":{' in after
        assert fmt == "multiplier", fmt
        await pg.click("nav >> text=Paper"); await pg.wait_for_timeout(1500)
        pt = await pg.inner_text("#pt-think"); print("paper tab thinking box:", pt.replace("\n", " | ")[:160]); assert "WHAT BCBOT IS THINKING" in pt.upper() and "Waiting" in pt
        await pg.wait_for_timeout(1200); pt2 = await pg.inner_text("#pt-think"); assert "WHAT BCBOT IS THINKING" in pt2.upper()  # still filled after the Paper tab refreshes
        print("errors:", errs); assert not errs; await b.close(); print("PASS")
asyncio.run(main())
