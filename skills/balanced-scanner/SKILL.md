---
name: balanced-scanner
description: Scan the whole US stock universe (thousands of single stocks, never ETFs or index funds) on daily charts for momentum and trend setups, tagged to a core or satellite sleeve, and return a ranked shortlist with triggers and stop levels. Use whenever the user asks what to buy, wants stock ideas, setups, breakouts, momentum leaders, swing trades or a scan of the market, mentions core/satellite or a growth strategy, or wants to run the scanner, even if they don't say "scanner".
---

# Balanced Scanner (growth profile)

The idea step of the pack: **trend -> scanner -> exit -> backtest -> risk**. It finds candidates; it never places orders and never says "buy now".

## Hard rule: single stocks only
Never recommend index funds, broad-market ETFs, sector/thematic ETFs, leveraged or inverse funds, volatility products, crypto trusts, closed-end funds, SPACs, warrants, units or preferreds (VOO, SPY, QQQ, VTI, IVV, DIA, IWM, TQQQ and the like). The user wants individual stocks with more upside than a market-cap-weighted index. The script enforces this twice: the ETF flag in the Nasdaq Trader symbol lists, and a blocklist. If the user names a fund anyway, say it is excluded under their rule instead of analysing it.

## How "thousands of charts" works
Claude does not read thousands of charts. A stdlib Python script does, then Claude reads the ranked output. Needs Python 3.8+ and internet (Claude Code or the user's own terminal; the chat sandbox usually has no network):

```
python3 scripts/scan.py universe                  # ~single-stock universe from Nasdaq Trader lists
python3 scripts/scan.py scan                      # scans all, writes trader/scan_<date>.json and .csv
python3 scripts/scan.py scan --asof 2026-11-04    # replay: only bars up to that close
python3 scripts/scan.py scan --symbols NVDA,AMD   # quick test on a short list
```
First full run takes a while (it is polite to the free data source and caches per symbol; reruns are fast). Data is Yahoo Finance's unofficial chart endpoint and can lag or rate-limit: verify with the broker before acting. If no script can run, fall back to a watchlist of at most ~30 tickers using whatever real data is available, say so, and never invent prices or indicator values.

## Filters applied before any setup
Price at least $5, 50-day average volume at least 500k shares and $15M per day, ATR under 10% of price, at least one year of history. Relative strength (RS) is the stock's 6-month return ranked as a percentile against every liquid stock scanned, which is why scanning the whole universe matters.

## The four setups (daily bars)
| Setup | Sleeve | Tier | Fires when |
|-------|--------|------|-----------|
| trend_pullback | Core | A | Above a rising 200-day, 50-day above 200-day, price within 3% of the 50-day, RSI(14) 35-60, RS 60+ |
| momentum_leader | Core | A | RS 90+, above rising 50 and 200-day, positive 12-1 month return, within 10% of the 52-week high, not over 15% above the 50-day |
| momentum_breakout | Satellite | B | Closes above the prior 20-day high on 1.5x average volume, closes in top 30% of the day's range, within 15% of the 52-week high, RS 60+ |
| oversold_bounce | Satellite | C | Above a rising 200-day, RSI(2) under 10, RS 40+, not more than 15% below the 50-day |

Tiers are evidence strength (see balanced-trend): A rests on slow trend persistence, B has mixed evidence and needs a backtest before sizing up, C is weakest and gets the smallest size. Subjective patterns (head-and-shoulders, Fibonacci, etc.) are deliberately not used.

## Profile: more aggressive than the earlier version, far less than a day-trading pack
More names, a bigger satellite sleeve, higher risk per trade and shorter time stops (see balanced-risk and balanced-exit). Still daily bars, no intraday signals, no same-day round trips, a few new entries per day at most, and the regime dial can cut or pause new buys.

## Regime gate
Run balanced-trend first (or ask for the current regime). CAUTION: only Tier A and the cleanest Tier B. RISK-OFF: Tier A watchlist only, new buys paused by the dial. Print regime and dial at the top of the results.

## Reading the output
Take the JSON/CSV the script wrote (or have the user paste it). Show at most 8 names overall, mixing sleeves sensibly. For each: symbol, setup, sleeve/tier, as-of date, close, trigger, suggested ATR stop and swing low, RS, volume ratio, distance from the 52-week high, and watch-outs. The script does not know earnings dates: look each name up and flag any report inside the holding window. Mention sector concentration if several names share one; `trader/sectors.json` also tags Cybersecurity and Biotech names under "industry" (run `sectors.py --industries-only` to refresh it offline), so call out a cluster of either theme too. If nothing qualifies, say so; an empty list beats a forced pick.

## Boundaries
Not financial advice; most active traders underperform. Single stocks are riskier than index funds and can gap past stops.

## Replay mode (point-in-time testing)
When the user gives an "as-of" date (e.g. "before the open on 11/5"), run the scan with `--asof <prior close date>`; the script discards every bar after it. Use only news timestamped before the cutoff, write the plan down before looking at any later prices, and discard anything dated after. Say clearly if any data could not be obtained point-in-time; never fill gaps from memory or hindsight.

## Scoring a replay
After the plan is locked, write it as `trader/plan_<test-date>.json` (format in `scripts/replay.py`) and run `python3 scripts/replay.py trader/plan_<test-date>.json`. It fetches the real daily bar for that date and applies fill rules mechanically (stop assumed to hit first if a bar touches both stop and target; gaps through the stop fill at the open). Report its output as-is rather than adjusting the plan.

## Earnings dates
`python scripts/earnings.py --user-agent "Your Name you@example.com"` downloads about 6 years of historical earnings dates from SEC EDGAR (8-K Item 2.02) into `trader/earnings.json` (resumable, about 8 requests/second, SEC requires the identifying user-agent). It is used by the backtest. It is history, not a forward calendar: before any live entry, check each name's next report date with the broker or company site.
