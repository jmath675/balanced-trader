# Balanced Trader skill pack (growth profile)

A swing/momentum pack for single stocks that sits between a conservative buy-and-hold approach and an intraday day-trading pack. Not financial advice; most active traders underperform. Paper trade first.

## Rules built in
- **Single stocks only.** No index funds, broad/sector ETFs, leveraged/inverse funds, volatility products, SPACs, warrants or preferreds (VOO, SPY, QQQ, etc. are blocked in the scanner and in the risk check).
- No order is ever placed by this pack. It produces a plan and a trade ticket; you place the order yourself.
- Daily bars only. No intraday signals, no same-day round trips.

## Workflow
trend -> scanner -> exit -> backtest -> risk -> (you place the order)

| Skill | Job |
|-------|-----|
| balanced-trend | Monthly market regime + stock trend check; outputs a risk dial (1.0 / 0.5 / 0.25) |
| balanced-scanner | Scans the full single-stock universe (script) for 4 setups; ranks by relative strength, volume, nearness to highs |
| balanced-exit | Stop, targets, trailing rule, 7-day time stop, planned before entry |
| balanced-backtest | Replays rules on past daily data with out-of-sample and robustness checks |
| balanced-risk | Sizes the position, applies the dial, PASS/BLOCK checks, plain-words ticket |

## How aggressive is it?
| | Earlier "balanced" | Now "growth" (default) |
|---|---|---|
| Core / satellite split | 70 / 30 | 40 / 60 |
| Risk per trade (core / satellite) | 0.50% / 1.00% | 0.75% / 1.50% |
| Max position (core / satellite) | 12% / 6% | 15% / 8% |
| Max open risk | 4% | 6% |
| Cash reserve | 10% | 5% |
| Max positions (core / satellite) | 8 / 5 | 6 / 8 |
| Satellite time stop | 10 days | 7 days |
The old profile is still available: `python3 scripts/size.py ... --profile balanced`.

## Running the scanner (needs Python 3.8+ and internet; use your own terminal or Claude Code)
```
cd skills/balanced-scanner
python3 scripts/scan.py universe                  # builds trader/universe.txt (single stocks only)
python3 scripts/scan.py scan                      # scan everything -> trader/scan_<date>.json + .csv
python3 scripts/scan.py scan --asof 2026-11-04    # replay: only bars through that close
python3 scripts/scan.py scan --symbols NVDA,AMD   # quick test
python3 -m unittest discover -s scripts         # offline tests (synthetic data)
```
On Windows use `py` instead of `python3`. Data: Nasdaq Trader symbol lists + Yahoo Finance's unofficial chart endpoint (can lag or rate-limit; verify with your broker). The scanner does not know earnings dates: check each name.

Plan builder: `py skills\balanced-risk\scripts\plan.py trader\scan_<date>.csv --equity 10000 --test-date <day>`

Sizing example: `python3 skills/balanced-risk/scripts/size.py --ticker NVDA --equity 10000 --entry 100 --stop 94 --sleeve satellite`

## Dashboard
`py skills\balanced-backtest\scripts\dashboard.py` builds `docs\index.html`, one page with charts of every result in `trader\`
(backtests vs the S&P 500, drawdowns, paper trading, the live account's latest orders, retired experiments). Open it in a browser;
it needs internet only for the chart library. The daily GitHub job rebuilds it after each paper run.
To view it online, turn on GitHub Pages (Settings > Pages > Deploy from a branch > `main` / `/docs`). On a personal plan the
Pages site is public to anyone with the link, even when the repo is private, so only do that if you are fine with the results being public.
The page reads only `trader\` results, never brokerage exports.

## Folders
- `skills/`   editable source, one folder per skill
- `packaged/` ready-to-install .skill files (rebuild with `py packaged\build.py` after editing `skills/`)
- `tests/`    notes from replay tests

All offline tests (every skill, about 5 seconds): `py run_tests.py` from the repo root. GitHub runs them on every push
and pull request (Actions > unit tests).

## Not included yet
Broker execution (must always require an explicit yes), alerts, weekly review. Earnings and company-news (8-K) tracking exists as
research only (Addendum 26: `corp_events.py`, `event_study.py`, `earnings_watch.py`); it does not change any trade.

## One-day replay test (two steps, on your machine)
1. `python3 scripts/scan.py scan --asof <last close before the test day>`  -> trader/scan_<date>.csv
2. After the plan is locked: `python3 scripts/replay.py trader/plan_<test-date>.json`  (real bars, mechanical fills)

## Multi-day backtest (needs a full scan first, so trader\cache exists)
```
py skills\balanced-backtest\scripts\backtest.py --days 120 --end <last completed trading day, e.g. 2026-11-11>
py -m unittest discover -s skills\balanced-backtest\scripts
```
Compares growth / growth + 3% trigger cap / growth without regime dial / balanced against buy-and-hold S&P 500 and writes
results to trader\backtest\. Limits: today's stock list (survivorship bias), ~2 years of cached history (max ~240 days),
no earnings modelling, daily bars only. Use it to compare settings, not to forecast returns.
