import os as _os
# Training mode: when the strict rules skip, the bot still places one small practice trade per round (paper only), and says which rule it overrode.
APP = _os.environ.get("BTC_APP", "file://" + _os.path.abspath(_os.path.join(_os.path.dirname(__file__), "..", "..", "index.html")))
import asyncio
from playwright.async_api import async_playwright
SETUP = """window.__fx = (pc, pk, dO, dU, sec, rtOff = 0) => { const PT = __btc.PT, t = Date.now() / 1000, rt = Math.floor(t / 300) * 300 + rtOff;
  const O = {dec: dO, raw: dO.toFixed(2) + 'x', impl: 1 / dO, at: t}, U = {dec: dU, raw: dU.toFixed(2) + 'x', impl: 1 / dU, at: t};
  __btc.OCR.odds.over = O; __btc.OCR.odds.under = U;
  return PT.decide(t, rt, sec, pc, {p: pc, T: 300 - sec, sig: 1}, {p: pk, both: true}, {ok: true}, {value: '52000.00', status: 'MANUAL'}, {v: 52010, src: 'Underdog live price (screen)'}); };"""
async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch(); pg = await (await b.new_context(viewport={"width": 1500, "height": 1100})).new_page(); errs = []
        pg.on("pageerror", lambda e: errs.append(str(e)))
        await pg.route("**/*", lambda r: r.abort() if r.request.url.startswith("http") else r.fallback())
        await pg.goto(APP + "#Paper"); await pg.wait_for_timeout(1500); await pg.evaluate("() => { " + SETUP + " }")
        assert await pg.evaluate("__btc.PT.cfg.train === true && __btc.PT.cfg.trainAt === 120"), "training mode should be on by default"
        await pg.evaluate("(() => { const PT = __btc.PT; PT.volRef = 1; __btc.BL.rounds = 0; })()")
        # no value (bot agrees with the market) early in the round: no trade yet, explains the training trade to come
        a = await pg.evaluate("__fx(0.50, 0.50, 1.85, 1.85, 60)"); print("early:", a["why"]); assert not a.get("placed") and "no value" in a["why"] and "training mode" in a["why"]
        # same at 2:30 into the round: a small practice trade, marked training, with the overridden rule in its note
        a = await pg.evaluate("__fx(0.52, 0.50, 1.85, 1.85, 150)"); q = a["placed"]; print("training:", a["why"])
        assert q and q["train"] and q["side"] == "over" and q["stake"] == 5 and "no value" in q["note"] and "training trade" in a["why"], q
        # one practice trade per round
        a = await pg.evaluate("__fx(0.52, 0.50, 1.85, 1.85, 200)"); print("again:", a["why"]); assert not a.get("placed") and "already placed" in a["why"]
        # heavy favorite skipped by the strict rules: practice trade goes on the side it rates best (here the favorite)
        a = await pg.evaluate("__fx(0.93, 0.85, 1.12, 6.0, 150, 300)"); q = a["placed"]; print("favorite:", a["why"]); assert q and q["train"] and q["side"] == "over" and "pays only" in q["note"]
        # memory cell untouched by a negative-EV practice trade's settlement (no bucket)
        a = await pg.evaluate("__fx(0.50, 0.50, 1.80, 1.80, 150, 600)"); q = a["placed"]; print("negative EV:", a["why"]); assert q and q["k"] is None and q["evAdj"] < 0
        # turned off: back to strict rules only
        await pg.evaluate("__btc.PT.cfg.train = false"); a = await pg.evaluate("__fx(0.50, 0.50, 1.85, 1.85, 150, 900)"); print("off:", a["why"]); assert not a.get("placed") and "training" not in a["why"]
        # settings box saves it
        await pg.evaluate("__btc.PT.cfg.train = true"); await pg.click("nav >> text=Paper"); await pg.wait_for_timeout(800)
        await pg.select_option("#pt-train", "0"); await pg.fill("#pt-tat", "90"); await pg.fill("#pt-tpct", "1"); await pg.click("#pt-save"); await pg.wait_for_timeout(300)
        c = await pg.evaluate("({t: __btc.PT.cfg.train, a: __btc.PT.cfg.trainAt, p: __btc.PT.cfg.trainPct})"); print("saved:", c); assert c == {"t": False, "a": 90, "p": 0.01}
        txt = await pg.inner_text("#p-Paper"); assert "training" in txt
        assert not errs, errs; print("OK"); await b.close()
asyncio.run(main())
