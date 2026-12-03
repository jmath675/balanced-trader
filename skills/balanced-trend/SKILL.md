---
name: balanced-trend
description: Check the market's trend regime (risk-on, caution, risk-off) and a stock's long-term trend and momentum, then output a risk dial that scales how aggressive the rest of the strategy should be. Use whenever the user asks if the market is in an uptrend, whether to be buying or sitting in cash, how much to risk right now, whether a stock is in a long-term trend, or wants a monthly regime or momentum check, even if they don't say "trend".
---

# Balanced Trend and Regime Gate

The slow-trend layer of the pack. Of everything in technical analysis, slow trend-following has the strongest research support; short-term chart patterns and most simple daily rules fare much worse once tested honestly. So this skill uses only simple, mechanical, slow rules, and uses them mainly to decide **how much risk to take**, not to predict prices.

## What the evidence does and doesn't say (keep this in mind, and tell the user when relevant)
- A 10-month moving average rule (roughly the 200-day) applied to stocks and other asset classes improved risk-adjusted returns in Faber's research, mostly by sidestepping big drawdowns rather than by picking tops.
- Long-run studies of trend-following across many markets find positive average returns over very long histories, but with long flat or losing stretches.
- Many published rules look great in-sample and fade out-of-sample once data-snooping is accounted for. Treat any rule as a hypothesis, not a fact.
- Whipsaws are the cost of the method: the rule will sometimes exit and then re-enter at a higher price.

## Checks (use real data with an as-of date; never invent values)
Run on a monthly cadence (month-end close) for the regime, so a single volatile day doesn't flip it.

1. **Market regime** on a broad index (default S&P 500 or SPY):
   - Close above the 10-month (~200-day) MA and that MA flat or rising: **RISK-ON**
   - Close above but the MA falling, or within ~2% either side: **CAUTION**
   - Close below the 10-month MA and the MA falling: **RISK-OFF**
2. **Stock trend** for core candidates: close above its own 10-month MA, and its trailing 12-month return (skipping the most recent month) is positive. Either failing means the stock is not a core trend candidate right now.
3. **Relative strength** (optional): the stock's 6- or 12-month return versus the index. Stronger than the index is a mild plus; weaker is a mild minus.

## The risk dial
Output a multiplier that balanced-risk applies to its per-trade risk limits:

| Regime | Dial | What it means |
|--------|------|---------------|
| RISK-ON | 1.0 | Normal limits |
| CAUTION | 0.5 | Half-size new trades; satellite setups only on the cleanest signals |
| RISK-OFF | 0.25 | New core buys paused; satellites minimal or paused; raise cash |

Say clearly that the dial is a risk-management choice that trades some upside for protection, and that the thresholds are starting points the user may change.

## Output format
```
REGIME: RISK-ON / CAUTION / RISK-OFF  | as of <date> | Index: <name>
Index close vs 10-month MA: ___ vs ___ (MA slope: rising/flat/falling)
Dial: x.xx
Stock check (if asked): TICKER above 10-mo MA? Y/N | 12-1 month return: ___% | vs index: ___
Note: next review at the next month-end close.
```

## Boundaries
This reduces risk in bad regimes; it does not forecast crashes or guarantee better returns. Not financial advice.

## Replay mode (point-in-time testing)
When the user gives an "as-of" date/time for a historical test (e.g. "before the open on 11/5"), act as if that moment is now:
- Use only data and news **timestamped before the cutoff**: prices through the prior session's close, plus pre-market info published before the open. Ignore and do not cite anything dated after.
- Search with date-scoped queries (e.g. "November 4 2026 close"). If a result mentions events after the cutoff, discard it, and say you did.
- **Lock the decisions first.** Write the full plan (candidates, entries, stops, targets, sizes) and show it BEFORE looking at any post-cutoff prices. Only then fetch outcomes.
- Be explicit about any data you could not obtain point-in-time. Never fill gaps from memory or hindsight, and never quietly adjust a plan after seeing results.
- Entries that need a trigger (e.g. "close above X") fill only if the later data shows the trigger happened, at a realistic price (next open or the trigger price, whichever is worse for the trader).
