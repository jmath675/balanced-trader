import math, unittest, datetime as dt
import backtest as bt


def dates(n, end=dt.date(2026, 11, 4)):
    out, d = [], end
    while len(out) < n:
        if d.weekday() < 5:
            out.append(d.isoformat())
        d -= dt.timedelta(days=1)
    return out[::-1]


def flat(n=70):
    d = dates(n)
    return {"d": d, "o": [100.0] * n, "h": [101.0] * n, "l": [99.0] * n, "c": [100.0] * n, "v": [1e6] * n}


def setbar(b, i, o, h, l, c):
    b["o"][i], b["h"][i], b["l"][i], b["c"][i] = o, h, l, c


def order(**kw):
    o = {"symbol": "AAA", "setup": "momentum_breakout", "sleeve": "satellite", "tier": "B",
         "shares": 10, "trigger": 105.0, "stop": 95.0}
    o.update(kw)
    o["reserved"] = o["shares"] * o["trigger"]
    return o


def book_with(b, order_, slip=0.0):
    bk = bt.Book({"AAA": b}, 10000.0, slip)
    bk.cash -= order_["reserved"]          # reservation made when the order is placed
    return bk


class Rules(unittest.TestCase):
    def test_fill_at_trigger_and_cash(self):
        b = flat(); setbar(b, 60, 100, 106, 99, 104)
        o = order(); bk = book_with(b, o)
        bk.day(b["d"][60], [o])
        self.assertEqual(len(bk.positions), 1)
        self.assertAlmostEqual(bk.positions[0]["entry"], 105.0)
        self.assertAlmostEqual(bk.cash, 10000 - 1050)

    def test_no_fill_refunds_reservation(self):
        b = flat(); setbar(b, 60, 100, 104, 99, 101)
        o = order(); bk = book_with(b, o)
        bk.day(b["d"][60], [o])
        self.assertEqual(bk.positions, [])
        self.assertAlmostEqual(bk.cash, 10000.0)

    def test_gap_up_fills_at_open(self):
        b = flat(); setbar(b, 60, 108, 110, 107, 109)
        o = order(); bk = book_with(b, o)
        bk.day(b["d"][60], [o])
        self.assertAlmostEqual(bk.positions[0]["entry"], 108.0)

    def test_same_day_stop_after_fill(self):
        b = flat(); setbar(b, 60, 100, 106, 94, 96)
        o = order(); bk = book_with(b, o)
        bk.day(b["d"][60], [o])
        self.assertEqual(bk.positions, [])
        self.assertEqual(bk.trades[0]["pnl"], -100.0)
        self.assertAlmostEqual(bk.mark(b["d"][60]), 9900.0)

    def test_partial_at_2R_then_trail_then_stop(self):
        b = flat(); setbar(b, 60, 100, 106, 99, 105); setbar(b, 61, 105, 126, 104, 125); setbar(b, 62, 120, 121, 98, 100)
        o = order(); bk = book_with(b, o)
        bk.day(b["d"][60], [o]); bk.day(b["d"][61], [])
        self.assertEqual(bk.positions[0]["remaining"], 5)             # half sold at 125
        self.assertAlmostEqual(bk.positions[0]["stop"], 99.0)         # trailed to the 10-day low
        bk.day(b["d"][62], [])
        self.assertEqual(bk.positions, [])
        t = bk.trades[0]
        self.assertAlmostEqual(t["pnl"], 70.0)                        # +100 partial, -30 trailing stop
        self.assertAlmostEqual(t["r_multiple"], 0.7)

    def test_time_stop_on_seventh_session(self):
        b = flat()
        for i in range(60, 67):
            setbar(b, i, 100, 104, 99.5, 102)
        setbar(b, 60, 100, 106, 99.5, 102)
        o = order(); bk = book_with(b, o)
        for i in range(60, 67):
            bk.day(b["d"][i], [o] if i == 60 else [])
        self.assertEqual(bk.positions, [])
        self.assertEqual(bk.trades[0]["exit_reason"], "time stop")
        self.assertEqual(bk.trades[0]["exit_date"], b["d"][66])

    def test_core_exits_next_open_after_close_below_50dma(self):
        b = flat(); setbar(b, 60, 100, 101, 99, 100); setbar(b, 61, 100, 100, 89, 90); setbar(b, 62, 91, 92, 90, 91)
        o = order(sleeve="core", setup="momentum_leader", tier="A", trigger=100.5, stop=80.0)
        bk = book_with(b, o)
        bk.day(b["d"][60], [o]); bk.day(b["d"][61], [])
        self.assertEqual(len(bk.positions), 1)
        self.assertTrue(bk.positions[0]["exit_next_open"])
        bk.day(b["d"][62], [])
        self.assertEqual(bk.positions, [])
        self.assertIn("50-day", bk.trades[0]["exit_reason"])
        self.assertIn("@91.00", bk.trades[0]["parts"])

    def test_slippage_costs_money(self):
        b = flat(); setbar(b, 60, 100, 106, 99, 104)
        o = order(); bk = book_with(b, o, slip=0.001)
        bk.day(b["d"][60], [o])
        self.assertGreater(bk.positions[0]["entry"], 105.0)


class Regime(unittest.TestCase):
    def test_dial_rules(self):
        up = [100 * 1.001 ** i for i in range(400)]
        self.assertEqual(bt.regime_dial_at(up, 399), 1.0)                       # well above a rising 200-day
        down = [100 * 0.999 ** i for i in range(400)]
        self.assertEqual(bt.regime_dial_at(down, 399), 0.25)                    # below a falling 200-day
        self.assertEqual(bt.regime_dial_at(up, 100), 1.0)                       # not enough history -> neutral


def trend_series(n, drift, phase):
    c = [100 * (1 + drift) ** i * (1 + 0.008 * math.sin(i * 0.9 + phase)) for i in range(n)]
    return {"d": dates(n), "o": c[:], "h": [x * 1.01 for x in c], "l": [x * 0.99 for x in c], "c": c, "v": [1e6] * n}


class EndToEnd(unittest.TestCase):
    def test_full_loop_invariants(self):
        n = 330
        data = {"S%02d" % i: trend_series(n, 0.0004 + 0.0003 * i, i) for i in range(12)}
        cal = data["S00"]["d"]
        sim_days = cal[-31:]
        cfg = dict(bt.scan.DEFAULT_CFG)
        sig = bt.compute_signals(data, sim_days[:-1], cfg, None, quiet=True)
        self.assertTrue(any(sig[t] for t in sim_days[:-1]))
        res = bt.run_backtest(data, sig, sim_days, 10000.0, bt.CONFIGS["growth"], 0.05, {t: 1.0 for t in sim_days})
        self.assertEqual(len(res["curve"]), 30)
        self.assertGreaterEqual(res["book"].cash, -1e-6)
        for _, eq, inv in res["curve"]:
            self.assertGreater(eq, 0)
            self.assertTrue(-1e-9 <= inv <= 1.0 + 1e-9)
        self.assertGreaterEqual(len(res["trades"]) + len(res["open"]), 1)
        m = bt.metrics(10000.0, res)
        self.assertEqual(m["closed_trades"], len(res["trades"]))
        # a stock list with a fund-like name never trades: all symbols are plain stocks here, so just check caps
        for t in res["trades"]:
            self.assertGreater(t["shares"], 0)

    def test_signals_only_use_bars_up_to_the_day(self):
        n = 330
        data = {"S%02d" % i: trend_series(n, 0.0004 + 0.0003 * i, i) for i in range(6)}
        cal = data["S00"]["d"]
        t = cal[-20]
        cfg = dict(bt.scan.DEFAULT_CFG)
        base = bt.signals_for_day(data, t, cfg)
        for s in data:                                   # wreck every price AFTER t; signals as of t must not change
            for k in ("o", "h", "l", "c"):
                for j in range(len(cal) - 19, len(cal)):
                    data[s][k][j] *= 0.2
        self.assertEqual(bt.signals_for_day(data, t, cfg), base)


class Variants(unittest.TestCase):
    def test_runner_has_no_partial_and_trails_after_1R(self):
        b = flat(); setbar(b, 60, 100, 106, 99, 105); setbar(b, 61, 105, 117, 104, 116); setbar(b, 62, 116, 140, 115, 139); setbar(b, 63, 138, 139, 98, 100)
        o = order(); bk = bt.Book({"AAA": b}, 10000.0, 0.0, "runner"); bk.cash -= o["reserved"]
        for i in (60, 61, 62):
            bk.day(b["d"][i], [o] if i == 60 else [])
        self.assertEqual(bk.positions[0]["remaining"], 10)           # 2R target (125) crossed: no partial in runner mode
        self.assertAlmostEqual(bk.positions[0]["stop"], 99.0)        # 20-day-low trail active after +1R
        bk.day(b["d"][63], [])
        self.assertEqual(bk.positions, [])
        self.assertAlmostEqual(bk.trades[0]["pnl"], -60.0)

    def test_confirmed_entry_buys_the_open_without_trigger(self):
        b = flat(); setbar(b, 60, 100, 101, 99, 100)
        o = order(trigger=110.0, at_open=True)
        bk = book_with(b, o)
        bk.day(b["d"][60], [o])
        self.assertAlmostEqual(bk.positions[0]["entry"], 100.0)

    def test_every_config_runs_and_keeps_the_books_straight(self):
        n = 330
        data = {"S%02d" % i: trend_series(n, 0.0004 + 0.0003 * i, i) for i in range(12)}
        sim_days = data["S00"]["d"][-41:]
        sig = bt.compute_signals(data, sim_days[:-1], dict(bt.scan.DEFAULT_CFG), None, quiet=True)
        for name in ("growth", "gapfilter", "confirm", "runner", "combo", "balanced"):
            res = bt.run_backtest(data, sig, sim_days, 10000.0, bt.CONFIGS[name], 0.05, {t: 1.0 for t in sim_days})
            self.assertEqual(len(res["curve"]), 40, name)
            self.assertGreaterEqual(res["book"].cash, -1e-6, name)
            for _, eq, inv in res["curve"]:
                self.assertTrue(eq > 0 and -1e-9 <= inv <= 1 + 1e-9, name)
            closed = sum(t["pnl"] for t in res["trades"]) + res["open_pnl"]
            self.assertAlmostEqual(res["curve"][-1][1] - 10000.0, closed, delta=1.0, msg=name)   # books reconcile

    def test_arrays_give_the_same_signals_as_lists(self):
        from array import array
        n = 330
        data = {"S%02d" % i: trend_series(n, 0.0004 + 0.0003 * i, i) for i in range(6)}
        arr = {s: {"d": b["d"], **{k: array("d", b[k]) for k in ("o", "h", "l", "c", "v")}} for s, b in data.items()}
        t = data["S00"]["d"][-10]
        cfg = dict(bt.scan.DEFAULT_CFG)
        self.assertEqual(bt.signals_for_day(data, t, cfg), bt.signals_for_day(arr, t, cfg))


class Periods(unittest.TestCase):
    RES = {"curve": [("d1", 10100.0, 0), ("d2", 10200.0, 0), ("d3", 10000.0, 0), ("d4", 10400.0, 0)],
           "trades": [{"exit_date": "d1", "pnl": 50.0, "r_multiple": 1.0}, {"exit_date": "d2", "pnl": -20.0, "r_multiple": -0.5},
                      {"exit_date": "d3", "pnl": -100.0, "r_multiple": -1.0}, {"exit_date": "d4", "pnl": 200.0, "r_multiple": 2.0}]}

    def test_before_and_after(self):
        b4 = bt.segment_stats(self.RES, 10000.0, None, "d2")
        af = bt.segment_stats(self.RES, 10000.0, "d2", None)
        self.assertAlmostEqual(b4["return_pct"], 2.0)
        self.assertEqual((b4["trades"], b4["win_rate_pct"]), (2, 50.0))
        self.assertAlmostEqual(af["return_pct"], round(100 * (10400 / 10200 - 1), 2))
        self.assertAlmostEqual(af["max_drawdown_pct"], round(100 * (10000 / 10200 - 1), 2))
        self.assertEqual(af["trades"], 2)

    def test_verdict_rule(self):
        base = {"return_pct": -5.0, "expectancy_R": -0.4, "trades": 60}
        self.assertEqual(bt.verdict(base, {"return_pct": -2.0, "expectancy_R": -0.1, "trades": 55}), "better")
        self.assertEqual(bt.verdict(base, {"return_pct": -2.0, "expectancy_R": -0.5, "trades": 55}), "not better")
        self.assertEqual(bt.verdict(base, {"return_pct": 9.0, "expectancy_R": 0.9, "trades": 12}), "too few trades")


class EarningsRules(unittest.TestCase):
    def test_window_check(self):
        self.assertTrue(bt.earnings_between(["2026-03-02", "2026-06-01"], "2026-02-27", "2026-03-02"))
        self.assertFalse(bt.earnings_between(["2026-03-02"], "2026-03-03", "2026-03-20"))
        self.assertFalse(bt.earnings_between(None, "2026-01-01", "2026-12-31"))

    def test_exits_the_close_before_a_report(self):
        b = flat(); setbar(b, 60, 100, 106, 99, 104)
        o = order(); bk = book_with(b, o)
        bk.day(b["d"][60], [o])
        self.assertEqual(len(bk.positions), 1)
        bk.exit_before_earnings(b["d"][60], b["d"][61], {"AAA": ["2026-01-01"]})          # report is not tomorrow: keep
        self.assertEqual(len(bk.positions), 1)
        bk.exit_before_earnings(b["d"][60], b["d"][61], {"AAA": [b["d"][61]]})            # report tomorrow: out at today's close
        self.assertEqual(bk.positions, [])
        self.assertEqual(bk.trades[0]["exit_reason"], "pre-earnings exit")
        self.assertAlmostEqual(bk.trades[0]["pnl"], (104 - 105) * 10)

    def test_entries_near_earnings_are_filtered_and_books_still_reconcile(self):
        n = 330
        data = {"S%02d" % i: trend_series(n, 0.0004 + 0.0003 * i, i) for i in range(12)}
        cal = data["S00"]["d"]
        sim_days = cal[-41:]
        sig = bt.compute_signals(data, sim_days[:-1], dict(bt.scan.DEFAULT_CFG), None, quiet=True)
        everyday = {s: cal[-60:] for s in data}                                          # a report in the window for every stock
        res = bt.run_backtest(data, sig, sim_days, 10000.0, bt.CONFIGS["earnings"], 0.05, None, everyday, cal)
        self.assertEqual(res["trades"] + res["open"], [])                                 # nothing may be entered
        some = {"S11": cal[-30:-28]}
        res2 = bt.run_backtest(data, sig, sim_days, 10000.0, bt.CONFIGS["earnings"], 0.05, None, some, cal)
        closed = sum(t["pnl"] for t in res2["trades"]) + res2["open_pnl"]
        self.assertAlmostEqual(res2["curve"][-1][1] - 10000.0, closed, delta=1.0)
        self.assertGreaterEqual(res2["book"].cash, -1e-6)

import metrics_extra as mx


class ExtraMetrics(unittest.TestCase):
    def test_cagr_sortino_underwater(self):
        self.assertAlmostEqual(mx.cagr(10000, 12100, 504), 0.10, places=6)
        self.assertAlmostEqual(mx.sortino([0.02, 0.02, -0.01, -0.01]), 0.005 / math.sqrt(0.00005) * math.sqrt(252), places=6)
        lw, share, cur = mx.underwater([100, 110, 105, 104, 111, 109])
        self.assertEqual(lw, 2)
        self.assertAlmostEqual(share, 3 / 5)
        self.assertAlmostEqual(cur, 109 / 111 - 1)
        self.assertAlmostEqual(mx.max_drawdown([100, 110, 99, 120]), 99 / 110 - 1)

    def test_period_returns(self):
        pr = mx.period_returns(["2026-01-30", "2026-02-02", "2026-02-27", "2026-03-02"], [100, 110, 121, 121], 100, 7)
        self.assertEqual([p[0] for p in pr], ["2026-01", "2026-02", "2026-03"])
        self.assertAlmostEqual(pr[1][1], 21.0)
        self.assertAlmostEqual(pr[1][2], 0.21)
        yr = mx.period_returns(["2025-12-31", "2026-01-02"], [105, 110], 100, 4)
        self.assertEqual([round(p[1]) for p in yr], [5, 5])

    def test_beta_alpha_corr(self):
        rb = [0.01, -0.02, 0.015, 0.004, -0.007, 0.02]
        beta, alpha, corr = mx.beta_alpha([2 * r for r in rb], rb)
        self.assertAlmostEqual(beta, 2.0); self.assertAlmostEqual(alpha, 0.0, places=9); self.assertAlmostEqual(corr, 1.0)
        beta2, alpha2, _ = mx.beta_alpha([r + 0.001 for r in rb], rb)
        self.assertAlmostEqual(beta2, 1.0); self.assertAlmostEqual(alpha2, 0.252, places=6)

    def test_losing_streak_and_quality(self):
        tr = [{"exit_date": "d%d" % i, "entry_date": "2026-01-01", "pnl": p, "r_multiple": p / 100.0, "days_held": 3,
               "exit_reason": "stop (gap)" if p == -300 else "stop", "shares": 10, "entry": 50.0}
              for i, p in enumerate([100, -50, -60, -300, 80, -10])]
        self.assertEqual(mx.longest_losing_streak(tr), 3)
        q = mx.trade_quality(tr, 252, 0.05)
        self.assertEqual((q["trades"], q["gap_stop_exits"], q["worse_than_minus2R"]), (6, 1, 1))
        self.assertAlmostEqual(q["est_costs_usd"], 2 * 0.0005 * 6 * 500)
        self.assertAlmostEqual(q["win_rate_pct"], 100 * 2 / 6)

    def test_bootstrap_is_deterministic_and_sensible(self):
        v = [1.0, -0.5, 0.3, 0.8, -0.2, 0.6, 0.1, -0.4] * 6
        a, b = mx.boot_mean(v, 500, 7), mx.boot_mean(v, 500, 7)
        self.assertEqual(a, b)
        self.assertTrue(a["lo"] <= a["mean"] <= a["hi"])
        self.assertEqual(mx.boot_mean([1.0, 2.0, 3.0], 200, 1)["p_pos"], 1.0)
        g = mx.month_groups([{"entry_date": "2026-01-05", "r_multiple": 1.0}, {"entry_date": "2026-01-09", "r_multiple": 2.0}, {"entry_date": "2026-02-01", "r_multiple": 3.0}])
        self.assertEqual(sorted(map(sorted, g)), [[1.0, 2.0], [3.0]])
        c = mx.boot_mean(v, 500, 7, g and mx.month_groups([{"entry_date": "2026-%02d-01" % (1 + i % 6), "r_multiple": x} for i, x in enumerate(v)]))
        self.assertGreater(c["hi"] - c["lo"], 0)
        d = mx.boot_diff([0.0, 0.1, -0.1] * 20, [1.0, 1.1, 0.9] * 20, 300)
        self.assertEqual(d["p_pos"], 1.0)

    def test_full_report_runs_and_reconciles(self):
        n = 330
        data = {"S%02d" % i: trend_series(n, 0.0004 + 0.0003 * i, i) for i in range(12)}
        cal = data["S00"]["d"]
        sim_days = cal[-41:]
        sig = bt.compute_signals(data, sim_days[:-1], dict(bt.scan.DEFAULT_CFG), None, quiet=True)
        runs = {nm: bt.run_backtest(data, sig, sim_days, 10000.0, bt.CONFIGS[nm], 0.05, {t: 1.0 for t in sim_days}) for nm in ("growth", "confirm")}
        bench = [100.0 * 1.001 ** i for i in range(len(sim_days))]
        import io, contextlib
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            info = mx.detail_report(["growth", "confirm"], runs, 10000.0, bench, sim_days[20], 0.05, boot=100)
        text = buf.getvalue()
        for header in ("DOLLARS", "RETURN AND RISK", "TRADE QUALITY", "EQUITY CHANGE BY CALENDAR YEAR", "HOW SURE ARE WE", "EXIT REASONS"):
            self.assertIn(header, text)
        for nm in ("growth", "confirm"):
            i = info[nm]
            self.assertAlmostEqual(i["net_pnl"], i["closed_pnl"] + i["open_pnl"], delta=1.0)

class DailyLossLimitInBacktest(unittest.TestCase):
    def test_limit_pauses_entries_and_zero_turns_it_off(self):
        n = 330
        data = {"S%02d" % i: trend_series(n, 0.0004 + 0.0003 * i, i) for i in range(12)}
        sim_days = data["S00"]["d"][-61:]
        sig = bt.compute_signals(data, sim_days[:-1], dict(bt.scan.DEFAULT_CFG), None, quiet=True)
        dials = {t: 1.0 for t in sim_days}
        run = lambda lim: bt.run_backtest(data, sig, sim_days, 10000.0, bt.CONFIGS["growth"], 0.05, dials, None, None, lim)
        free, tight, one = run({"loss": 0.0, "trades": 3}), run({"loss": 0.0001, "trades": 3}), run({"loss": 0.0, "trades": 1})
        count = lambda r: len(r["trades"]) + len(r["open"])
        self.assertEqual(free["loss_pauses"], 0)
        self.assertGreater(tight["loss_pauses"], 0)
        self.assertLessEqual(count(tight), count(free))
        self.assertLessEqual(count(one), count(free))


if __name__ == "__main__":
    unittest.main()
