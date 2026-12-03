---
name: balanced-backtest
description: Test a trade setup against a stock's own past daily price history to see how often it worked, the average win and loss, and the expectancy, before risking money. Use whenever the user asks whether a setup actually works, wants odds, a backtest, historical hit rate, a reality check on a trade idea or exit plan, or asks "has this worked before on this stock".
---

# Balanced Backtest (reality check)

Replay the exact entry and exit rules from balanced-scanner and balanced-exit on the stock's own history, and report honest odds. The point is to catch ideas that sound good but have no track record, not to justify a trade already decided on. A "coin flip" verdict is a useful answer.

## Inputs
- The setup definition (entry trigger) and the exit plan (stop, targets, time stop), written as rules a computer could follow.
- Daily OHLC history: ideally 3+ years. Use a data tool or script if available; otherwise ask the user to paste or upload a CSV. Never fabricate history. If you only have a few months, say the sample will be too small to trust.

## Method
1. Walk forward through the history day by day. When the entry rule fires, enter at the next day's open (not the same-day close, which isn't achievable).
2. Apply the exit rules in order: stop, targets, trailing rule, time stop. If a single daily bar touches both the stop and a target, assume the **stop hit first** (the conservative choice).
3. Record each trade's result in R multiples (profit divided by initial risk).
4. Subtract a simple cost allowance (e.g. 0.05R per trade for slippage and fees) and say you did.
5. If a script is available, compute these numbers in code rather than by hand. Show or save the code so the user can re-run it.

## Report
- Number of signals (n), win rate, average win in R, average loss in R, **expectancy** (average R per trade), worst losing streak, and largest loss.
- If a bootstrap is available, resample the trade results 5,000-10,000 times and report the 5th-95th percentile range of total R over the next 20 trades.

## Verdict rubric
- n under 20: **Insufficient evidence.** Say so; don't draw conclusions.
- Expectancy near zero (between about -0.1R and +0.1R): **Coin flip.** The setup has no demonstrated edge on this stock.
- Expectancy above about +0.2R with n of 20 or more: **Supports the idea**, with caveats.
- Negative expectancy: **Skip or rework** the rules.

## Always state the limits
This is in-sample: the past 3 years may not resemble the next 3, rules can be accidentally fit to what already happened, and a stock that survived to today flatters the result. A positive backtest raises confidence slightly; it never guarantees anything. Not financial advice.

## Next step
If the verdict is acceptable, hand to balanced-risk to size the position.

## Guardrails against fooling yourself
Studies of technical rules show how easily a backtest flatters a rule: many rules that looked profitable in old data faded in later data, and testing many variations until one wins finds luck. Apply these every time:

1. **Out-of-sample split.** Fit or choose rules on the first ~60% of history; report results on the untouched last ~40% separately. If the second half is much worse, say the edge likely isn't real.
2. **Parameter neighbors.** Re-run with nearby settings (e.g. 40, 50 and 60-day MA instead of only 50). A real edge survives small changes; a lone spike in one setting is a red flag.
3. **Count your tries.** Report how many variations were tested. More tries means the best result is less trustworthy.
4. **Beat the benchmark.** Compare against buy-and-hold on the same stock or index over the same dates, on both return and worst drawdown. A rule that only matches buy-and-hold with extra effort has no edge. A rule that gives similar returns with a much smaller drawdown may still be useful; say that.
5. **Many stocks beat one.** If possible, test the same rule across a basket of similar stocks. One stock yields few signals and misleading luck.
6. **Costs and gaps.** Keep the cost allowance, and assume stops can fill past their price on gaps.

Add a line to the verdict: "Robustness: passed / mixed / failed" with a one-sentence reason.

## Replay mode (point-in-time testing)
When the user gives an "as-of" date/time for a historical test (e.g. "before the open on 11/5"), act as if that moment is now:
- Use only data and news **timestamped before the cutoff**: prices through the prior session's close, plus pre-market info published before the open. Ignore and do not cite anything dated after.
- Search with date-scoped queries (e.g. "November 4 2026 close"). If a result mentions events after the cutoff, discard it, and say you did.
- **Lock the decisions first.** Write the full plan (candidates, entries, stops, targets, sizes) and show it BEFORE looking at any post-cutoff prices. Only then fetch outcomes.
- Be explicit about any data you could not obtain point-in-time. Never fill gaps from memory or hindsight, and never quietly adjust a plan after seeing results.
- Entries that need a trigger (e.g. "close above X") fill only if the later data shows the trigger happened, at a realistic price (next open or the trigger price, whichever is worse for the trader).

## Running the portfolio backtest (script)
`scripts/backtest.py` replays the whole pack day by day on the price data already cached by `scan.py` (needs a full scan first; run from the unzipped pack):
```
py skills\balanced-backtest\scripts\backtest.py --days 120 --end <last completed trading day>
```
It compares four configurations (growth, growth with a 3% trigger-gap cap, growth without the regime dial, and the older balanced profile) and prints win rate, average win/loss in R, expectancy, profit factor, max drawdown, Sharpe, exposure and buy-and-hold S&P 500 for the same dates. It writes trades, daily equity and a summary per config to `trader/backtest/`.

Trade management in the simulation: buy-stops fill the next day at max(open, trigger); stops hit first if a bar touches stop and target; gaps through a stop fill at the open; satellite sells half at 2R then trails under the 10-day low, with a 7-session time stop if the trade never reached +1R; core trims a quarter at 3R and exits at the next open after a close under the 50-day average; 0.05% cost per side.

When reading the output for the user:
- Compare configurations against each other and against buy-and-hold; don't quote any absolute return as a forecast.
- Report closed-trade stats AND open-position P&L: winners are often still open, which makes closed-trade stats look worse than the account.
- Apply the robustness checks above: split the period in half and see whether the ranking of configs holds; with fewer than ~30 closed trades, say the sample is too small.
- Always state the limits: today's stock list (survivorship bias flatters momentum strategies), about two years of history, no earnings modelling, daily bars only.

## Variants and pre-registration
`PREREGISTERED.md` (next to this file) fixes the hypotheses, thresholds and pass rule BEFORE results are seen. Variants available in `backtest.py --configs`: `growth` (baseline), `gapfilter`, `confirm`, `runner`, `combo`, plus `growth_gap3`, `growth_noregime`, `balanced`. Results are reported before/after a split date (default 2026-06-04): the ideas were derived from trades after that date, so only improvement BEFORE it is evidence. Never adjust thresholds after looking at results; a changed rule is a new test on new data.

For a longer, more meaningful test download 5 years and use every available day:
```
py skills\balanced-scanner\scripts\scan.py scan --refresh --range 5y
py skills\balanced-backtest\scripts\backtest.py --days 0 --end <last completed trading day>
```

## Earnings test (H5)
`earnings.py` (in balanced-scanner/scripts) downloads historical earnings dates from SEC EDGAR to `trader/earnings.json`; the `earnings` config in `backtest.py` then skips entries within 10 sessions of a report and exits the close before one. It is pre-registered in `PREREGISTERED.md` (Addendum 2). It is history for testing only: live trading needs a forward calendar from a broker or the company.

## Report sections (backtest.py)
Besides the config table and the before/after table, every run prints and saves (trader/backtest/report.txt, detail.json): DOLLARS (net P&L, closed vs open, estimated costs), RETURN AND RISK (CAGR, volatility, Sharpe, Sortino, Calmar, max drawdown, longest and share of time underwater), MONTHS AND MARKET LINK (best/worst month, % up months, alpha, beta, correlation vs the S&P 500), TRADE QUALITY (win rate, average win/loss in dollars, payoff, expectancy, longest losing streak, gap-stop exits, trades worse than -2R), EQUITY CHANGE BY CALENDAR YEAR, HOW SURE ARE WE (95% bootstrap intervals of expectancy resampling whole entry-months, plus the unpaired difference vs the baseline) and EXIT REASONS. When the user sends report.txt, read the intervals first: an interval spanning zero is not evidence of an edge, and results driven by a single year are not robust.

## Momentum test (pre-registered, Addendum 3)
`scripts/momentum.py` runs a monthly 12-1 momentum portfolio (top 20, equal weight, next-open trades, 0.05%/side) with and without a cash rule when the S&P 500 is below its 200-day average, against same-universe equal-weight controls and buy-and-hold S&P 500. Pass rule (fixed in advance): each strategy must beat its own control on BOTH return and Sharpe in the period before 2026-06-04; the monthly active return gets a bootstrap interval, and an interval spanning zero is reported as not distinguishable from zero. Outputs go to `trader/momentum/` (report.txt, summary.csv, equity.csv, monthly_returns.csv, holdings_mom20.csv); the screen shows about 12 lines. When the user sends summary.csv and report.txt, apply the rule exactly as written, state the survivorship caveat (it affects the controls too), and do not change any parameter after seeing results.

## Output convention
Scripts show a short summary on screen and write everything else to files. Ask the user to upload `report.txt` / `summary.csv` (and `*_trades.csv` only when trade-level detail is needed) instead of pasting screen text.

## Per-trade odds (`odds.py`)
`py odds.py SYMBOL --setup momentum_breakout` runs 10,000 paths bootstrapped from the stock's last 250 daily candles (drift removed and own drift), replays past firings of the rule on that stock, and shows the all-stocks base rate from your backtest trades. Verdict: coin flip / tilted against you / tilted your way. Adapted from the Time Machine idea in Jakeschincariol/day-trader-skill (MIT licence), moved from 5-minute to daily bars. Output in trader/odds/. A reality check, not a forecast.

## Addendum 4 tests
`momentum.py` now also runs `dvw` (dollar-volume weights), `mom20_l500` and its control `ew500`. `earnings_drift.py` runs the post-earnings drift test. Rules are in PREREGISTERED.md, Addendum 4: read them before looking at results.
