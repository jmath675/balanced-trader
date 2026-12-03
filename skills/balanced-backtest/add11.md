
## Addendum 11 (2026-12-01): buy-the-dip analyzer, SHADOW ONLY (written before any run on real data)
Script: `scripts/dips.py`. It never feeds the paper tracker; it is tracked alongside it.
- Universe each month: top 500 by 50-day dollar volume at the prior month-end (same filters as momentum.py).
- Event: 5-session close-to-close drop of 10% or more. `dip_leader` = event in a top-100 residual-momentum name (prior month-end);
  `dip_any` = any of the 500 (control). One event per stock per 20 sessions.
- Trade: buy next open, sell at the close 20 sessions later; 10 slots of 10%; idle money in the S&P; 0.05% per side.
- Window 2022-11-30 -> 2026-11-20 (before/after split 2026-06-04 reported from events.csv).
- PASS for dip_leader: 95% bootstrap interval (by month) of the mean 20-session excess return vs the S&P is above zero
  AND its Sharpe beats the S&P. Passing does NOT enable it; it would need its own forward record from `dips.py scan`/`review`.
- News: headlines are logged forward only (no free history), so no claim is made about whether news improves dip picks until
  at least 100 logged dips have 20 sessions of prices.
