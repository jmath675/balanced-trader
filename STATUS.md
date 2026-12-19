# balanced-trader STATUS (as of 2026-11-25, v7)

Attach this file (or skills.zip) to a new chat and say "continue from STATUS.md".

## User / setup
- Windows, runs scripts locally from a `balanced-trader` folder (folders: `skills\`, `trader\` = data, cache, outputs).
- On a credit cap: keep replies lean; scripts write reports to files; user sends `report.txt` / `summary.csv`, not screen text.
- Deliver updates as a skills-only zip (`skills.zip`); user copies it over `skills\` and keeps `trader\`.
- Goal: single stocks only (no ETFs/index funds), maximize profit; less aggressive than intraday day trading
  (modeled on github.com/Jakeschincariol/day-trader-skill, MIT). Honest testing: pre-register, compare to controls and S&P 500.

## Market data cache (2026-12-18)
- `data/` holds S&P 500 daily since 1927, other indexes, rates, ETFs and 31 FRED series, refreshed nightly by the `market data` job.
  Read `data/SUMMARY.md` first; load series with `marketdata.py` (README section "Market data cache") instead of downloading.

## Skills (5 folders)
- balanced-trend: regime dial from S&P 500 vs 200-day average (1.0 / 0.5 / 0.25).
- balanced-scanner: `scan.py universe`, `scan.py scan [--asof --range 5y --refresh]`; 4 daily setups:
  trend_pullback, momentum_leader (core); momentum_breakout, oversold_bounce (satellite). ETF filter, min ATR 1.5%. `earnings.py` (SEC EDGAR dates -> trader/earnings.json).
- balanced-exit: exit rules (satellite: half at 2R, trail 10-day low, 7-session time stop; core: trim 1/4 at 3R, exit next open after close < 50-day avg).
- balanced-risk: `size.py`, `plan.py` (scan CSV -> locked plan; `--odds`). Growth profile: 40/60 core/satellite, risk/trade 0.75%/1.5%,
  caps 15%/8%, open risk 6%, cash 5%, max positions 6/8. Balanced profile: 70/30, 0.5%/1.0%, 12%/6%, 4%, 10%, 8/5.
  Daily limits: growth 3% loss / 3 entries; balanced 2% / 2. Override: CLI > env TRADER_DAILY_LOSS_LIMIT_PCT, TRADER_MAX_TRADES_PER_DAY > trader/config.json > default. 0 = off.
- balanced-backtest: `backtest.py` (portfolio sim of the setups, configs growth/gapfilter/confirm/runner/combo/earnings; limits applied;
  `--daily-loss-limit-pct 0 --max-trades-per-day 99` = old behaviour), `momentum.py`, `earnings_drift.py`, `odds.py` (per-trade Monte Carlo
  from last 250 daily candles + history replay + base rate), `metrics_extra.py`, `replay.py`. PREREGISTERED.md holds all rules (Addenda 1-4).
- Tests (offline): `py -m unittest discover -s skills\balanced-risk\scripts` (11) and `...\balanced-backtest\scripts` (51).

## Results so far (2022-11-30 -> 2026-11-20, $10k, S&P 500 = +74.6%, maxDD -18.9%)
- Short-term setup family: all 6 configs lost money (-$230 to -$1,865); every expectancy interval spans zero. H5 earnings filter FAILED. Retired as "no demonstrated edge".
- Momentum (Addendum 3): mom20 +38.8% vs control ew +38.5%; better before the 2026-06-04 split, not after/full; active +0.66%/mo, CI [-2.15, +3.44];
  maxDD -50.7%, beta 2.13, alpha -11.3%. mom20_regime -21.6%. No demonstrated edge.
- Judged not useful: 10-year run, social media monitoring (low value), market-cap weighting (copies the index).

## Next (pending user runs)
1. `py skills\balanced-backtest\scripts\momentum.py --days 0 --end 2026-11-20` -> send trader\momentum\report.txt
   (adds dvw, mom20_l500 vs ew500; pass rule in Addendum 4).
2. `py skills\balanced-backtest\scripts\earnings_drift.py` -> send trader\earnings_drift\report.txt
   (UP group, before split: 100+ events, mean abnormal > 0, CI excludes zero).
3. Judge results strictly by Addendum 4. A pass = paper-trade forward test only, not real money.
   If nothing passes: the honest recommendation is that no tested strategy beat simple index exposure.

## Known caveats
Survivorship bias (today's stock list), no taxes, daily bars only, EDGAR filing dates are a proxy for earnings dates.

## Research only: company moves + earnings (Addendum 26, added 2026-12-14)
- `py skills\balanced-scanner\scripts\corp_events.py` (SEC: every 8-K item, quarterly EPS, share counts; needs the SEC user agent like earnings.py)
- `py skills\balanced-backtest\scripts\event_study.py` -> trader\events\report.txt (13 event families vs the market, rule in Addendum 26)
- `py skills\balanced-backtest\scripts\earnings_watch.py` -> trader\events\watch.md (held stocks: last/next-estimated report, last EPS surprise, recent 8-Ks)
- Or run the manual GitHub job "research - company moves and earnings" (needs repo secret SEC_USER_AGENT).
- Nothing here changes paper, live or orders. A candidate only earns a new pre-registered overlay test.

## Research only: open-source GitHub traders (Addendum 28, 2026-12-15)
- `py skills\balanced-backtest\scripts\ghtraders.py --out-dir trader10 --etfs "..."` (or the research GitHub job) -> trader\research\ghtraders_10 / _5.
- Clenow (Stocks on the Move, Trading Evolved) and je-suis-tm/quant-trading indicators (MACD, SAR, AO, RSI), standalone and as tweaks to the core.
- Result: none beats the live core (10y +602.3%, 5y +219.7%). Inverse-volatility weights cut drawdown ~3-6 points but cost 46-100 points of return.

## Research only: university ideas (Addendum 29, 2026-12-15)
- `academic.py` (or the research GitHub job) -> trader\research\academic_10 / _5. Ken French factors are downloaded in the job.
- 52-week-high ranking and frog-in-the-pan both lose to the live core (o_hi52 -16.7% 10y; o_fip +405.7% vs +638.9%).
- Core's factor alpha: +11.6%/yr (t 2.6) over 10y, an upper bound because of survivorship. Deflated Sharpe vs the S&P 0.09 (10y) /
  0.16 (5y): not significant after ~100 tries. Trust the forward record over the backtests. Nothing adopted.

## Research only: sub-strategies as sleeves by market regime (Addendum 34, 2026-12-15)
- `py skills\balanced-backtest\scripts\regime_sleeves.py run --out-dir trader10 --core trader10\grid2\equity.csv` (or the research GitHub job) -> trader\research\sleeves34_10 / _5, verdict in sleeves34\verdict.txt.
- 9 sleeves (mom10, week's losers, crash dips, pre-earnings, news gaps, IPOs, small, mega, high beta) x 4 regimes (always, VIX > 25, S&P 10% off its high, S&P < 200-day), 20% of the book.
- Nothing helps all the time. Two pass the rule only when the S&P is 10%+ off its high (high-beta / week's losers: about +60 points over 10y, +16-21 over 5y), but the deflated Sharpe says it could be luck (three rebounds carry it). Pre-earnings, news gaps, IPOs and small caps hurt in every regime.

## Research only: overnight round, Addendum 35 (2026-12-15)
- `regime35.py` (stock sleeves x 8 market indicators), `longhist.py` (sector funds and the S&P since 1999), `news_vol.py` (GDELT Iran news vs XLE/XOP).
- Best new idea: when the S&P is 10%+ off its high, wait for fear to fade (VIX 20% below its 20-day high) or the S&P to close above its 10-day
  average before buying beaten-down stocks/sectors. Sector-fund version passes over 27 years (in-regime interval above zero), stock versions pass
  10y and 5y; all fail the deflated-Sharpe luck check. Buying at the VIX spike itself hurt everywhere.
- Iran news: no link to next-week energy volatility or returns (the move happens the same day); data gap 2025-06 -> 2026-11.

## Research only: five regime follow-ups, Addendum 39 (2026-12-16)
- `ideas39.py longrun/corerun/judge` (or the research GitHub job) -> trader\research\ideas39*, verdict in ideas39\verdict.txt. Pass rule v2 in `regime_sleeves.judge_row_v2`.
- No candidate. Worst sectors held always hurts next to the core (10y ~+486-535% vs +601.7%). Defensive cushion cuts drawdown 3-4 points but costs ~22% of return.
- Tightening tilt in stocks (staples/health/energy after a first Fed hike or high inflation): 10y +693.8% vs +601.7%, 5y +226.2% vs +219.7%, but misses the 5y first half (90.0% vs 93.7%) and DSR says it could be luck.
- Cyclicals after inflation peaks pass the fixed rule but lose in one of the three long-history episodes. The pass rule fix changes only that verdict; dollar_surge still lacks 5y evidence.

## Research only: position sizing and partial trades (Addendum 40, 2026-12-16)
- `py skills\balanced-backtest\scripts\sizing.py --out-dir trader10 ...` (or the research GitHub job) -> trader\research\sizing_10 / _5.
- Live core holds 20 picks in equal slices (dial / 20), rest in VOO; weekly trades go straight back to equal.
- Result: nothing passes. Near miss `z_rank` (rank-weighted, top pick ~9.5%): 10y +671.5% vs +593.3%, 5y +243.9% vs +219.7%, better
  Sharpe and drawdown, but trails in the 5y first half. All slicing lines (part-way moves, scale-in, scale-out, let winners run,
  rebalance band) lose 15-120 points; fewer trades save far less in costs than the slower moves give up.
## Research only: recessions, crashes and calling the upturn (Addendum 41, 2026-12-18)
- `py skills\balanced-backtest\scripts\recovery.py` (downloads ^GSPC daily since 1927 and FRED series once to trader\recovery\data)
  -> trader\recovery\report.txt, bears.csv, drawdowns.csv, recessions.csv, signals.csv.
- Averages: post-war bear -28.5%, ~12 months down, ~15 months back to the old peak; recessions median 10 months. Stocks bottom a
  median 5 months before the recession ends; claims peak ~1 month before; unemployment peaks ~3 months after.
- Calling the swing: nothing passes. Every signal pays 15-33% over the exact low. A trend turn (close > 200-day, or month-end >
  10-month average) pays about the same as blind buying at -20% but with ~-6% further loss instead of ~-17%. Nothing adopted.
