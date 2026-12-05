"""Underdog line integration test (mocked exchanges, mocked screen share + OCR engine)."""
import os as _os
# The app under test: index.html at the repo root (override with BTC_APP=file:///path/to/index.html)
APP = _os.environ.get("BTC_APP", "file://" + _os.path.abspath(_os.path.join(_os.path.dirname(__file__), "..", "..", "index.html")))
for _d in ("/tmp/shots", "/tmp/sweep"): _os.makedirs(_d, exist_ok=True)
import asyncio, json, math, random, time, datetime as dt
from urllib.parse import urlparse, parse_qs
from playwright.async_api import async_playwright

FILE = APP + ""
T0 = (int(time.time()) // 300 + 1) * 300
START = T0 - 200
MIDS = {"cb": 90000.0, "kr": 90002.0, "bs": 90004.0, "ge": 90006.0, "cc": 90008.0}   # median = 90004.00
def iso(t): return dt.datetime.fromtimestamp(t, dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%fZ")

FAKE_TESS = """let __wn = 0, __k = 0; window.Tesseract = {createWorker: async () => { const id = __wn++; return {setParameters: async () => {}, recognize: async () => ({data: {text: id === 0 ? (window.__ocrText || '') : [window.__pxText, window.__overText, window.__underText][__k++ % 3] || '', confidence: 91}})}; }};"""
INIT = """
window.__ocrText = '';
navigator.mediaDevices.getDisplayMedia = async () => { const c = document.createElement('canvas'); c.width = 400; c.height = 100;
  const g = c.getContext('2d'); setInterval(() => { g.fillStyle = '#fff'; g.fillRect(0, 0, 400, 100); g.fillStyle = '#000'; g.font = '40px sans-serif'; g.fillText(window.__ocrText, 10, 60); }, 100);
  return c.captureStream(5); };
"""

async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch(); ctx = await b.new_context(viewport={"width": 1500, "height": 1300}); pg = await ctx.new_page()
        errs = []; pg.on("pageerror", lambda e: errs.append(str(e)))
        await pg.add_init_script(INIT)
        await pg.clock.install(time=START)
        async def candles(route):
            q = parse_qs(urlparse(route.request.url).query)
            s = int(dt.datetime.fromisoformat(q["start"][0].replace("Z", "+00:00")).timestamp()); e = int(dt.datetime.fromisoformat(q["end"][0].replace("Z", "+00:00")).timestamp())
            out = [[t, 89990, 90010, 90000, 90000 + random.Random(t).uniform(-5, 5), 3] for t in range(s - s % 60, e + 1, 60)][::-1]
            await route.fulfill(status=200, headers={"Access-Control-Allow-Origin": "*"}, body=json.dumps(out[:300]))
        await pg.route("https://api.exchange.coinbase.com/**", candles)
        await pg.route("https://cdn.jsdelivr.net/npm/tesseract.js@5.1.1/dist/tesseract.min.js", lambda r: r.fulfill(status=200, content_type="text/javascript", body=FAKE_TESS))
        for pat in ("https://futures.kraken.com/**", "https://api.elections.kalshi.com/**", "https://external-api.kalshi.com/**"): await pg.route(pat, lambda r: r.abort())
        S = {}
        def h(name):
            def f(ws): S[name] = ws; ws.on_message(lambda m: None)
            return f
        await pg.route_web_socket("wss://ws-feed.exchange.coinbase.com", h("cb"))
        await pg.route_web_socket("wss://advanced-trade-ws.coinbase.com", h("l2"))
        await pg.route_web_socket("wss://ws.kraken.com/v2", h("kr"))
        await pg.route_web_socket("wss://ws.bitstamp.net", h("bs"))
        await pg.route_web_socket(lambda u: "api.gemini.com" in u, h("ge"))
        await pg.route_web_socket("wss://stream.crypto.com/exchange/v1/market", h("cc"))
        await pg.route_web_socket(lambda u: "binance.us" in u, h("bn"))
        await pg.goto(FILE + "#Live"); await pg.clock.run_for(1500)
        fake = START; seq = 0; shared = False
        while fake < T0 + 330:
            if "cb" in S:
                seq += 1; m = MIDS["cb"]
                S["cb"].send(json.dumps({"type": "ticker", "price": f"{m:.2f}", "best_bid": f"{m - .5:.2f}", "best_ask": f"{m + .5:.2f}", "time": iso(fake)}))
                S["cb"].send(json.dumps({"type": "match", "trade_id": seq, "side": "sell", "size": "0.01", "price": f"{m:.2f}", "time": iso(fake + 0.2)}))
            if "kr" in S: m = MIDS["kr"]; S["kr"].send(json.dumps({"channel": "ticker", "type": "update", "data": [{"symbol": "BTC/USD", "bid": m - 1, "ask": m + 1, "last": m}]}))
            if "bs" in S: m = MIDS["bs"]; S["bs"].send(json.dumps({"event": "data", "channel": "order_book_btcusd", "data": {"bids": [[f"{m - .5:.2f}", "1"]], "asks": [[f"{m + .5:.2f}", "1"]]}}))
            if "ge" in S: m = MIDS["ge"]; S["ge"].send(json.dumps({"type": "update", "events": [{"type": "change", "side": "bid", "price": f"{m - 1:.2f}", "remaining": "1", "reason": "top-of-book"}, {"type": "change", "side": "ask", "price": f"{m + 1:.2f}", "remaining": "1", "reason": "top-of-book"}]}))
            if "cc" in S:
                m = MIDS["cc"]; S["cc"].send(json.dumps({"id": -1, "method": "subscribe", "code": 0, "result": {"channel": "book", "subscription": "book.BTC_USD.10", "data": [{"bids": [[f"{m - .5:.2f}", "1", "1"]], "asks": [[f"{m + .5:.2f}", "1", "1"]], "t": fake * 1000}]}}))
            if fake == START + 20 and not shared:
                await pg.click("nav >> text=Underdog"); await pg.clock.run_for(200)
                await pg.click("#ocr-start"); await asyncio.sleep(0.5); await pg.clock.run_for(300)
                await pg.evaluate("__btc.OCR.rects = {line: {x: 0, y: 0, w: 1, h: 1}, cd: null}"); shared = True
                await pg.evaluate("window.__ocrText = '$90,123.45'")       # previous round's line on screen
            if fake == T0 + 3:                                              # typed line before screen reading gets it
                await pg.click("nav >> text=Live"); await pg.clock.run_for(300)
                await pg.fill("#q-line", "90010.00"); await pg.click("#q-save"); await pg.clock.run_for(300)
                early = await pg.evaluate(f"!!__btc.Preds.get({T0})")
                print("locked right after the typed line?", early); assert not early
                await pg.click("nav >> text=Underdog"); await pg.clock.run_for(300)
            if fake == T0 + 7: await pg.evaluate("window.__ocrText = 'Over/Under $90,004.00'")
            await pg.clock.run_for(1000); await asyncio.sleep(0.02); fake += 1
            if fake == T0 + 20:
                lv = await pg.evaluate(f"(() => {{ const r = __btc.Lines.get({T0}); return r && {{obs: r.obs, src: r.obsSrc, est: r.est, byOff: r.estByOff, lat: r.latency}}; }})()")
                prev = await pg.evaluate(f"(() => {{ const r = __btc.Lines.get({T0 - 300}); return r && r.obs; }})()")
                idx = await pg.evaluate("__btc.idxNow()")
                print("index estimate now:", idx)
                print("previous round line (screen):", prev, "| this round:", lv)
                assert prev == "90123.45", prev
                assert lv["obs"] == "90004.00" and lv["src"] == "OCR", lv
                assert lv["est"] == "90004.00", lv
                # the line appears on screen at +7 s; how much later it is accepted depends on how fast the fake screen's video frames
                # arrive in real time (3 matching reads are needed), so only bound it loosely; the lock must follow acceptance closely
                assert 7 <= lv["lat"] <= 20, lv["lat"]
                await pg.click("nav >> text=Live"); await pg.clock.run_for(600); await asyncio.sleep(0.3)
                print("line card:", (await pg.inner_text("#uline")).replace("\n", " | ")[:330])
                await pg.screenshot(path="/tmp/shots/u_live.png")
                await pg.click("nav >> text=Underdog"); await pg.clock.run_for(600)
        ev = await pg.evaluate(f"(() => {{ const r = __btc.Lines.get({T0}); return r && {{evEst: r.evEst, n: r.evEstN, tracked: r.tracked}}; }})()")
        print("after round end:", ev); assert ev["evEst"] == "90004.00", ev
        w = await pg.evaluate(f"(() => {{ const r = __btc.Lines.get({T0}); return r.win && {{idx: r.win.idx.length, idxNull: r.win.idx.filter(x => x == null).length, ex: Object.fromEntries(Object.entries(r.win.ex).map(([k, v]) => [k, v.filter(x => x != null).length]))}}; }})()")
        await pg.clock.run_for(3000); await asyncio.sleep(0.5)
        ol = await pg.evaluate(f"(() => ({{rounds: __btc.OL.rounds, n: __btc.OL.n, done: __btc.Lines.get({T0}).olDone, b: __btc.OL.buckets.map(x => x.n)}}))()")
        print("online model after round:", ol); assert ol["rounds"] >= 1 and ol["done"] is True and ol["n"] >= 50, ol
        print("recorded window:", w); assert w and w["idx"] == 41 and all(v == 16 for v in w["ex"].values()), w
        # manual correction of the round
        await pg.select_option("#man-round", str(T0)); await pg.fill("#man-line", "90004.01"); await pg.fill("#man-ev", "90004.01"); await pg.click("#man-save")
        await pg.clock.run_for(1200); await asyncio.sleep(0.5)
        r = await pg.evaluate(f"(() => {{ const r = __btc.Lines.get({T0}); return {{obs: r.obs, src: r.obsSrc, corrected: r.corrected, ocr: r.ocrValue, ev: r.ev}}; }})()")
        pr = await pg.evaluate(f"(() => {{ const p = __btc.Preds.get({T0}); return p && {{mode: p.lockMode, lag: p.lockLag, line: p.lineAtLock, src: p.lineSrcAtLock, dir: p.dir, status: p.status, correct: p.correct, ou: p.ou, ver: p.ouVerified, hashOk: !!p.hash}}; }})()")
        print("locked call:", pr)
        assert pr["mode"] == "line" and pr["line"] == "90004.00" and 0 <= pr["lag"] - lv["lat"] <= 3 and pr["status"] == "scored" and pr["ou"] == "OVER" and pr["ver"] is True
        assert pr["correct"] == (1 if pr["dir"] == "UP" else 0)
        print("after manual correction:", r); r2 = await pg.evaluate(f"__btc.Lines.get({T0}).manualLine")
        print("typed line kept as a check:", r2)
        assert r["obs"] == "90004.00" and r["src"] == "OCR" and r["ev"] == "90004.01" and r2 == "90004.01", r
        print("validation:", (await pg.inner_text("#ud-val")).replace("\n", " | ")[:420])
        print("log row:", (await pg.inner_text("#ud-log")).split("\n")[2][:200])
        await pg.screenshot(path="/tmp/shots/u_tab.png", full_page=True)
        # odds + live price boxes
        units = await pg.evaluate("['+120', '-150', '1.85x', '52¢', '48%', 'Over 1.92'].map(s => { const q = __btc.parseOdds(s, 'auto'); return q && [s, q.kind, +q.dec.toFixed(4)]; })")
        print("odds parsing:", units)
        assert [u[2] for u in units] == [2.2, 1.6667, 1.85, 1.9231, 2.0833, 1.92], units
        await pg.evaluate("window.__pxText = '$90,010.50'; window.__overText = '1.85x'; window.__underText = '1.95x'")
        await pg.evaluate("__btc.OCR.rects = {line: {x:0,y:0,w:1,h:1}, cd: null, price: {x:0,y:0,w:1,h:1}, over: {x:0,y:0,w:1,h:1}, under: {x:0,y:0,w:1,h:1}}")
        for _ in range(6):
            for k, m in MIDS.items():
                pass
            await pg.clock.run_for(1000); await asyncio.sleep(0.05)
        await pg.click("nav >> text=Live"); await pg.clock.run_for(800); await asyncio.sleep(0.3)
        vis = await pg.evaluate("getComputedStyle(document.getElementById('odds')).display")
        print("odds widget display:", vis, "| ref:", await pg.evaluate("__btc.refPrice()"))
        print("odds widget:", (await pg.inner_text("#odds")).replace("\n", " | ")[:400])
        assert vis != "none" and "—\t—\t—\t—" not in (await pg.inner_text("#odds")).split("\n")[2], "model column empty"
        await pg.screenshot(path="/tmp/shots/odds.png", clip={"x": 1090, "y": 150, "width": 410, "height": 760})
        await pg.click("nav >> text=Underdog"); await pg.clock.run_for(500); await pg.click("#ocr-reset"); await pg.clock.run_for(500)
        await pg.click("nav >> text=Live"); await pg.clock.run_for(800); await asyncio.sleep(0.3)
        vis2 = await pg.evaluate("getComputedStyle(document.getElementById('odds')).display")
        print("after reset, odds widget display:", vis2, "| rects:", await pg.evaluate("__btc.OCR.rects"))
        assert vis2 == "none"
        print("page errors:", errs); await b.close()
asyncio.run(main())
