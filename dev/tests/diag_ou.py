import os as _os
# The app under test: index.html at the repo root (override with BTC_APP=file:///path/to/index.html)
APP = _os.environ.get("BTC_APP", "file://" + _os.path.abspath(_os.path.join(_os.path.dirname(__file__), "..", "..", "index.html")))
for _d in ("/tmp/shots", "/tmp/sweep"): _os.makedirs(_d, exist_ok=True)
import asyncio
from playwright.async_api import async_playwright
JS = r"""
(useTrueSig) => {
  let seed = 5; const rnd = () => { seed = (seed * 16807) % 2147483647; return seed / 2147483647; };
  const gauss = () => { const u = rnd() || 1e-9, v = rnd(); return Math.sqrt(-2 * Math.log(u)) * Math.cos(2 * Math.PI * v); };
  const bins = {}; let p = 90000;
  for (let k = 0; k < 1500; k++) {
    const sig = 1e-4 * (0.6 + rnd()), line = p, path = [];
    for (let i = 0; i < 300; i++) { p *= Math.exp(gauss() * sig); path.push(p); }
    const ev = path.slice(240, 300).reduce((a, b) => a + b, 0) / 60, y = ev > line ? 1 : 0;
    for (const i of [60, 150, 210]) {
      const T = 299 - i, ref = path[i];
      const s = useTrueSig ? sig * 1e4 : __btc_sigmaSec(path.slice(Math.max(0, i - 120), i + 1), sig * 1e4 * Math.sqrt(60)).sig;
      const pb = __btc.ouBase(line, ref, T, s, 0, null).p, key = i + ":" + Math.min(9, Math.floor(pb * 10));
      (bins[key] = bins[key] || [0, 0, 0]); bins[key][0]++; bins[key][1] += y; bins[key][2] += pb;
    }
  }
  return Object.entries(bins).filter(([, v]) => v[0] > 80).map(([k, v]) => `${k} n=${v[0]} pred=${(v[2] / v[0]).toFixed(2)} actual=${(v[1] / v[0]).toFixed(2)}`);
}
"""
async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch(); pg = await b.new_page()
        await pg.route("**/*", lambda r: r.abort() if r.request.url.startswith("http") else r.continue_())
        await pg.goto(APP + ""); await pg.wait_for_timeout(1200)
        # expose sigmaSec through a tiny shim (it's block-scoped in the app)
        for ts in (True,):
            for line in await pg.evaluate(JS, ts): print(line)
        await b.close()
asyncio.run(main())
