# Robinhood live trading: scope and first portfolio review (2026-12-18)

Nothing here has placed an order or connected to a brokerage account.

## 1. How Claude can reach Robinhood

| Route | What it does | Fit |
|---|---|---|
| **Official Robinhood MCP** (`https://agent.robinhood.com/mcp/trading`, launched May 2026) | OAuth login. Trades only in a separate **Robinhood Agentic** account (a self-directed *individual, taxable* account). Read access to all your Robinhood accounts: positions, balances, orders, tax lots (`get_equity_tax_lots`). Orders: market by shares or by **dollars**, limit, stop, stop-limit. Trade approvals are **off by default** for MCP accounts. | **Use this.** Dollar orders match `orders.py`. Claude Code is a listed client: `claude mcp add robinhood-trading --transport http https://agent.robinhood.com/mcp/trading` then `/mcp` to sign in. |
| Unofficial `robin_stocks` / `pyhood` | Private app API with username, password and MFA | Avoid: breaks without notice, against Robinhood's terms, password sits in a secret |
| Robinhood Crypto API | Crypto only | Not relevant |

Limits found:
- **No IRAs.** The agent can only place trades in the agentic individual account. Your main account and any Robinhood IRA stay manual.
- **Separate account.** Money (or positions, if Robinhood allows an internal transfer: unverified) must be moved into the agentic account. It counts toward the 10-account limit and needs a main account in good standing.
- **Unattended runs are unverified.** OAuth token lifetime is not published, so a GitHub Action probably can't log in by itself. Plan on a weekly Claude Code session on your PC (or a scheduled Claude task if the token survives).
- Rate limits per tool and user; orders carry an idempotency key, so retries don't double-fill.

## 2. IRA / backdoor Roth (from the earlier broker research, 2026-12-10)
- **Public.com**: API trading in Traditional and Roth IRAs, dollar orders ($5 minimum), long-lived API secret (works from a GitHub job), backdoor Roth done by support once a year, 1% IRA match. No paper sandbox.
- **Alpaca**: Roth/Traditional IRA via API, paper trading that mirrors live, but no conversions (do the backdoor at Fidelity, then transfer).
- IBKR, Schwab, E*TRADE, tastytrade, Tradier: no fractional shares by API or tokens that expire in 1-7 days.
- Watch: wash sales across accounts (taxable loss + IRA buy within 30 days = loss lost for good) and the pro-rata rule if any pre-tax IRA money exists.

## 3. Work estimate

| Step | Who | Effort |
|---|---|---|
| Open the Robinhood Agentic account, fund it, turn **trade approvals ON** | Josh | ~15 min |
| Add the MCP to Claude Code on the PC and sign in | Josh | ~5 min |
| `portfolio.py`: tax lots -> gains (ST/LT), STRONG/WEAK vs res_etf_w picks, trade list, sell-everything comparison | Claude | **done** (this branch) |
| Weekly run: read positions + tax lots via MCP -> `portfolio.py` / `orders.py plan` -> preview -> place after your yes -> write real fills back to `state.json` | Claude | ~half a day, then ~5 min/week |
| Fully unattended (no session): only with Public or Alpaca API keys in GitHub secrets | Claude | ~1 day (adapter + dry-run + order cap + kill switch) |

## 4. Portfolio management rules (`portfolio.py`)
- STRONG = in the current res_etf_w picks (top 20 by 12-1 momentum, rest of the book in VOO). WEAK = everything else.
- WEAK at a loss: sell (harvest the loss; flags wash-sale risk if held elsewhere).
- WEAK with a short-term gain that turns long-term within 45 days: wait until that date (saves gain x (ST rate - LT rate)).
- Other WEAK: sell. STRONG: hold, trim above target, top up below.
- Reports the tax of the plan next to the tax of selling everything.

Run: `py skills\balanced-backtest\scripts\portfolio.py --lots lots.csv --picks trader\paper\picks_week_<date>.csv --cash <cash>`
(lots.csv columns: symbol, quantity, cost_basis, acquired, price, optional account).

## 5. First review: the bot's $2,000 book (state.json, prices of 2026-12-18)
- Value about $1,967; all 21 holdings are STRONG (they are the 2026-12-04 picks). Unrealized: -$33, all short-term.
- Plan: hold; three trims under $16 each (MU, TWST, VOO) and small top-ups. Selling everything would realize the -$33 loss (~$10 tax saved) and abandon the strategy: not worth it.
- No new res_etf_w signal since 2026-12-04 (`pending` is empty). Check the daily job before the next trade.
- Any other Robinhood holdings are unknown until positions and tax lots are read.

## 6. Review of the other Robinhood holdings (pasted 2026-12-18, prices of 2026-12-18 close)
No cost basis yet, so no tax math. STRONG = in the current res_etf_w picks (2026-12-04): **none are**, so all seven are WEAK under the strategy.

| Holding | Shares | Value | 12-1 momentum | Off 52-wk high | Above 200-day | Note | Proposal |
|---|---|---|---|---|---|---|---|
| KEYS | 2 | ~$664 | +44% | -14% | yes | Healthy trend, not a pick | Sell into the strategy (wait if a gain turns long-term within 45 days) |
| MRNA | 2 | ~$484 | +545% | -10% | yes | Strongest trend, not a pick (residual momentum penalises its volatility) | Same as KEYS |
| TONX | 180 | ~$385 | +12% | -49% | no | Small cap, likely outside the 500 largest | Sell |
| UBER | 3 | ~$180 | -13% | -32% | no | Downtrend | Sell |
| UAMY | 40 | ~$85 | -44% | -83% | no | Small cap, downtrend | Sell |
| BLNE | 200 | ~$48 | -78% | -93% | no | Penny stock | Sell |
| RR | 50 | ~$34 | -81% | -88% | no | Penny stock | Sell |

Total about $1,880. Plan: sell all seven (losers first, they harvest losses), then send the cash into the res_etf_w book
(about 45% VOO, the rest split over the 20 picks). Before selling KEYS or MRNA, check the buy date: if the lot is in a gain and
turns long-term within 45 days, wait until then. Run `portfolio.py` once cost basis and buy dates are available.
