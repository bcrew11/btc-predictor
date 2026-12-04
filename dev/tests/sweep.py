"""UI sweep: mocked feeds (test fixtures), every tab at several sizes; checks overflow, scrolling, typing, buttons."""
import os as _os
# The app under test: index.html at the repo root (override with BTC_APP=file:///path/to/index.html)
APP = _os.environ.get("BTC_APP", "file://" + _os.path.abspath(_os.path.join(_os.path.dirname(__file__), "..", "..", "index.html")))
for _d in ("/tmp/shots", "/tmp/sweep"): _os.makedirs(_d, exist_ok=True)
import asyncio, json, math, random, time, datetime as dt, sys
from urllib.parse import urlparse, parse_qs
from playwright.async_api import async_playwright
FILE = APP + ""
NOW = int(time.time()); START = (NOW // 300) * 300 - 1500
def cp(t): r = random.Random(t // 60); return 90000 + 400 * math.sin(t / 7200) + 120 * math.sin(t / 900) + r.uniform(-15, 15)
def iso(t): return dt.datetime.fromtimestamp(t, dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%fZ")
CHECK = r"""(() => { const W = innerWidth, out = {hscroll: document.documentElement.scrollWidth > W + 1, docW: document.documentElement.scrollWidth, W, spills: []};
  for (const c of document.querySelectorAll('.page.on .card, .page.on .stat')) { if (!c.offsetParent) continue; const R = c.getBoundingClientRect();
    for (const e of c.querySelectorAll('*')) { if (!e.offsetParent || e.closest('.scroll,.tall,[style*="overflow"]') && e.closest('.scroll,.tall,[style*="overflow"]') !== c && c.contains(e.closest('.scroll,.tall,[style*="overflow"]'))) continue;
      const r = e.getBoundingClientRect(); if (r.width && (r.right > R.right + 2 || r.left < R.left - 2)) { out.spills.push(`${c.id || c.className}: <${e.tagName.toLowerCase()} ${e.id || e.className || ''}> ${Math.round(r.right - R.right)}px "${(e.innerText || '').slice(0, 30)}"`); break; } } }
  out.scrolls = [...document.querySelectorAll('.page.on .scroll, .page.on .tall')].filter(e => e.offsetParent).map(e => ({id: (e.closest('[id]') || {}).id, sh: e.scrollHeight, ch: e.clientHeight, sw: e.scrollWidth, cw: e.clientWidth}));
  return out; })()"""
async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch(); ctx = await b.new_context(viewport={"width": 1500, "height": 1000}, accept_downloads=True); pg = await ctx.new_page(); errs = []
        pg.on("pageerror", lambda e: errs.append("PAGE " + str(e))); pg.on("console", lambda m: errs.append(m.text) if m.type == "error" and "WebSocket" not in m.text and "ERR_" not in m.text else None)
        await pg.clock.install(time=START)
        async def candles(route):
            q = parse_qs(urlparse(route.request.url).query); s = int(dt.datetime.fromisoformat(q["start"][0].replace("Z", "+00:00")).timestamp()); e = int(dt.datetime.fromisoformat(q["end"][0].replace("Z", "+00:00")).timestamp())
            out = [[t, min(cp(t-60), cp(t)) - 3, max(cp(t-60), cp(t)) + 3, cp(t - 60), cp(t), 5] for t in range(s - s % 60, min(e, START) + 1, 60)]; out.sort(reverse=True)
            await route.fulfill(status=200, headers={"Access-Control-Allow-Origin": "*"}, body=json.dumps(out[:300]))
        await pg.route("https://api.exchange.coinbase.com/**", candles)
        await pg.route("https://futures.kraken.com/**", lambda r: r.fulfill(status=200, headers={"Access-Control-Allow-Origin": "*"}, body=json.dumps({"result": "success", "ticker": {"symbol": "PF_XBTUSD", "fundingRate": 1.2e-7, "openInterest": 1234.5, "markPrice": 90000}})))
        await pg.route(lambda u: "kalshi" in u or "jsdelivr" in u or "api.github" in u, lambda r: r.abort())
        S = {}
        def h(n):
            def f(ws): S[n] = ws; ws.on_message(lambda m: None)
            return f
        for pat, n in [("wss://ws-feed.exchange.coinbase.com", "cb"), ("wss://advanced-trade-ws.coinbase.com", "l2"), ("wss://ws.kraken.com/v2", "kr")]:
            await pg.route_web_socket(pat, h(n)); await pg.route_web_socket(pat + "/**", h(n))
        await pg.route_web_socket(lambda u: "binance.us" in u or "bitstamp" in u or "gemini" in u or "crypto.com" in u, lambda ws: None)
        await pg.goto(FILE + "#Live"); await pg.clock.run_for(500)
        seq = [0]; fake = START; l2 = False
        async def feed(n):
            nonlocal fake, l2
            for _ in range(n):
                px = cp(fake)
                if "cb" in S:
                    S["cb"].send(json.dumps({"type": "ticker", "product_id": "BTC-USD", "price": f"{px:.2f}", "best_bid": f"{px-.5:.2f}", "best_ask": f"{px+.5:.2f}", "time": iso(fake)}))
                    for k in (0.1, 0.6): seq[0] += 1; S["cb"].send(json.dumps({"type": "match", "trade_id": seq[0], "side": "sell" if seq[0] % 3 else "buy", "size": "0.05", "price": f"{px+k:.2f}", "product_id": "BTC-USD", "sequence": seq[0], "time": iso(fake + k)}))
                if "l2" in S and not l2:
                    S["l2"].send(json.dumps({"channel": "l2_data", "timestamp": iso(fake), "sequence_num": 0, "events": [{"type": "snapshot", "product_id": "BTC-USD", "updates": [{"side": "bid", "event_time": iso(fake), "price_level": f"{px - 1 - i:.2f}", "new_quantity": "0.5"} for i in range(20)] + [{"side": "offer", "event_time": iso(fake), "price_level": f"{px + 1 + i:.2f}", "new_quantity": "0.4"} for i in range(20)]}]})); l2 = True
                if "kr" in S:
                    S["kr"].send(json.dumps({"channel": "ticker", "type": "update", "data": [{"symbol": "BTC/USD", "bid": px + 1, "ask": px + 3, "last": px + 2}]}))
                await pg.clock.run_for(1000); await asyncio.sleep(0.005); fake += 1
        await feed(330)
        # screen-reading state injected directly (real capture can't run here): line, live price, odds
        await pg.evaluate("""(() => { const O = __btc.OCR; O.active = () => true; O.worker = O.worker || {}; O.rects = {line: {x:.1,y:.1,w:.2,h:.1}, cd: null, price: {x:.1,y:.3,w:.2,h:.1}, over: {x:.1,y:.5,w:.2,h:.1}, under: {x:.4,y:.5,w:.2,h:.1}};
          setInterval(() => { const t = Date.now() / 1000; O.odds.over = {raw: '1.62x', kind: 'multiplier', dec: 1.62, impl: 1/1.62, at: t, conf: 0}; O.odds.under = {raw: '2.25x', kind: 'multiplier', dec: 2.25, impl: 1/2.25, at: t, conf: 0};
            O.oddsDiag = {over: {text: '1.62x', at: t, why: 'ok'}, under: {text: '2.25x', at: t, why: 'ok'}}; const ix = __btc.idxNow(); if (ix) O.livePx = {v: ix.v, at: t}; }, 250);
          const t = Date.now() / 1000, rt = Math.floor(t / 300) * 300, r = __btc.Lines.get(rt) || {t: rt, end: rt + 300}; const ix = __btc.idxNow();
          Object.assign(r, {obs: (ix ? ix.v - 12 : 90000).toFixed(2), obsSrc: 'OCR', obsAt: t}); __btc.saveLine(r); })()""")
        await feed(40)
        print("projection:", await pg.evaluate("__btc.M.projNow && [__btc.M.projNow.pm, __btc.M.projNow.pk, __btc.M.projNow.pc]"))
        for vw, vh in [(1500, 1000), (1280, 800), (1024, 768), (390, 844)]:
            await pg.set_viewport_size({"width": vw, "height": vh})
            for tab in ["Live", "Underdog", "Paper", "Analytics", "Backtest", "Settings"]:
                await pg.evaluate(f"location.hash = '{tab}'"); await pg.evaluate(f"document.querySelector('nav') && [...document.querySelectorAll('nav button')].find(b => b.textContent.trim().startsWith('{tab}'))?.click()")
                await feed(2); c = await pg.evaluate(CHECK)
                bad = c["hscroll"] or c["spills"]
                print(f"[{vw}x{vh} {tab}] hscroll={c['hscroll']} ({c['docW']}/{c['W']}) spills={len(c['spills'])}", *c["spills"][:6], sep="\n   ")
                await pg.screenshot(path=f"/tmp/sweep/{vw}_{tab}.png", full_page=True)
        await pg.set_viewport_size({"width": 1500, "height": 1000}); await pg.click("nav >> text=Live"); await feed(2)
        # 1. wheel over the chart: does the page scroll?
        await pg.evaluate("scrollTo(0, 0)"); bx = await pg.locator("#chart").bounding_box()
        await pg.mouse.move(bx["x"] + 100, bx["y"] + 100); await pg.mouse.wheel(0, 400); await feed(1)
        print("wheel over chart -> page scrollY:", await pg.evaluate("scrollY"))
        await pg.evaluate("scrollTo(0, 0)"); await feed(1); bx = await pg.locator("#chart").bounding_box(); await pg.mouse.move(bx["x"] + 100, bx["y"] + 100)
        await pg.keyboard.down("Control"); await pg.mouse.wheel(0, 300); await pg.keyboard.up("Control"); await feed(1); print("ctrl+wheel -> scrollY (should stay 0):", await pg.evaluate("scrollY"))
        # 2. scroll inside the recent list survives the refresh (fill it with void test records first)
        await pg.evaluate("""(() => { const P = __btc.Preds, t0 = Math.floor(Date.now() / 1000 / 300) * 300; for (let i = 6; i < 30; i++) { const st = t0 - i * 300; if (!P.has(st)) P.set(st, {start: st, end: st + 300, dir: 'UP', prob: 0.55, status: 'void', voidReason: 'sweep fixture'}); } })()""")
        await feed(3)
        st = await pg.evaluate("(() => { const e = document.querySelector('#recent .scroll'); e.scrollTop = 120; return [e.scrollTop, e.scrollHeight, e.clientHeight]; })()")
        await feed(4); print("recent list scrollTop before/after refresh:", st[0], await pg.evaluate("document.querySelector('#recent .scroll').scrollTop"), "(content", st[1], "box", st[2], ")")
        # 3. page scroll position survives refreshes
        await pg.evaluate("scrollTo(0, 500)"); await feed(4); print("page scrollY after 4 s of refreshes (set 500):", await pg.evaluate("scrollY"))
        # 4. typing survives refreshes (Live quick entry, Underdog manual, Settings)
        await pg.click("#q-line"); await pg.keyboard.type("90012.3"); await feed(3)
        print("quick-entry value/focus after 3 s:", await pg.evaluate("[document.getElementById('q-line').value, document.activeElement.id]"))
        await pg.click("nav >> text=Underdog"); await feed(1); await pg.click("#man-line"); await pg.keyboard.type("90001.5"); await feed(3)
        print("underdog manual value/focus after 3 s:", await pg.evaluate("[document.getElementById('man-line').value, document.activeElement.id]"))
        st = await pg.evaluate("(() => { const e = document.querySelector('#ud-log .scroll, #ud-log .tall'); if (!e) return null; e.scrollTop = 80; return e.scrollTop; })()"); await feed(3)
        print("underdog log scroll kept:", st, await pg.evaluate("(document.querySelector('#ud-log .scroll, #ud-log .tall') || {}).scrollTop"))
        await pg.evaluate("scrollTo(0, 700)"); await feed(3); print("underdog page scrollY after refresh (set 700):", await pg.evaluate("scrollY"))
        await pg.click("nav >> text=Settings"); await feed(1); await pg.fill("#s-stale", "12"); await feed(3); print("settings stale value:", await pg.input_value("#s-stale"))
        # 5. buttons
        await pg.click("nav >> text=Live"); await feed(1)
        for b_ in await pg.locator("#tfs button").all():
            await b_.click(); await feed(1)
        print("timeframe buttons:", await pg.evaluate("[...document.querySelectorAll('#tfs button')].map(b => b.textContent + (b.classList.contains('on') ? '*' : '')).join(' ')"))
        for sel, tb in [("#csv", "Analytics"), ("#bkp", "Analytics"), ("#ud-csv", "Underdog")]:
            await pg.click(f"nav >> text={tb}"); await feed(1)
            try:
                async with pg.expect_download(timeout=3000) as d: await pg.click(sel)
                dl = await d.value; print(sel, "download:", dl.suggested_filename)
            except Exception as e: print(sel, "download FAILED", str(e)[:80])
        await pg.click("nav >> text=Backtest"); await feed(1); await pg.click("#bt-run")
        for _ in range(40):
            await feed(1)
            if "Running" not in (await pg.inner_text("#bt-prog")) and (await pg.inner_text("#bt-out")).strip(): break
        print("backtest out:", (await pg.inner_text("#bt-out"))[:200].replace("\n", " | "))
        await pg.screenshot(path="/tmp/sweep/backtest_done.png", full_page=True)
        await pg.click("nav >> text=Settings"); await feed(1); await pg.click("#s-save"); await feed(1); print("settings save msg:", await pg.inner_text("#s-msg"))
        await pg.click("#cl-on"); await feed(1); print("cloud with no token:", await pg.inner_text("#cl-msg"))
        print("ERRORS:", errs[:10]); await b.close()
asyncio.run(main())
