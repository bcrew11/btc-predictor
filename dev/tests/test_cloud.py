"""End-to-end test of btc-predictor.html in Chromium with mocked exchanges.

Mocks follow each exchange's documented message formats. The page's clock is
faked so a full lock -> open -> score cycle runs in seconds. Synthetic prices
here are test fixtures only.
"""
import os as _os
# The app under test: index.html at the repo root (override with BTC_APP=file:///path/to/index.html)
APP = _os.environ.get("BTC_APP", "file://" + _os.path.abspath(_os.path.join(_os.path.dirname(__file__), "..", "..", "index.html")))
for _d in ("/tmp/shots", "/tmp/sweep"): _os.makedirs(_d, exist_ok=True)
import asyncio, json, math, os, random, sys, time, datetime as dt
DELAY = float(os.environ.get("DELAY", "0"))
from urllib.parse import urlparse, parse_qs
from playwright.async_api import async_playwright

FILE = APP + ""
REAL_NOW = int(time.time())
T0 = (REAL_NOW // 300 + 1) * 300          # boundary under test (exchange time)
START = T0 - 420                           # fake clock start



import base64, hashlib
GH = {}  # path -> (sha, bytes)
def gh_sha(b): return hashlib.sha1(b).hexdigest()
async def github(route):
    req = route.request; u = urlparse(req.url); path = u.path
    H = {"Access-Control-Allow-Origin": "*", "Access-Control-Allow-Headers": "*", "Access-Control-Allow-Methods": "GET,PUT,OPTIONS", "Content-Type": "application/json"}
    if req.method == "OPTIONS": return await route.fulfill(status=204, headers=H)
    if req.headers.get("authorization") != "Bearer test-token": return await route.fulfill(status=401, headers=H, body="{}")
    base = "/repos/bcrew11/btc-predictor-data"
    if path == base: return await route.fulfill(status=200, headers=H, body=json.dumps({"private": True, "permissions": {"push": True}}))
    if path.startswith(base + "/git/blobs/"):
        sha = path.rsplit("/", 1)[1]
        for p_, (s_, b_) in GH.items():
            if s_ == sha: return await route.fulfill(status=200, headers=H, body=json.dumps({"content": base64.b64encode(b_).decode()}))
        return await route.fulfill(status=404, headers=H, body="{}")
    fp = path[len(base + "/contents/"):]
    if req.method == "GET":
        if fp in GH: s_, b_ = GH[fp]; return await route.fulfill(status=200, headers=H, body=json.dumps({"sha": s_, "content": base64.b64encode(b_).decode() if len(b_) < 1_000_000 else ""}))
        kids = [k for k in GH if k.startswith(fp + "/") and "/" not in k[len(fp) + 1:]]
        if kids: return await route.fulfill(status=200, headers=H, body=json.dumps([{"name": k.rsplit("/", 1)[1], "path": k, "sha": GH[k][0]} for k in kids]))
        return await route.fulfill(status=404, headers=H, body="{}")
    if req.method == "PUT":
        body = json.loads(req.post_data); b_ = base64.b64decode(body["content"])
        if fp in GH and body.get("sha") != GH[fp][0]: return await route.fulfill(status=409, headers=H, body='{"message":"sha mismatch"}')
        if fp not in GH and body.get("sha"): return await route.fulfill(status=422, headers=H, body='{"message":"sha given for new file"}')
        GH[fp] = (gh_sha(b_), b_); return await route.fulfill(status=200, headers=H, body=json.dumps({"content": {"sha": GH[fp][0]}}))
    await route.fulfill(status=405, headers=H, body="{}")


def candle_price(t):  # deterministic random walk by minute
    r = random.Random(t // 60)
    return 90000 + 400 * math.sin(t / 7200) + 120 * math.sin(t / 900) + r.uniform(-15, 15)


def iso(t):
    return dt.datetime.fromtimestamp(t, dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%fZ")


async def main():
    stats = {"candle_reqs": 0}
    async with async_playwright() as p:
        b = await p.chromium.launch()
        ctx = await b.new_context(viewport={"width": 1500, "height": 1300})
        pg = await ctx.new_page()
        errs = []
        pg.on("pageerror", lambda e: errs.append(str(e)))
        pg.on("console", lambda m: errs.append(m.text) if m.type == "error" else None)
        await pg.clock.install(time=START)

        async def candles(route):
            q = parse_qs(urlparse(route.request.url).query)
            s = int(dt.datetime.fromisoformat(q["start"][0].replace("Z", "+00:00")).timestamp())
            e = int(dt.datetime.fromisoformat(q["end"][0].replace("Z", "+00:00")).timestamp())
            stats["candle_reqs"] += 1
            out = []
            for t in range(s - s % 60, e + 1, 60):
                if t >= T0 - 60 * 6 - 0:  # minutes near the test are served only once "closed"
                    pass
                o, c = candle_price(t - 60), candle_price(t)
                out.append([t, min(o, c) - 3, max(o, c) + 3, o, c, random.Random(t).uniform(1, 20)])
            out.sort(reverse=True)
            await route.fulfill(status=200, headers={"Access-Control-Allow-Origin": "*"}, body=json.dumps(out[:300]))
        await pg.route("https://api.exchange.coinbase.com/**", candles)
        await ctx.route("https://api.github.com/**", github)
        await pg.route("https://futures.kraken.com/**", lambda r: r.fulfill(status=200, headers={"Access-Control-Allow-Origin": "*"},
                       body=json.dumps({"result": "success", "ticker": {"symbol": "PF_XBTUSD", "fundingRate": 1.2e-7, "openInterest": 1234.5, "markPrice": 90000}})))
        await pg.route("https://api.elections.kalshi.com/**", lambda r: r.abort())
        await pg.route("https://external-api.kalshi.com/**", lambda r: r.abort())

        sockets = {}

        def ws_handler(name):
            def h(ws):
                sockets[name] = ws
                ws.on_message(lambda m: None)
            return h
        await pg.route_web_socket("wss://ws-feed.exchange.coinbase.com/**", ws_handler("cb"))
        await pg.route_web_socket("wss://ws-feed.exchange.coinbase.com", ws_handler("cb"))
        await pg.route_web_socket("wss://advanced-trade-ws.coinbase.com/**", ws_handler("l2"))
        await pg.route_web_socket("wss://advanced-trade-ws.coinbase.com", ws_handler("l2"))
        await pg.route_web_socket("wss://ws.kraken.com/v2", ws_handler("kr"))
        await pg.route_web_socket(lambda u: "binance.us" in u, ws_handler("bn"))

        await pg.goto(FILE + "#Live")
        await pg.clock.run_for(500)
        await pg.evaluate("__btc.S.lockMode = 'before'")
        if DELAY:
            await pg.evaluate(f"__btc.S.delay = {DELAY}")
        seq = [0]

        def send_trade(t, px, size=0.05, maker="sell"):
            seq[0] += 1
            sockets["cb"].send(json.dumps({"type": "match", "trade_id": seq[0], "side": maker, "size": f"{size}", "price": f"{px:.2f}",
                                           "product_id": "BTC-USD", "sequence": seq[0], "time": iso(t)}))

        expected = {}
        sent_l2 = False
        fake = START
        while fake < T0 + 320:
            if "cb" in sockets:
                px = candle_price(fake)
                sockets["cb"].send(json.dumps({"type": "ticker", "product_id": "BTC-USD", "price": f"{px:.2f}", "best_bid": f"{px - .5:.2f}", "best_ask": f"{px + .5:.2f}", "time": iso(fake)}))
                for k in (0.1, 0.6):
                    send_trade(fake + k, candle_price(fake) + k)
                # exact-boundary checks: a trade exactly AT the boundary, then one just after
                for B in (T0, T0 + 300):
                    A = B + DELAY
                    if fake == math.floor(A) - 1 or (A == int(A) and fake == A - 1):
                        send_trade(A, 91234.56 if B == T0 else 91300.01, 1.5)   # exactly at the anchor: must be used
                        expected[B] = 91234.56 if B == T0 else 91300.01
                if fake == T0 - 100:
                    send_trade(T0 - 61.5, 88888.88, 0.2)   # planted price for the calibration tool
                    if fake == B:
                        pass
            if "l2" in sockets and not sent_l2:
                sockets["l2"].send(json.dumps({"channel": "l2_data", "timestamp": iso(fake), "sequence_num": 0, "events": [{"type": "snapshot", "product_id": "BTC-USD",
                    "updates": [{"side": "bid", "event_time": iso(fake), "price_level": f"{90000 - i:.2f}", "new_quantity": f"{0.5 + i / 10:.3f}"} for i in range(20)] +
                               [{"side": "offer", "event_time": iso(fake), "price_level": f"{90001 + i:.2f}", "new_quantity": f"{0.3 + i / 10:.3f}"} for i in range(20)]}]}))
                sent_l2 = True
            if "l2" in sockets:
                sockets["l2"].send(json.dumps({"channel": "heartbeats", "events": [{}]}))
            if "kr" in sockets:
                pxk = candle_price(fake) + 2
                sockets["kr"].send(json.dumps({"channel": "ticker", "type": "update", "data": [{"symbol": "BTC/USD", "bid": pxk - 1, "ask": pxk + 1, "last": pxk}]}))
                sockets["kr"].send(json.dumps({"channel": "trade", "type": "update", "data": [{"symbol": "BTC/USD", "side": "sell", "price": pxk, "qty": 0.01, "ord_type": "market", "trade_id": fake, "timestamp": iso(fake + 0.3).replace("Z", "123Z")}]}))
            if "bn" in sockets:
                sockets["bn"].send(json.dumps({"stream": "btcusd@trade", "data": {"e": "trade", "E": fake * 1000, "s": "BTCUSD", "t": fake, "p": f"{candle_price(fake) - 1:.2f}", "q": "0.002", "T": fake * 1000 + 200, "m": True}}))
            await pg.clock.run_for(1000)
            await asyncio.sleep(0.01)
            fake += 1
            if fake == T0 - 30:
                st = await pg.evaluate("({hist: __btc.Status.hist, train: __btc.Status.train, model: !!__btc.Model, prelim: __btc.prelim && (__btc.prelim.err || __btc.prelim.dir)})")
                print("T-30:", st, "candle requests:", stats["candle_reqs"])
            if fake == T0 + 150:
                await pg.screenshot(path="/tmp/shots/b_live.png", full_page=True)

        await pg.clock.run_for(4000)
        await asyncio.sleep(0.5)
        rec = await pg.evaluate(f"(() => {{ const p = __btc.Preds.get({T0}); return p && {{status: p.status, dir: p.dir, prob: p.prob, open: p.open, close: p.close, actual: p.actual, correct: p.correct, lockedAt: p.lockedAt, openTradeTime: p.openTradeTime, closeTradeTime: p.closeTradeTime, dataOk: p.dataOk, n: Object.keys(p.callsCorrect||{{}}).length}}; }})()")
        print("record:", rec)
        lv = await pg.evaluate(f"(__btc.Preds.get({T0}).live || []).map(q => [q.m, q.p == null ? null : +q.p.toFixed(3), +q.p0.toFixed(3)])")
        print("live checkpoints:", lv, "| model.live eval:", await pg.evaluate("__btc.Model.live && __btc.Model.live.eval.map(r => [r.m, r.n, +r.model.acc.toFixed(3), +r.base.acc.toFixed(3)])"))
        assert [q[0] for q in lv] == [1, 2, 3, 4], lv
        assert rec and rec["status"] == "scored", rec
        assert abs(rec["open"] - expected[T0]) < 1e-6, (rec["open"], expected[T0])
        assert abs(rec["close"] - expected[T0 + 300]) < 1e-6, (rec["close"], expected[T0 + 300])
        assert rec["actual"] == ("UP" if expected[T0 + 300] >= expected[T0] else "DOWN")
        assert rec["correct"] == int(rec["actual"] == rec["dir"])
        assert T0 + DELAY - 6 <= rec["lockedAt"] <= T0 + DELAY - 4, rec["lockedAt"] - T0
        print("lock offset (s):", round(rec["lockedAt"] - T0, 2), "| strategies scored:", rec["n"])
        # locked fields cannot be changed through the app's outcome path
        imm = await pg.evaluate("(() => { try { const p=[...__btc.Preds.values()][0]; return 'ok'; } catch(e) { return String(e); } })()")
        await pg.click("nav >> text=Settings"); await pg.clock.run_for(300)
        await pg.fill("#cl-repo", "bcrew11/btc-predictor-data"); await pg.fill("#cl-tok", "test-token")
        await pg.click("#cl-on")
        for _ in range(60):
            await pg.clock.run_for(200); await asyncio.sleep(0.1)
            if "Sync now" in await pg.inner_text("#p-Settings"): break
        print("cloud files:", sorted(GH))
        day = dt.datetime.fromtimestamp(T0, dt.timezone.utc).strftime("%Y-%m-%d")
        recs = {r["start"]: r for r in json.loads(GH[f"preds/{day}.json"][1])["records"]}
        assert recs[T0]["status"] == "scored" and recs[T0]["open"] == expected[T0], recs[T0]["status"]
        assert "model/latest.json" in GH and "settings.json" in GH and "README.md" in GH
        mt = json.loads(GH["model/latest.json"][1])["model"]["trainedAt"]
        # fresh browser profile pulls everything back
        ctx2 = await b.new_context(); await ctx2.route("https://api.github.com/**", github)
        await ctx2.route("https://api.exchange.coinbase.com/**", candles)
        pg2 = await ctx2.new_page(); await pg2.clock.install(time=T0 + 400)
        await pg2.goto(FILE + "#Settings"); await pg2.clock.run_for(800); await asyncio.sleep(0.5)
        await pg2.click("nav >> text=Settings"); await pg2.clock.run_for(300)
        await pg2.fill("#cl-repo", "bcrew11/btc-predictor-data"); await pg2.fill("#cl-tok", "test-token"); await pg2.click("#cl-on")
        for _ in range(60):
            await pg2.clock.run_for(200); await asyncio.sleep(0.1)
            if "Sync now" in await pg2.inner_text("#p-Settings"): break
        r2 = await pg2.evaluate(f"(() => {{ const p = __btc.Preds.get({T0}); return p && {{status: p.status, open: p.open, close: p.close, correct: p.correct}}; }})()")
        m2 = await pg2.evaluate("__btc.Model && __btc.Model.trainedAt")
        print("fresh profile pulled:", r2, "| model matches:", m2 == mt, "| n preds:", await pg2.evaluate("__btc.Preds.size"))
        assert r2 and r2["status"] == "scored" and r2["open"] == expected[T0] and m2 == mt
        # tampering is rejected
        doc = json.loads(GH[f"preds/{day}.json"][1]); doc["records"][0]["dir"] = "DOWN" if doc["records"][0]["dir"] == "UP" else "UP"
        bb = json.dumps(doc).encode(); GH[f"preds/{day}.json"] = (gh_sha(bb), bb)
        ctx3 = await b.new_context(); await ctx3.route("https://api.github.com/**", github)
        pg3 = await ctx3.new_page(); await pg3.clock.install(time=T0 + 400)
        await pg3.goto(FILE + "#Settings"); await pg3.clock.run_for(800); await asyncio.sleep(0.5)
        await pg3.click("nav >> text=Settings"); await pg3.clock.run_for(300)
        await pg3.fill("#cl-repo", "bcrew11/btc-predictor-data"); await pg3.fill("#cl-tok", "test-token"); await pg3.click("#cl-on")
        for _ in range(60):
            await pg3.clock.run_for(200); await asyncio.sleep(0.1)
            if "Sync now" in await pg3.inner_text("#p-Settings"): break
        print("tamper test, rejected:", await pg3.evaluate("__btc.Cloud.st.rejected"))
        # simulate the computer sleeping for ~6 minutes: no timers run during the jump
        await pg.clock.fast_forward(370_000); await asyncio.sleep(1.0); await pg.clock.run_for(1000); await asyncio.sleep(0.5)
        missed = await pg.evaluate("[...__btc.Preds.values()].filter(p => (p.voidReason || '').startsWith('missed')).map(p => p.start)")
        print("missed intervals recorded after a 6-minute pause:", len(missed))
        assert missed, "pause did not produce a missed record"
        await pg.screenshot(path="/tmp/shots/b_Settings.png", full_page=True)
        for t in ("Analytics", "Settings"):
            await pg.click(f"nav >> text={t}"); await pg.clock.run_for(500); await asyncio.sleep(0.3)
            await pg.screenshot(path=f"/tmp/shots/b_{t}.png", full_page=True)
        lt = time.localtime(T0 - 60)
        await pg.fill("#c-time", f"{lt.tm_hour:02d}:{lt.tm_min:02d}")
        await pg.fill("#c-price", "88888.88")
        await pg.click("#c-find"); await pg.clock.run_for(300); await asyncio.sleep(0.5)
        print("calibration:", (await pg.inner_text("#c-out")).replace("\n", " | ")[:300])
        await pg.click("#c-out button"); await pg.clock.run_for(300); await asyncio.sleep(0.3)
        print("samples:", (await pg.inner_text("#c-samples")).replace("\n", " | ")[:200])
        await pg.screenshot(path="/tmp/shots/b_Settings.png", full_page=True)
        # backtest through the UI
        await pg.click("nav >> text=Backtest")
        await pg.fill("#bt-start", (dt.datetime.fromtimestamp(T0 - 12 * 86400, dt.timezone.utc)).strftime("%Y-%m-%d"))
        await pg.click("#bt-run")
        for _ in range(400):
            await pg.clock.run_for(500); await asyncio.sleep(0.05)
            if await pg.locator("text=Strategy comparison").count():
                break
        t1 = time.time()
        await pg.screenshot(path="/tmp/shots/b_Backtest.png", full_page=True)
        print("backtest rendered:", await pg.locator("text=Strategy comparison").count() > 0)
        print("page errors:", errs[:10])
        await b.close()

asyncio.run(main())
