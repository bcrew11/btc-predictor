import os as _os
# Risk rules for paper trading (no waiting for live rounds): caution haircut toward the market, minimum payout (skip heavy favorites),
# hard caps applied last, volatility scaling, per-round risk cap, drawdown/daily stops, and runs that end when the money runs out.
# All odds, prices and balances here are test fixtures set directly in the page; nothing real is contacted.
APP = _os.environ.get("BTC_APP", "file://" + _os.path.abspath(_os.path.join(_os.path.dirname(__file__), "..", "..", "index.html")))
_os.makedirs("/tmp/sweep", exist_ok=True)
import asyncio
from playwright.async_api import async_playwright
SETUP = """window.__fx = (pc, pk, dO, dU, opts = {}) => { const PT = __btc.PT, t = Date.now() / 1000, rt = Math.floor(t / 300) * 300 + (opts.rtOff || 0);
  const O = {dec: dO, raw: dO.toFixed(2) + 'x', impl: 1 / dO, at: t}, U = {dec: dU, raw: dU.toFixed(2) + 'x', impl: 1 / dU, at: t};
  __btc.OCR.odds.over = O; __btc.OCR.odds.under = U;
  return PT.decide(t + (opts.dt || 0), rt, 100, pc, {p: pc, T: 200, sig: opts.sig ?? 1}, {p: pk, both: true}, {ok: true}, {value: '52000.00', status: 'MANUAL'}, {v: 52010, src: 'Underdog live price (screen)'}); };"""
async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch(); pg = await (await b.new_context(viewport={"width": 1500, "height": 1100})).new_page(); errs = []
        pg.on("pageerror", lambda e: errs.append(str(e)))
        await pg.route("**/*", lambda r: r.abort() if r.request.url.startswith("http") else r.fallback())
        await pg.goto(APP + "#Paper"); await pg.wait_for_timeout(1500); await pg.evaluate("() => { " + SETUP + " }")
        m = await pg.evaluate("(() => { const PT = __btc.PT; PT.load({cfg: {ddStop: 0.25, dayLoss: 0.05, minEdge: 0.03}}); return [PT.cfg.ddStop, PT.cfg.dayLoss]; })()"); print("old save migrated:", m); assert m == [0, 0]
        await pg.evaluate("(() => { const PT = __btc.PT; PT.cfg.gap = 0; PT.cfg.perRound = 20; PT.volRef = 1; __btc.BL.rounds = 0; })()")
        # 1. heavy favorite: Over pays 1.12x (risk $8.33 to win $1); the bot is 93% sure but the market says 85% -> skipped, no trade
        a = await pg.evaluate("__fx(0.93, 0.85, 1.12, 6.0)"); print("favorite:", a["why"]); assert "skip" in a["why"] and "1.12x" in a["why"] and not a.get("placed")
        # same favorite, but the user lowers the minimum payout: the caution haircut still blocks it (93% vs 85% -> about 89% after the haircut, EV under 3%)
        await pg.evaluate("__btc.PT.cfg.minMult = 1.05"); a = await pg.evaluate("__fx(0.93, 0.85, 1.12, 6.0)"); print("favorite, min 1.05x:", a["why"]); assert "no value" in a["why"] and "haircut" in a["why"]
        await pg.evaluate("__btc.PT.cfg.minMult = 1.5")
        # 2. even money with a modest edge -> small quarter-Kelly stake on the cautious probability
        a = await pg.evaluate("__fx(0.60, 0.50, 1.90, 1.90)"); q = a["placed"]; print("even money:", a["why"]); assert q and q["side"] == "over" and abs(q["pa"] - 0.55) < 1e-9
        assert 1 <= q["stake"] <= 7 and abs(q["toWin"] - round(q["stake"] * 0.9, 2)) < 0.011, q
        # 3. caps come last: full Kelly + a strong memory verdict (x2) can't exceed 2% of balance
        await pg.evaluate("""(() => { const PT = __btc.PT; PT.cfg.kelly = 1; PT.cells['4|0'] = {n: 0, staked: 0, pnl: 0, wins: 0, cn: 500, cpnl: 300, cw: 400, cr: 200}; })()""")
        a = await pg.evaluate("__fx(0.90, 0.50, 2.4, 1.6, {rtOff: 300})"); q = a["placed"]; bal = await pg.evaluate("__btc.PT.balBefore || 0"); print("capped:", a["why"])
        assert q and q["stake"] <= 0.02 * q["balBefore"] + 1e-9 and q["stake"] >= 0.019 * q["balBefore"], q
        # 4. round risk cap: further trades in the same round stop at 3% of balance in total
        for _ in range(4): a = await pg.evaluate("__fx(0.90, 0.50, 2.4, 1.6, {rtOff: 300})")
        r = await pg.evaluate("(() => { const rt = Math.floor(Date.now()/1000/300)*300 + 300; return __btc.PT.cur().filter(q => q.rt === rt).reduce((a, q) => a + q.stake, 0); })()")
        print("round total:", r, a["why"]); assert r <= 0.03 * 1000 + 1e-6 and "round risk limit" in a["why"]
        # 5. volatility scaling: BTC moving 4x faster than its average -> quarter size
        a = await pg.evaluate("__fx(0.90, 0.50, 2.4, 1.6, {rtOff: 600, sig: 4})"); print("high vol:", a["why"]); assert a["placed"]["volMult"] == 0.25 and "volatility size" in a["why"]
        # 6. stops are off by default (runs indefinitely); when turned on, the daily loss limit and drawdown stop pause trading
        d = await pg.evaluate("({d: __btc.PT.cfg.dayLoss, s: __btc.PT.cfg.ddStop})"); assert d == {"d": 0, "s": 0}, d
        await pg.evaluate("(() => { const PT = __btc.PT; PT.day = {d: PT.dayKey(Date.now()/1000), eq0: PT.equity() / 0.9}; PT.peak = PT.equity() / 0.7; })()")
        a = await pg.evaluate("__fx(0.60, 0.50, 1.90, 1.90, {rtOff: 1200})"); print("stops off:", a["why"]); assert a.get("placed") and a["placed"]["ddMult"] < 1
        await pg.evaluate("(() => { const PT = __btc.PT; PT.peak = 1000; Object.assign(PT.cfg, {dayLoss: 0.05, ddStop: 0.25}); })()")
        await pg.evaluate("(() => { const PT = __btc.PT; PT.day = {d: PT.dayKey(Date.now()/1000), eq0: PT.equity() / 0.9}; })()")
        a = await pg.evaluate("__fx(0.60, 0.50, 1.90, 1.90, {rtOff: 900})"); print("day stop:", a["why"]); assert "daily loss limit" in a["why"] and not a.get("placed")
        await pg.evaluate("(() => { const PT = __btc.PT; PT.day = null; PT.peak = PT.equity() / 0.7; })()")
        a = await pg.evaluate("__fx(0.60, 0.50, 1.90, 1.90, {rtOff: 900})"); print("drawdown stop:", a["why"]); assert "drawdown stop" in a["why"]
        # 7. runs: open trades block the end; once settled and the money is gone, the run is recorded and a new one starts at $1,000 with memory kept
        res = await pg.evaluate("""(async () => { const PT = __btc.PT; PT.peak = 1000; PT.maxDD = 0; PT.bal = 4; const cells = Object.keys(PT.cells).length;
          const open = PT.cur().filter(q => q.status === 'open').length; await PT.checkRun(); const still = PT.runs.length;
          for (const q of PT.cur()) if (q.status === 'open') Object.assign(q, {status: 'lost', pnl: -q.stake, payout: 0}); await PT.checkRun();
          return {open, still, runs: PT.runs, run: PT.run, bal: PT.bal, cells: Object.keys(PT.cells).length, cells0: cells, cur: PT.cur().length, all: PT.trades.length}; })()""")
        print("run end:", {k: v for k, v in res.items() if k != "runs"}, res["runs"][-1]); assert res["open"] > 0 and res["still"] == 0
        assert len(res["runs"]) == 1 and res["runs"][0]["reason"] == "out of money" and res["runs"][0]["trades"] >= 3 and res["run"] == 2 and res["bal"] == 1000 and res["cur"] == 0 and res["all"] >= 3 and res["cells"] == res["cells0"]
        # drawdown-stop run end
        await pg.evaluate("(async () => { const PT = __btc.PT; PT.bal = 700; PT.peak = 1000; await PT.checkRun(); })()"); await pg.wait_for_timeout(200)
        rr = await pg.evaluate("__btc.PT.runs.map(r => r.reason)"); print("runs:", rr); assert len(rr) == 2 and "drawdown" in rr[1]
        # 8. Paper tab shows the run history and the sizing explanation; it survives a reload
        await pg.evaluate("Object.assign(__btc.PT.cfg, {gap: 30, kelly: 0.25, perRound: 3})"); await pg.click("nav >> text=Live"); await pg.click("nav >> text=Paper"); await pg.wait_for_timeout(1200)
        txt = await pg.inner_text("#p-Paper"); T = txt.upper(); assert "OUT OF MONEY" in T and "RUNS" in T and "HOW STAKES ARE SIZED" in T and "#3" in T and "DRAWDOWN STOP" in T, txt[:600]
        await pg.screenshot(path="/tmp/sweep/paper_runs.png", full_page=True)
        await pg.fill("#pt-mult", "1.8"); await pg.click("#pt-save"); await pg.wait_for_timeout(300); assert await pg.evaluate("__btc.PT.cfg.minMult") == 1.8
        await pg.reload(); await pg.wait_for_timeout(2000)
        r3 = await pg.evaluate("({runs: __btc.PT.runs.length, run: __btc.PT.run, mult: __btc.PT.cfg.minMult, all: __btc.PT.trades.length})"); print("after reload:", r3); assert await pg.input_value("#pt-mult") == "1.8", "rules boxes must show the saved values after a reload (opened straight on the Paper tab)"; assert r3["runs"] == 2 and r3["run"] == 3 and r3["mult"] == 1.8 and r3["all"] >= 3
        print("errors:", errs); assert not errs; await b.close(); print("PASS")
asyncio.run(main())
