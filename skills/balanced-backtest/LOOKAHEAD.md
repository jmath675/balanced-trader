# Look-ahead checklist

Every dated input, what stops it from leaking the future, and the test that proves it. Borrowed from TradingAgents (v0.4-0.7 shipped a
look-ahead fix and a test for each data path after the paper's results were published). Add a row whenever a new data source arrives.
Run all tests: `py -m unittest discover -s skills\balanced-backtest\scripts` and `... -s skills\balanced-scanner\scripts`.

| Path | Guard | Test |
|------|-------|------|
| Scanner bars on a replay day | `scan.truncate(bars, asof)` keeps bars dated <= asof | `test_scan.py`: `test_asof_truncates`, `test_asof_ignores_future_bars` |
| 12-1 momentum ranking | `momentum.snapshot` reads bars up to t only | `test_momentum.py`: `test_signal_does_not_see_the_future` |
| Residual momentum (res_spx, res_spx_h, res_etf_w) | `residual_scores` uses returns t-252 .. t-21 | `test_lookahead.py`: `test_residual_momentum_ignores_bars_after_t` |
| Top-500 universe by dollar volume | `dollar_volumes` reads the 50 bars up to t | `test_lookahead.py`: `test_dollar_volume_and_vol_scale_ignore_bars_after_t` |
| Fills | signal at the close of t, fill at the next open (`px_open`) | `test_paper.py`: `test_rebalance_then_update_fills_at_next_open_and_tracks_spx` |
| Insider buys (Form 4) | counted from the filing date, entered the next session | `test_lookahead.py`: `test_insider_buys_count_only_once_filed` |
| House trades (PTRs) | counted from the filing date; a member's record uses only trades whose 63 sessions ended by t | none yet (gap) |
| Earnings dates | SEC 8-K filing/acceptance time, moved to the next session after the close | `test_earnings.py`, `test_backtest.py`: `test_exits_the_close_before_a_report` |
| Live order prices | as-of close on or before t; missing or more than 5 days stale = REVIEW, never a later close | `test_orders.py` |
| Signal scoring | alpha starts at the next open; unfinished windows are PENDING | `test_signal_score.py` |
| GitHub-trader indicators (Clenow score, SAR, MACD, AO, RSI, ATR; Addendum 28) | computed causally from bars <= t; fills at the next open | `test_ghtraders.py`: `test_every_pick_ignores_bars_after_t` |

## Known gaps (not look-ahead in the code, but they flatter backtests)
- **Today's stock list** (`universe.txt`): stocks that were delisted or went bust are missing. Survivorship bias, worst for momentum.
- **Today's sectors** (`sectors.json`): the sector cap uses current classifications for past dates.
- **Yahoo split-adjusted prices**: fine for returns; past share prices (the $5 filter) are split-adjusted, not what was quoted then.
- **News and social data**: no free point-in-time history, so no backtest uses them (forward logging only, Addendum 11).
- **LLM decisions** (e.g. TradingAgents): a model trained after the test window may already know the outcome. Only forward tests count.
