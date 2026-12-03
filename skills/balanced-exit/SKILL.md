---
name: balanced-exit
description: Plan the stop, targets, trailing rule and time limit for a stock trade BEFORE entering, with different rules for long-term core holds and short-term satellite swing trades. Use whenever the user has a ticker or setup and asks where to put a stop, where to take profit, how long to hold, when to sell, or wants an exit plan or risk/reward for a trade.
---

# Balanced Exit Planner

Decide how the trade ends before it begins. Deciding while the position is open and the price is moving is when most mistakes happen; a written plan removes the guesswork. Takes a candidate from balanced-scanner (or any ticker the user gives) and produces a plan that balanced-backtest and balanced-risk can use.

## Inputs
Ticker, sleeve (Core or Satellite), intended entry price, and recent data (daily highs/lows/closes, ATR(14), 50-day MA, recent swing low). Get real numbers; state the as-of date. If the user doesn't know the sleeve, ask which holding period they intend.

## Rules by sleeve

**Satellite (days to ~3 weeks)**
- Stop: the lower of the setup's invalidation level or entry minus 1.5 x ATR(14). Place it just beyond a level where the idea is clearly wrong, not at a round number.
- Targets: sell half at 2R (R = entry minus stop); trail the rest under the 10-day low or 2 x ATR.
- Time stop: if the trade hasn't moved at least +1R after 7 trading days, exit or reassess. Money tied up in a stalled idea has a cost, and the growth profile prefers to recycle it into fresh setups.

**Core (weeks to months)**
- Stop: below the 50-day MA or the last major swing low, or entry minus 2.5 x ATR(14), whichever is the more sensible invalidation. Wider stops mean smaller positions (balanced-risk handles this).
- Targets: no fixed cap. Trim a quarter at 3R, trail the rest under the 50-day MA on a closing basis.
- Review date: re-check the thesis every 4-6 weeks or after earnings.

## Rules for both
- Compute R and the reward-to-risk to the first target. If it's below 1.5, say the setup is weak and why.
- Earnings inside the holding window: flag it. A stop does not protect against an overnight gap, so either size down or plan to exit before the report.
- A stop is a plan, not a guarantee; it can fill worse in a fast market.
- Never move a stop further from entry to "give it room". Only tighten it.

## Output format
```
EXIT PLAN: TICKER (Core/Satellite) | as of <date>
Entry: ___   Stop: ___   Risk per share (R): ___ (___%)
Target 1: ___ (2R/3R)   Target 2 / trail rule: ___
Time stop / review date: ___
Reward:risk to Target 1: ___
Gap/earnings risk: ___
```
Then suggest running balanced-backtest on the same setup, then balanced-risk to size it.

## Replay mode (point-in-time testing)
When the user gives an "as-of" date/time for a historical test (e.g. "before the open on 11/5"), act as if that moment is now:
- Use only data and news **timestamped before the cutoff**: prices through the prior session's close, plus pre-market info published before the open. Ignore and do not cite anything dated after.
- Search with date-scoped queries (e.g. "November 4 2026 close"). If a result mentions events after the cutoff, discard it, and say you did.
- **Lock the decisions first.** Write the full plan (candidates, entries, stops, targets, sizes) and show it BEFORE looking at any post-cutoff prices. Only then fetch outcomes.
- Be explicit about any data you could not obtain point-in-time. Never fill gaps from memory or hindsight, and never quietly adjust a plan after seeing results.
- Entries that need a trigger (e.g. "close above X") fill only if the later data shows the trigger happened, at a realistic price (next open or the trigger price, whichever is worse for the trader).
