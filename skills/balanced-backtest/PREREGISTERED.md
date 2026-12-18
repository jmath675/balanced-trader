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

## Addendum AR (2026-12-10): analyst rating changes, exploratory (shadow, written before the data was downloaded)
`ratings.py` (fetch: Yahoo upgradeDowngradeHistory for every stock ever in the monthly top 500; study: event study + overlay test).
Events: up, down, init_bull, init_bear, pt_raise, pt_cut, one per stock/type/day. Entry = open of the first session after the rating
date; excess vs the S&P after 0.05%/side over 5/21/63 sessions; 95% bootstrap by entry month; before/after 2026-06-04 and by year.
Overlay test: res_spx top 20 at each month-end, split by rating flow over the prior 21 sessions (net_down / none / net_up).
Adoption bar, fixed now: a "drop net-downgraded leaders" filter is worth a backtest only if net_down minus the rest is below -0.5% per
21 sessions with the 95% interval below zero AND the sign is the same before and after 2026-06-04. Otherwise nothing is adopted.
Limits: today's stock list, Yahoo's history is incomplete (missing firms, gaps), no point-in-time consensus, no Fidelity/StarMine data.
Result (2026-12-10, GitHub job, 867 stocks, 52,117 events 2023-01 -> 2026-11, 168 firms): the information is in the same-day jump
(up +1.89%, down -2.15%, init_bull +0.72%), which can't be captured from the next open. After entry, 21-session excess is ~0 for every
type (up -0.21%, down +0.07%, pt_raise -0.45%, pt_cut -0.05%; all intervals span zero); 63 sessions after upgrades and target raises
is slightly negative (-1.30%, -1.21%). Overlay: net_down leaders +2.79% vs rest; net_down minus rest +1.56% [-3.39, +7.83]: FAILS the
bar (wrong sign). 68% of leader-months are net_up: ratings mostly follow momentum. Nothing adopted. Report: trader/ratings/report.txt.

## Addendum ESS (2026-12-10): Fidelity Equity Summary Score forward test (shadow, rules fixed before any score is recorded)
`ess.py update` ingests user-downloaded Fidelity exports (trader/ess/inbox/ess_YYYY-MM-DD.csv -> trader/ess/scores.csv) and scores them.
A score dated D is acted on at the open of the first session after D; excess vs the S&P after 0.05%/side over 21 and 63 sessions;
only the first snapshot in each calendar month counts; a month needs 30+ scored stocks in our price data.
Judged once 12 months have 63-session returns (not before; interim numbers are shown but are not a result):
- Signal passes only if the mean monthly Spearman IC (score vs 21-session excess) is > 0 with its 95% bootstrap interval above zero,
  AND top-minus-bottom (score >= 7.1 minus <= 3.0) is positive at both 21 and 63 sessions.
- An overlay on res_spx is worth a paper variant only if, in addition, res_spx picks scored <= 3.0 trail the other picks by more than
  0.5% per 21 sessions on average with the sign the same in both halves of the record. Otherwise nothing is adopted.
- A pass means a paper-test variant (e.g. res_spx minus picks scored <= 3.0), never a live change by itself.
Limits: only ~1 year of data at judgment, the score is a blend of the same analyst ratings that showed no drift in Addendum AR,
missing months if exports are skipped, and Fidelity can change the methodology without notice.

## Addendum ESSP (2026-12-10): ESS-style proxy rebuilt from Yahoo rating history, backtest (shadow, written before running on real data)
`ess_proxy.py`: at each month-end, firms' current ratings (<=365 days old, 4+ firms), normalized by each firm's own average, weighted by
each firm's trailing 2-year accuracy (calls at least 100 days old, so their 63-session returns are complete), force-ranked to 0.1-10 across
the top 500. Second variant "consensus" = plain average rating. Same scoring and the same bars as Addendum ESS: the signal passes only if
mean monthly IC21 > 0 with its 95% interval above zero AND top-minus-bottom > 0 at 21 and 63 sessions; a res_spx overlay ("drop picks
scored <= 3.0") needs, in addition, low-score picks trailing the rest by > 0.5% per 21 sessions with the same sign before and after
2026-06-04. A pass = paper variant only. Not Fidelity's actual score: Yahoo carries mostly brokers, not the independent firms ESS uses.
Result (2026-12-10, 867 stocks, 242k rating rows, 46 month-ends 2023-01 -> 2026-10): FAILS. proxy mean IC21 +0.015 [-0.014, +0.043],
top-minus-bottom 21 sessions +0.01%; consensus IC21 +0.013 [-0.020, +0.045], +0.18%. Weak 63-session tilt (proxy IC63 +0.027
[+0.002, +0.051], top-minus-bottom +0.97%; windows overlap, so that interval is too narrow). Overlay: res_spx picks scored <= 3.0 minus rest
-1.56% [-4.64, +1.94] per 21 sessions (2-5 picks a month; -1.21% before / -4.21% after the split): the right sign, but not significant,
and the signal bar fails first. Nothing adopted; the live Fidelity record (Addendum ESS) continues. Report: trader/ess_proxy/report.txt.

## Addendum 22 (2026-12-14): capped bull/bear satellite sleeves next to the core, SHADOW ONLY (written before any run)
Idea: keep the core (res_spx family) as is and add two small, aggressive sleeves, each in its own bucket of money that the core
never refills. Script: `scripts/bullbear.py`. Instruments are index-level (a 3x long and a 3x inverse S&P fund, modeled from the
S&P series), because a $2k cash account cannot short single stocks; this needs an exception to the "single stocks only / no
leveraged or inverse funds" rule before any real use, and is the user's call.
- Signal (close of day t, position held over day t+1): trend = S&P close vs its 50-day average AND 20-session return.
  `bull` holds the 3x long fund when close > 50-day average and 20-session return > 0; otherwise cash.
  `bear` holds the 3x inverse fund when close < 50-day average and 20-session return < 0; otherwise cash.
  Controls: `bull_always` (always 3x long) and `bear_always` (always 3x inverse), same caps.
- Fund model per day: L x (S&P price return + 1.3%/yr dividends) + (1 - L) x cash rate - 1.0%/yr fee; L = +3 or -3; cash rate 4%/yr,
  idle sleeve cash earns it too. 0.05% per side on every entry/exit. No intraday data: all trades at the close.
- Loss caps (two levels): (1) monthly stop: once a sleeve closes L_m below its value at the start of the calendar month it goes to cash
  for the rest of the month (L_m = 5% or 10%); the report shows the worst overshoot past the stop. (2) lifetime cap: the sleeve's
  bankroll b (5% or 10% of the account at the start) is never topped up, so the most the sleeves can ever cost is 2b.
- Combined book = (1 - 2b) core + b bull + b bear, no rebalancing between buckets. Core = res_spx from momentum/equity.csv
  (2022-11-30 -> 2026-11-20); with `--cache`, ^GSPC from a 10-year cache and the core column of a given equity file.
- PRIMARY config (fixed now): both sleeves, b = 10%, L_m = 10%. Others (b 5/10 x L_m 5/10 x bull-only/bear-only/both) are reported
  but are not the test.
- PASS (primary, all needed): combined ending value > core alone over the full window AND before AND after 2026-06-04; combined
  Sharpe >= core Sharpe; combined max drawdown no more than 2 points worse than core; and each sleeve beats its `_always` control
  and cash over the full window. Taxes: every sleeve gain is short-term; the report also shows sleeve gains after 33%.
- Searching 8 configs per side will produce a winner by luck; only the primary config is the test. Passing does NOT enable it:
  it would be paper-tracked forward first, and the 5-year window has few bear phases, so the 10-year run (2018, 2020, 2022) decides.

## Results of Addendum 22 (5 years, 2022-11-30 -> 2026-11-20, run 2026-12-14 after the addendum was committed)
`trader/bullbear/report.txt`. Core res_spx +173.2% (Sharpe 1.10, maxDD -25.7%); primary both_b10_L10 +149.7% (Sharpe 1.12, maxDD -24.6%).
FAIL: lower return than the core over the full window and before the split; higher only after it (-23.8% vs -24.5%). Every one of the 12
configs ended below the core. bull sleeve +136.7% but trailed bull_always (+168.7%); bear sleeve -25.4% (cash +17.1%), though +10.0% after
the split. Monthly stops held: worst close past the stop -2.9 points (bull, 10%), -7.9 (bull_always, 5%). Sharpe rose ~0.02 and drawdown
fell ~1 point, roughly what holding cash in the sleeves would do. Not adopted. The 10-year cache run (2018, 2020, 2022 bear phases) is
pending on the user's machine; a different result there would still need a forward paper record.

## Addendum 23 (2026-12-14): concentrated stock-level bull sleeve with a monthly stop, SHADOW ONLY (written before any run)
Addendum 22 used index funds. This is the single-stock version of an aggressive bull sleeve (a bear sleeve would need short sales,
which a cash account cannot do, so there is none). Script: `scripts/conc.py`, run by the `research` GitHub job.
- Sleeves (each 10% of the account, never refilled): universe = top 500 by 50-day dollar volume (refreshed at month-end); score =
  Addendum 8 residual momentum; signal at each week's last session close, equal weights, filled at the next open, always fully in stocks.
  `c5` = top 5; `c5_stop` = top 5 + monthly stop: a close 10% or more below the month-start value sells everything at the next open and
  the sleeve stays in cash until the first weekly signal of the next month; `c10_stop` = top 10 with the same stop. 0.05% per side.
- Core = r20_h (= res_spx_h) from `grid.py` on the same cache. Combined = 90% core + 10% sleeve, no rebalancing between them.
- Windows: 10 years 2017-11-30 -> 2026-11-20 (trader10 cache), halves split at 2022-11-30; also the 5-year cache 2022-11-30 -> 2026-11-20.
- PRIMARY: 90% core + 10% c5_stop on 10 years. PASS (all needed): combined beats core in BOTH halves and in full; combined Sharpe >= core;
  and c5_stop alone, taxed at 33% on each year's net gain (all short-term), still ends above the core alone taxed the same way.
  c5, c10_stop and the 5-year window are reported but are not the test. Passing does NOT enable it: forward paper record first.

## Results of Addendum 22 on 10 years (research job, 2017-11-30 -> 2026-11-20, core r20_h)
`trader/research/bullbear10/report.txt`. FAIL on every check but drawdown. Core +484.3% (Sharpe 0.85, maxDD -36.9%); primary both_b10_L10
+406.2% (0.85, -32.7%). bull +266.7% vs bull_always +878.2% (the trend filter missed the rebounds); bear -78.6% (bear_always -95.0%; cash
+43.0%). The 10% stop was overshot by up to 13 points on gaps. Inverse-fund sleeves lose steadily in a rising market; closed.

## Results of Addendum 23 (research job)
10 years, primary core90_c5_stop: +503.4% vs core +484.3%, Sharpe 0.867 vs 0.852, after-33%-tax sleeve +336.8% vs core +247.7%, but
2017-11-30 -> 2022-11-30 +93.0% vs core +98.6%: FAIL (half 1). The stop hurt over 10 years: c5 alone +926.5%, c5_stop +675.8% (21 stops).
5 years (not the test): core90_c5_stop +251.8% vs core +210.0%, every check passes. Caveat that matters more for 5 names than 20: today's
stock list (survivorship) flatters concentrated momentum. Not adopted.

## Addendum 24 (2026-12-14): concentrated bull sleeve grid, EXPLORATORY (rule written before the run; Addendum 23 results already seen)
`conc.py --configs ... --weights 0.1,0.2,0.3`: top 3/5/7/10 x weekly (w) / month-end + mid-month (h) x with/without the 10% monthly stop
(16 sleeves), each at 10/20/30% of the account next to r20_h. A config counts as a CANDIDATE only if, at BOTH 10% and 20%, the combined
book beats the core in both 10-year halves (split 2022-11-30) AND in both 5-year halves (split 2024-11-29), with Sharpe >= core in both
windows. 48 cells will produce lucky winners; a candidate goes to paper tracking only, and survivorship bias flatters small top-N.

Correction (same day): the first research run's 10-year download missed 39 symbols (4,779 files vs 4,818 on the second run), so the
Addendum 22/23 10-year numbers above came from a slightly incomplete cache. On the complete cache (`trader/research/grid24_10`, same
c5 weekly + stop config): core +506.6%, core90_c5_w_stop +550.5%, half 1 +99.8% vs core +106.0%. Addendum 23 still FAILS on half 1.

## Results of Addendum 24 (complete caches)
10 years (`trader/research/grid24_10/report.txt`) and 5 years (`grid24_5`). CANDIDATES by the rule: `c7_w` and `c10_w` (weekly, no stop).
10y: core +506.6% (halves 106.0 / 194.5, Sharpe 0.869); core90_c10_w +558.5% (108.8 / 215.4, 0.880); core80_c10_w +610.5% (111.6 / 235.7,
0.887); core90_c7_w +551.8% (106.2 / 216.0, 0.874). 5y: core +210.0% (95.8 / 58.3, 1.226); core90_c10_w +229.0% (97.3 / 66.7, 1.240);
core80_c10_w +247.9% (98.9 / 75.0, 1.250). Cost: max drawdown 1-3 points deeper. Every stop variant and every twice-monthly sleeve failed;
the 10% monthly stop lowered returns in 13 of 16 configs over 10 years. Top 3 was erratic (c3_w half 1 -9.3%).

## Addendum 25 (2026-12-14): candidates vs the live core and a weekly top-20 control, EXPLORATORY (rule written before the run)
The live account follows res_etf_w (= grid2 `fw_u500_etf`, weekly, ETFs in the ranking), not r20_h. Re-run `c7_w`, `c10_w` and the
control `c20_w` (weekly top 20, always fully in stocks: the core's own picks without the volatility dial or ETFs) as 10% and 20% sleeves
next to fw_u500_etf, 10 years and 5 years. A candidate SURVIVES only if, at both weights, it beats fw_u500_etf in both halves of both
windows with Sharpe >= fw_u500_etf, AND its combined book beats the c20_w combined book at the same weight over both full windows
(otherwise the gain is just "drop the dial", which Addendum 20 already measured). A survivor goes to paper tracking only.

## Results of Addendum 25 (`trader/research/add25_10`, `add25_5`)
Live core fw_u500_etf: 10y +602.9% (halves 120.2 / 219.2, Sharpe 0.945, maxDD -35.9%); 5y +219.7% (93.7 / 65.1, 1.265, -22.7%).
c10_w at 10%: 10y +645.2% (121.6 / 236.3, Sharpe 0.944, -36.6%); 5y +237.7% (95.5 / 72.8, 1.271). At 20%: 10y +687.5% (Sharpe 0.941,
-38.9%); 5y +255.7% (1.274, -26.0%). Beats the c20_w control in both windows. FAILS the rule only on 10-year Sharpe (0.944 / 0.941 vs 0.945).
c7_w fails half 1 of 10 years. NO SURVIVOR. Rolling windows (exploratory): core80_c10_w beat the core in 59 of 72 three-year windows,
median +1.2% (about +0.4%/yr), worst -4.5%. Reading: the sleeve adds return roughly in proportion to the extra risk, not a better trade-off.
A profit-first owner could still choose a 10-20% c10_w sleeve knowingly; it would need a forward paper record first. Not adopted.
## Addendum 26 (2026-12-14): company moves + earnings surprise, RESEARCH ONLY (written before any run on real data)
Scripts: `balanced-scanner/scripts/corp_events.py` (SEC data), `balanced-backtest/scripts/event_study.py` (the test),
`balanced-backtest/scripts/earnings_watch.py` (forward log for held stocks). None of them feeds paper.py, auto.py, orders.py or the
live account. The only earlier earnings test (Addendum 4, price-reaction drift) did NOT pass: UP +0.20% [-0.47, +0.90]; DOWN -0.56%
[-1.07, -0.06] before the split, informational. This round asks different questions: the size of the EPS surprise, and non-earnings news.

Data (SEC EDGAR, free): every 8-K item for the universe (reaction session = acceptance time, after 4:00 PM ET = next business day; 8-K/A
skipped; same-day filings merged); quarterly diluted EPS and cover-page shares outstanding from the XBRL frames API (calendar quarters
from 2018). Price window: the 5-year cache, split at 2026-06-04 as before.

Every event: buy the open after the reaction session, sell at the close H sessions after it, 0.05% per side. Abnormal = stock minus the
equal-weight eligible market over the same window. Eligible = the momentum.py filters ($5, 500k shares, $15M a day, 253+ bars).
Families (parameters fixed now):
- Company moves, H = 20 (60 reported): `m_agreement` 1.01, `m_acq_done` 2.01, `m_writedown` 2.05/2.06, `m_equity_sale` 3.02,
  `m_restatement` 4.02, `m_exec_change` 5.02, `m_regfd` 7.01 (investor days, guidance updates), `m_other` 8.01 (buybacks, dividends,
  litigation). Only "pure" filings: no 2.02 in the filing and no 2.02 within 2 sessions. One event per stock per family per 20 sessions.
  Control: `placebo_vote` 5.07 (annual-meeting vote results).
- Earnings surprise, H = 60 (20 reported): SUE = (EPS - EPS same quarter a year earlier) / stdev of up to 8 earlier such differences
  (4+ needed), for the newest quarter ending 1-100 days before an 8-K 2.02. `sue_pos` SUE >= +2, `sue_neg` SUE <= -2,
  `sue_confirm` SUE >= +2 AND reaction-day return minus the market >= +2%. One event per stock per 60 sessions.
- Buybacks vs dilution, H = 21: at each month-end, among the top 500 by 50-day dollar volume, 12-month change in shares outstanding
  (latest count at least 15 days old and at most 120 days old, vs the count 330-400 days before it; changes outside -30%..+40% dropped
  as splits/mergers). `shr_shrink` <= -2%, `shr_dilute` >= +5%.

Rule (fixed now): a family is a research CANDIDATE if BEFORE the split it has 100+ events and a 95% month-bootstrap interval that excludes
zero, AFTER the split it has 30+ events with a mean of the same sign, and its before-split mean is larger in size than the placebo's.
Positive = "buy-side" lead, negative = "avoid-side" lead (no short selling). 13 families are tested, so about 0.65 false candidates are
expected by luck. A candidate earns a NEW pre-registration of a concrete overlay on res_spx_h / res_etf_w (e.g. skip or trim an
avoid-side name), tested against those books; it never changes them directly.
Caveats: today's stock list; frames hold the latest filed value (restatements can leak in; split-restated EPS can distort the SUE
history); EPS is matched to the 8-K by period end, assuming the press release carried the same number; Q4 is often missing because
10-Ks report full years; multi-class companies have no single share count; 8-K items are coarse (5.02 mixes CEO exits with routine
board appointments; 8.01 mixes buybacks with lawsuits).
Forward log: `earnings_watch.py` lists, for res_spx_h, res_etf_w and the live account, the last report, an estimated next report
(median of recent gaps, NOT a calendar), the last SUE, and 30 days of company-move filings -> trader/events/watch.md.
## Addendum 27 (2026-12-14): TradingAgents paper claims, LLM-free check (written before any run)
Claim under test (arXiv 2412.20138, Table 1): over 2024-01-01 -> 2024-03-29 the multi-agent LLM trader made cumulative return (CR)
26.62% / 24.36% / 23.21% with Sharpe (SR) 8.21 / 6.39 / 5.60 on AAPL / GOOGL / AMZN, vs buy-and-hold CR -5.23% / 7.78% / 17.1% and
reported annualized returns (ARR) 30.5% / 27.58% / 24.90%. One run per ticker, no costs stated. Running their LLM pipeline is NOT part of
this test (API cost, and models trained after the window may know the outcome). Script: `scripts/ta_check.py`, cached Yahoo daily bars.
Window = sessions 2024-01-02 .. 2024-03-28 (61 sessions; 2024-03-29 was a market holiday).
- T1 reproduction: our buy-and-hold CR, close(01-02)->close(03-28) and open(01-02)->close(03-28). REPRODUCES if, for every ticker,
  either convention is within 1.0 point of the paper's figure. Otherwise the paper's own baselines cannot be rebuilt from standard data.
- T2 consistency: the reported ARR is CONSISTENT if within 2.0 points of (1+CR)^(252/61)-1 or of CR*252/61, for every ticker.
- T3 luck: 10,000 random daily position series per ticker (each session long/flat/short with equal odds, decided at the close, held to the
  next close, no costs, seed 22). Also the perfect-foresight long/short bound. NOT LUCK if the paper's CR is above the 99.9th percentile of
  random CRs on every ticker. NOT LUCK does not mean skill: it leaves skill vs look-ahead/leakage, which only a forward test can separate.
- T4 base rate (descriptive, no pass/fail): share of (stock, 61-session window) cells with buy-and-hold CR >= 23.21% or daily-Sharpe >= 5.60,
  windows starting every 5 sessions from 2022-11-30 to the last full window before 2026-11-20, stocks = top 500 by 50-day dollar volume at
  each window start (momentum.py filters). Shows how often a hand-picked 3-month, 3-stock window looks this good with no skill at all.
- Overall: whatever T1-T4 show, the TradingAgents result stays UNVERIFIED for us. The only acceptable evidence would be a preregistered
  forward paper test on dates after the chosen model's training cutoff, scored with `signal_score.py` against the S&P.

## Results of Addendum 27 (run 2026-12-14 in the `checks` workflow on the saved price cache; trader/ta_check/report.txt)
- T1 DOES NOT REPRODUCE. Buy-and-hold close->close (open->close): AAPL -7.63% (-8.37%) vs paper -5.23%; GOOGL +9.23% (+8.94%) vs +7.78%;
  AMZN +20.31% (+19.03%) vs +17.1%. All three are off by 1.2-3.2 points under both conventions.
- T2 INCONSISTENT. A 26.62% / 24.36% / 23.21% gain in 61 sessions compounds to 165% / 146% / 137% a year (simple: 110% / 101% / 96%).
  The paper reports 30.5% / 27.58% / 24.90%.
- T3 NOT SHOWN (within luck by the rule). The paper's CR beats 99.89% / 98.07% / 98.08% of 10,000 random long/flat/short strategies, so it is
  below the 99.9th percentile on every ticker. Its Sharpe is more extreme: it beats 100% / 99.97% / 99.75% of random Sharpes (AAPL 8.21 vs a
  random max of 8.02). It captures 34% / 22% / 22% of the perfect-foresight long/short return.
- T4: of 93,000 (top-500 stock, 61-session window) cells from 2022-11-30 to 2026-11-20, 11.1% had buy-and-hold CR >= 23.21% and 0.5% had
  Sharpe >= 5.60 (today's stock list, so somewhat high).
- Verdict: UNVERIFIED, as fixed in advance. The returns are reachable by luck on a single run. The baselines don't match standard data, and the
  annualized figures don't follow from the cumulative ones. Nothing from TradingAgents' trading logic is adopted. Only the engineering ideas
  are (REVIEW state, signal_score.py, LOOKAHEAD.md).
## Addendum 28 (2026-12-15): open-source GitHub traders vs the live core, EXPLORATORY (written before any run)
Question: do popular open-source trading strategies on GitHub beat the live core (res_etf_w = grid2 `fw_u500_etf`), and is any of
their indicators worth borrowing? Script: `scripts/ghtraders.py` (stdlib, own code; the sources were read, not imported).
Sources: Clenow "Stocks on the Move" as implemented in GGabriele/momentum and mcf-long-short/stocks-momentum-strategy; Clenow's
"Trading Evolved" equity momentum model (zipline example code); je-suis-tm/quant-trading (MACD, Parabolic SAR, Awesome Oscillator,
RSI). Not tested, with reason: virattt/ai-hedge-fund (LLM personas + PEAD; LLMs can know the outcome, PEAD already failed Addendum 4
and is retested in Addendum 26), TradingAgents (Addendum 27), FinRL / qlib (trained ML models: needs a separate walk-forward design),
freqtrade and jesse (crypto), pair trading / London breakout / dual thrust (intraday or FX).

Same engine as the core for every line: $10k, 0.05% per side, signal at the close, fill at the next open, today's stock list,
top 500 stocks by 50-day dollar volume refreshed at month-end. Windows: 10y 2017-11-30 -> 2026-11-20 (halves split 2022-11-30) and
5y 2022-11-30 -> 2026-11-20 (split 2024-11-29).
Lines (parameters fixed now, the authors' defaults):
- `core`: rebuild of fw_u500_etf (weekly, residual top 20 with the 41 ETFs competing, 25% vol dial into the S&P).
  REPRODUCTION CHECK: within 1.0 point of add25's committed fw_u500_etf return in each window, else every overlay result is void.
- Overlays on the core (same dial, ETFs, weekly timing; only the named piece changes; dropped picks are refilled from the next rank):
  `o_clenow_rank` rank by Clenow's 90-session exponential-regression slope (annualized) x R^2 instead of residual momentum;
  `o_clenow_filt` drop picks closing below their 100-day average or with a one-day move over 15% in the last 90 sessions;
  `o_invvol` the same 20 picks weighted by inverse 20-day volatility instead of equally;
  `o_macd` drop picks with 10-day average < 21-day average; `o_sar` drop picks with Parabolic SAR (0.02/0.02/0.20) above the close;
  `o_ao` drop picks with Awesome Oscillator (5 vs 34-day average of the high-low midpoint) < 0; `o_rsi` drop picks with RSI(14) > 70.
- Standalones (stocks only, no ETFs, no dial): `s_som` Stocks on the Move (weekly; buy only when the S&P closes above its 200-day
  average; rank by the 90-session Clenow score among names above their 100-day average with no 15% move; hold while in the top 100;
  size = 0.1% of equity per 20-day ATR; resize every second week; leftover cash stays cash). `s_te` Trading Evolved (month-end;
  125-session score; sell below 40; fill to 30 names scoring above 40; inverse 20-day-volatility weights).
  Timing books (weekly, equal weight across the top-500 stocks whose signal is long, cash if none): `s_macd`, `s_sar`, `s_ao`,
  `s_rsi` (long after RSI(14) < 30 until RSI(14) > 70). Control `ew500_w`: all top-500 stocks equal weight, weekly.
Rule (fixed now): an overlay or standalone BEATS THE CORE only if it beats core's return in both halves of BOTH windows, has Sharpe >=
core in both windows, and max drawdown no more than 5 points deeper in either window. 15 lines are tested, so a lucky pass is
plausible: a pass earns a forward paper track only and never changes paper, auto, orders or the live account. Timing books are also
compared with ew500_w (does the indicator add anything over just owning the same stocks?). Survivorship (today's list) flatters
every momentum line here, the core included.

### Addendum 28, first run (2026-12-15, `trader/research/ghtraders_first`): reproduction check FAILED as written
core 587.5% vs add25's committed fw_u500_etf 602.9% (10y) and 218.7% vs 219.7% (5y). The code matches grid2 exactly on synthetic data
(`test_ghtraders.py`: `test_core_equals_grid2_fw_u500_etf`); daily returns differ on only 6 days per window, i.e. the price caches were
re-downloaded/refreshed since Addendum 25 (Yahoo revisions). Deviation, recorded before the rerun: run grid2 on the SAME cache in the
same job and use that as the reference. No line or parameter is changed. First-run ordering (for the record): no overlay or standalone
passed the rule in either window; best overlays o_rsi (584.0 / 214.0) and o_invvol (492.3, Sharpe 0.966 / 172.4).
Rerun with the same-cache reference still FAILED (10y core 587.5% vs grid2 602.3%). Cause found (`research/core_diff.py`,
`trader/research/core_diff_*.log`): at each window's start no stock yet has 253 bars, so the top-500 list is empty and only ETFs are
ranked. grid2 keeps that empty list until the first month-end; ghtraders re-built it each week, so it switched to stocks two weeks
early. Fixed to grid2's behaviour (also: equal weight = 1/number of picks when fewer than 20 rank), with a regression test. These are
fixes to the rebuild only; no strategy line or parameter changed. The live core's published figures include those ETF-only first weeks.

## Results of Addendum 28 (`trader/research/ghtraders_10`, `ghtraders_5`; core reproduces grid2 exactly: 602.3% / 219.7%)
NOTHING BEATS THE CORE. No overlay or standalone passes the rule in either window.
- Closest: `o_rsi` (skip picks with RSI > 70): 10y +600.5% vs +602.3% (Sharpe 0.938 vs 0.945), 5y +215.0% vs +219.7%; adds turnover
  (24.6x vs 18.8x a year). Skipping "overbought" names does nothing useful for a momentum book.
- `o_invvol` (Clenow-style inverse-volatility weights): shallower drawdowns (10y -30.2% vs -35.9%; 5y -19.7% vs -22.7%) and 10y Sharpe
  0.972 vs 0.945, but 100 points less return over 10y (+500.5%) and 46 less over 5y (+173.4%; Sharpe 1.251 vs 1.265). A risk-first
  trade-off, not a profit gain; it fails half 2 in both windows.
- Short-term trend filters hurt badly: MACD +151.8% / +99.2%, SAR +149.8% / +50.5%, AO +257.3% / +118.9%, Clenow's 100-day/gap filter
  +196.7% / +128.3%. They sell strong names on ordinary pullbacks and raise turnover to 25-51x a year.
- Ranking by Clenow's regression score instead of residual momentum: +267.3% / +121.7%, deeper drawdown (-47.5% / -32.9%).
- Standalones: Stocks on the Move +93.9% / +39.3%, Trading Evolved +243.6% / +75.5% (the only one above the S&P's +161.0% over 10y, but
  below it over 5y: +69.4%). The je-suis-tm timing books all trail just owning the same 500 stocks (ew500_w) by 39-71 points over 10y
  and 17-25 over 5y, and trail the S&P in both windows.
Reading: the live core's edge (market-adjusted 12-1 momentum, weekly, ETFs competing, a volatility dial) is not improved by any common
open-source indicator we could port. Nothing is adopted; paper, auto, orders and the live account are unchanged. The one idea worth
remembering is inverse-volatility weighting as a drawdown lever if the owner ever prefers smoother returns over maximum profit.

## Addendum 29 (2026-12-10): regime overlay for res_spx + 2008 / 2020 crash test (written BEFORE regime.py was built or run)
(Addenda 29-33 were written as 22-26 on a branch and renumbered when merged with main, which had used 22-28 meanwhile.)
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

## Addendum 30 (2026-12-10): drawdown switch into T-bills for res_spx (written BEFORE drawdown.py was built or run)
Script: `scripts/drawdown.py`, on the Addendum 29 curves (`trader/regime/equity.csv`: point-in-time S&P-member res_spx, ^IRX T-bills).
Already seen: that res_spx curve's results (2008 -57.7%, 2020 -35.5%, since 2026-06-04 -20.6% max drawdowns), so every big crash triggers.
- Trigger: res_spx's own curve closes 20%+ below its peak (peak = highest close since the last re-entry). Move f of the portfolio to
  T-bills (stand-in for SGOV; ^IRX yield, no fund fee). f = 25%, 50%, 100%.
- Re-entry (all of f back into res_spx): half = curve recovers half of the loss from peak to the lowest close since the trigger;
  newhigh = curve closes at or above the old peak; m3 = 63 sessions after the trigger; m6 = 126 sessions. 3 x 4 = 12 candidates.
- Timing and costs as Addendum 29: decided at close t, earns from day t+2; 0.1% per full switch, scaled by f.
- After tax: the repo's aftertax.py fallback method (each calendar year's net gain taxed at 33% short-term, losses carried forward,
  tax leaves the account at year end), applied to every strategy, T-bill interest included. res_spx turns over monthly, so the extra
  selling of the switch barely changes realized gains; the method charges it the same way.
- Split: TRAIN 2007-01-03 -> 2016-12-30, HOLDOUT 2017-01-03 -> 2026-11-20. Selection: highest TRAIN after-tax return.
- PASS: in HOLDOUT the selected rule beats plain res_spx on after-tax return AND Sharpe. Reported, cannot pass: all 12, 2008 and 2020
  crash/recovery windows (Addendum 29 dates), since 2026-06-04. A pass means a forward paper test, not a live change.
Result (2026-12-10): selected on TRAIN dd20_100%_m6 (after tax +88.1% vs res_spx +31.0%). HOLDOUT after tax +72.7% (Sharpe 0.51) vs
res_spx +161.7% (0.74): NOT PASSED. Best HOLDOUT rule, dd20_25%_half, +153.3% after tax, still below res_spx. Triggers: 2008-09-09,
2018-12-20, 2020-03-12, 2022-07-14, 2026-11-20 (the last day of data). Exploratory sweep (drops 5-40%, not pre-registered) in the same
report: the best setting differs by window and leave-one-window-out scores 40.2% / 7.9% / 26.8% vs res_spx 29.1% / 32.5% / 26.8%.
Nothing adopted.

## Addendum 31 (2026-12-10): market-direction re-entry for the drawdown switch (written BEFORE the indicator data was exported or run)
Same as Addendum 30 (trigger: res_spx 20% below its peak; 25/50/100% to T-bills; timing, costs, after-tax method, split, selection by
TRAIN after-tax return, PASS = HOLDOUT after-tax return AND Sharpe above plain res_spx), but re-entry waits for a market-direction signal
at a close: spx50 = S&P above its 50-day average; spx200 = S&P above its 200-day average; breadth50 = at least 50% of point-in-time
members above their 200-day average (Addendum 29 definition); vix25 = VIX close below 25; own50 = res_spx curve above its 50-day average.
Each signal must be seen at a close AFTER the trigger day. 5 x 3 = 15 candidates. Also reported: Addendum 30's rules side by side and
each candidate's switch-out / buy-back dates. Already seen: Addendum 30 results and the trigger dates (2008-09-09, 2018-12-20,
2020-03-12, 2022-07-14, 2026-11-20).
Result (2026-12-10): selected on TRAIN dd20_100%_spx200 (after tax +67.9%). HOLDOUT +95.9% after tax (Sharpe 0.60) vs res_spx +161.7%
(0.74): NOT PASSED. No indicator rule beat res_spx after tax in HOLDOUT; closest dd20_25%_spx50 +156.4% (Sharpe 0.75 vs 0.74). Nothing adopted.

## Addendum 32 (2026-12-10): buy-the-dip parameter sweep over 20 years (written BEFORE dipsweep.py was built or run)
Script: `scripts/dipsweep.py`, on the Addendum 29 data (point-in-time S&P 500 members, 2006-2026; delisted names missing, which flatters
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

## Addendum 33 (2026-12-15): forward paper log of the crash-dip rule (Addendum 32 winner), SHADOW ONLY
`dips.py scan` (run by the daily job) also logs every top-500 stock (repo universe, today's list) whose close fell 25%+ over 3 sessions
to `trader/dips/crash_log.csv`, one per stock per 40 sessions, with the pre-dip close and headlines. `dips.py review` scores each after
40 sessions: buy the next open, return minus the S&P over the same days, for (a) hold 40 sessions and (b) sell at the first close at or
above the pre-dip close. Verdict once 30+ dips are scored (expect 1-2 years at the backtest's ~24 a year): PASS = (a)'s 95%
month-bootstrap interval above zero. No money follows it before a pass.
(Numbering note, added at merge 2026-12-18: the regime-overlay Addenda 29-33 above and Addenda 29-40 below were written on
parallel branches. Both sets keep their original numbers so the scripts and results that cite them stay valid; "Addendum 29" below
means the university-ideas addendum, "regime Addendum 29-33" means the block above.)

## Addendum 29 (2026-12-15): university research ideas vs the live core, EXPLORATORY (written before any run)
Source survey: `research` thread, university_resources.md (project files). Script: `scripts/academic.py` (stdlib; reuses the Addendum 28
engine `ghtraders.simulate`, so `core` is the same fw_u500_etf rebuild). Same engine, costs, universe and windows as Addendum 28:
10y 2017-11-30 -> 2026-11-20 (halves split 2022-11-30) and 5y 2022-11-30 -> 2026-11-20 (split 2024-11-29).
Overlays on the core (same dial, ETFs, weekly timing; only the ranking changes; parameters are the papers' defaults, fixed now):
- `o_hi52` George & Hwang (J. Finance 2004): rank the names that have a residual score by close / highest close of the last 252
  sessions (ties keep residual order); hold the top 20.
- `o_fip` Da, Gurun & Warachka (RFS 2014) "frog in the pan": of the top 40 by residual momentum, hold the 20 with the lowest
  information discreteness ID = sign(return t-252..t-21) x (share of down days - share of up days) over the same window.
Rule (fixed now, as Addendum 28): an overlay BEATS THE CORE only if it beats core's return in both halves of BOTH windows, has Sharpe >=
core in both windows, and max drawdown no more than 5 points deeper in either window. Two lines: a pass earns a forward paper track
only and never changes paper, auto, orders or the live account. Survivorship (today's list) flatters every line, the core included.
Diagnostics (no pass rule; reported, change nothing):
- Factor regression (Ken French data library, daily FF5 + momentum, downloaded in the job): OLS of each line's daily excess return,
  Newey-West 5 lags. Question: is the core's return alpha, or exposure to market + momentum that a cheap factor fund also gives?
  Reading fixed now: FF5+Mom alpha t-stat >= 2 = "alpha beyond the standard factors"; below 2 = "explained by factor exposure".
  The French files lag by about a month, so the regression covers the overlap only (dates printed).
- Deflated Sharpe (Bailey & Lopez de Prado 2014) of core's daily return over the S&P 500. Trial-Sharpe variance from this run's lines
  plus Addendum 28's 14 lines in the same window. Headline N = 100 tries (a round count of variants tried across Addenda 1-29);
  N = 25 and 400 shown for sensitivity. DSR >= 0.95 = "core's edge over the S&P survives the multiple-testing haircut".

## Results of Addendum 29 (`trader/research/academic_10`, `academic_5`)
NOTHING BEATS THE CORE. Note: this job's 10-year cache gives core +638.9% (vs +602.3% in Addendum 28; Yahoo revisions again); the
5-year core reproduces exactly (+219.7%). Overlays are judged against the core on the same cache, so the rule is unaffected.
- `o_fip` (frog in the pan): 10y +405.7% (Sharpe 0.841, maxDD -34.6%) vs core +638.9% (0.967, -34.1%); 5y +187.1% (1.251) vs +219.7%
  (1.265). Fails both halves of both windows. Restricting the core to "smooth" winners gives up its best (jumpy) names.
- `o_hi52` (52-week high): 10y -16.7%, 5y -1.0%, turnover 78x a year. Ranking weekly by nearness to the high picks whichever names
  (often low-volatility ETFs) sit at a new high that week and churns them; it is far worse than residual momentum in our setup.
- Factor regression (diagnostic): core FF5+Mom alpha +11.6%/yr (t 2.61) over 10y and +13.8%/yr (t 2.00) over 5y, momentum beta
  0.59-0.65, market beta 1.00, negative profitability loading (RMW -0.38). By the fixed reading this is "alpha beyond the standard
  factors", BUT today's stock list (survivorship) inflates exactly this number, so it is an upper bound. The S&P line's own -1.3 to
  -1.8%/yr "alpha" is the dividends missing from ^GSPC.
- Deflated Sharpe (diagnostic): core's active Sharpe over the S&P 0.73 (10y) / 0.98 (5y) vs a luck hurdle of 1.19 / 1.48 for 100
  tries. DSR 0.09 / 0.16: NOT significant (even at N = 25: 0.27 / 0.35). After this many variants, the core's lead over the S&P in
  backtests cannot be told apart from the best of many lucky tries; the forward paper/live record is the evidence that counts.
Nothing is adopted; paper, auto, orders and the live account are unchanged.
## Addendum 34 (2026-12-15): sub-strategies as sleeves next to the live core, always or only in a market regime, EXPLORATORY (written before any run)
Numbering: open PR 4 uses 29-33 and open PR 12 uses 29, so this round is 34. Question (owner): can any earlier sub-plan, or a new idea
(market-cap tilt, earnings reactions and pre-earnings drift, IPOs, buying dips, companies with notable news), run ALONGSIDE the live core
(res_etf_w = grid2 `fw_u500_etf`) to raise return, either all the time or only in certain market conditions? Script: `scripts/regime_sleeves.py`
(stdlib). Parameters come from the published rules (Lehmann 1990 / Nagel 2012 reversal; Frazzini & Lamont 2007 earnings-announcement
premium; Gervais, Kaniel & Mingelgrin 2001 volume shocks; Daniel & Moskowitz 2016 rebounds; PR 4's Addendum 32 crash-dip selection;
Addendum 24/25's c10_w), not from our data. Nothing here touches paper.py, auto.py, orders.py or the live account.

Engine for every sleeve: $10k, signal at the close of t, fill at the next open, 0.05% per side, today's stock list. Universe = top 500
stocks by 50-day dollar volume (momentum.py filters; ETFs excluded), refreshed at month-end. "Weekly" = each ISO week's last session.
Sleeves (each a standalone book; parameters fixed now):
- `mom10`  weekly residual-momentum (Addendum 8 score) top 10, equal weight. The Addendum 25 near miss (c10_w).
- `rev20`  weekly: the 20 stocks with the lowest 5-session return minus the S&P's 5-session return, equal weight (buy the week's losers).
- `crashdip` daily: close <= 75% of the close 3 sessions earlier -> buy next open, sell at the open 40 sessions after entry; 10 slots of
           10% of the sleeve's value; deepest drops first when oversubscribed; one event per stock per 40 sessions; idle money in the S&P.
- `preearn` past announcement days detected from volume: day D with volume >= 3x its prior 50-day average and the highest volume within
           30 sessions either side. Predicted next report P = D + 364 calendar days (Frazzini & Lamont's one-year-earlier rule; only D at
           least 330 days before the signal are used). Signal at close t when P is 5-9 calendar days after t; sell at the open of the second
           session after P. 20 slots of 5%; one trade per stock per 40 sessions; idle money in the S&P.
- `newsgap` daily: volume >= 3x prior 50-day average AND the day's return minus the S&P's >= +5% (an earnings beat, product launch or other
           notable news, without needing a news feed) -> buy next open, sell at the open 20 sessions later; 20 slots of 5%, biggest
           abnormal move first; one event per stock per 20 sessions; idle money in the S&P.
- `ipo`    weekly: stocks whose first cached bar is 30+ days after the cache's first S&P bar (a listing; also catches spin-offs and ticker
           changes), aged 21-252 sessions, close >= $5, average dollar volume since listing (up to 50 sessions) >= $15M; the 20 most traded,
           equal weight; S&P if none.
- `small`  weekly residual-momentum top 20 among dollar-volume ranks 501-1500 (market-cap tilt down; dollar volume stands in for size,
           we have no point-in-time market caps).
- `mega`   weekly residual-momentum top 10 among the 100 most traded stocks (market-cap tilt up).
- `beta`   weekly: the 20 highest 252-session betas vs the S&P in the universe, equal weight (the momentum-crash "rebound" side).
Regimes, read at each weekly signal close: `always`; `vix25` = VIX close > 25; `dd10` = S&P close at least 10% below its 252-session high;
`bear200` = S&P close below its 200-day average.
Combined book: at each weekly signal the money is reset to (1 - w) core + w sleeve when the regime is on, 100% core when off; buckets drift
between signals; money moved between buckets costs 0.1% of the amount (sell + buy). Core = grid2 `fw_u500_etf` from the same job and cache.
PRIMARY weight w = 20% (10% and 30% are reported, not the test). 9 sleeves x 4 regimes = 36 primary trials.
Windows: 10y 2017-11-30 -> 2026-11-20 (halves split 2022-11-30) and 5y 2022-11-30 -> 2026-11-20 (split 2024-11-29).
Rule (fixed now). A sleeve x regime SURVIVES only if, at w = 20%, the combined book beats the core in both halves of BOTH windows, has Sharpe
>= core in both windows, and max drawdown no more than 3 points deeper in either window. For any survivor we also report the deflated Sharpe
ratio (Bailey & Lopez de Prado 2014) of its daily return over the core, with N = 36 and N = 136 (about 100 earlier tries in this repo); a
survivor whose DSR is below 0.95 is labelled "could be luck". A survivor earns a forward paper track only, never a live change.
Diagnostic (no pass/fail): for each sleeve and regime, mean weekly sleeve return minus core return in regime-on weeks, with a 95% bootstrap
interval (2,000 resamples of weeks, seed 34), so "does it beat the core in those conditions?" is answered even when the full rule fails.
Caveats fixed now: today's stock list flatters crashdip (failed companies vanish), ipo (failed listings vanish) and small most of all; a pass
in those is an upper bound. Volume-detected report dates are approximate. Few independent regime episodes exist in 10 years (2018 Q4,
2020, 2022, 2025, 2026), so regime results rest on a handful of events.

## Results of Addendum 34 (`trader/research/sleeves34_10`, `sleeves34_5`, verdict in `sleeves34/verdict.txt`; run 2026-12-15 in the research job)
Same-cache core (fw_u500_etf): 10y +608.9% (halves 126.1 / 213.6, Sharpe 0.949, maxDD -37.0%); 5y +219.7% (93.7 / 65.1, 1.265, -22.7%).
The 10y figure is 6.6 points above Addendum 28's +602.3% because the cache was refreshed; every line here uses the same cache.
TWO SURVIVORS BY THE RULE, BOTH "COULD BE LUCK" BY THE DEFLATED SHARPE:
- `rev20.dd10` (20% in the week's 20 biggest losers while the S&P is 10%+ below its 52-week high): 10y +669.4% (136.6 / 225.2, Sharpe 0.961,
  maxDD -39.5%); 5y +235.3% (99.7 / 67.9, 1.302, -22.7%). DSR 0.11 (N=36), 0.05 (N=136).
- `beta.dd10` (20% in the 20 highest-beta stocks in the same regime): 10y +676.3% (134.1 / 231.6, 0.957, -37.6%); 5y +240.5% (100.1 / 70.1,
  1.309, -22.7%). DSR 0.09 / 0.04.
- Where the gain comes from (combined minus core per dd10 episode, 10y): 2020-02 -> 2020-05 +4.2 / +8.5 points; 2022-03 (one week) +4.3 / +4.8;
  2025-04 +1.9 / +3.2; the long 2022-04 -> 2023-03 grind +0.6 / -5.2 (the beta sleeve lost 38.9% there). Three V-shaped rebounds carry the
  result, as Daniel & Moskowitz (2016) and Nagel (2012) predict, and a grinding bear costs it. The two survivors are the same bet (high-beta
  names after a sell-off), not two independent findings, and the 5y window overlaps the 10y window, so "both windows" is weaker than it looks.
  Weekly sleeve-minus-core in dd10 weeks: rev20 +0.61% [-0.74, +1.86] (10y, n=89), beta +0.67% [-1.04, +2.49]: intervals span zero.
- The dd10 regime helped most sleeves over 10y (crashdip, ipo and mega also passed the 10y half of the rule), which supports "add risk after a
  10% market drop" as a theme, but none of those passed 5y.
Always-on sleeves: none survives. mom10 (Addendum 25's c10_w) again passes 10y (+686.3%, Sharpe 0.949 vs 0.949) and fails 5y Sharpe (1.259 vs 1.265).
Owner's new ideas, one line each (sleeve alone, 10y / 5y):
- Pre-earnings drift (`preearn`): +29.8% / +12.8%, Sharpe 0.24, 79x turnover. Hurts the core in every regime. Not worth it with volume-detected dates.
- Earnings reaction / notable news (`newsgap`, +5% on 3x volume, hold 20): +63.0% / +40.2%. Hurts the core in every regime.
- IPOs (`ipo`, 1-12 months after listing): -32.6% / -15.5% even with failed IPOs missing from the data (an upper bound). Worst sleeve tested.
- Market cap: small (ranks 501-1500) +346.6% / +100.2%, below the core and hurts it in every regime; mega (top 100) +685.3% / +251.0% alone but
  lower Sharpe; mega.vix25 passes 10y and fails 5y half 1 (93.0% vs 93.7%). No size tilt survives.
- Buying dips: crashdip (25% in 3 days) always-on hurts (-105 points over 10y at 20%); only inside dd10 does it help, and not in 5y.
Reading: no sub-strategy raises return reliably all the time. The only pattern with support in both windows is a regime switch: when the S&P is
10%+ off its high, a 20% sleeve of high-beta or just-sold-off stocks has added about +60 points over 10 years and +16-21 over 5. It rests on three
rebounds (2020, 2022-03, 2025-04), fails the deflated-Sharpe check, and lost 5 points in the 2022 grind. It earns a forward paper track only
(a shadow line, rules unchanged) if the owner wants one; paper, auto, orders and the live account are unchanged.

## Addendum 35 (2026-12-15, overnight): what else pairs with the S&P-drop regime, EXPLORATORY (written before any run)
Follow-up to Addendum 34, whose only survivors (`beta.dd10`, `rev20.dd10`) could be luck. Owner's questions: (1) which sectors move more when the
S&P is 10%+ off its high; (2) do other market indicators work as well or better than the S&P drop; (3) in crashes, can buying dips and timing the
upturn (S&P or Dow moves, stocks at or below 52-week lows) add profit, using as much history as possible; (4) does news about the Iran war line up
with energy-stock volatility. Research only; paper, auto, orders and the live account are unchanged.

### 35A: stock sleeves x new regime indicators (10y and 5y, same engine, combiner, windows and rule as Addendum 34; script `scripts/regime35.py`)
New sleeves (weekly, top-500 universe, equal weight): `lows52` = the 20 highest-beta stocks whose close is within 2% of (or below) their
252-session low close; `sect3` = the 3 Select Sector SPDRs (XLK XLF XLE XLV XLI XLY XLP XLU XLB XLRE XLC; only those with 253+ bars) with the
highest 252-session beta vs the S&P. Old sleeves reused: `beta`, `rev20`.
Regimes (read at the weekly signal close): `dd10` (reference, as in 34); `dji10` = Dow (^DJI) 10%+ below its 252-session high; `vixspike` = VIX
close >= 1.5x its 50-session average; `breadth30` = under 30% of the top-500 stocks close above their 200-day average; `lows10` = 10%+ of the
top 500 close within 2% of their 252-session low; `dd10_turn` = dd10 AND the S&P closes above its 10-day average (timing the upturn);
`dd10_vixfall` = dd10 AND VIX at or below 80% of its 20-session high (fear fading); `credit` = HYG/IEF price ratio down 2%+ over 20 sessions.
4 sleeves x 8 regimes = 32 trials at w = 20%. SURVIVES = Addendum 34's rule (both halves of both windows beat the core, Sharpe >= core in both,
maxDD within 3 points). A survivor counts as AN IMPROVEMENT on Addendum 34 only if it also beats the same sleeve's dd10 version over the full
10y AND 5y windows. Deflated Sharpe reported with N = 32 and N = 168 (36 + 32 + ~100 earlier).

### 35B: long history with index funds and sector funds only (script `scripts/longhist.py`)
Data: Yahoo daily bars, range=max, for ^GSPC, ^DJI, ^VIX and the 9 original Select Sector SPDRs (XLK XLF XLE XLV XLI XLY XLP XLU XLB; from
1998-12). Window 1999-12-01 -> 2026-11-20 (crashes 2000-02, 2008-09, 2011, 2015-16, 2018, 2020, 2022, 2025). Baseline = 100% S&P (price index;
dividends ignored on both sides). Book = 80% S&P + 20% sleeve when the regime is on, else 100% S&P; weekly decisions applied one session
later, 0.1% on money moved (same combiner as 34). Sleeves: `sec_beta3` = 3 sector funds with the highest 252-session beta; `sec_loser3` = 3 with
the worst 20-session return; `sec_all` = equal weight in all 9 (control: is it the sectors or just more equity?). Regimes: dd10, dd20 (20%+ off
the high), dji10, vixspike, dd10_turn, dd10_vixfall. 3 x 6 = 18 trials. Halves split 2013-01-01. PASS = beats the S&P in both halves with
Sharpe >= S&P and maxDD no more than 3 points deeper, AND beats the `sec_all` sleeve in the same regime over the full window.
Descriptive (no pass/fail): for each sector fund, mean weekly return minus the S&P in dd10 weeks, in the 8 weeks after a dd10 spell ends, and
otherwise, with 95% bootstrap intervals; and the same by crash episode. Note: leverage is not used; the 20% sleeve is extra equity beta, not cash.

### 35C: Iran-conflict news vs energy volatility (script `scripts/news_vol.py`)
News series: GDELT 2.0 DOC API, `timelinevolraw`-style daily article counts for the query `(Iran AND (war OR strike OR attack OR missile OR
Israel OR "Strait of Hormuz"))`, English-language sources, 2017-01-01 -> 2026-11-20, normalized by the day's total article count (share).
Market series: XLE and XOP daily absolute return minus the S&P's absolute return, 5-session realized volatility, and ^OVX (oil VIX) where available.
Tests (fixed now): T1 contemporaneous: Spearman correlation of weekly news share with weekly XLE realized volatility; T2 leading: news-share
spike days (top 5% of days by share, or share >= 3x its 60-day median) vs the next 5 sessions' XLE realized volatility and XLE minus S&P return,
compared with all other days (difference and 95% bootstrap interval, resampling by month). A LEAD exists only if T2's volatility difference has an
interval above zero; a TRADEABLE lead also needs the XLE-minus-S&P return interval to exclude zero with the same sign in both halves (split
2022-01-01). Anything less is described as "news coincides with energy volatility" (T1) or "no link". Caveats: GDELT coverage changes over time,
keyword queries catch unrelated articles, and news is often published after prices move (same-day news cannot be traded at that day's open).

## Results of Addendum 35A (`trader/research/regime35_10`, `regime35_5`, `regime35/verdict.txt`; research job 2026-12-15 09:18 UTC)
Same-cache core: 10y +602.3% (120.0 / 219.2, Sharpe 0.945, maxDD -35.9%); 5y +219.7% (93.7 / 65.1, 1.265, -22.7%). (Addendum 34's 10y run had
+608.9% on an earlier cache refresh, so beta.dd10 and rev20.dd10 read 664.9% / 650.1% here vs 676.3% / 669.4% there.)
Note: the verdict file's DSR labels say "N=36 / N=136" (printed by regime_sleeves' judge); for 35A the values are N = 32 / N = 168.
- 9 lines SURVIVE Addendum 34's rule: beta.dd10, beta.dd10_vixfall, rev20.dd10, rev20.dd10_turn, rev20.dd10_vixfall, rev20.credit,
  lows52.dd10_vixfall, lows52.credit, sect3.dd10_vixfall. Every one is "could be luck": DSR (N=168) 0.04-0.32 (best rev20.dd10_vixfall 0.32).
- IMPROVEMENT on Addendum 34 by the rule (also beats its own dd10 version in both windows): only `lows52.credit` (20% in the 20 highest-beta
  stocks near their 52-week low while HYG/IEF has fallen 2%+ in 20 sessions): 10y +648.9% (120.6 / 239.5, Sharpe 0.960, maxDD -35.0%);
  5y +240.1% (94.2 / 75.1, 1.318, -21.4%); weekly sleeve-minus-core when on +0.70% [-0.71, +2.20] (10y, n=60), +2.58% [+0.15, +5.24] (5y, n=12).
  The 52-week-low sleeve alone made +3.0% in 10 years: it only works as a short, credit-stress-timed position.
- Timing the upturn: waiting for fear to fade (dd10 AND VIX at or below 80% of its 20-day high) gave the best 10y Sharpes (rev20 0.983,
  beta 0.974 vs core 0.945) but did not beat plain dd10 over 5y. Waiting for the S&P to close above its 10-day average (dd10_turn) helped
  rev20/beta Sharpe slightly; neither beat plain dd10 in both windows.
- Indicators that HURT: VIX spike (VIX >= 1.5x its 50-day average; beta.vixspike 10y +561.4%, rev20 +535.6%), and 10%+ of stocks at 52-week
  lows (beta.lows10 +557.1%). Buying at the moment of peak panic was worse than waiting. Dow 10% off its high (dji10) did best for beta over 10y
  (+707.3%, Sharpe 0.976) but fails the 5y window. Breadth < 30% helped drawdown (beta -32.9%) but not the 5y window.
- Sectors: the 3 highest-beta sector SPDRs (sect3) add little: best sect3.dd10_vixfall +609.3% vs +602.3% (10y).

### Addendum 35 deviations recorded before the rerun of 35B and 35C (no parameter or rule changed)
- 35B: Yahoo's chart endpoint silently returns MONTHLY bars for range=max (first run: episodes dated on the 1st of months, S&P "Sharpe" 4.05,
  no sector fund reached 252 bars for beta). Results of that run are void. Fetch changed to daily bars via period1/period2 (from 1993), with a
  check that fails if bars are not daily.
- 35C: GDELT rejected the query ("Parentheses may only be used around OR'd statements") and rate-limited (HTTP 429). Query rewritten to the
  equivalent `Iran (war OR strike OR attack OR missile OR Israel OR "Strait of Hormuz") sourcelang:english`; pause 12 s, back-off 30 s x try.

## Results of Addendum 35B (`trader/research/longhist35`; daily bars, separate job 2026-12-15 11:10 UTC)
Window 1999-12-01 -> 2026-11-20, S&P price index +394.4% (1999-2012 +2.0%, 2013-2026 +384.5%), Sharpe 0.405, maxDD -56.8%.
- PASSES (rule incl. beating sec_all in the same regime): `sec_loser3.dd10_turn` (+431.4%, halves 8.6 / 389.2, Sharpe 0.420, maxDD -56.5%;
  weekly sleeve-minus-S&P when on +0.30% [+0.07, +0.54], n=169; DSR N=18 0.56), `sec_loser3.dd20` (+408.3%, DSR 0.20) and
  `sec_loser3.dd10_vixfall` (+400.7%, DSR 0.13). All "could be luck" by DSR < 0.95, but dd10_turn is the first line in this repo whose
  in-regime weekly interval excludes zero over 27 years. Reading: once the S&P is 10%+ off its high AND closes back above its 10-day average,
  20% in the 3 sector funds that fell most over the last 20 sessions added about +37 points over 27 years (+1.4 points a year at most).
- Highest-beta sectors (sec_beta3) did not help; buying at a VIX spike hurt every sleeve (sec_loser3.vixspike +371.9%, sec_all +387.8%).
- Sectors in dd10 weeks (mean weekly return minus S&P): consumer discretionary XLY +0.23% [+0.04, +0.43] (the only interval above zero),
  utilities XLU -0.15% [-0.42, +0.11]; in the 8 weeks after a spell ends, tech XLK +0.20% [-0.11, +0.52], energy XLE -0.28%. No sector is a
  reliable "drawdown mover" on its own; which sector leads changes by episode (2000-03 tech -26.8 points; 2008-09 financials -16.2, energy
  -14.3; 2020 tech +6.6, energy -9.1; 2022 energy +15.4, discretionary -13.7; 2025-04 tech +5.4, energy -7.5). That is why the "worst 3
  sectors after the turn" rule works better than any fixed sector.

## Results of Addendum 35C (`trader/research/news35`; two passes because GDELT rate-limited the GitHub runner)
Coverage: 1,257 news days (2017-01 -> 2018-06 and 2022-06 -> 2025-06-14); 2018-07 -> 2022-05 and 2025-06-15 -> 2026-11 could not be
downloaded (HTTP 429 / time budget), so the most recent conflict period is NOT covered. Verdict on what exists: NO LINK.
- T1: weekly Iran-conflict news share vs XLE realized volatility, Spearman -0.18 [-0.33, -0.03] (negative: heavy-news weeks were, if anything,
  calmer for energy); XOP -0.15 [-0.32, +0.03].
- T2: 55 spike days vs 808 others: next-5-session XLE volatility -2.6 points [-6.6, +1.0]; XLE minus S&P over the next 5 sessions -0.02%
  [-0.98, +0.92]; the halves disagree in sign (before 2022 +1.22%, after -0.54%). No lead, nothing tradeable.
- Same-day: XLE was up on 11 of the 15 biggest news days (e.g. 2023-10-09 +3.3%, 2024-10-01 +2.3%, 2025-06-13 +1.7%), i.e. the market reprices
  energy the same day the news breaks, before a next-open trade could act; the following 5 sessions average out.

## Addendum 37 (2026-12-15): market-environment indicators (macro, credit, rates, commodity, volatility/leadership), EXPLORATORY (written before any run)
Numbering: PR 13 used 34-35; 36 is left to the parallel "luck check" thread. Question (owner): can a "market environment" indicator (e.g. tech
in Covid, recession signals) be used to raise return? Script: `scripts/envregime.py`. Research only: paper, auto, orders and live are unchanged.
Round-1 categories came from five literature reviews (one per category) done before any data was pulled; thresholds below are taken from
those reviews (published where a source exists, otherwise a common practitioner convention, marked [conv]). None was chosen by looking at
returns. Categories may be revised in later rounds; every revision is written here before it runs, and counts as new trials.

Data (fetched in the GitHub job; point-in-time rules are part of the definition):
- Yahoo daily bars: ^GSPC ^VIX ^VIX3M DX-Y.NYB and the 9 Select Sector SPDRs (XLK XLF XLE XLV XLI XLY XLP XLU XLB), via longhist.fetch_daily.
- FRED CSV (fredgraph.csv?id=): T10Y3M, BAA10Y, DGS10, DCOILWTICO (daily; a value dated d is used from the next session after d),
  DFEDTAR (to 2008-12-15) + DFEDTARU (after; daily target, same next-session rule), ICSA (weekly, week ending Saturday d: used from d+6 days),
  SAHMREALTIME (monthly, real-time vintage by construction; month M used from day 12 of M+1), CPIAUCNS (monthly, not seasonally adjusted, not
  revised; month M used from day 20 of M+1). Known gap: government-shutdown delays (2013-10, 2025-10/11) are not modelled.
- Excluded on purpose: NFCI/ANFCI and STLFSI4 (re-estimated every week; FRED serves only the last vintage, so a backtest would look ahead);
  ICE BofA high-yield spreads (FRED keeps ~3 years); the Caldara-Iacoviello GPR index (Excel only, preliminary values revised; Addendum 35C
  already found no Iran-news edge). ICSA is the revised series (small look-ahead), kept and labelled.

Tilt baskets (equal weight, weekly): DEF = XLP XLV XLU; CYC = XLY XLF XLI XLK; CYC3 = XLF XLY XLI; REAL = XLE XLB; RATE = XLF XLE;
DEFE = XLP XLV XLE; DOLLAR = XLU XLP; LOSER3 = 3 funds with the worst 60-session return; RIDE = every fund with a 504-session return >= 100% and
a close above its 200-day average (S&P if none); LEAD2 = 2 funds with the best 12-1 month return (sessions t-252..t-21).

Regimes (flags evaluated at every session close from data available at that close; read at the weekly signal close like Addenda 34-35):
  Recession / cycle
  - curve_inv      T10Y3M 10-session mean < 0 (Estrella-Mishkin 1996/98)                                       -> DEF
  - curve_steep    the 10-session mean crosses back above 0 after >= 63 sessions below; ON for 252 sessions  -> CYC  (early cycle, add risk)
  - sahm           SAHMREALTIME >= 0.50 ON, OFF when < 0.30 (Sahm 2019; exit [conv])                           -> DEF
  - sahm_recover   SAHMREALTIME falls back below 0.50 after a sahm spell; ON for 252 sessions               -> CYC
  - claims         ICSA 4-week mean >= 1.20 x its 52-week low of the 4-week mean [conv]                         -> DEF
  Credit
  - credit_onset   BAA10Y 5-session mean up >= 0.50 over 60 sessions AND above its 250-session median [conv; Gilchrist-Zakrajsek 2012] -> DEF
  - credit_ease    BAA10Y 5-session mean <= 0.75 x its 120-session max AND that max >= 2.50 [conv; Fama-French 1989]          -> CYC3
  Inflation / rates / Fed
  - infl_high      CPIAUCNS YoY >= 4%, or >= 3% and up >= 2 points over 12 months; OFF when < 3% and below 3 months earlier
                   [conv; Neville et al. 2021, Ang-Briere-Signori 2012]                                         -> REAL
  - rate_shock     DGS10 252-session change >= +1.00 ON, OFF when < +0.50 [conv; Gormsen-Lazarus 2023]           -> RATE
  - fed_ease       last change in the fed funds target was a cut (Jensen-Mercer-Johnson 1996; Conover et al. 2008)  -> CYC
  - fed_ease_up    fed_ease AND S&P above its 200-day average                                                   -> CYC
  - fed_tight      last change was a hike                                                                       -> DEFE
  Commodity / dollar
  - oil_shock      month-end WTI > 1.20 x the max of the 36 previous month-ends (Hamilton 2003 NOPI, 20% [conv]); stays ON
                   while the month-end close >= 0.90 x the max of the last 12 month-ends; switches at month-ends only -> REAL
  - dollar_surge   DX-Y.NYB 126-session change >= +8% ON, OFF when < +3% [conv; Avdjiev et al. 2019]            -> DOLLAR
  Volatility / euphoria / leadership
  - vix_clear      panic = ^VIX / ^VIX3M > 1; after a panic, 3 consecutive closes < 1 start a 63-session ON spell (a new
                   panic ends it). Never ON before ^VIX3M exists (2007-12).                                    -> LOSER3
  - extended       S&P >= 1.20 x its 200-day average [conv]                                                     -> DEF
  - bubble_ride    at least one fund has a 504-session return >= 100% and closes above its 200-day average (Greenwood-Shleifer-You
                   2019 run-up definition; ride/exit rule [conv])                                               -> RIDE
  - lead_disp      cross-fund st.dev. of 252-session returns above its trailing 1260-session median (Moskowitz-Grinblatt 1999 industry
                   momentum, dispersion gate [conv])                                                            -> LEAD2

Test A (long history, 1999-12-01 -> 2026-11-20, halves split 2013-01-01): baseline 100% S&P; book = 80% S&P + 20% tilt sleeve when ON
(regime_sleeves.combine, 0.1% on money moved). Controls for each regime: (i) `all` = the 9 funds equal weight with the same ON/OFF timing,
(ii) `always` = the same tilt sleeve held at 20% all the time, (iii) placebo = 500 circular shifts of the weekly ON/OFF series by 52+ weeks
(seed 37). A PASSES if: beats the S&P in both halves, Sharpe >= S&P, maxDD within 3 points, full return > `all` AND > `always`.
Reported, not part of the pass: placebo percentile of the full return, DSR with N = 18, weekly sleeve-minus-S&P when ON with 95% bootstrap.
Test B (stock core; 10y 2017-11-30 -> 2026-11-20 half 2022-11-30, and 5y 2022-11-30 -> 2026-11-20 half 2024-11-29): core = grid2
`fw_u500_etf`. For each regime two sleeves: `etf` = the same tilt basket of sector funds; `stk` = 20 stocks with the best 126-session
return among the month's top-500 universe whose sector (trader/sectors.json) maps to the basket's funds (XLK Technology, XLF Financials,
XLE Energy, XLV Health Care, XLI Industrials, XLY Consumer Discretionary, XLP Consumer Staples, XLU Utilities, XLB Materials); for LOSER3 the
stock sleeve is regime35's `lows52` (20 highest-beta stocks near a 52-week low). Rule = Addendum 34 (beats the core in both halves of both
windows, Sharpe >= core in both, maxDD within 3 points in both).
HEADLINE: a regime is a candidate only if it PASSES test A and one of its sleeves survives test B. A candidate earns a forward shadow line
only by owner decision; nothing changes paper or live trading.
Round 2 (planned): one reviewer per category reads the results and may propose up to 2 changed or new regimes; they are written here
before running and judged by the same rule, with the trial count raised accordingly.

### Addendum 37 deviation recorded before the rerun (no rule or threshold changed)
- First run (job 49635144072): every FRED download timed out from the GitHub runner, so all FRED-based regimes were never ON and
  their rows are void (only dollar_surge, vix_clear, extended, bubble_ride and lead_disp were really tested). The fetch now tries curl and
  urllib with browser headers, two URL forms and three rounds. If FRED still cannot be reached, Yahoo stand-ins are used and named in the
  report: T10Y3M = ^TNX - ^IRX (13-week bill instead of the 3-month constant maturity), DGS10 = ^TNX, DCOILWTICO = CL=F (front-month
  future). Same next-session lag. Sahm, claims, BAA10Y, CPI and the Fed target have no stand-in and stay untested if FRED fails.

## Addendum 37 round 2 (2026-12-16), written before any round-2 run
Round-1 summary (job 49642968858, details in the PR): FRED cannot be reached from the GitHub runner (probe: `trader/research/env37/probe.txt`), so
only curve_inv, curve_steep, rate_shock (Yahoo stand-ins), oil_shock (never fired: broken threshold), dollar_surge, vix_clear, extended (never
fired), bubble_ride and lead_disp were really tested. Only dollar_surge passed test A (placebo 0.96); no regime survived test B; no candidate.
Three category reviewers read those results and proposed the set below (fixes of broken definitions are marked FIX; nothing was tuned to round-1
numbers). Dropped as tested-and-failed or untestable: curve_inv, curve_steep, rate_shock, vix_clear, extended, bubble_ride, lead_disp; replaced:
sahm/claims/credit/infl/fed/oil definitions that depended on FRED.

New data (all reachable from the runner per the probe):
- DBnomics BLS: CPI-U NSA `BLS/cu/CUUR0000SA0` (identical to CPIAUCNS, not revised; month M used from day 20 of M+1) and unemployment rate
  `BLS/ln/LNS14000000` (latest vintage: revisions are a small look-ahead, labelled; month M used from day 12 of M+1).
- US Dept of Labor `oui.doleta.gov/unemploy/csv/ar539.csv`: national NSA initial claims = sum of column c3 over states per rptdate; a week
  is used from rptdate + 12 days (conservative). The report prints the 2020-03/04 weeks as a sanity check.
- NY Fed effective fed funds rate (daily from 2000-07; value dated d used from the next session). Yahoo HYG (2007+), IEF.

Round-2 regimes (13; tilts as in round 1):
  Recession: sahm (FIX source: Sahm = 3-month mean unemployment minus the min of the 3-month means of the prior 12 months; ON >= 0.50, OFF < 0.30)
             -> DEF; sahm_recover (same series, round-1 rule) -> CYC; claims_yoy (FIX for NSA data: 4-week mean / the same 4-week mean 52 weeks
             earlier >= 1.20 ON, OFF < 1.10; cannot turn ON while the 4-week mean is below its level 104 weeks earlier) -> DEF
  Credit:    hyg_stress (HYG/IEF close ratio 20-session change <= -2% ON, OFF > -1%; Addendum 35's flag) -> DEF;
             credit_calm (stress = ratio <= 0.95 x its 60-session max; after stress, 5 consecutive closes above its 50-session mean start a
             126-session ON spell; a new stress ends it) -> CYC3. Both exist only from 2007.
  Inflation/Fed: infl_high (FIX source, round-1 rule) -> REAL; infl_fall (12-month peak of CPI YoY >= 4% and YoY <= peak - 1.5 points; ON 126
             sessions from each new trigger) -> CYC; fed_pivot_cut / fed_first_hike from an EFFR change detector (5-session median m5,
             change when |m5(t) - m5(t-10)| >= 0.20, 30-session refractory, ignored when both m5 values < 0.30): pivot_cut = a cut when the last
             change was a hike or there was no change for 504 sessions, ON 252 sessions -> CYC; first_hike = a hike after a cut or after 504
             sessions with no hike, ON 252 sessions -> DEFE
  Commodity/dollar: oil_nopi (FIX: Hamilton NOPI without the 20% add-on: CL=F month-end >= max of the 36 previous month-ends; exit as round 1)
             -> DEFE; dollar_surge (kept, round-1 rule) -> DOLLAR; dollar_fall (mirror: 126-session change <= -8% ON, > -3% OFF) -> REAL
  Volatility: vix_stress_turn (armed when the S&P is 10%+ below its 252-session high and ^VIX/^VIX3M > 1 on any of the last 20 sessions;
             3 consecutive closes with the ratio < 1 while armed start a 63-session spell; a new 252-session S&P low or a new armed panic ends it)
             -> LOSER3 (stock sleeve lows52); cyc_leadership (geometric-mean price ratio of XLY XLF XLI XLK over XLP XLV XLU: ON when above its
             200-session mean AND up over 126 sessions; OFF only after 10 consecutive closes below the mean) -> CYC
Pass rules unchanged (test A and test B as in round 1; headline = A pass and B survive). DSR now uses N = 31 (18 + 13 trials).
Added, reported, not part of the pass: a FAMILY placebo for test A: the mean over the 13 regimes of (book return - S&P return), against 500
joint circular shifts that move every regime's ON/OFF series by the same offset (seed 37); and test B ON-week diagnostics (already printed).
Count note (before the run): the round-2 list has 14 lines = 13 new or rebuilt regimes + dollar_surge kept from round 1; the family placebo
uses every line that is ever ON; the DSR trial count stays N = 31.

## Results of Addendum 37 (rounds 1 and 2; `trader/research/env37*`, `env37r2*`)
Data: FRED was unreachable from the runner in every run, so round 1 tested only 9 of 18 regimes (Yahoo stand-ins for the curve, 10y yield and
oil). Round 2 used BLS (via DBnomics), Labor Dept claims (sanity: 6.16M NSA initial claims in the week of 2020-04-04), NY Fed EFFR (detected
changes match FOMC moves, e.g. cuts 2001-01, hikes 2004-07, 2015-12, 2022-03) and Yahoo HYG/IEF. A cancelled round-2 run (job 49687572054)
already produced test A; the rerun (49701437888, same code apart from a faster FRED skip) reproduced it and added test B.
VERDICT: NO CANDIDATE. No regime in either round passed test A AND survived test B.
- Round 1, test A: only dollar_surge passed (placebo 0.96). Test B: no survivor.
- Round 2, test A (S&P 1999-2026 +394.4%): PASS hyg_stress (DEF, +405.4%, plc 0.91, DSR(31) 0.08), infl_high (REAL, +434.3%, plc 0.91, DSR 0.31),
  fed_first_hike (DEFE, +428.1%, plc 0.95, DSR 0.65, weekly +0.16% [-0.02, +0.34]), dollar_surge (DOLLAR, +434.7%, plc 0.96, DSR 0.28).
  Family placebo (14 regimes shifted jointly): mean +8.4 points vs the S&P, 92nd percentile: suggestive, not significant.
  Failed: sahm, sahm_recover, claims_yoy, credit_calm, infl_fall (failed only vs the CYC tilt held always; plc 0.97), fed_pivot_cut,
  oil_nopi, dollar_fall, vix_stress_turn, cyc_leadership.
- Round 2, test B (core 10y +601.7%, 5y +219.7%): nearest miss fed_first_hike.etf (XLP XLV XLE while ON): 10y +644.0%, Sharpe 0.976 vs 0.945,
  maxDD -34.2% vs -35.9%; 5y +231.4%, Sharpe 1.310 vs 1.265, maxDD -20.7% vs -22.7%, but 5y first half 92.4% vs 93.7% (fails one of
  eight checks). Its stock version fails (10y +596.5%). infl_high.etf: 10y +659.3% but 10y second half and the 5y window fail.
  Recession signals hurt the core: sahm.etf 10y +497.1% (weekly -0.58% [-1.16, -0.02] while ON).
Reading: the only consistent theme is "tightening/inflation environment -> staples, health care and energy funds" (fed_first_hike, infl_high,
dollar_surge all point the same way). Recession and credit-stress signals arrive too late or too often; volatility/leadership gates mostly cut
time in a tilt that works better held always. Nothing changes paper or live trading.
## Addendum 36 (2026-12-15): challenge the luck check (deflated Sharpe), EXPLORATORY, research only (written before any run)
Owner's question: is the luck check (deflated Sharpe ratio, DSR, Bailey & Lopez de Prado 2014, used as a "could be luck" label since Addendum 34)
keeping us from return, or is it limiting losses? Every recent survivor failed it (DSR 0.04-0.56). Nothing here changes paper, auto, orders or the
live account, and no rule from Addenda 34-35 is re-judged: this addendum judges the CHECK, not the sleeves.
Data: the daily curves of the 36 (Addendum 34) + 32 (35A) sleeve x regime trials next to the live core (10y and 5y windows) and the 18 (35B) sector
trials next to the S&P (1999-12 -> 2026-11), all at w = 20% with the existing combiner (`regime_sleeves.combine`). 35A and 35B curves are
re-dumped by the research job from the same scripts and parameters (a `--dump` flag only; no rule or parameter changes). Scripts:
`scripts/luckcheck.py` (methods), `scripts/luck_sim.py` (placebo, power, walk-forward). Stdlib only. Seeds 36.
Questions and tests (fixed now):
- Q1 Is the deflation what fails them? Report, for every rule survivor, the plain probabilistic Sharpe (PSR vs 0, no multiple-testing
  penalty, N = 1), DSR at N = 1, 2, 5, 10, N_eff and the N used before, and the minimum track record length (years of data needed for PSR >= 0.95
  at the observed information ratio). If PSR (N = 1) is already below 0.95, the multiple-testing penalty is NOT what fails them.
- Q2 Is N too big? Effective number of independent trials N_eff from the eigenvalues of the correlation matrix of the trials' daily excess
  returns (participation ratio (sum l)^2 / sum l^2, and the count of eigenvalues needed for 95% of variance); DSR recomputed with N_eff.
  Also report the implementation check: the trial-Sharpe variance used by the DSR comes from the window's own trials while N may count
  earlier addenda; we report DSR with variance and N from the same set.
- Q3 Other luck checks on the same trials: stationary-bootstrap (mean block 20 sessions, 2,000 resamples) p-value of mean daily excess > 0 per
  trial; Holm and Benjamini-Hochberg at 5%; White's Reality Check and Hansen's SPA for "best trial beats the core"; probability of backtest
  overfitting (PBO) by CSCV with 16 blocks (Bailey et al. 2017). Reported side by side with the DSR.
- Q4 Placebo timing (calibration, the most direct luck test for regime sleeves): shift each trial's weekly regime-on series by a random
  circular offset (keeps the share and clustering of on-weeks, breaks the link to real market drops), 1,000 shifts. Report, per trial, where
  the real result ranks among its shifts (one-sided p), and for the family the share of shifts in which ANY trial passes the Addendum 34 rule
  (false-positive rate of the rule alone). If the rule alone already passes placebo trials rarely (<= 5%), the DSR adds little protection; if
  often, the DSR (or a stand-in) is needed.
- Q5 Power: synthetic worlds where the sleeve's true in-regime edge equals the observed mean (weekly stationary bootstrap of on-weeks with that
  mean kept) vs zero edge. Share of worlds where DSR >= 0.95 (N used before and N_eff), PSR >= 0.95, and the Addendum 34 rule passes, for
  9 years and for 27 years of data. A check with power < 20% at the observed edge cannot tell a real edge from luck; it is not protecting
  money, it is just silent.
- Q6 Out of sample (what would actually have happened): walk-forward with yearly re-selection on (a) the 35B sector trials (select on data up to
  each Nov 30 from 2005, hold the next 12 months, 21 out-of-sample years) and (b) the Addendum 34 + 35A trials (select from 2020-11-30, 6 years,
  descriptive only). Selection policies: P0 baseline only; P1 every trial that passes the in-sample rule (beats baseline in both in-sample
  halves, Sharpe >= baseline, maxDD within 3 points), equal weight across chosen trials' combined books; P2 = P1 AND DSR >= 0.95; P3 = P1 AND
  PSR >= 0.95; P4 = P1 AND Holm-significant; P5 the single best in-sample trial by return. Report out-of-sample return, Sharpe, maxDD and
  worst 12-month period vs P0, and how often each policy holds anything.
Verdict rule (fixed now): the DSR is COSTING RETURN if P1 beats P2 out of sample in the 21-year walk-forward by more than its 95% bootstrap
interval of yearly differences (excludes zero) without a deeper maxDD than 3 points; it is LIMITING LOSSES if P2 beats P1 the same way; otherwise
it is NOT DECISIVE and the reading falls to Q4/Q5 (calibration and power). Any proposed replacement check earns a new preregistration only.
Caveats fixed now: the 10y window has 4-5 drawdown episodes, so Q6(b) is anecdote; 35B sector funds are survivorship-free but price-only; all
trials share the core or the S&P as baseline, so they are positively correlated, which is exactly what N_eff measures.

## Results of Addendum 36 (`trader/research/luck36/`; research job 2026-12-15 20:0x UTC, run 49635015637)
VERDICT BY THE RULE: NOT DECISIVE. The deflated Sharpe neither cost return nor saved money out of sample, because the trials it rejected made
almost no difference either way. Reading falls to Q4/Q5: the DSR has close to zero power for 20% regime sleeves, and the Addendum 34 rule alone
passes random timing most of the time.
- Q1 (penalty?): with NO multiple-testing penalty (PSR, N = 1) the survivors still mostly fail 0.95: Addendum 34 rev20.dd10 0.815, beta.dd10
  0.780; 35A 0.75-0.947 (best rev20.dd10_vixfall 0.947); 35B sec_loser3.dd10_turn 0.952 (the only one >= 0.95). Minimum track record at the
  observed edge: 9-52 years (35A), 30-41 (34), 26-510 (35B). The deflation is not what fails them; the sample is too short for the size of edge.
- Q2 (N too big?): N_eff (participation ratio) 6.5 of 36 (34), 4.6 of 32 (35A), 6.3 of 18 (35B). DSR at N_eff: 0.30-0.76; no line reaches 0.95.
  N = 136/168 overstated the penalty, but fixing it does not change any label.
- Q3 (other checks): bootstrap Holm and BH reject nothing in any set. White RC p 0.65 / 0.32 / 0.12, Hansen SPA 0.61 / 0.58 / 0.39, PBO 0.54 /
  0.58 / 0.30 (34 / 35A / 35B). No set-level evidence of an edge; 35B is the closest.
- Q4 (placebo timing, 1,000 circular shifts): the Addendum 34 rule passes AT LEAST ONE random-timed trial in 95% (34), 98% (35A) and 83% (35B) of
  shifts; mean per-trial placebo pass rate 11-15%. The rule alone does not filter luck. Real timing does beat random timing more often than
  chance: trials with placebo p <= 0.05: 2 of 27 (34; ~1.4 expected), 8 of 32 (35A; ~1.6 expected), 3 of 18 (35B; ~0.9 expected). Only
  sec_loser3.dd10_turn (35B, p 0.002) survives Holm across its family (0.002 x 18 = 0.036). Buying at VIX spikes is the worst timing in every set.
- Q5 (power, weekly approximation): at the observed edge the DSR flags a real edge in a median 0-1% of synthetic worlds (9-10y) and 1-4% (27y,
  3x tiling); PSR 12-25% (1x) and 20-48% (3x). Under zero edge PSR's false-positive rate is 3-5% (calibrated), the DSR's ~0%. Best case
  sec_loser3.dd10_turn: DSR power 26% on 27 years, 86% on 81. The DSR as used is not protecting money; it is silent.
- Q6 (walk-forward, yearly re-selection): 35B 21 years 2005-2026: P0 S&P +453.1%, P1 every in-sample rule passer +452.1%, P2 (DSR gate) never
  holds anything = P0, P3 +450.3%, P5 best backtest +456.7%; P1 - P2 -0.00 points a year [-0.09, +0.08]; maxDD -57.0% vs -56.8%. Stock sleeves
  (6 years, descriptive): 34 P1 +251.8% vs P0 +262.9% (maxDD -38.0 vs -37.0); 35A P1 +230.7% vs +249.6% (maxDD -39.7 vs -36.2), P5 +238.6%.
  So taking rule winners would have cost 11-19 points over 2020-2026 with a deeper drawdown; the DSR's "no" happened to avoid that, but by
  saying no to everything, not by telling good from bad.
Reading: the luck check is not costing ROI. It is also not a working filter: it rejects every regime sleeve regardless of merit. What has
limited losses is the policy around it (paper track only, nothing adopted). A better-matched check for regime sleeves is the placebo-timing test
with a family correction, which has a calibrated false-positive rate and some power; adopting it would need a new preregistration. Nothing in
paper, auto, orders or the live account changes.

## Addendum 38 (2026-12-15): metric combinations, judged by condition, with a family-level placebo, EXPLORATORY (written before any run)
Numbering: 36 = luck-check thread, 37 = market-environment thread (PR 14), so this round is 38. Question (owner): which COMBINATIONS of stock
metrics show promise, so they can later be crossed with the market-environment regimes (Addendum 37) and sectors? Owner's position, tested
here rather than assumed: "regime-conditional combinations are a different hypothesis from the single-strategy failures". Script:
`scripts/combos38.py`. Research only: paper, auto, orders and live are unchanged.

Why the design differs from Addenda 34-35: the luck-check thread (Addendum 36) found (a) deflated Sharpe has ~0% power at our edge sizes, and
(b) under RANDOM regime timing, at least one of 36 lines passes the "both halves" rule 95% of the time. So a per-line pass means little, and a
per-line DSR fail also means little. This round therefore puts the main weight on a FAMILY test (does real condition timing produce more
passes than placebo timing, across all cells at once?) and on whether a combination beats its own parts. Neither depends on the trial count.

Engine, universe, costs, core, windows: as Addendum 35A (`regime_sleeves` engine; weekly signal at the close, fill next open, 0.05% per side;
month-end top-500 universe by 50-day dollar volume; core = grid2 `fw_u500_etf`; combined book = 80% core + 20% sleeve when the condition is ON,
else 100% core, 0.1% on money moved; 10y 2017-11-30 -> 2026-11-20 halves split 2022-11-30; 5y 2022-11-30 -> 2026-11-20 split 2024-11-29).

Metrics (each a percentile rank 0..1 within that week's top-500 universe, from bars up to the signal close only; "high rank = wanted"):
  MOM   residual 12-1 momentum (momentum.residual_scores, the core's own signal)        high = wanted
  BETA  252-session OLS beta vs the S&P (regime_sleeves.betas)                          high
  LOW   close / min(252-session closes) - 1                                             low (nearer the 52-week low)
  DD    1 - close / max(252-session closes)                                             high (deeper drawdown)
  REV   5-session return minus the S&P's                                                low (short-term loser)
  TURN  close / 10-session average close - 1                                            high (turning up)
  LVOL  st.dev. of the last 63 daily returns                                            low (calm stock)
  HI52  close / max(252-session closes)                                                 high (near the 52-week high)
A stock missing any metric of a sleeve is skipped for that sleeve. Composite = mean of the sleeve's metric ranks; sleeve = top 20 by
composite, equal weight, rebuilt weekly (if fewer than 20 qualify, equal weight in those; if none, 100% S&P).

Sleeves (18): the 8 single metrics (parents) and 10 combinations, each with a rationale fixed now (no others will be added this round):
  C1 BETA+LOW        rebound beta (Addendum 35A lows52, rank-based)       C6 MOM+HI52     52-week-high momentum (George-Hwang 2004)
  C2 BETA+REV        high-beta short-term losers (Nagel 2012)             C7 MOM+REV      leaders on a pullback
  C3 DD+TURN         deep drawdown names turning up                       C8 LOW+REV+TURN capitulation then turn
  C4 BETA+DD+TURN    rebound beta with a turn                             C9 LVOL+HI52    calm leaders
  C5 MOM+LVOL        low-volatility momentum (crash-resistant, Barroso-Santa-Clara 2015)   C10 MOM+BETA  aggressive momentum
Conditions (8; read at the weekly signal close; all defined in earlier addenda or fixed now WITHOUT looking at returns):
  always; dd10, dd10_turn, dd10_vixfall, credit (exactly as regime35.flags_at); vix25 (VIX close > 25, Addendum 34);
  calm = S&P above its 200-day average AND VIX close < 20 [conv]; disp_hi = cross-sector st.dev. of 20-session returns of the 9 original
  Select Sector SPDRs above its trailing 252-session median [conv].
Cells: 18 sleeves x 8 conditions = 144 at w = 20%.

Per cell, in each window: full/half returns, Sharpe, maxDD of the combined book; RULE34 = Addendum 34's rule (beats the core in both halves,
Sharpe >= core, maxDD within 3 points). Weekly sleeve-minus-core return while ON (mean, 95% bootstrap). For conditions other than always:
PLACEBO percentile of the 10y combined-book final value among 500 circular shifts of the weekly ON series by >= 52 weeks (seed 38).

Tests (all fixed now):
 F1 FAMILY TIMING (the owner's hypothesis, as a whole): statistic = number of the 126 non-always cells that pass RULE34 in BOTH windows.
    Null = 200 joint circular shifts (one shift applied to every condition's ON series in both windows at once, >= 52 weeks, seed 38),
    recount. p = share of shifts with count >= observed. Second statistic: mean over the 126 cells of the 10y in-condition weekly t-stat
    (mean / s.e. of sleeve-minus-core while ON), same null. SUPPORTED if either p <= 0.05; otherwise "condition timing not distinguishable
    from random timing in this data".
 F2 COMBINATION VALUE: for each combination x condition, does the combination's 10y combined-book return beat BOTH parents' (for C4 and C8:
    all three) under the same condition, and the same in 5y? Count reported vs the count expected if combination and best parent were a coin
    flip (binomial, 80 cells; cells are correlated so this is indicative only).
 PROMISING (per cell) = RULE34 in both windows AND placebo percentile >= 0.90 AND (combinations only) F2 holds in both windows.
 WALK-FORWARD (descriptive): each January 2020..2026, pick the non-always cell with the best combined-book return from 2017-11-30 to that date
    (10y data), hold that cell's book for the year; chain vs the core. Also "every PROMISING-by-trailing-data cell, equal weight".
DSR (N = 144 and N = 312 = 144 + 168) is reported for completeness only; Addendum 36 showed it has ~0% power here, so it is not a gate.

Debate (recorded with the results, in trader/research/combos38/debate.md): for each PROMISING cell (or, if fewer than 3, the 3 best cells
by 10y placebo percentile among RULE34-in-both passers), one advocate argues it is real, one argues "we have tried too many strategies,
this is luck", and a judge rules using only the numbers above plus published evidence. The judge must address the owner's point explicitly:
a regime-conditional combination is a different hypothesis ONLY to the extent F1 says real timing beats random timing and F2 says the
combination beats its parts; otherwise it is another draw from the same search. Outcome labels: CROSS-READY (carry into the crossing with
Addendum 37 regimes and sectors), WATCH, or DROP. Nothing earns paper or live money from this round.

## Results of Addendum 38 (`trader/research/combos38_10`, `combos38_5`, `combos38/verdict.txt`, `combos38/debate.md`; research job 2026-12-15)
Same-cache core: 10y +558.6% (Sharpe 0.922, maxDD -36.3%); 5y +219.7% (1.265, -22.7%).
- F1 FAMILY TIMING: SUPPORTED. Non-always cells passing RULE34 in both windows: 23 (weekly recount; 22 daily) vs null mean 1.44, max 14,
  p = 0.000 (200 joint shifts). Mean 10y in-condition t: -0.33 vs null -0.67, p = 0.030. 19 of the 23 are S&P-drawdown conditions.
- F2 COMBINATION VALUE: NOT SUPPORTED. 16 of 80 cells in each window (11 in both). Deviation recorded after the run: the preregistered
  "coin-flip expectation 40" is wrong because a combination must beat ALL its parents (P = 1/3 for pairs, 1/4 for triples under
  exchangeability), so the correct expectation is ~25 per window; 16 is still below it. Conclusion unchanged.
- PROMISING: 13 cells, all S&P-drawdown or credit conditions: BETA, LOW, REV (dd10, dd10_turn, dd10_vixfall and REV.credit), DD.dd10_vixfall,
  and the only combination, C2 = BETA+REV, in dd10 / dd10_turn / dd10_vixfall. C2.dd10: 10y +655.7% (Sharpe 0.951, maxDD -37.3%), 5y +253.8%
  (1.349, -22.7%), weekly sleeve-minus-core while ON +0.96% [-0.65, +2.65] (n = 89), positive in 6 of 8 half-year episodes.
- dd10_vixfall cells have the highest weekly edge but rest mostly on 2020 (REV.dd10_vixfall: +60.2 of about +67 summed points); 5y has 6 ON weeks.
- WALK-FORWARD: best-to-date cell each year 2020-26 chained +393.7% vs core +429.5%; equal weight of trailing-RULE34 cells +434.0% (2021-26
  +208.9% vs +210.5%). No out-of-sample gain yet.
- DSR (N = 144) for every PROMISING cell <= 0.02 (not a gate; Addendum 36).
- Debate rulings: CROSS-READY = drawdown-conditioned rebound exposure (family) and C2.dd10 as its lead line; WATCH = C2.dd10_vixfall as a
  timing variant; DROP = credit-timed stock cells and multi-metric combinations as a search direction. Nothing changes paper or live trading.

## Addendum 39 (2026-12-16): five follow-ups from Addenda 35B and 37, EXPLORATORY (written before any run)
Research only: nothing here changes the scanner, paper or live trading. The live pack bans ETFs, so sector-fund (".etf") lines are reported
as references only; only stock lines can become candidates. Windows, core and sleeve mechanics are those of Addendum 37 test B: core =
grid2 equity, 10y 2017-11-30 -> 2026-11-20 (halves split 2022-11-30) and 5y 2022-11-30 -> 2026-11-20 (split 2024-11-29); book = core +
20% sleeve while ON, weekly signals, `rs.combine` costs. Long-history references (test A style, 80% S&P + 20% funds, 1999-12-01 -> 2026-11-20,
split 2013-01-01) are printed for every idea that has a fund version.

Stock versions (two, both from the monthly top-500 dollar-volume universe, equal weight, 20 names, rebalanced at the weekly signal):
- stk_big: the wanted sectors' largest names by 63-session mean dollar volume, split as evenly as possible across the wanted sectors
  (closest stock stand-in for the funds).
- stk_mom: Addendum 37's stock_picks (top 20 by 126-session return inside the wanted sectors).
Fund prices may be used as signals (not holdings) by stock lines.

Ideas:
1. worst_sectors (always ON): wanted sectors = the 3 funds with the worst 60-session return (Addendum 37 LOSER3 fund rule).
2. tight (Fed first hike OR high inflation, round-2 flags fed_first_hike | infl_high): sectors staples, health care, energy (DEFE).
   The two parts are printed separately as diagnostics, not judged.
3. cushion (always ON): DEFE sectors. Judged by the cushion rule below, not the return rule.
4. infl_fall (round-2 flag): cyclicals (XLY XLF XLI XLK sectors). Extra condition because it rests on few episodes: the long-history table
   lists every ON spell (dates, CYC funds minus S&P during the spell); every spell must be positive.
5. Pass rule v2 (the "both halves" flaw). A half is ACTIVE when the line was ON in at least 8 weekly signals of that half (always-ON lines
   are always active). Active half: book return > core return (as v1). Inactive half: book return >= core return - 1.0 point (no damage).
   A window with no active half gives "insufficient" and the line cannot survive. Sharpe >= core and maxDD within 3 points: unchanged.
   v2 is applied to the new lines AND re-applied to the 28 Addendum 37 round-2 lines (corerun rerun only to record per-half ON weeks; the
   numbers must match env37r2_10/_5). The report shows v1 and v2 verdicts side by side. Addenda 34/35/38 are not re-judged here.

Verdicts:
- Return lines (ideas 1, 2, 4): SURVIVES = v2 passes in both windows (idea 4 also needs every long-history spell positive).
- Cushion (idea 3): PASSES when, in both windows, Sharpe >= core, maxDD at least 2.0 points shallower than the core, and full-window
  return >= 90% of the core's return.
- Luck check for every stock survivor: deflated Sharpe with N = 39 (31 earlier trials + 8 new stock lines); placebo percentile (500 circular
  shifts, seed 39) for regime lines. DSR < 0.95 is reported as "could be luck". A survivor earns only a forward paper test in a later addendum.

## Results of Addendum 39 (`trader/research/ideas39*`, `env39r2_10`/`_5`; research job run 49719185613, 2026-12-16)
Run notes: the first attempt hit a Yahoo 429 on the price download (re-run once); in the re-run every backtest finished but the judge step
crashed on a text column (`tilt`) in the long-history summary. The fix touches only CSV parsing in `ideas39.py judge`, which was then run on
the committed summaries. The env37r2 rerun matches the original exactly at 5y; at 10y three stock lines moved 1-2 points (oil_nopi.stk,
dollar_fall.stk, cyc_leadership.stk; most likely the refreshed price cache), with no verdict change.
VERDICT: NO CANDIDATE. No stock line survives; nothing changes paper or live trading.
Core: 10y +601.7% (Sharpe 0.945, maxDD -35.9%), 5y +219.7% (Sharpe 1.265, maxDD -22.7%).
1. worst_sectors (always): hurts next to the core. 10y stk_big +485.8%, stk_mom +535.0%, fund +491.5%; 5y +176.1% / +195.6% / +181.3%.
   Long history (80% S&P + 20% funds) +451.0% vs S&P +394.4%: the fund edge over the S&P does not carry over next to the stock core.
2. tight (first hike OR high inflation -> staples/health/energy): stk_big 10y +693.8% (Sharpe 1.010, maxDD -31.1%), 5y +226.2% (Sharpe 1.298,
   maxDD -20.7%), but the 5y first half is 90.0% vs 93.7%: fails one of eight checks again, as in Addendum 37. stk_mom fails more.
   Placebo 1.00 in both windows (long history 1.00) but DSR(39) 0.03 / 0.00: could be luck. Still the most consistent theme.
3. cushion (staples/health/energy always): lowers maxDD by ~3-4 points (10y -32.7% vs -35.9%, 5y -18.4% vs -22.7%) but costs ~22% of the
   core's return (10y +462.3%, 5y +172.0%) and Sharpe is lower at 10y: fails the cushion rule.
4. infl_fall (cyclicals after inflation peaks): passes v2 in both windows (stk_big 10y +636.4%, 5y +233.5%; ON only in 2022-12 -> 2023-06,
   29 weeks) but fails the extra condition (long-history spell 2006-10 -> 2007-04: CYC funds -1.43% vs S&P) and DSR 0.02 / 0.05.
5. Pass rule v2: of the 28 Addendum-37 lines, only infl_fall.etf/.stk change verdict (they survive v2). dollar_surge still fails: it was
   never ON in the 5y window, so v2 marks that window "insufficient" rather than passing it. claims_yoy is the same. v2 removes the automatic
   failure, but it cannot turn missing evidence into a pass.
Reading: "tightening -> staples/health/energy" is the one idea that keeps nearly passing (stock version now matches the fund version), but one
half-window and the luck check stand in the way. Adopt nothing; if pursued, it needs a forward paper test, not more backtest tuning.
## Addendum 40 (2026-12-16): position sizing and partial trades vs the live core, EXPLORATORY (written before any run)
Question from the owner: the live core holds its 20 picks in equal slices (each `dial / 20`, rest in the S&P fund) and every week
trades each name straight back to that slice. Would sizing by conviction, momentum or risk, or trading slices of a position (scaling
in, scaling out, partial moves, letting winners run) do better? Script: `scripts/sizing.py` (stdlib; reuses ghtraders' engine,
`stats`, `judge`, `vol`, `at`). Everything else is the core exactly: weekly signal at the close, fill at the next open, 0.05% per side,
residual 12-1 top 20 with the 41 ETFs competing, top-500 universe refreshed at month-end, 25% vol dial into the S&P computed from each
line's own undialed sleeve curve (as ghtraders). Windows: 10y 2017-11-30 -> 2026-11-20 (split 2022-11-30) and 5y 2022-11-30 ->
2026-11-20 (split 2024-11-29). Reproduction check: `core` within 1.0 point of grid2 `fw_u500_etf` on the same cache, else void.

Sleeve weights below sum to 1 across stocks/ETFs; the dial multiplies them as for the core. Cap: no name above 10% of the sleeve
(2x equal); excess is spread pro rata over the uncapped names (repeat until none exceeds). Scores = the residual scores that rank.
Sizing lines (same 20 names as the core, weights change):
- `z_score` weight proportional to residual score (floored at 0; all-zero -> equal).
- `z_rank` linear rank weights 20, 19, ..., 1 (sum 210).
- `z_tilt` half equal + half `z_score`.
- `z_scorevol` proportional to score / 20-day volatility (conviction per unit of risk).
- `o_invvol` reference only (Addendum 28 line, inverse 20-day volatility), already known to fail.
Slicing lines (equal-weight targets; only how the book moves toward them changes; current sleeve weights = the undialed shadow book's):
- `x_half` each week every name moves halfway from its current sleeve weight to target (dropped names halve each week; a name under
  0.5% of the sleeve is sold fully); new weights renormalized to 1.
- `x_third` the same, one third of the way.
- `x_scalein` a new pick enters at half its slice and gets the full slice the next week if still in the top 20; trims and exits full.
- `x_scaleout` a name leaving the top 20 but still in the top 40 is cut to half a slice; outside the top 40 it is sold. Buys full.
  The sleeve is renormalized to 1 (so up to 40 names can be held).
- `x_ride` let winners run: names staying in the top 20 keep their current weight (no trim back to equal), new picks get 1/20,
  renormalize, then the 10% cap is the only trim.
- `x_band` trade a held name only when its weight is more than 25% (relative) away from its slice; otherwise leave it.
Luck check / placebo: `p_rand_1`..`p_rand_20`, the core's 20 names with random weights (uniform(0,1) normalized, then the cap;
random.Random(seed k)). Not candidates.
Rule (fixed now, same as Addendum 28): a line BEATS THE CORE only if it beats core's return in both halves of BOTH windows, has Sharpe >=
core in both windows, and max drawdown no more than 5 points deeper in either window; AND its 10y return beats the 95th percentile of
the 20 placebo 10y returns. 10 candidate lines are tested, so a lucky pass is plausible. A pass earns a later forward paper track only
and never changes paper, auto, orders or the live account. Also reported (not part of the rule): after-tax return (33% short-term),
turnover/year and costs, since slicing mostly aims at fewer trades. Survivorship (today's list) flatters every line, the core included.

## Results of Addendum 40 (`trader/research/sizing_10`, `sizing_5`; core reproduces grid2 on the same cache: 593.3% / 219.7%)
NOTHING BEATS THE CORE UNDER THE RULE. Near miss: `z_rank`.
- `z_rank` (linear rank weights, top pick 9.5% of the sleeve, 20th 0.5%): 10y +671.5% vs +593.3% (Sharpe 0.976 vs 0.939, maxDD -34.8%
  vs -36.6%); 5y +243.9% vs +219.7% (Sharpe 1.309 vs 1.265, maxDD -21.1% vs -22.7%); beats placebo p95 in both windows (573.3 / 234.9).
  It fails ONE check: 5y first half (2022-11 -> 2024-11) +86.3% vs +93.7%. Recorded as a failure, not re-tuned. Random weightings reach
  625.8% / 259.0% at their best, so a ~10% edge from tilting weights is within reach of luck; only out-of-sample time can settle it.
- Score-proportional weights (`z_score`, `z_tilt`) are within ~1-14 points of the core either way: residual scores of the top 20 are
  too similar for proportional weighting to change much. `z_scorevol` and `o_invvol` again cut drawdown ~5 points but cost ~85 (10y)
  and ~45 (5y) points.
- Every slicing line LOSES return in both windows. Moving part way (`x_half` +509.1% / +188.9%, `x_third` +474.5% / +182.9%) cuts turnover
  from 18.7x to 10-13x a year and saves ~$900-1,230 of costs over 10y, but gives up 84-119 points: momentum rewards acting on the new
  ranking at once. Scaling in (+558.6% / +212.4%), scaling out through a top-40 buffer (+551.6% / +202.9%), letting winners run without
  trimming back to equal (+511.6% / +196.6%) and a 25% rebalance band (+565.8% / +217.5%) all trail the core. Deviations noted in review,
  not changed: `x_band` still makes small trades when the sleeve is renormalized; `x_half`, `x_third`, `x_scalein`, `x_band` are not
  capped (they cannot exceed the cap by much from equal targets).
Reading: equal slices with full weekly moves remain the best tested way to hold the core's picks. Nothing is adopted; paper, auto,
orders and the live account are unchanged. If the owner wants to pursue `z_rank`, the honest next step is a new addendum that runs it as
a forward paper strategy beside res_etf_w (no real money) and judges it on months that did not exist when this rule was written.
## Addendum 29 (2026-12-18): recessions, crashes and what calls the upturn, RESEARCH ONLY (written before any run on real data)
Question (owner, 2026-12-18): how long do recessions and stock crashes last on average, which indicators signal the upturn, and
what is the best way to call the swing back up from history? Script: `scripts/recovery.py` (stdlib). Data: S&P 500 daily closes
from Yahoo (^GSPC, 1927-12-30 on, price only, no dividends) and FRED series (NBER recession flag USREC; UNRATE, ICSA, INDPRO,
PERMIT, UMCSENT, BAA, GS10, TB3MS, FEDFUNDS). Honest limit: the author knows the broad history of these episodes, so nothing here
is tuned: every threshold below is a round number fixed now and no threshold is changed after the run. FRED gives today's revised
numbers, not what was known at the time (ALFRED vintages would fix this; not used), which flatters the macro signals.
Publication lag (applied everywhere): monthly macro (UNRATE, INDPRO, PERMIT, UMCSENT) usable from the first day of month M+2;
monthly market averages (BAA, GS10, TB3MS, FEDFUNDS) from the first day of M+1; weekly claims from the week-end date + 6 days.

Part A, descriptive (no rule, reported as measured):
- Bear markets on daily closes: a bear starts when the close is 20%+ below the highest close since the last bear's trough; its trough
  is the lowest close before the index closes 20%+ above that low (which ends it). Report for each: peak, bear-state date (first
  close at -20%), trough, depth, peak->trough days, trough->back-to-the-old-peak days. Also all 10%+ declines bucketed 10-20 / 20-30
  / 30-50 / 50+% with median durations.
- NBER recessions since 1929 (USREC): length, S&P peak and low dates relative to the recession start/end, and for each recession the
  month of each indicator's turn within 18 months either side of the NBER trough (S&P monthly low, claims peak, unemployment peak,
  IP low, permits low, sentiment low, credit-spread peak, curve 10y-3m low). Median lead (+) / lag (-) vs the NBER trough, months.

Part B, calling the swing. For each bear, signals are watched from the bear-state date to trough + 24 months; each fires once,
the first time its condition holds on or after the bear-state date (macro conditions are "improved X from the worst value seen since
the bear-state date", using only data published by that day; the signal is checked daily on published values).
Baselines: `b_down20` buy at the bear-state date; `b_down30` first close 30%+ below the peak; `b_dca12` buy equal amounts every
session for 12 months from the bear-state date (average price).
Price signals (1928 on): `p_up20` close 20%+ above the lowest close since the bear-state date; `p_200d` close above its 200-day
average; `p_cross` 50-day average above the 200-day; `p_10m` month-end close above its 10-month average (fill next session).
Macro signals: `m_unrate` unemployment 0.3 points below its worst; `m_claims` claims 4-week average 10% below its worst (1967 on);
`m_indpro` IP 1% above its worst; `m_permit` permits 10% above their worst (1960 on); `m_sent` sentiment 10 points above its worst
(1978 on); `m_spread` BAA-GS10 0.5 points below its worst (1953 on); `m_curve` GS10-TB3MS 1.0 point above its worst; `m_fed` fed
funds 1.0 point below its worst (1955 on). One composite: `c_trend_credit` p_200d and m_spread both true.
A signal is scored only on bears whose bear-state date has its data. If it never fires in the window it is scored at the window-end
close and counted as a miss.
Metrics per bear: `premium` = fill price / trough close - 1 (what you paid over the exact bottom; early and late both cost);
`pain` = worst close in the 12 months after the fill / fill - 1; `lag` = sessions from the trough (negative = before the bottom);
`fwd12` = 12-month price return from the fill.
Rule (fixed now): a signal CALLS THE SWING BETTER than blind buying only if, on the bears it covers (at least 8), its median premium
is below the median premium of BOTH b_down20 and b_dca12 on the same bears, its median pain is no worse than -10%, and it wins on
both halves (bears with bear-state before / from 1980-01-01; a half with fewer than 3 bears is skipped and reported). 15 signals on
about 15-20 bears: a lucky pass is plausible, and Part B is about entry timing for cash already waiting, not a forecast.
Nothing here changes paper, auto, orders or the live account; a pass only earns a later pre-registered overlay test on the core.

## Results of Addendum 29 (2026-12-18, `trader/recovery/`; S&P 500 daily 1927-12-30 -> 2026-12-18, FRED as of the same day)
NOTHING PASSES. No signal buys closer to the bottom than blind buying in both halves; every signal and baseline pays a median
15-33% over the exact low. The bottom itself is not predictable from these data. What signals do buy is far less pain afterwards.
Part A (descriptive):
- 27 confirmed bears since 1929 (the 1930s split into many because of 20% rallies): median depth -32.9%, peak->trough 240 days,
  trough->old peak 650 days. Post-war (15 bears): median -28.5%, ~12 months down (355 days), ~15 months back to the old peak (464).
  Declines from a record: 10-20% (15 cases) median 87 days down, 89 back; 20-30% (5) 282 / 337; 30-50% (5) 543 / 650; 50%+ (2): 1929-32 -86% (25 years back to the
  record, 1954) and 2007-09 -57% (4 years back, 2013). drawdowns.csv lists them all.
- 15 NBER recessions since 1929: median 10 months (mean 12.5). The S&P's high came a median 8 months before the NBER peak, and its
  monthly low a median 5 months BEFORE the NBER trough (14 of 15). Jobless claims peaked ~1 month before the trough (6 of 8), permits
  2.5 months before (5 of 8), the credit spread ~1.5 months before (6 of 10), industrial production at the trough, and unemployment
  3 months AFTER it (0 of 12 before). The curve low and the fed-funds peak come 14-15 months before: too early to time anything.
  Window caveat: turns are the extreme within 18 months of the trough, so 1945, 1980 and 2020 pick up neighbouring lows.
Part B (median over the bears each signal covers; full table in report.txt, per-bear rows in signals.csv):
- Baselines: b_down20 premium +19.5%, pain -17.3%, fwd12 +2.7%; b_dca12 +18.7%, -16.4%, +8.0% (27 bears).
- Trend: p_200d +18.4% / -7.5% / fwd12 +18.0%; p_10m +18.4% / -5.4% / +18.0%; p_cross +18.8% / -6.8%. About the same price as
  blind buying, with less than half the further loss and a far better next 12 months. Fail: lose the pre-1980 half (and p_200d's
  pain is -16% pre-1980; it bought a false rally in 2001 and fell another 33%).
- m_indpro (IP 1% off its low) +15.1% beat both baselines overall and post-1980 (+13.2%) but lost pre-1980 and pain -11.9%: fail.
- Confirmation signals with little pain but a higher price: m_claims +22.5% / -0.7% (10 bears), m_permit +19.2% / -4.6% (12),
  m_spread +32.7% / -4.0%, m_unrate +33.2% / -0.9%, c_trend_credit +32.4% / -2.6%. Waiting for the economy to turn costs a
  further 5-15 points of the rally. m_fed (Fed cutting) +30.5% with -13.4% pain: the worst of both.
Reading: you cannot buy the bottom with these signals, and price is the only thing that turns before the economy. For cash already
waiting in a bear, a trend turn (close above the 200-day average, or month-end above the 10-month average) pays about what blind or
averaged buying pays but avoids most of the extra drawdown; jobless claims 10% off their peak is the calmest macro confirmation.
None of this changes paper, auto, orders or the live account (the core already has a regime and a volatility dial). The trend-turn
re-entry is the only candidate worth a later pre-registered overlay test on the core.
