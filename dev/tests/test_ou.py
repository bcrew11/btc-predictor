import os as _os
# The app under test: index.html at the repo root (override with BTC_APP=file:///path/to/index.html)
APP = _os.environ.get("BTC_APP", "file://" + _os.path.abspath(_os.path.join(_os.path.dirname(__file__), "..", "..", "index.html")))
for _d in ("/tmp/shots", "/tmp/sweep"): _os.makedirs(_d, exist_ok=True)
import asyncio, json
from playwright.async_api import async_playwright
JS = r"""
(phi) => {
  const OL = __btc.OL; let seed = 11; const rnd = () => { seed = (seed * 16807) % 2147483647; return seed / 2147483647; };
  const gauss = () => { const u = rnd() || 1e-9, v = rnd(); return Math.sqrt(-2 * Math.log(u)) * Math.cos(2 * Math.PI * v); };
  OL.w = [1, 0, 0, 0, 0, 0]; OL.b = 0; OL.n = 0; OL.rounds = 0; OL.buckets.forEach(b => Object.assign(b, {n: 0, bm: 0, bb: 0, bo: 0, am: 0, ab: 0, ao: 0}));
  let p = 90000, r = 0;
  for (let k = 0; k < 1500; k++) {
    const path = [], sig = 1e-4 * (0.6 + rnd());                 // volatility varies by round
    const line = p;                                               // line = index at the round start
    for (let i = 0; i < 300; i++) { r = phi * r + Math.sqrt(1 - phi * phi) * gauss() * sig; p *= Math.exp(r); path.push(Math.round(p * 100) / 100); }
    const ev = path.slice(240, 300).reduce((a, b) => a + b, 0) / 60;
    OL.learnRound(path, line.toFixed(2), ev.toFixed(2), sig * 1e4 * Math.sqrt(60));
  }
  return {w: OL.w.map(x => +x.toFixed(3)), b: +OL.b.toFixed(3), buckets: OL.buckets.map(b => ({k: b.k, n: b.n, old: +(b.bo / b.n).toFixed(4), base: +(b.bb / b.n).toFixed(4), learned: +(b.bm / b.n).toFixed(4)}))};
}
"""
async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch(); pg = await b.new_page()
        await pg.route("**/*", lambda r: r.abort() if r.request.url.startswith("http") else r.continue_())
        await pg.goto(APP + ""); await pg.wait_for_timeout(1500)
        for phi, name in ((0.0, "pure random walk"), (0.3, "planted momentum (phi=0.3)")):
            r = await pg.evaluate(JS, phi)
            print(f"\n{name}: weights {r['w']} b {r['b']}")
            for x in r["buckets"]: print(f"  {x['k']:14s} n={x['n']:5d}  old {x['old']:.4f}  baseline {x['base']:.4f}  learned {x['learned']:.4f}")
        await b.close()
asyncio.run(main())
