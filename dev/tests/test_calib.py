import os as _os
# Calibration: projections scored against outcomes, binned; an overconfident bot (says ~75% Over, Over happens ~50%) is pulled back,
# but only in proportion to the evidence; history already in the browser is used on load; the Paper tab shows the table.
# Rounds and outcomes are test fixtures created in the page.
APP = _os.environ.get("BTC_APP", "file://" + _os.path.abspath(_os.path.join(_os.path.dirname(__file__), "..", "..", "index.html")))
import asyncio
from playwright.async_api import async_playwright
MK = """(async ([n, off]) => { const base = Math.floor(Date.now() / 1000 / 300) * 300 - 300 * (200 - off);
  for (let i = 0; i < n; i++) { const rt = base + i * 300, rows = []; for (let s = 10; s < 290; s += 5) rows.push([s, 0.75, 0.5, 0.75, 52010, 1.9, 1.9, 1]);
    const r = {t: rt, end: rt + 300, obs: '52000.00', obsSrc: 'OCR', ev: i % 2 ? '52010.00' : '51990.00', proj: rows}; __btc.Lines.set(rt, r); await __btc.saveLine(r); await __btc.projScore(rt); }
  return __btc.PT.calStats(); })"""
async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch(); pg = await (await b.new_context(viewport={"width": 1500, "height": 1100})).new_page(); errs = []
        pg.on("pageerror", lambda e: errs.append(str(e)))
        await pg.route("**/*", lambda r: r.abort() if r.request.url.startswith("http") else r.fallback())
        await pg.goto(APP + "#Paper"); await pg.wait_for_timeout(1500)
        assert await pg.evaluate("__btc.PT.calib(0.75)") == 0.75
        cs = await pg.evaluate(MK, [4, 0]); b7 = cs["B"][7]; c4 = await pg.evaluate("__btc.PT.calib(0.75)"); print("4 rounds:", cs["rounds"], b7["w"], b7["act"], c4)
        assert cs["rounds"] == 4 and abs(b7["w"] - 4) < 1e-6 and abs(b7["act"] - 0.5) < 1e-9 and 0.69 < c4 < 0.72  # little evidence -> small pull
        cs = await pg.evaluate(MK, [60, 10]); c60 = await pg.evaluate("__btc.PT.calib(0.75)"); print("60 more rounds:", cs["rounds"], c60, cs["ece"])
        assert c60 < 0.56 and c60 > 0.5 and cs["ece"] > 0.2
        # decisions use the corrected probability: Over at 1.9x looks like +42% EV raw, but after calibration it is no value
        sg = await pg.evaluate("(() => { const t = Date.now()/1000, O = {dec: 1.9, impl: 1/1.9, at: t, raw: '1.90x'}, U = O; return __btc.PT.signal(__btc.PT.calib(0.75), O, U, 200, 0.5); })()")
        print("signal:", sg["side"], sg["evAdj"]); assert sg["evAdj"] < 0.03
        # switch off -> raw probability back
        await pg.evaluate("__btc.PT.cfg.calib = false"); assert await pg.evaluate("__btc.PT.calib(0.75)") == 0.75; await pg.evaluate("__btc.PT.cfg.calib = true")
        # Paper tab table
        await pg.click("nav >> text=Live"); await pg.click("nav >> text=Paper"); await pg.wait_for_timeout(1200)
        txt = (await pg.inner_text("#pt-calib")).upper(); print(txt[:200].replace("\n", " | ")); assert "CALIBRATION" in txt and "70–80%" in txt and "64 SCORED ROUNDS" in txt
        # history rebuilt from saved rounds when the saved calibration is missing (as on first load of this version)
        await pg.evaluate("(async () => { __btc.PT.cal = null; await __btc.PT.save(); })()"); await pg.reload(); await pg.wait_for_timeout(2500)
        r = await pg.evaluate("__btc.PT.calStats().rounds"); print("backfilled rounds:", r); assert r == 64
        print("errors:", errs); assert not errs; await b.close(); print("PASS")
asyncio.run(main())
