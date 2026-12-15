# Pre-registered tests (written 2026-11-24, BEFORE any of these variants were run)

## Baseline
Growth profile, first backtest: 2026-06-04 -> 2026-11-23 (120 trading days). Result: -13.82% vs -4.19% for buy-and-hold S&P 500,
86 closed trades, 27.9% win rate, expectancy -0.425R, profit factor 0.4.

## Where the hypotheses came from
Diagnostics of those 86 trades (all AFTER 2026-06-04). That window is therefore IN-SAMPLE for every idea below.
It cannot validate them. The honest test is the period BEFORE 2026-06-04, which the ideas never saw (needs the 5-year download).

## Hypotheses (parameters fixed now; no tuning after seeing results)
- H1 `gapfilter`: skip stocks with an overnight gap of 10% or more in the last 60 sessions (an earnings/news-gap proxy).
  Rationale: 5 trades gapped through stops for -$712; capping them at -1R would have saved about $471.
- H2 `confirm`: breakout entries wait one day and buy the next open only if the day after the breakout closes higher than the breakout close.
  Rationale: 25 trades were stopped within 4 days (0 winners, -$1,374), 22 of them breakouts.
- H3 `runner`: no partial exits; once a trade has traded +1R, trail the stop under the 20-day low (satellite). Core unchanged except no 3R trim.
  Rationale: average win +1.01R vs average loss -0.98R with a 28% win rate; only 2 of 24 winners reached 2R.
- H4 `combo`: H1 + H2 + H3 together.

## Pass rule (applied per period)
A variant counts as better than `growth` only if BOTH its period return and its expectancy in R are higher, with at least 30 closed trades in that period.
Also check by hand: max drawdown no more than 5 percentage points worse than the baseline.
Evidence = "better" in the period BEFORE the split. "Better" only after the split is not evidence.

## Rules of the game
- Do not change thresholds after seeing results. A new idea needs a new pre-registration and, ideally, data not used to form it.
- Four variants are being tested: one may pass by luck. A pass justifies a forward paper test on new data, not real money.
- If the baseline itself fails to beat buy-and-hold in the BEFORE period, the conclusion is "no demonstrated edge", whatever the variants do.
- Survivorship bias (today's stock list) flatters momentum strategies, more so over 5 years. Compare variants with each other; do not quote returns.

---
# Addendum 2 (written 2026-11-24, BEFORE the earnings test was run on real data)

## Results of round 1 (5-year run, 2022-11-30 -> 2026-11-20)
Baseline `growth`: -7.77% vs +74.61% for buy-and-hold S&P 500; before the split +0.39% (421 trades, -0.061R), after -8.13%.
Pre-registered verdicts: `gapfilter` failed (worse before the split), `runner` failed, `confirm` and `combo` beat the baseline before the split
but not after. Conclusion under the rules: no demonstrated edge. The gap-size proxy for earnings risk did not help.

## H5 `earnings`: real earnings dates instead of a gap proxy
Data: SEC EDGAR 8-K Item 2.02 filings (`earnings.py`). A filing accepted after the 4:00 PM ET close counts for the next business day.
Rules (fixed now): (a) no new entry if a report reaction session falls within the next 10 trading sessions after the entry day;
(b) an open position is sold at the close before a report session.
Rationale: five trades gapped through their stops for -$712 in the first test, and the original pack screens for earnings exposure
because holding through a report is a different risk from a same-day trade.

## Assumptions to keep in mind
- The test uses actual report dates. Firms usually announce dates 2-4 weeks ahead, so a 10-session window is approximately point-in-time,
  but a surprise or rescheduled date is not captured.
- Filing dates can lag the release by a day for some firms; foreign filers and some small caps have no 8-K 2.02 history (the run prints coverage).
  Stocks without dates cannot be filtered, which biases the test against H5.
- This is HISTORY only. A live version needs a forward calendar (broker or company site).

## Pass rule
Same as before: higher period return AND higher expectancy than `growth`, 30+ closed trades, judged in the period BEFORE the split first.
Also report by hand: number of trades, how many "stop (gap)" exits remain, and max drawdown versus the baseline.
Only `earnings` is a new test; the others are shown for reference and are not re-judged.

---
# Addendum 3 (written 2026-11-25, BEFORE the momentum test was built or run)

## Results of round 2 (earnings test, 5-year run)
H5 `earnings` FAILED the pre-registered rule (before the split: -0.56% and -0.053R vs +0.39% and -0.061R for the baseline). Gap-stop exits
barely changed (41 -> 42), so most overnight gaps through stops were not earnings reports. Every expectancy interval spans zero; all six
configurations lost money (-$230 to -$1,865 on $10,000) against +74.6% for buy-and-hold S&P 500; alpha vs the S&P was negative in all six.
Conclusion: the short-term breakout/pullback/bounce family shows no demonstrated edge. It is retired.

## Why a different family
The research cited at the start found the strongest support for slow trend/momentum rules (holding periods of 1 to 12 months), not short-term patterns.

## Strategies (parameters fixed now)
Universe: single stocks from the scanner universe (no ETFs/funds), eligible on a date if the bar exists, 253+ bars of history, price >= $5,
50-day average volume >= 500,000 shares and >= $15M per day.
Signal: 12-1 momentum = close 21 sessions ago / close 252 sessions ago - 1 (skips the most recent month).
Rebalance: at each month-end close (also at the start); trades execute at the NEXT session's open; equal weight; fractional shares allowed;
cost 0.05% of traded value per side.
- `mom20`: hold the 20 highest-momentum eligible stocks.
- `mom20_regime`: same, but hold 100% cash for the month if the S&P 500 month-end close is below its 200-day average.
Controls (same universe, same costs, same rebalance schedule):
- `ew`: equal weight ALL eligible stocks. `ew_regime`: same with the same cash rule. These carry the same survivorship bias as the strategies.
- Buy-and-hold S&P 500 (informational benchmark).

## Pass rule (fixed now)
`mom20` must beat `ew`, and `mom20_regime` must beat `ew_regime`, on BOTH total return AND Sharpe ratio in the period BEFORE 2026-06-04, with the same
comparison reported for the full period. The active return (strategy minus control, monthly) gets a bootstrap 95% interval; an interval that spans
zero is reported as "not distinguishable from zero" even if the point estimate is positive. Beating the S&P 500 is reported but is NOT the pass rule.
Only two strategies are tested, so a lucky pass is still possible: a pass justifies a paper-traded forward test, not real money.

## Rules of the game
No parameter changes after seeing results (top 20, 12-1, monthly, 200-day, $5, $15M are final). A new idea needs a new pre-registration.
If neither momentum strategy beats its control before the split, the conclusion is "no demonstrated momentum edge in this universe and period".

## Addendum 4 (written BEFORE running anything below; the round-3 momentum results above were already seen)
Round 3 result, for the record: `mom20` +38.8% vs `ew` +38.5% (and +74.6% for the S&P 500); BETTER than its control before the split, not better after
or over the full period; active return +0.66%/month with a 95% interval of [-2.15%, +3.44%]. Max drawdown -50.7%, beta 2.13. No demonstrated edge.

New tests, parameters fixed now:
1. Dollar-volume-weighted control `dvw`: all eligible stocks, weight proportional to 50-day average dollar volume (a size proxy). Informational: it shows how much a
   cap-style weighting changes the result. It is not part of a pass rule.
2. Large-cap momentum `mom20_l500`: restrict to the 500 eligible stocks with the highest 50-day dollar volume on the rebalance day, then hold the 20 highest 12-1 momentum names.
   Control `ew500`: equal weight those same 500. Same pass rule as Addendum 3 (beat the control on return AND Sharpe BEFORE 2026-06-04; the full period is reported; bootstrap interval on active return).
3. Post-earnings drift (`earnings_drift.py`): events from earnings.json; reaction = reaction-day close / previous close - 1; UP group reaction >= +5%.
   Enter at the next open, exit at the close 20 sessions after the reaction day, 0.05% cost per side. Abnormal return = stock minus the equal-weight eligible-universe return over
   the same window. One event per stock per 20 sessions. Pass rule: UP group entered on or before 2026-06-04 has 100+ events, mean abnormal return > 0 and a 95% interval
   (resampling whole entry months) that excludes zero. DOWN group is informational. After-split and full-period results are reported either way.
Rules of the game: no parameter changes after seeing results (500, 20, +5%, 20 sessions are final). A pass justifies a paper-traded forward test only.
Three families are tested, so one lucky pass is possible; a single pass with an interval near zero should be treated with suspicion.

Daily limits (not a hypothesis): backtest.py now applies the default growth limits (3% daily loss pauses the next day's entries; 3 new entries per day), so its numbers
differ from earlier runs. Use `--daily-loss-limit-pct 0 --max-trades-per-day 99` to reproduce the old numbers.

---
# Addendum 5 (written 2026-11-25, BEFORE either variant was run)

## Results of round 4 (Addendum 4)
`mom20_l500` +185.2% vs `ew500` +49.9% (S&P 500 +74.6%); BETTER than its control before the split (+560% vs +71%, Sharpe 1.41 vs 0.99) and over the full
period, not after (-56.8%). Active return +2.32%/month, 95% interval [-1.03%, +5.68%] (spans zero). Max drawdown -58.3%, beta 2.24.
Earnings drift: NOT PASSED (UP group before the split +0.20%, interval [-0.47%, +0.90%]). `dvw` +98.6% (informational).
Verdict: `mom20_l500` qualifies for a paper-traded forward test. Its drawdown is the problem the two variants below try to fix.

## Variants (same monthly picks as mom20_l500; parameters fixed now)
1. `l500_vol` (volatility scaling): at each month-end, exposure = min(1, 25% / annualized volatility of mom20_l500's last 126 daily returns);
   the rest is cash. Fully invested while there are fewer than 60 returns.
2. `l500_dip` (chart-based sell and buy back): each pick gets 1/20 of the portfolio at the monthly rebalance, but only if it closes at or above its
   50-day average. Every day: a held pick that closes below its 50-day average is sold at the next open; a pick that is not held and closes back
   at or above its 50-day average is bought back at the next open (1/20 of current value, cash permitting). New picks each month-end.
   Costs 0.05% per side on every trade.

## Pass rule (fixed now)
Each variant vs `mom20_l500`, judged in the period BEFORE 2026-06-04: higher Sharpe AND max drawdown at least 10 percentage points smaller.
Higher return is NOT required (these are risk controls). After-split and full-period results are reported. A pass justifies a paper-traded forward
test only. Two variants are tested; one lucky pass is possible.

---
# Addendum 6 (written 2026-11-25, BEFORE the sector-capped variant was run)

## Results of round 5 (Addendum 5)
`l500_vol` +124.1% (Sharpe 0.87, maxDD -25.4%) and `l500_dip` +95.6% (0.69, -37.2%) vs `mom20_l500` +185.2% (0.77, -58.3%).
Before the split both cut drawdown by more than 10 points but had a lower Sharpe (1.25 and 1.18 vs 1.41): both NOT PASSED.
Exploratory, not pre-registered: monthly-rebalanced blends of the S&P 500 and `l500_vol` (70/30 Sharpe 1.03 vs 1.01 for the S&P alone).
The user keeps this portfolio as the higher-risk, single-stock part of a wider portfolio that already holds index funds.

## Variant (parameters fixed now)
`l500_vol_sec`: same as `l500_vol` (top 500 by dollar volume, 12-1 momentum, monthly, exposure min(1, 25% / realized vol of mom20_l500)),
but no sector may hold more than 30% of the picks (6 of 20 slots at equal weight); when a sector is full, the next-ranked stock from another
sector takes the slot. Sectors come from today's SEC SIC codes mapped to 11 broad sectors (`sectors.py`); stocks without a code are not capped.

## Pass rule (fixed now)
vs `l500_vol`, judged BEFORE 2026-06-04: higher Sharpe AND max drawdown no worse. After-split and full period reported.
A pass justifies adding the cap to the paper-traded version; it is not evidence of beating the S&P 500.

---
# Addendum 7 (written 2026-11-25, BEFORE any of these variants were run)

## Results of round 6 (Addendum 6)
`l500_vol_sec` (30% sector cap) +125.3% (Sharpe 0.90, maxDD -23.6%) vs `l500_vol` +124.1% (0.87, -25.4%); before the split Sharpe 1.23 vs 1.25:
NOT PASSED (a wash; the cap rarely binds). Exploratory after-tax view (33% short-term, 24% long-term, all gains short-term): `l500_vol` +76%
vs S&P 500 +75% held / +57% sold. Account: taxable brokerage (a Roth IRA is not available).

## Variants (all on top of l500_vol; parameters fixed now)
1. `l500_spx`: the uninvested share (1 - vol scale) is held in the S&P 500 index instead of cash (^GSPC as a proxy for an index fund; 0.05% cost per side).
2. `l500_buf`: hold buffer. At each month end, keep a holding while it ranks in the top 40 by 12-1 momentum (within the top 500); sell the rest; fill
   free slots up to 20 names with the best-ranked new names at (vol scale / 20) of the portfolio each; kept names are not re-weighted unless the
   vol scale requires a pro-rata trim. Aim: fewer sales, more long-term gains, lower costs.
3. `l500_v35`: vol target 35% instead of 25% (the user's choice for a higher-risk account; a risk preference, not a fit).
4. `l500_combo`: 1 + 2 + 3 together.
The backtest now tracks tax lots (average cost; held more than 365 days = long-term) and writes realized gains by year (realized.csv).

## Pass rule (fixed now)
Each vs `l500_vol`, BEFORE 2026-06-04: higher return AND Sharpe no more than 0.05 lower AND max drawdown no more than 10 points worse.
After-tax results (aftertax.py, 33% / 24%, realized gains) are reported for the full period and are the deciding view for the user, but they are
not part of the pass rule. A pass changes what is paper-traded; it is not real-money evidence. Four variants: a lucky pass is possible.

---
# Addendum 8 (written 2026-11-30, BEFORE residual momentum was built or run)

## Results of round 7 (Addendum 7, refreshed 5-year data)
vs `l500_vol` (+100.7%, after tax +59.7%): `l500_spx` PASS (+129.3%, after tax +83.3%), `l500_v35` PASS (+127.6%, +73.1%),
`l500_buf` NOT PASSED (+97.1%, +70.2%: lower return, about 30% less tax), `l500_combo` NOT PASSED on drawdown (+139.5%, +96.8%, maxDD -38.2%).
S&P 500 +74.6% (after tax +56.7% sold, +74.6% held). Paper tracking (from the 2026-11-30 close): l500_vol, l500_spx, l500_combo.

## Exploratory, NOT a test: number of names (--top 10 / 20 / 40, run 2026-11-30 after Addendum 7)
After tax: l500_combo +72% / +97% / +121%; l500_spx +91% / +83% / +87%. 40 names had equal or better Sharpe with similar drawdowns.
This was seen on all the data, so no backtest pass can be claimed. Its test is forward: `l500_combo40` (40 names, otherwise l500_combo)
is added to the paper tracker. No other parameter is changed on the strength of this run.

## Residual momentum (parameters fixed now)
Score on each month-end t, for the top 500 by dollar volume: daily returns over sessions t-252 .. t-21; beta = OLS slope of the stock on the
S&P 500 over those days; score = sum(stock return - beta x index return) / stdev of those residuals. Needs 150+ matched days.
- `res_l500`: top 20 by score, equal weight, fully invested. Compared with `mom20_l500`.
- `res_spx`: `res_l500` with the l500_spx rules (exposure = min(1, 25% / realized vol of res_l500's last 126 daily returns), the rest in the S&P).
  Compared with `l500_spx`.
## Pass rule (fixed now)
BEFORE 2026-06-04: higher Sharpe AND smaller max drawdown than the comparison. After-split (the recent crash) and full period reported,
after-tax via aftertax.py. A pass changes what is paper-traded; it is not real-money evidence.

---
# Addendum 9 (written 2026-11-30, BEFORE the Congress backtest was built or run; only parse coverage had been seen)

## Results of round 8 (Addendum 8)
`res_l500` PASS vs `mom20_l500` (before split Sharpe 1.61 vs 1.30, maxDD -23.3% vs -41.1%); `res_spx` PASS vs `l500_spx` (1.57 vs 1.22,
-23.3% vs -31.1%); full period `res_spx` +174.4%, Sharpe 1.11, maxDD -25.7%, after tax +91.4% (S&P +74.6%, Sharpe 1.01).
Paper tracking from the 2026-11-30 close: l500_vol, l500_spx, l500_combo, l500_combo40, res_spx.

## Data
House Periodic Transaction Reports filed 2023-01 .. 2026-11 (house.py): 1,910 PDFs, 1,657 readable (253 handwritten/scanned skipped),
18,620 rows. Used: purchases (type P) of tickers in our price cache. Senate not included.

## Strategies (parameters fixed now; see congress.py)
Monthly, signals from 2024-01-31 (a year of filings first), trades at the next open, 0.05% per side.
Member score at t = mean over the member's purchases FILED in the 365 days before t of (stock - S&P 500) return from the open of the
session after filing to the close 63 sessions later, only purchases whose 63 sessions ended by t; 5+ purchases required.
- `cong_top`: the 20 most recently filed distinct stock purchases (last 90 days, price >= $5) of the 10 best-scoring members, equal weight.
- `cong_all`: the same with every member (control).
- `cong_spx`: `cong_top` with the res_spx rules (min(1, 25% / cong_top's realized vol), rest in the S&P).
## Pass rule (fixed now)
BEFORE 2026-06-04: `cong_top` beats `cong_all` on return AND Sharpe (does ranking members add value?), and `cong_spx` beats `res_spx` (same
window) on return AND Sharpe (is it better than what we already have?). Both are reported; only the second would change the paper tracker.
Short test window (about 29 months before the split): treat any pass with suspicion.

---
# Addendum 10 (written 2026-11-30, BEFORE the insider backtest was built or run; only the extract counts had been seen)

## Results of round 9 (Addendum 9, House PTRs, 2024-02 .. 2026-11)
`cong_top` +34.9% (Sharpe 0.64) beat `cong_all` +20.4% (0.45): PASS on the first check. `cong_spx` (= cong_top; vol scale stayed 1)
+34.9% vs `res_spx` +113.9% (1.10): NOT PASSED. S&P 500 +42.6% (0.89). Not added to the paper tracker.

## Data
SEC Insider Transactions Data Sets, 2022 Q1 .. 2026 Q1 (Q2/Q3 2026 not yet published): 104,482 Form 4 open-market purchases (code P).
Test window: signals 2022-03-31 .. 2026-03-31, valued to 2026-04-30. The whole window is before the 2026-06-04 split.

## Strategies (parameters fixed now; insiders_bt.py)
Monthly, trades at the next open, 0.05% per side. Events: purchases by officers or directors FILED in the 30 days to the month-end.
Eligible: close >= $5, 50-day average dollar volume >= $5M, in the price cache.
- `ins_cluster`: 2+ distinct buyers and $100k+ total; the 20 largest totals, equal weight.
- `ins_single`: $100k+ total from 1+ buyers; the 20 largest totals (does clustering matter?).
- `ins_spx`: ins_cluster with the res_spx rules (min(1, 25% / its realized vol), rest in the S&P).
## Pass rule (fixed now)
`ins_spx` beats `res_spx` over the same window on return AND Sharpe. Reported: all three vs the S&P 500. A pass adds it to the paper tracker
only; real-money evidence needs the forward test. The window holds no out-of-sample split: treat a pass with suspicion.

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

## Addendum 12 (2026-12-01): investor-buy overlay on res_spx, SHADOW ONLY (written before any run)
Script: `scripts/overlay.py`. When a stock res_spx holds (top 20 residual momentum, prior month-end) gets an investor buy, add a
3%-of-portfolio tranche at the next open, funded from the S&P. Only the tranche is sold: first close +10% above entry, 63 sessions,
or the month-end momentum drops the stock. One tranche per stock, max 5 open. Signals by filing date: insider = Director/Officer
open-market buy $100k+; house = purchase by a member whose trailing-365-day record (5+ scored buys) beat the S&P; both = either;
control = a tranche in every held stock at each month start. Window = momentum/equity.csv (2022-11-30 -> 2026-11-20).
PASS (per signal): 95% month-bootstrap interval of mean tranche excess vs S&P above zero AND overlay Sharpe >= res_spx alone AND
mean tranche excess above the control. Passing does not enable it; it would be tracked forward first.

## Addendum 13 (2026-12-01): investor buys by type, with take-profit/stop-loss, SHADOW ONLY (written before any run)
Script: `scripts/investors.py`. Every buy of $25k+ by insiders (CEO, CFO, other officer, director, 10% owner) and every House purchase
(all members; and members with a winning trailing record) in the top-500 stocks. Buy at the open after filing; exit at take-profit,
stop-loss (daily high/low; stop assumed first if both touched) or 63 sessions. Score = return minus the S&P over the same days.
Grid TP +5/10/15/20/none x SL -1/-2/-5/none. The best cell per type is chosen on trades filed before 2026-06-04 only, then judged
on trades filed after: a type counts as promising only if its AFTER 95% month-bootstrap interval is above zero. Promising types go to
step (b), longer SEC history, before any use. Searching 20 cells x 8 types x 2 scopes will produce winners by luck; the after check is the test.

## Addendum 14 (2026-12-01): res_spx volatility target (the S&P "cash buffer"), exploratory
res_spx re-run with VOL_TARGET 0.25 (now), 0.30, 0.35, 0.40 and none (always fully in stocks). Winner = best after-tax return on the
before-2026-06-04 segment, then checked after. No drawdown limit (user accepts any). The live setting changes only if the winner also
beats 0.25 after the split.

## Addendum 15 (2026-12-02): tax-aware selling for res_spx, exploratory (result recorded same day)
`scripts/taxaware.py`: res_buf (top-40 hold), res_lt (+ hold winning lots 300-365 days unless out of top 100), res_harv (+ December
loss sales), res_lean (no trims, S&P slice not reset), res_lean_lt. After tax (33%/24%), 2022-11-30 -> 2026-11-20: res_spx +100.0%,
res_lt +94.5%, res_harv +92.3%, res_buf +91.7%, res_lean_lt +91.7%, res_lean +82.2%. None adopted: the extra trading in res_spx earns
more than its tax costs. Addendum 13 re-checked with the split at 2025-06-04 (insider files end 2026-03): no type passed.

## Addendum 16-17 (2026-12-02): quick wins and dip sleeve, exploratory (results recorded same day)
16 `quickwins.py`: TP +2/3/5% x SL x 5/10/20 days after signals, chosen before 2025-06-04. Dips in leaders (TP+5%, 20d): 78% hit before,
81% after (n=2,805), +0.73%/trade vs S&P after; random buys 63%. CEO/officer buys positive but n<50 after; House/director = random.
17 `sleeve.py`: 20% dip sleeve (5 slots, TP+5%/20d, idle in S&P) + 80% res_spx vs res_spx alone. 10y data (trader10, today's listed
stocks), 2017-11-30 -> 2026-11-20 after tax: res_spx +173.5%, res_dip +164.8%, sleeve alone +136.8%, S&P +122.4%; sleeve max DD -50%.
5y: res_spx +111.4%, res_dip +96.7%. Not adopted.

## Addendum 18 (2026-12-02): stock count x rebalance frequency, exploratory (results recorded same day)
`grid.py`: res_spx with 10/15/20 stocks, monthly (m) or monthly + mid-month (h). After tax 33%/24%:
10y (trader10, 2017-11-30 -> 2026-11-20): r20_h +196.4%, r20_m +178.2%, r15_h +173.5%, r10_h +172.0%, r10_m +165.5%, r15_m +148.3%, S&P +122.4%.
5y (2022-11-30 -> 2026-11-20): r20_h +115.8%, r15_h +100.9%, r20_m +100.0%, r10_h +97.0%, r10_m +84.1%, r15_m +83.3%, S&P +52.7%.
r20_h best in both windows, also since 2026-06-03 (-23% vs -25%) and smaller max drawdown. Candidate only: forward paper test before use.
`orb.py` + `fetch_intraday.py`: the original repo's default opening-range breakout on 60 days of 5-minute bars (run pending).
ORB result (2026-09-09 -> 2026-12-02, 100 most-traded stocks): 3,263 trades, 38% wins, -0.15%/trade, -12.1% compounded; gappers -14.6%;
S&P -3.4%. res_spx 2026-09-08 -> 2026-11-20: -19.5% (twice-monthly -18.9%), S&P -9.9%. res_spx_h added to paper.py (2026-12-02).

## Addendum 19 (2026-12-03): momentum-crash guards, exploratory (results recorded same day)
`crash.py`: guards bear (S&P 24m < 0), gap (winners trailed losers by 10%+ last month), self (own 21-day loss 10%+) cut stocks to 50%;
fast = 42-day volatility dial. After tax (33/24): 10y none_h +196.4%, fast_h +190.6%, self_h +187.4%, bear_h +185.7%, gap_m +181.6%,
none_m +178.2%, gap_h +165.2%. 5y none_h +115.9%, bear_h +114.3%, gap_h +108.6%, self_h +107.5%, fast_h +103.8%. No guard adopted:
gap trims the since-June loss by ~2 points but costs more elsewhere.

## Addendum 20 (2026-12-03): aggressive res_spx_h with per-stock loss caps, exploratory (results recorded same day)
`aggro.py` on trader10 (2017-11-30 -> 2026-11-20), twice-monthly, after tax 33%/19% (Washington, $10k start): v25_eq_none (=res_spx_h)
$30,243; full_eq_none $30,608 (max DD -47% vs -36%, since June -33% vs -23%); every loss cap (trailing 15%/25% since rebalance, 50-day
average) and rank-tilted weights lowered after-tax results ($20.5k-$28.9k). VTI instead of the S&P fund (grid.py --sleeve-symbol VTI):
+2-3 points over 9 years, ~0 over 4. Nothing adopted.

## Addendum 21 (2026-12-03): rebalance frequency x universe size x ETFs in the ranking, exploratory (results recorded same day)
`grid2.py` on trader10 (2017-11-30 -> 2026-11-20), after tax 33%/19%, $10k: fw_u500_etf $31,743; fw_u1000 $30,909; fh_u500 (= res_spx_h)
$30,243; fh_u500_etf $29,892; fh_u1000 $29,583; fw_u500 $29,184; fm_u500_etf $29,176; fm_u500 $28,404; fm_u1000 $26,080.
Pre-2023 winner (return and Sharpe): fm_u500_etf (+105%, 0.66); 2023-26 it made +179% vs res_spx_h +208%: fails the check. ETFs (40 sector,
country, commodity, bond funds) raised pre-2023 Sharpe at every frequency (m .61->.66, h .58->.62, w .54->.63). Nothing adopted.
res_etf_w (fw_u500_etf) added to paper.py and the daily job on 2026-12-03 as a forward-test candidate next to res_spx_h. Note: paper.py uses
res_spx's volatility dial for it (the backtest used the ETF version's own unscaled curve); first weekly signal 2026-12-04.

## Addendum 22 (2026-12-10): regime overlay for res_spx + 2008 / 2020 crash test (written BEFORE regime.py was built or run)
Script: `scripts/regime.py`. Already seen before writing this (so not clean evidence): the 4-year res_spx curve (+174%, -24.8% since
2026-06-03 vs S&P -8.5%), and over 2025-11-28 -> 2026-11-20 res_spx +8.7%, + S&P 200-day filter +3.4%, + its own 200-day filter +27.7%
(`volatile.py`). Nothing older than 2017-11 has been looked at for res_spx with point-in-time membership.
- Data: ~20 years of daily bars (Yahoo, from 2005-01-01) for every ticker that was ever in the S&P 500 since 2005, using a public
  point-in-time membership file (github.com/fja05680/sp500). At each date only that date's members are eligible. Survivorship is reduced,
  NOT removed: delisted and renamed tickers have no Yahoo history and silently drop out (coverage by year is reported).
- res_spx (same rules as Addendum 8): month-end, top 500 eligible members by 50-day dollar volume, top 20 by residual momentum,
  volatility dial min(1, 25% / realized vol of the unscaled top-20 portfolio's last 126 days), rest in the S&P; trade next open; 0.05%/side.
- Overlay signals (closes through t; the switch earns from day t+2; 0.1% per full switch):
  own200 = res_spx curve above its 200-day average; spx200 = S&P above its 200-day average; vix25 = VIX close below 25;
  breadth50 = at least 50% of members above their own 200-day average; own200_vix25 = own200 AND vix25.
  Signal on = hold res_spx; off = 100% in the defensive asset.
- Defensive assets: tbill (^IRX 13-week yield, daily accrual), spx (the S&P price index), lowvol50 (50 least volatile members with
  positive 12-1 momentum among the same top 500, equal weight, monthly). 5 signals x 3 assets = 15 candidates.
- Split: TRAIN 2007-01-03 -> 2016-12-30 (includes 2008); HOLDOUT 2017-01-03 -> 2026-11-20 (includes 2020, 2022, 2026).
- Selection: the candidate with the highest TRAIN Sharpe (daily, no risk-free rate) is the one tested. Only it can pass.
- PASS: in the HOLDOUT it beats plain res_spx on Sharpe AND total return. Everything else (all 15, max drawdown, 2026-06-04 -> 2026-11-20)
  is reported but cannot pass. A pass means a forward paper test, not a live change.
- "Long-term winner" check: res_spx vs the S&P (return, Sharpe, maxDD) in TRAIN and HOLDOUT, and calendar years.
- Crash windows (fixed now, S&P closing peak/trough dates): 2008 crash 2007-10-09 -> 2009-03-09, recovery 2009-03-09 -> 2013-03-28;
  2020 crash 2020-02-19 -> 2020-03-23, recovery 2020-03-23 -> 2020-08-18; 2022 bear 2022-01-03 -> 2022-10-12, recovery -> 2024-01-19.
  Return and max drawdown for S&P, res_spx, the selected overlay, and all candidates.
Data fix (2026-12-10, rules unchanged): the first run read the fja05680 file that stops in 2019, so 2019-2026 used the 2019 member list
(coverage stuck at 424/504). It is rerun with the "(Updated)" file. First-run result, for the record: selected breadth50>tbill, holdout
+83.5% vs res_spx +222.8%, NOT PASSED.
Result (2026-12-10, rerun): coverage 316/497 members in 2006 -> 491/503 in 2026. Selected on TRAIN: breadth50>tbill (Sharpe 0.33 vs res_spx
0.30). HOLDOUT: +97.1% (Sharpe 0.50) vs res_spx +302.7% (0.74), S&P +206.1% (0.71): NOT PASSED. No candidate beat res_spx on holdout
return; none helped since the split (res_spx -18.3%, overlay -18.6%, S&P -8.9%). res_spx vs S&P: TRAIN +52.6% vs +58.0% (0.30 vs 0.32),
HOLDOUT +302.7% vs +206.1% (0.74 vs 0.71). Crashes: 2008 res_spx -56.9% (S&P -56.8%), 2020 -35.5% (-33.9%). Nothing adopted.

## Addendum 23 (2026-12-10): drawdown switch into T-bills for res_spx (written BEFORE drawdown.py was built or run)
Script: `scripts/drawdown.py`, on the Addendum 22 curves (`trader/regime/equity.csv`: point-in-time S&P-member res_spx, ^IRX T-bills).
Already seen: that res_spx curve's results (2008 -57.7%, 2020 -35.5%, since 2026-06-04 -20.6% max drawdowns), so every big crash triggers.
- Trigger: res_spx's own curve closes 20%+ below its peak (peak = highest close since the last re-entry). Move f of the portfolio to
  T-bills (stand-in for SGOV; ^IRX yield, no fund fee). f = 25%, 50%, 100%.
- Re-entry (all of f back into res_spx): half = curve recovers half of the loss from peak to the lowest close since the trigger;
  newhigh = curve closes at or above the old peak; m3 = 63 sessions after the trigger; m6 = 126 sessions. 3 x 4 = 12 candidates.
- Timing and costs as Addendum 22: decided at close t, earns from day t+2; 0.1% per full switch, scaled by f.
- After tax: the repo's aftertax.py fallback method (each calendar year's net gain taxed at 33% short-term, losses carried forward,
  tax leaves the account at year end), applied to every strategy, T-bill interest included. res_spx turns over monthly, so the extra
  selling of the switch barely changes realized gains; the method charges it the same way.
- Split: TRAIN 2007-01-03 -> 2016-12-30, HOLDOUT 2017-01-03 -> 2026-11-20. Selection: highest TRAIN after-tax return.
- PASS: in HOLDOUT the selected rule beats plain res_spx on after-tax return AND Sharpe. Reported, cannot pass: all 12, 2008 and 2020
  crash/recovery windows (Addendum 22 dates), since 2026-06-04. A pass means a forward paper test, not a live change.
Result (2026-12-10): selected on TRAIN dd20_100%_m6 (after tax +88.1% vs res_spx +31.0%). HOLDOUT after tax +72.7% (Sharpe 0.51) vs
res_spx +161.7% (0.74): NOT PASSED. Best HOLDOUT rule, dd20_25%_half, +153.3% after tax, still below res_spx. Triggers: 2008-09-09,
2018-12-20, 2020-03-12, 2022-07-14, 2026-11-20 (the last day of data). Exploratory sweep (drops 5-40%, not pre-registered) in the same
report: the best setting differs by window and leave-one-window-out scores 40.2% / 7.9% / 26.8% vs res_spx 29.1% / 32.5% / 26.8%.
Nothing adopted.

## Addendum 24 (2026-12-10): market-direction re-entry for the drawdown switch (written BEFORE the indicator data was exported or run)
Same as Addendum 23 (trigger: res_spx 20% below its peak; 25/50/100% to T-bills; timing, costs, after-tax method, split, selection by
TRAIN after-tax return, PASS = HOLDOUT after-tax return AND Sharpe above plain res_spx), but re-entry waits for a market-direction signal
at a close: spx50 = S&P above its 50-day average; spx200 = S&P above its 200-day average; breadth50 = at least 50% of point-in-time
members above their 200-day average (Addendum 22 definition); vix25 = VIX close below 25; own50 = res_spx curve above its 50-day average.
Each signal must be seen at a close AFTER the trigger day. 5 x 3 = 15 candidates. Also reported: Addendum 23's rules side by side and
each candidate's switch-out / buy-back dates. Already seen: Addendum 23 results and the trigger dates (2008-09-09, 2018-12-20,
2020-03-12, 2022-07-14, 2026-11-20).
Result (2026-12-10): selected on TRAIN dd20_100%_spx200 (after tax +67.9%). HOLDOUT +95.9% after tax (Sharpe 0.60) vs res_spx +161.7%
(0.74): NOT PASSED. No indicator rule beat res_spx after tax in HOLDOUT; closest dd20_25%_spx50 +156.4% (Sharpe 0.75 vs 0.74). Nothing adopted.

## Addendum 25 (2026-12-10): buy-the-dip parameter sweep over 20 years (written BEFORE dipsweep.py was built or run)
Script: `scripts/dipsweep.py`, on the Addendum 22 data (point-in-time S&P 500 members, 2006-2026; delisted names missing, which flatters
dip buying in particular: the dips that ended in bankruptcy are not in the data). Already seen: Addendum 11 (2022-2026, today's stocks:
dip_leader 5-day -10% / 20-day hold, +1.40% per trade vs S&P, interval spans zero) and the last-year rerun (dip_leader -4.9%).
- Universe each month: top 500 point-in-time members by 50-day dollar volume at the prior month-end. leader = top 100 of those by
  residual momentum (Addendum 8 score); any = all 500.
- Event at close t: close fell drop or more over the last L sessions. drop 5/10/15/20/25%, L 3/5/10/20. One event per stock per H sessions.
- Trade: buy at the next open; hold up to H = 5/10/20/40 sessions; exit rule time (close of day H), recover (first close at or above the
  pre-dip close c[t-L], else time), stop (first close 10%+ below the entry, else time). 0.05% per side.
- Score per trade: trade return minus the S&P return over the same open-to-close span. Config score = mean over entry months of that
  month's mean excess (months weighted equally). 5 x 4 x 4 x 3 x 2 = 480 configs.
- Split by entry date: TRAIN 2007-01-03 -> 2016-12-30, HOLDOUT 2017-01-03 -> 2026-11-20. Selection: best TRAIN score among configs with
  100+ TRAIN trades in 24+ months; also the best leader and best any config, reported.
- PASS (selected config only): HOLDOUT 95% month-bootstrap interval of mean trade excess above zero. Reported, cannot pass: top 10 on
  TRAIN and their HOLDOUT scores, and best-with-hindsight per window: 2008 (2007-2013 entries), 2020 (2020-2021), 2026 (2026).
  A pass means a forward paper test (dips.py scan/review), not a live change.
Result (2026-12-10): selected any -25%/3d hold 40 time (TRAIN +8.88% per trade vs S&P, 168 trades, 154 of them entered 2007-2013).
HOLDOUT +5.31%, 95% interval [-2.31%, +8.23%], 240 trades: NOT PASSED. Rank correlation TRAIN vs HOLDOUT across configs 0.24. Pattern:
bigger drops, shorter lookbacks and longer holds scored higher in both halves; stops scored lowest; leaders beat any on HOLDOUT average.
The deep-drop winners are mostly crash-month trades and the data lacks delisted names, so they are the most flattered. Nothing adopted.

## Addendum 26 (2026-12-15): forward paper log of the crash-dip rule (Addendum 25 winner), SHADOW ONLY
`dips.py scan` (run by the daily job) also logs every top-500 stock (repo universe, today's list) whose close fell 25%+ over 3 sessions
to `trader/dips/crash_log.csv`, one per stock per 40 sessions, with the pre-dip close and headlines. `dips.py review` scores each after
40 sessions: buy the next open, return minus the S&P over the same days, for (a) hold 40 sessions and (b) sell at the first close at or
above the pre-dip close. Verdict once 30+ dips are scored (expect 1-2 years at the backtest's ~24 a year): PASS = (a)'s 95%
month-bootstrap interval above zero. No money follows it before a pass.
