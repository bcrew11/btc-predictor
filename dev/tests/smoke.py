import os as _os
# The app under test: index.html at the repo root (override with BTC_APP=file:///path/to/index.html)
APP = _os.environ.get("BTC_APP", "file://" + _os.path.abspath(_os.path.join(_os.path.dirname(__file__), "..", "..", "index.html")))
for _d in ("/tmp/shots", "/tmp/sweep"): _os.makedirs(_d, exist_ok=True)
import asyncio
from playwright.async_api import async_playwright
async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch(); pg = await b.new_page(viewport={"width": 1500, "height": 1100})
        errs = []; pg.on("pageerror", lambda e: errs.append(str(e)))
        await pg.route("**/*", lambda r: r.abort() if r.request.url.startswith("http") else r.continue_())
        await pg.goto(APP + "#Live"); await pg.wait_for_timeout(3000)
        await pg.screenshot(path="/tmp/shots/smoke_live.png")
        await pg.click("nav >> text=Settings"); await pg.wait_for_timeout(800)
        await pg.fill("#c-price", "51866.28"); await pg.click("#c-find"); await pg.wait_for_timeout(500)
        print("calib:", (await pg.inner_text("#c-out"))[:200])
        await pg.screenshot(path="/tmp/shots/smoke_settings.png", full_page=True)
        print("errors:", errs); await b.close()
asyncio.run(main())
