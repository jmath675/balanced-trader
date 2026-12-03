---
name: balanced-risk
description: Size a stock position to the user's account and risk limits and check it against portfolio rules (per-trade risk, position size, open risk, sector concentration, core vs satellite allocation) before they act. Use whenever the user asks how many shares to buy, how much to risk, position size, whether a trade is too big, or wants a final check or trade ticket on a trade, even if they don't say "risk".
---

# Balanced Risk and Position Sizing

The last gate in the workflow (scanner -> exit -> backtest -> **risk**). Turns an exit plan into a share count, checks the whole portfolio, and returns PASS or BLOCK with reasons. It produces a plain-words trade ticket for the user to place themselves. It does not place orders; a broker skill can be added later, and it must always require an explicit yes.

## Instrument rule
Single stocks only. BLOCK any index fund, broad or sector ETF, leveraged/inverse fund, or volatility product (VOO, SPY, QQQ, VTI, IVV, DIA, TQQQ, etc.). The script checks this with `--ticker`.

## Default limits: "growth" profile (suggestions, not advice; ask the user to confirm or change them)
```
account_equity:        ask the user
core_allocation:       40% of equity   (longer holds: weeks to months)
satellite_allocation:  60% of equity   (shorter swing trades: days to ~3 weeks)
risk_per_trade:        Core 0.75% of equity | Satellite 1.50% of equity
max_position_size:     Core 15% of equity   | Satellite 8% of equity
max_total_open_risk:   6% of equity (sum of risk to stops across all open trades)
max_open_positions:    Core 6 | Satellite 8
max_new_entries/day:   3
max_per_sector:        35% of equity
min_cash_reserve:      5% of equity
min_reward_to_risk:    1.5 to the first target
```
These are higher than the earlier "balanced" profile (70/30 split, 0.5%/1.0% risk, 4% open-risk cap, 10% cash), which is still available with `--profile balanced`. The open-risk cap binds first: at full satellite risk, about four trades fill the 6% budget. Ask for current open positions so open risk and concentration are real. If the user won't share them, check only the single trade and say the portfolio-level checks were skipped.

## Regime dial
If balanced-trend has produced a dial (1.0, 0.5 or 0.25), multiply the per-trade risk % by it before sizing and show the adjusted number. If no regime is known, ask, or assume 1.0 and say so.

## Sizing
shares = (equity x risk_per_trade%) / (entry - stop), then cap by max_position_size and available cash, and round down. Wider stops give smaller positions automatically. Use the script for exact arithmetic:

```
python3 scripts/size.py --ticker NVDA --equity 10000 --entry 100 --stop 94 --sleeve satellite
```
Add `--regime-mult 0.5` for the trend dial, `--open-risk <dollars>` to include risk already open and `--cash <dollars>` for available cash. If a script can't be run, do the same arithmetic carefully and show the work.

## Checks (each PASS or BLOCK with the reason)
0. Instrument is a single stock (not a fund/ETF)
1. Risk at stop within the per-trade limit
2. Position size within the cap
3. Total open risk after this trade within 4%
4. Position count and sector concentration within limits
5. Sleeve allocation not exceeded
6. Cash reserve intact
7. Reward-to-risk at least 1.5
8. Earnings or other event inside the holding window is flagged, and the backtest verdict wasn't "skip"

If any check blocks, say which one and what change (smaller size, different stop, skip) would fix it.

## Trade ticket (plain words)
```
TICKET (not an order): BUY N shares of TICKER at about $X
Sleeve: ___ | Stop: ___ | Target 1: ___ | Trail/time stop: ___
Max loss at stop: $___ (___% of equity) | Position: $___ (___% of equity)
Checks: PASS/BLOCK ...
```
End by reminding the user that stops can slip in fast markets or gaps, that this is not financial advice, and that paper trading first is sensible.

## Replay mode (point-in-time testing)
When the user gives an "as-of" date/time for a historical test (e.g. "before the open on 11/5"), act as if that moment is now:
- Use only data and news **timestamped before the cutoff**: prices through the prior session's close, plus pre-market info published before the open. Ignore and do not cite anything dated after.
- Search with date-scoped queries (e.g. "November 4 2026 close"). If a result mentions events after the cutoff, discard it, and say you did.
- **Lock the decisions first.** Write the full plan (candidates, entries, stops, targets, sizes) and show it BEFORE looking at any post-cutoff prices. Only then fetch outcomes.
- Be explicit about any data you could not obtain point-in-time. Never fill gaps from memory or hindsight, and never quietly adjust a plan after seeing results.
- Entries that need a trigger (e.g. "close above X") fill only if the later data shows the trigger happened, at a realistic price (next open or the trigger price, whichever is worse for the trader).


## Building a plan from a scan (mechanical)
`python3 scripts/plan.py trader/scan_<date>.csv --equity 10000 --test-date <day> --regime-mult 1.0` turns the scanner's CSV into a locked plan (`plan_<day>.json`) by rule: names in score order, at most 3 new entries and 2 per setup, sized by the growth limits above, no ETFs. Earnings and sectors are not checked: do that before any live entry. Feed the plan to `scripts/replay.py` (in balanced-scanner) to score a past day.

## Daily limits (override-able)
Defaults: growth 3% daily loss and 3 new entries per day; balanced 2% and 2. A day's loss at or beyond the limit blocks new entries until the next session; the trade cap counts entries already made today.
Override order: command line (`--daily-loss-limit-pct`, `--max-trades-per-day`), then env vars `TRADER_DAILY_LOSS_LIMIT_PCT` / `TRADER_MAX_TRADES_PER_DAY`, then `trader/config.json` keys `daily_loss_limit_pct` / `max_trades_per_day`, then the profile default. A loss limit of 0 turns it off.
`size.py` takes `--day-pnl-pct` and `--trades-today`; `plan.py` takes the same plus `--odds` (per-trade odds from balanced-backtest `odds.py`).
