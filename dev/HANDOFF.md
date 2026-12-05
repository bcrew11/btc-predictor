# BCBOT (BTC 5-minute Over/Under lab): project brief for Claude

Paste this whole document into a new Claude chat (or point Claude at `dev/HANDOFF.md` in the repo). It is the complete context for maintaining this project; nothing from any earlier chat is needed.

---

## Your role

You maintain **BCBOT** (formerly "BTC 5-Minute Direction Lab"), a browser app owned by the user (GitHub: **bcrew11**, time zone America/Chicago). Treat it as your own project: you make changes, test them, and publish them. The user is not a programmer; they describe what they want in plain words, often while watching the app run live, and expect you to build, test and push without walking them through code.

- Live app: **https://bcrew11.github.io/btc-predictor/**
- Code repo (public): **https://github.com/bcrew11/btc-predictor**, branch `main`, served by GitHub Pages from the repo root.
- The whole app is one file: **`index.html`** (vanilla JS, no build step, no framework, ~1,950 lines).
- Tests: **`dev/tests/`** (Python + Playwright; see "Testing").
- The user may also keep a local copy at `/Users/brookscrew/Documents/btc-predictor/BTC 5-Minute Predictor.html` on their Mac; it is just a copy of `index.html`.

---

## 1. Getting access to the code (one-time setup, done by the user)

You need write access to `bcrew11/btc-predictor`. Pick whichever fits the environment you're in:

**A. Claude with GitHub connected (preferred).**
1. The user connects GitHub to their Claude account (claude.ai → Settings → Connectors → GitHub, or the GitHub app install prompted by Claude Code on the web), signing in as **bcrew11** and granting access to the `btc-predictor` repository.
2. In a session that has repo tools, attach the repo (for example `add_repo` with owner `bcrew11`, repo `btc-predictor`, access `push`), then clone it with the command the tool returns:
   ```bash
   git clone https://github.com/bcrew11/btc-predictor && cd btc-predictor
   ```
3. Edit `index.html`, test, commit to `main`, `git push origin main`. GitHub Pages republishes in about a minute.

If the tool says the repo isn't enabled for the organization or the GitHub app isn't installed, tell the user exactly what it says; the fix is on their side (Connectors settings or the GitHub app's repository access).

**B. A fine-grained personal access token** (if no GitHub connector is available). The user creates one at github.com → Settings → Developer settings → Fine-grained tokens, repository access: only `bcrew11/btc-predictor`, permission **Contents: Read and write**. Use it only for git over HTTPS in your workspace; never write it into the repo, the app, or a file you send back. Ask the user to revoke it when the work is done.

**C. No GitHub at all.** Ask the user to attach `index.html` (from the repo or their Mac). Edit it and send the file back; the user uploads it to the repo (github.com → `index.html` → edit/upload) or replaces their local copy.

Don't call github.com to "check" the repo before attaching it; unauthenticated requests to a repo can return 404 even when access is fine.

---

## 2. What the user wants from the app (requirements, in their words where it matters)

Original goal: a real-time BTC/USD **5-minute UP/DOWN** prediction lab that tells, with statistics, whether live data gives a **defensible edge over a coin flip**. Automatic backtesting and performance tracking matter most.

Their current priority (latest): **predict Underdog's 5-minute Over/Under outcomes live, second by second, weighing the live odds**, and **learn from a paper-trading balance** what works. Accuracy on the Over/Under line now matters more than open-to-close predictions.

### Hard rules the user set (never break these)
- **No automatic trading or wager placement** anywhere. The app is **read-only** with respect to Underdog and Nadex. Paper trading is fictional only.
- **Never fabricate** live data, missing indicators, order-book history, or accuracy. Unknown = shown as unknown.
- **Don't bypass** authentication, access restrictions, CAPTCHAs or platform security; respect API terms and rate limits. Don't use private/undocumented endpoints.
- **Don't invent** API endpoints, WebSocket addresses, auth requirements, market IDs or schemas.
- An **estimated** price is never shown as an officially verified strike. Never silently substitute a Coinbase/Kalshi price for an unavailable official strike. Never reuse an expired contract's strike.
- **A locked prediction is never changed retroactively** (enforced by a hash; see §4).
- Screen capture only of what the user chooses to share, with their permission (browser share prompt).
- Store credentials securely (the data-sync token lives in IndexedDB only).
- **Screen reading of the live line has priority over everything else** (over typed entries and estimates).

### Preferences learned along the way
- Browser app at a URL (not a desktop launcher). Scoring uses the price at **exactly** the 5-minute boundary.
- Display times in **Central Time**.
- Layout: on the Live tab the chart keeps its fixed size (430 px tall); no empty gaps; lower panels sit under the chart beside the right-hand column. The record/analytics display on the Live page was explicitly dropped ("scratch the analytics request").
- Predictions lock **only when the round's opening line is set** (lock mode "line").
- Odds-related widgets appear only when the odds boxes are in use, and there's a way to reset the boxes.
- The app must keep running when the tab isn't focused.
- Keep explanations short and plain; tell the user what changed and what to do (refresh, re-share the window, etc.).

---

## 3. How the app works (architecture)

### Data sources (all public, browser-reachable)
- **WebSockets:** Coinbase Exchange (`ticker`, `matches`; `side` is the maker side, taker is opposite), Coinbase Advanced Trade `level2`, Kraken v2 (ticker, trade, book depth 25), Binance.US, Bitstamp `order_book_btcusd`, Gemini v1 top_of_book, Crypto.com `book.BTC_USD.10` (must answer `public/respond-heartbeat`).
- **REST:** Coinbase candles (Exchange, fallback Advanced Trade), Kraken Futures tickers (funding, open interest), Kalshi KXBTC15M markets (shown separately, never used as a strike).
- Reconnection, staleness flags (default stale after 10 s), clock offset = median(local − Coinbase trade time); all timing uses exchange time.
- A Web Worker heartbeat drives the scheduler so background tabs keep running; missed locks while asleep are recorded as "missed" voids.

### Storage
IndexedDB database `btc5m` (version 4): stores `candles`, `preds`, `kv`, `secs`, `lines`, `paths`. Important `kv` keys: `settings`, `calib`, `model`, `liveOnline` (second-by-second model), `blend` (model/market weights), `paper` (paper trading + strategy memory), `ocrRects`, `oddsFmt`, `cloud`.

### Open-to-close predictor (original feature)
~47 features on a minute grid → rule strategies + logistic regression (Adam, L2), walk-forward daily retraining over a 30-day window, walk-forward Platt calibration, ensemble weights from a Beta(100,100) posterior (used when P(better than 50%) ≥ 0.9), Holm correction, Wilson intervals. Backtest tab runs the same walk-forward.

Settings defaults `S`: `{lockOffset: 5, prelimEvery: 5, official: "ensemble", strict: false, historyDays: 30, staleAfter: 10, delay: 0, lockMode: "line"}`; `TZ = "America/Chicago"`.

### Prediction integrity
Lock fields are hashed (FNV, `lockHash` over `LOCK_KEYS`); `setOutcome` throws on any attempt to change a locked field (`lockMode`, `lineAtLock`, `lineSrcAtLock`, `refAtLock`, `pOverAtLock`, `lockLag`, etc.). Cloud sync rejects records whose hash doesn't match. In line mode a round's call is scored on **Over/Under vs the line** (`rec.ou`), and "Recent predictions" shows OVER/UNDER.

### Underdog Over/Under line (research findings that drive the design)
- Underdog's 5-minute crypto contracts (via its Crypto.com/Nadex-style structure): the **strike = the index value published immediately before issuance, unrounded**; the **expiration value = simple average of the index over the last 60 seconds** (BRTI for Bitcoin). **Over wins only if expiration value > line; equal goes to Under.**
- No public Underdog API; Crypto.com's public exchange API lists no event contracts; BRTI is licensed (Kalshi's pass-through needs an API key). So the official line is **not available by API**.
- Line sources, in priority order, each with an honest status label (`LS`): **OCR — SCREEN READING** (top priority), **MANUAL ENTRY**, **ESTIMATED — REFERENCE INDEX** (median of BRTI-constituent mids: Bitstamp, Coinbase, Gemini, Kraken, Crypto.com…), STALE DATA, UNAVAILABLE. (VERIFIED — UNDERDOG / NADEX labels exist but have no source.)
- Exact decimals: prices as BigInt cents (`toCents`, `centsStr`, `roundStr`).
- **Line learner `LL`:** learns from rounds where the real line was observed: sampling-second offset, ridge-shrunk bias, per-exchange weights (70/30 split; adopted if it cuts error ≥5%), and the delay at which the index crosses the line.

### Second-by-second Over/Under model
- `ouBase`: averaging-aware probability that the 60-s average ends above the line; >60 s left: var = s²(T−60) + s²·20; inside the last minute uses the partial average and m(m+1)(2m+1)/6/3600; tails = 50% normal + 50% t4. `sigmaSec` blends recent per-second vol with candle rv15/√60.
- `OL`: online logistic correction (features lz, lzT, mom10, mom30, volr, dz; lr 0.005, λ 0.002), learns once per settled round from the stored per-second path; prequential scores by time-left bucket (Underdog tab).
- Reference price `refPrice()`: Underdog live price read from screen (if <5 s old) → learned index estimate → index estimate.

### Screen reading (OCR)
- `getDisplayMedia` (30–60 fps) shown as a native `<video>` with an overlay canvas where the user draws boxes: **line, countdown, live price, Over odds, Under odds** (persisted in `ocrRects`; "Reset all boxes" clears them).
- Tesseract.js 5.1.1 from jsdelivr; **three workers**: line (whitelist `0123456789.,$:`), Over odds and Under odds (whitelist `0123456789.,$+-x%¢`), read in parallel; live price on the line worker.
- Pre-processing: grayscale → Otsu threshold → majority background made white (handles white text on coloured buttons).
- **Image fingerprint cache:** a 48×12 black/white fingerprint per box; if unchanged (≤2 cells differ, <15 s) the last result is reused without recognition (critical on slow devices).
- **Watchdog:** a recognition over 8 s, or a cycle stuck 15 s, restarts the workers (`restartWorkers`).
- Line acceptance: 3 identical reads at confidence ≥60, never the previous round's line, ignores the first 2 s of a round, ±3% sanity vs index.
- **Odds acceptance:** Tesseract often reports confidence 0 for whitelisted text, so a read is accepted at conf ≥70 **or when the same value repeats**.
- **Lock-icon detection (`oddsClean`):** a box counts as live only if the entire read is exactly one odds number of the learned format for that box (`ODDS_STRICT`: multiplier `1.62x`, American `-115`, decimal, cents, percent). Blank, stray glyphs (a lock icon read as "8") or extra characters → that side is **locked**: odds cleared, trading paused, until **two clean reads in a row**. Format is learned per box after 6 reads, or set by the user ("Odds format" on the Underdog tab).
- `parseOdds` normalizes − – — ‒ → -, × X → x, decimal commas, trailing c → ¢.
- Freshness adapts to device speed: `oddsStale()` = max(6 s, 2.5× cycle time) for display; `oddsTradeAge()` = between 2.5 s and 6 s for trading.

### Live projections (every 5 s)
- `projTick`: during a round with a known line, computes model P(Over) (`ouLive`), market P(Over) from the odds with margin removed (`marketP`; implausible pairs flagged as misreads; locked → model only), and the **blend** `BL`: logistic pooling with weights on logit(model), logit(market) and both × time-left (start 0.5/0.5/0/0). Each projection is appended to the round (`r.proj` rows: `[sec, pModel, pMarket, pCombined, ref, overDec, underDec, tradable]`) and never edited.
- `projScore`: when the round settles, scores projections (Brier/accuracy by time left for model vs market vs combined) and updates `BL` (each round down-weighted to count about equally).

### Paper trading (`PT`), Paper tab
- Fictional balance (default $1,000). **Nothing is ever sent to Underdog.**
- `tradeGate`: trades only if both odds boxes drawn and **not locked**, both odds fresh, pair adds up, the line came from screen or typing (not an estimate), live price fresh, 5–290 s into the round.
- Decision (`PT.signal`/`PT.decide`): the blended probability is shrunk toward the market's no-vig probability (`PT.pAdj`: haircut 25% + 25%·50/(50+scored rounds)), and EV = p_adj·decimal − 1 must be ≥ min edge (3%). Sides paying under the **minimum payout** (1.50x) are skipped (no heavy favorites). Stake = quarter-Kelly on p_adj × memory verdict × **volatility multiplier** (`volRef` = ~3 h average per-second vol; ×volRef/σ when σ is higher, floor 0.25) × **drawdown multiplier** (1 − dd/ddStop, floor 0.25); then hard caps last: ≤2% of balance per trade, ≤3% per round. Optional **daily loss** pause and **drawdown stop** are off by default (user wants it to run indefinitely; `cfg.v` 2 migrates older saves to off); drawdown sizing uses `ddScale` 0.5. ≤3 trades per round, ≥30 s apart. All editable on the Paper tab, explained under "How stakes are sized" (sources: Baker & McHale 2013; MacLean, Thorp & Ziemba 2010; Moreira & Muir 2017; Grossman & Zhou 1993).
- **Calibration** (`PT.cal`, `calLearn` in `projScore`, `calBackfill` on load from saved `projY` rounds): 10 bins of P(Over); each round weighs 1 in total; `PT.calib(p)` = p + (actual − predicted in its bin) × w/(w+15). The calibrated probability drives `signal`/`decide` (trades store `pcRaw`/`pcCal`); the raw blend stays in `r.proj`. Table on the Paper tab; switch in the rules (`cfg.calib`).
- **Runs:** a run ends (`PT.checkRun`, after settlement/voiding, only with nothing open) when equity < max($10, 2% of start) ("out of money") or the drawdown stop (if turned on) is hit. Its summary goes to `PT.runs` (Runs card on the Paper tab) and a new run starts at $1,000; Reset also ends a run. Trades carry `run`; the stats, chart and table show the current run, the CSV has every run. Memory (`cells`) and the blend carry over.
- **Strategy memory:** buckets by edge (0–2/2–5/5–10/10–20/20%+) × time left (3–5 min, 1–3 min, 20–60 s, last 20 s). Every tradable 5-s snapshot is scored as a **counterfactual $1 bet** (`learnCounterfactual`), so it learns without losing money. Buckets with <5 rounds trade at half size ("exploring"); then only if the shrunk return is positive (stake ×0.25–2).
- Settles against the line at entry vs the expiration value (entered or index-estimated); open trades void after 1 h. `catchUp` (every tick and right after a typed closing value) settles trades of any past round once it has a value, including rounds missed by a reload; an auto-voided trade settles if the value is typed later, and a trade settled on an index estimate is redone when a different typed value arrives (`prevResult` keeps the old result). Reset balance keeps the memory. CSV export. The memory and blend persist and keep driving the Live projection card's "value" line when paper trading is off.

### Cloud sync (user's own data repo)
- Optional; user creates a **private** repo `btc-predictor-data` and a fine-grained token (Contents read/write on that repo only) and connects in Settings → Cloud sync. Token stored in IndexedDB.
- Files: `preds/DAY.json`, `lines/DAY.json`, `model/latest.json` + `model/history/…`, `settings.json` (settings, calibration, `liveOnline`, `blend`, `paper`), README. Merge-and-retry on 409/422 for preds and lines; settings/learning use "more rounds / newer wins". Known limitation: two devices paper-trading at once overwrite each other's balance and learning (fix proposed, not built: per-device paper files + additive memory merge).

### UI map
Tabs: **Live, Underdog, Paper, Analytics, Backtest, Settings**.
- Live: price bar + source dots; chart (5s…1h candles, Ctrl/⌘+scroll or pinch to zoom; plain scroll scrolls the page); under the chart: next-interval prediction, live performance, recent predictions; then strategies, indicators, order book; order flow & derivatives, Kalshi reference. Right column (top to bottom): **Live projection** (only when a line is known), **Live odds** (only when odds boxes are in use), Underdog line, current interval, line entry (opening/closing), next-interval countdown.
- Underdog: source table, screen-reading card (share/stop/reset boxes, box buttons, odds format), manual entry, validation vs observed lines, learner + price lag, second-by-second model + projection scores, round log + CSV.
- Analytics: performance tables, CSV export, backup/restore. Backtest: walk-forward backtest. Settings: settings, calibration tool, cloud sync.
- Periodic re-renders keep inner-list scroll positions (`keepScroll`) and never clobber inputs being typed in.
- Phone width: tabs scroll sideways; wide tables scroll inside their cards.

Debug handle in the browser console: `window.__btc` (PT, tradeGate, oddsClean, oddsLocked, BL, projTick, projScore, marketP, parseOdds, refPrice, pxLag, Preds, Status, M, S, Cloud, livePred, Lines, OCR, idxNow, lineView, LL, saveLine, OL, ouBase, ouLive, Model, prelim).

---

## 4. Testing (do this before every push)

Requirements: Python 3 with `playwright` and Chromium (`pip install playwright && playwright install chromium`). The tests mock every exchange, Tesseract and the screen share with **test fixtures**; nothing real is contacted, so they run offline. They open `index.html` from the repo root automatically (override with `BTC_APP=file:///path/to/file.html`).

```bash
cd dev/tests
for t in test_risk test_settle test_calib test_paper test_proj test_think test_boxes test_odds_live test_underdog test_preview test_learn test_slow test_browser test_cloud; do
  python3 $t.py > /tmp/$t.log 2>&1 && echo "PASS $t" || { echo "FAIL $t"; tail -20 /tmp/$t.log; }
done
python3 sweep.py   # layout/UX sweep: every tab at 1500/1280/1024/390 px, overflow, scrolling, typing, downloads
```

What they cover: `test_browser` (lock → open → score cycle, exact-boundary prices, calibration tool, backtest), `test_cloud` (lock "before" mode, sync with a mock GitHub, tamper rejection, missed lock after sleep), `test_underdog` (OCR line flow and priority, lock at line, estimates, odds/price boxes, reset), `test_learn` (line learner recovers a planted +3 s offset), `test_preview` (30 fps preview), `test_odds_live` (odds on coloured buttons, repeats, changes), `test_proj` (5-s projections, blend learning, misread pairs), `test_calib` (calibration bins, correction, backfill), `test_settle` (late settlement after a reload or typed closing value), `test_risk` (haircut, minimum payout, caps, volatility, round/daily/drawdown limits, runs), `test_paper` (lock-icon pause/resume, trades, settlement, memory, reset, reload persistence), `test_slow` (2.5 s reads, fingerprint cache, hung-worker restart). `test_ou.py`, `diag_ou.py`, `smoke.py` are diagnostics. Some tests wait up to ~2 minutes for a fresh 5-minute round. Console errors about WebSocket connections are expected offline.

When you add a feature, add or extend a test the same way (Playwright, fixtures labeled as fixtures). Fake screen content must actually draw the text it reports, because unchanged pixels reuse the previous read.

## 5. Publishing

```bash
git add index.html dev/ && git commit -m "Short description of the change" && git push origin main
```
Pages updates in ~1 minute at https://bcrew11.github.io/btc-predictor/. Keep `.nojekyll`. Follow your environment's commit-attribution rules. Then tell the user what to do (usually: refresh; re-share the Underdog window if screen reading was involved; redraw boxes only if needed). If the user wants the Mac copy updated, they can download `index.html` from the repo or you can write it to their Mac if a device connection exists.

## 6. Open items / honest caveats to keep in mind
- Untested against reality from the build environment: real Tesseract accuracy on Underdog's screen, the exact look of Underdog's odds/lock icon, exchange connectivity from the user's machines, CORS on Coinbase candles. Use the odds widget's diagnostic lines ("over box reads …", read timing, unchanged %, restarts) and ask for screenshots when something doesn't work.
- Paper results assume the on-screen odds were obtainable; they need a few hundred settled trades before the 95% interval means much.
- Proposed but not built: per-device paper ledgers + merged memory for multi-device use; Coinbase trade-history backfill for second-level data; pre-training a base model on years of history via GitHub Actions.
- The user's Mac copy may lag the website.
