import os as _os
# Late settlement: paper trades in a round whose closing value was missed (page reloaded during the round change) settle
# as soon as the closing value is typed in, for older rounds too, after a reload, for auto-voided trades, and they re-settle
# when a typed value replaces an estimate. Trades, rounds and prices here are test fixtures set in the page.
APP = _os.environ.get("BTC_APP", "file://" + _os.path.abspath(_os.path.join(_os.path.dirname(__file__), "..", "..", "index.html")))
import asyncio
from playwright.async_api import async_playwright
MK = """(async ([k, extra]) => { const PT = __btc.PT, cs = Math.floor(Date.now() / 1000 / 300) * 300, rt = cs - k * 300;
  const r = __btc.Lines.get(rt) || {t: rt, end: rt + 300}; Object.assign(r, {obs: '52000.00', obsSrc: 'OCR'}); delete r.ev; delete r.evEst; Object.assign(r, extra.line || {}); await __btc.saveLine(r);
  const q = {id: 'fx' + k, rt, sec: 100, at: rt + 100, side: 'over', dec: 2.0, raw: '2.00x', p: 0.6, ev: 0.2, stake: 10, k: '3|1', line: '52000.00', status: 'open', T: 200, run: PT.run, ...(extra.q || {})};
  PT.trades.push(q); if (q.status === 'open') PT.bal -= 10; await PT.save(); return rt; })"""
async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch(); ctx = await b.new_context(viewport={"width": 1500, "height": 1100}); pg = await ctx.new_page(); errs = []
        pg.on("pageerror", lambda e: errs.append(str(e)))
        await pg.route("**/*", lambda r: r.abort() if r.request.url.startswith("http") else r.fallback())
        await pg.goto(APP); await pg.wait_for_timeout(1500)
        b0 = await pg.evaluate("__btc.PT.bal")
        # 1. round 3 back (older than "previous"), no closing value seen: stays open
        rt = await pg.evaluate(MK, [3, {}]); await pg.wait_for_timeout(2500)
        st = await pg.evaluate("__btc.PT.trades.find(q => q.id === 'fx3').status"); print("before entry:", st); assert st == "open"
        # typed in through the Live tab's quick entry -> settles right away (52010 > 52000: Over wins 2.00x)
        await pg.select_option("#q-round", str(rt)); await pg.fill("#q-ev", "52010.00"); await pg.click("#q-save"); await pg.wait_for_timeout(800)
        q = await pg.evaluate("__btc.PT.trades.find(q => q.id === 'fx3')"); bal = await pg.evaluate("__btc.PT.bal"); print("typed:", q["status"], q.get("evValue"), q.get("evSrc"), bal)
        assert q["status"] == "won" and q["evSrc"] == "entered" and q["evValue"] == "52010.00" and abs(bal - (b0 + 10)) < 0.01
        # 2. stuck trade + closing value already saved, then a reload (what the user's browser has now): settles on load
        await pg.evaluate("__btc.PT.settleDue = async () => {}")  # simulate the old app: nothing settles it before the reload
        rt2 = await pg.evaluate(MK, [5, {"q": {"side": "under", "id": "fx5"}}])
        await pg.evaluate("(async (rt) => { const r = __btc.Lines.get(rt); r.ev = '52020.00'; r.evAt = Date.now() / 1000; await __btc.saveLine(r); })", rt2)
        await pg.wait_for_timeout(1500); assert await pg.evaluate("__btc.PT.trades.find(q => q.id === 'fx5').status") == "open"
        await pg.reload(); await pg.wait_for_timeout(3000)
        q = await pg.evaluate("__btc.PT.trades.find(q => q.id === 'fx5')"); print("after reload:", q["status"], q.get("evValue")); assert q["status"] == "lost" and q["evValue"] == "52020.00"
        # 3. auto-voided after an hour without a value (stake returned), then the value is typed: settled, stake taken back first
        b1 = await pg.evaluate("__btc.PT.bal")
        rt3 = await pg.evaluate(MK, [7, {"q": {"id": "fx7", "status": "void", "note": "no expiration value within an hour: stake returned"}}])
        await pg.select_option("#q-round", str(rt3)); await pg.fill("#q-ev", "51990.00"); await pg.click("#q-save"); await pg.wait_for_timeout(800)
        q = await pg.evaluate("__btc.PT.trades.find(q => q.id === 'fx7')"); bal = await pg.evaluate("__btc.PT.bal"); print("late void:", q["status"], bal, q.get("note"))
        assert q["status"] == "lost" and abs(bal - (b1 - 10)) < 0.01
        # 4. settled on an index estimate, then the real closing value is typed and flips it: result redone
        rt4 = await pg.evaluate(MK, [9, {"line": {"evEst": "51995.00"}, "q": {"id": "fx9"}}]); await pg.wait_for_timeout(2000)
        q = await pg.evaluate("__btc.PT.trades.find(q => q.id === 'fx9')"); b2 = await pg.evaluate("__btc.PT.bal"); print("on estimate:", q["status"], q["evSrc"]); assert q["status"] == "lost" and q["evSrc"] == "estimated"
        await pg.select_option("#q-round", str(rt4)); await pg.fill("#q-ev", "52005.00"); await pg.click("#q-save"); await pg.wait_for_timeout(800)
        q = await pg.evaluate("__btc.PT.trades.find(q => q.id === 'fx9')"); bal = await pg.evaluate("__btc.PT.bal"); print("re-settled:", q["status"], q["evSrc"], q.get("prevResult"), bal)
        assert q["status"] == "won" and q["evSrc"] == "entered" and abs(bal - (b2 + 20)) < 0.01 and "lost" in q["prevResult"]
        n = await pg.evaluate("__btc.PT.cells['3|1'] && __btc.PT.cells['3|1'].n"); print("memory paper count for the bucket:", n); assert n == 4
        print("errors:", errs); assert not errs; await b.close(); print("PASS")
asyncio.run(main())
