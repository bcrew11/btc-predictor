import os as _os
# The app under test: index.html at the repo root (override with BTC_APP=file:///path/to/index.html)
APP = _os.environ.get("BTC_APP", "file://" + _os.path.abspath(_os.path.join(_os.path.dirname(__file__), "..", "..", "index.html")))
for _d in ("/tmp/shots", "/tmp/sweep"): _os.makedirs(_d, exist_ok=True)
import asyncio, json
from playwright.async_api import async_playwright
JS = r"""
(() => {
  let seed = 7; const rnd = () => { seed = (seed * 16807) % 2147483647; return seed / 2147483647 - 0.5; };
  const EX = ["coinbase", "kraken", "bitstamp", "gemini", "cryptocom"], base0 = Math.floor(Date.now() / 1000 / 300) * 300 - 60 * 300;
  for (let k = 0; k < 40; k++) {
    const rt = base0 + k * 300, ex = {}, idx = [];
    let p = 90000 + k * 7; const path = []; for (let s = -30; s <= 10; s++) { p += rnd() * 8; path.push(p); }        // common price path
    const off = {}; for (const e of EX) off[e] = rnd() * 6;                                                          // per-exchange spread
    const midAt = (e, s) => path[s + 30] + off[e];
    for (const e of EX) { ex[e] = []; for (let o = -10; o <= 5; o++) ex[e].push(Math.round(midAt(e, o) * 100) / 100); }
    for (let s = -30; s <= 10; s++) { const v = EX.map(e => midAt(e, s)).sort((a, b) => a - b); idx.push(Math.round(v[2] * 100) / 100); }
    const line = 0.5 * midAt("cryptocom", 3) + 0.5 * midAt("kraken", 3) + 1.25;                                     // planted: 2 exchanges, +3 s, +$1.25
    __btc.Lines.set(rt, {t: rt, end: rt + 300, obs: (Math.round(line * 100) / 100).toFixed(2), obsSrc: "MANUAL", win: {idx, ex}});
  }
  const m = __btc.LL.fit();
  return {n: m.n, off: m.off, adopted: m.adopted, maeBase: m.maeBase, maeL: m.maeL, b: m.b, w: m.w, cross: m.cross};
})()
"""
async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch(); pg = await b.new_page()
        await pg.route("**/*", lambda r: r.abort() if r.request.url.startswith("http") or r.request.url.startswith("ws") else r.continue_())
        await pg.goto(APP + "#Underdog"); await pg.wait_for_timeout(1500)
        r = await pg.evaluate(JS)
        print(json.dumps(r, indent=1))
        assert r["adopted"] and r["off"] == 3 and r["maeL"] < r["maeBase"] * 0.5, r
        await pg.click("nav >> text=Live"); await pg.click("nav >> text=Underdog"); await pg.wait_for_timeout(1500)
        print((await pg.inner_text("#ud-learn")).replace("\n", " | ")[:700])
        await b.close()
asyncio.run(main())
