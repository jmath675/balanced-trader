# Addendum 38 debate, round 1: the candidates (after results)

Inputs: `debate_input.txt` (verdict, cell numbers, per-episode table, coordinator notes). Advocate and skeptic: Sonnet workers, run
independently; judge: coordinator (Opus). Note: the debaters' input briefly contained a second per-episode table built with a one-week
misalignment (flags applied to the segment BEFORE they act); both noticed the two tables disagreed. It was removed; the table in
`debate_input.txt` now is the correctly aligned one, and the rulings below use only that table.

## Owner's point: "new combinations given market conditions are a different hypothesis"
- **Conditions: SUPPORTED.** F1 count 23 vs null mean 1.44 (max 14 in 200 joint shifts), p = 0.000; mean t p = 0.03. The skeptic conceded
  "this is just multiple-testing noise" is wrong for the family. Real market timing beats random timing, so the blanket "we've tried too
  many strategies" objection does not dispose of condition-timed sleeves as a class.
- **Metric combinations: NOT SUPPORTED.** A combination beat all its parents in 16 of 80 cells per window, below the ~25 expected by chance
  (the preregistered "40" was mis-computed; see Results). Mixing two or three metrics did not add over the best single metric.
- **It is one finding, not 23.** 19 of 23 passes are S&P-drawdown conditions; the evidence is ~5 independent drawdowns (2018Q4, 2020,
  2022, 2023-10, 2025-04). Mechanism fits: the core is residual momentum, and momentum crashes in rebounds after drawdowns
  (Daniel-Moskowitz 2016); MOM's own drawdown cells are flat, every rebound-type sleeve beats it.

## Rulings
| Candidate | Advocate's best point | Skeptic's best point | Ruling |
|---|---|---|---|
| D. Drawdown-conditioned rebound exposure (family) | F1 passes; 7 different sleeves agree in sign; MOM control flat | ~5 episodes; walk-forward ~= core (+434.0% vs +429.5%, 2021-26 +208.9% vs +210.5%); drawdown not reduced | **CROSS-READY** as the hypothesis to cross with Addendum 37 regimes and sectors; size is small (+50-100 points over 10y at 20%) |
| A. C2.dd10 (high-beta 5-day losers while S&P 10%+ off high) | Only combination PROMISING in all 3 drawdown conditions; beats both parents; positive in 6 of 8 episodes; 5y +253.8% vs +219.7%, Sharpe 1.349 vs 1.265 | weekly CI [-0.65, +2.65]; 2022b -14.7 over 30 weeks; edge thin after costs/taxes | **CROSS-READY** (lead line) |
| B. dd10_vixfall cells (REV, LOW, C1, C2) | Best placebo (1.0) and highest weekly edge (+1.2 to +2.1%) | 2020a supplies most of it (REV: +60.2 of ~+67 total); 5y has 6 ON weeks; four near-copies | **WATCH**: keep C2.dd10_vixfall as a timing variant of A only |
| C. Credit cells (REV.credit, LOW.credit) | Partly independent funding channel (Gilchrist-Zakrajsek) | t 0.90 / 0.78; Sharpe +0.008; loses in 2019b and LOW in 2018b-2019 | **DROP** as stock sleeves (Addendum 35A's lows52.credit does not replicate strongly here) |

Practical reading: drop multi-metric "combos" as a search direction; carry ONE simple rebound sleeve (BETA+REV, or REV alone) and spend the
remaining tests on WHICH condition times it (Addendum 37's environment regimes, sector filters), judged by the same family placebo, never by
the best single cell. Nothing earns paper or live money from this round.
