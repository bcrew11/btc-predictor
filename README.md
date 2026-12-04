# BTC 5-Minute Direction Lab

A browser-only research tool that predicts whether BTC/USD will close each clock-aligned 5-minute interval UP or DOWN. It locks each prediction a few seconds before the interval, scores it on the Coinbase price at the exact boundary, and backtests every strategy walk-forward against coin-flip baselines.

**Live:** https://bcrew11.github.io/btc-predictor/

- Live data comes straight from public exchange feeds (Coinbase, Kraken, Binance.US) in your browser.
- Predictions, history and models are stored only in your own browser (IndexedDB).
- No trading or wagering of any kind.
