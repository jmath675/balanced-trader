import json, math, os, subprocess, sys, tempfile, unittest, datetime as dt
import momentum as mo

HERE = os.path.dirname(os.path.abspath(__file__))


def dates(n, end=dt.date(2026, 11, 20)):
    out, d = [], end
    while len(out) < n:
        if d.weekday() < 5:
            out.append(d.isoformat())
        d -= dt.timedelta(days=1)
    return out[::-1]


def flatgap(n, drift, phase, start=50.0, vol=1e6):
    """Bars where each open equals the previous close, so a trade at the open is a trade at the prior close."""
    c = [start * (1 + drift) ** i * (1 + 0.01 * math.sin(i * 0.7 + phase)) for i in range(n)]
    o = [c[0]] + c[:-1]
    return {"d": dates(n), "o": o, "h": [max(a, b) * 1.005 for a, b in zip(o, c)], "l": [min(a, b) * 0.995 for a, b in zip(o, c)],
            "c": c, "v": [float(vol)] * n}


class Signals(unittest.TestCase):
    def test_snapshot_filters_and_momentum_value(self):
        n = 330
        data = {"UP": flatgap(n, 0.002, 0), "DN": flatgap(n, -0.0005, 1), "PENNY": flatgap(n, 0.001, 2, start=1.0),
                "THIN": flatgap(n, 0.001, 3, vol=1000), "SHORT": flatgap(200, 0.001, 4)}
        t = data["UP"]["d"][-1]
        snap = dict(mo.snapshot(data, t))
        self.assertEqual(sorted(snap), ["DN", "UP"])
        c = data["UP"]["c"]
        self.assertAlmostEqual(snap["UP"], c[-22] / c[-253] - 1)           # 12-1 momentum skips the last month
        self.assertGreater(snap["UP"], snap["DN"])

    def test_signal_does_not_see_the_future(self):
        n = 330
        data = {"A%d" % i: flatgap(n, 0.0005 * i, i) for i in range(6)}
        t = data["A0"]["d"][-30]
        base = mo.snapshot(data, t)
        for b in data.values():
            for k in ("o", "h", "l", "c"):
                for j in range(len(b["c"]) - 29, len(b["c"])):
                    b[k][j] *= 0.1
        self.assertEqual(mo.snapshot(data, t), base)

    def test_top_picks_and_regime_cash(self):
        snap = [("A", 0.5), ("B", 0.9), ("C", -0.1), ("D", 0.2)]
        self.assertEqual(mo.targets_for("momentum", snap, 2, True), {"B": 0.5, "A": 0.5})
        self.assertEqual(mo.targets_for("equal", snap, 2, True), {s: 0.25 for s, _ in snap})
        self.assertEqual(mo.targets_for("momentum", snap, 2, False), {})


class Portfolio(unittest.TestCase):
    def setUp(self):
        n = 330
        self.data = {"A": flatgap(n, 0.001, 0), "B": flatgap(n, 0.0005, 1)}
        self.d = self.data["A"]["d"]

    def test_equal_weight_no_cost_conserves_value(self):
        p = mo.Port(10000.0, 0.0)
        p.rebalance(self.data, self.d[-10], self.d[-11], {"A": 0.5, "B": 0.5})
        self.assertAlmostEqual(p.value(self.data, self.d[-11]), 10000.0, places=6)
        va, vb = [p.sh[s] * mo.px_open(self.data[s], self.d[-10]) for s in "AB"]
        self.assertAlmostEqual(va, vb)

    def test_costs_are_charged_on_traded_value(self):
        p = mo.Port(10000.0, 0.001)
        p.rebalance(self.data, self.d[-10], self.d[-11], {"A": 1.0})
        self.assertAlmostEqual(p.costs, 0.001 * p.traded)
        self.assertGreaterEqual(p.cash, -1e-6)                                  # room was left for the costs
        p.rebalance(self.data, self.d[-9], self.d[-10], {"B": 1.0})              # full turnover
        self.assertGreaterEqual(p.cash, -1e-6)
        self.assertEqual(list(p.sh), ["B"])

    def test_cash_signal_liquidates(self):
        p = mo.Port(10000.0, 0.0)
        p.rebalance(self.data, self.d[-10], self.d[-11], {"A": 1.0})
        p.rebalance(self.data, self.d[-9], self.d[-10], {})
        self.assertEqual(p.sh, {})
        self.assertGreater(p.cash, 9900)


class Engine(unittest.TestCase):
    def test_equal_weight_matches_a_hand_calculation(self):
        n = 330
        data = {"A": flatgap(n, 0.001, 0), "B": flatgap(n, 0.0004, 1), "C": flatgap(n, -0.0002, 2)}
        sim = data["A"]["d"][-45:]
        ports, curves, held, nh, log = mo.run(data, None, sim, 10000.0, 0.0, 20)
        month_end = [k for k in range(len(sim) - 1) if k == 0 or sim[k + 1][:7] != sim[k][:7]]
        pos = {d: i for i, d in enumerate(data["A"]["d"])}
        base_k, start_val = 0, 10000.0
        for k in range(1, len(sim)):
            if k - 1 in month_end:                       # signal at the close of day k-1; flat gaps make the open equal that close
                base_k = k - 1
                start_val = curves["ew"][k - 2] if k >= 2 else 10000.0
            ratio = sum(data[s]["c"][pos[sim[k]]] / data[s]["c"][pos[sim[base_k]]] for s in data) / 3
            self.assertAlmostEqual(curves["ew"][k - 1], start_val * ratio, places=6)

    def test_regime_off_keeps_the_regime_strategies_in_cash(self):
        n = 330
        data = {"A": flatgap(n, 0.001, 0), "B": flatgap(n, 0.0004, 1)}
        d = data["A"]["d"]
        c = [100.0 * 0.998 ** i for i in range(n)]                     # index in a steady decline: below its 200-day
        idx = {"d": d, "o": c, "h": c, "l": c, "c": c, "v": [1e9] * n}
        sim = d[-30:]
        ports, curves, held, nh, log = mo.run(data, idx, sim, 10000.0, 0.0005, 20)
        self.assertTrue(all(abs(v - 10000.0) < 1e-9 for v in curves["ew_regime"]))
        self.assertTrue(all(abs(v - 10000.0) < 1e-9 for v in curves["mom20_regime"]))
        self.assertEqual(held["ew_regime"], 0)
        self.assertGreater(held["ew"], 0)                              # unfiltered control still invests


def write_cache(root, n=420, k=25):
    os.makedirs(os.path.join(root, "cache"), exist_ok=True)
    syms = []
    for i in range(k):
        s = "T%02d" % i
        syms.append(s)
        b = flatgap(n, 0.0002 + 0.0001 * (i % 7), i, start=20 + 3 * i)
        with open(os.path.join(root, "cache", s + ".json"), "w") as f:
            json.dump(b, f)
    with open(os.path.join(root, "universe.txt"), "w") as f:
        f.write("\n".join(syms) + "\n")
    idx = flatgap(n, 0.0004, 99, start=4000.0, vol=1e9)
    with open(os.path.join(root, "cache", "%5EGSPC.json"), "w") as f:
        json.dump(idx, f)


class CommandLine(unittest.TestCase):
    def run_script(self, script, root, *args):
        r = subprocess.run([sys.executable, os.path.join(HERE, script), "--out-dir", root] + list(args), capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr[-800:])
        return r.stdout

    def test_momentum_screen_is_short_and_files_are_written(self):
        root = tempfile.mkdtemp()
        write_cache(root)
        out = self.run_script("momentum.py", root, "--days", "0")
        self.assertLess(len(out.strip().splitlines()), 32)    # one row per strategy (16 since Addendum 8)
        od = os.path.join(root, "momentum")
        for f in ("report.txt", "summary.csv", "equity.csv", "monthly_returns.csv", "holdings_mom20.csv"):
            self.assertTrue(os.path.exists(os.path.join(od, f)), f)
        with open(os.path.join(od, "report.txt")) as f:
            rep = f.read()
        for h in ("HEADLINE", "BEFORE / AFTER", "ACTIVE RETURN", "CALENDAR YEAR", "IMPLEMENTATION"):
            self.assertIn(h, rep)
        with open(os.path.join(od, "summary.csv")) as f:
            header = f.readline()
        self.assertIn("beats_control_before", header)

    def test_backtest_screen_is_short_and_summary_csv_written(self):
        root = tempfile.mkdtemp()
        write_cache(root)
        out = self.run_script("backtest.py", root, "--days", "40", "--configs", "growth,confirm")
        self.assertLess(len(out.strip().splitlines()), 30)
        bd = os.path.join(root, "backtest")
        with open(os.path.join(bd, "report.txt")) as f:
            self.assertIn("RETURN AND RISK", f.read())
        with open(os.path.join(bd, "summary.csv")) as f:
            lines = f.read().strip().splitlines()
        self.assertEqual(len(lines), 3)                                  # header + 2 configs
        self.assertTrue(lines[1].startswith("growth,"))


class Addendum4(unittest.TestCase):
    def test_dollar_volume_weights_and_large_cap_variant(self):
        snap = [("A", 0.5), ("B", 0.4), ("C", 0.1)]
        dv = {"A": 10.0, "B": 30.0, "C": 60.0}
        w = mo.targets_for("dvw", snap, 2, True, dv)
        self.assertAlmostEqual(sum(w.values()), 1.0)
        self.assertAlmostEqual(w["C"], 0.6)
        self.assertEqual(mo.targets_for("dvw", snap, 2, False, dv), {})
        old, mo.LARGE_N = mo.LARGE_N, 2
        try:
            self.assertEqual(mo.targets_for("equal500", snap, 2, True, dv), {"B": 0.5, "C": 0.5})
            self.assertEqual(mo.targets_for("mom_l500", snap, 1, True, dv), {"B": 1.0})
        finally:
            mo.LARGE_N = old

    def test_new_pair_is_registered(self):
        self.assertEqual(mo.PAIRS["mom20_l500"], "ew500")
        self.assertIn("dvw", mo.STRATS)




class Addendum5(unittest.TestCase):
    def test_vol_scale(self):
        self.assertEqual(mo.vol_scale([100.0] * 30), 1.0)                      # too little history
        calm = [100.0 * (1.0001 ** i) for i in range(200)]
        self.assertEqual(mo.vol_scale(calm), 1.0)                               # no volatility -> fully invested
        wild = [100.0 * (1.05 if i % 2 else 0.95) for i in range(200)]
        self.assertLess(mo.vol_scale(wild), 0.5)                                # ~80% annual vol -> about 0.3

    def test_above_sma(self):
        d = ["2026-01-%02d" % i for i in range(1, 61)]
        up = {"d": d, "c": [float(i) for i in range(1, 61)]}
        down = {"d": d, "c": [float(61 - i) for i in range(1, 61)]}
        self.assertTrue(mo.above_sma(up, d[-1]))
        self.assertFalse(mo.above_sma(down, d[-1]))

    def test_trade_names_sells_then_buys_and_conserves_value(self):
        b = {"d": ["2026-01-02"], "o": [10.0], "c": [10.0]}
        p = mo.Port(1000.0, 0.0)
        p.cash, p.sh = 500.0, {"A": 50.0}
        p.trade_names({"A": b, "B": b}, "2026-01-02", ["A"], {"B": 0.25}, "2026-01-02")
        self.assertNotIn("A", p.sh)
        self.assertAlmostEqual(p.sh["B"], 25.0)
        self.assertAlmostEqual(p.cash + 10.0 * p.sh["B"], 1000.0)


class Addendum6(unittest.TestCase):
    def test_sector_cap_skips_the_crowded_sector(self):
        snap = [("T%d" % i, 1.0 - i / 100) for i in range(10)] + [("H%d" % i, 0.5 - i / 100) for i in range(10)]
        old = dict(mo.SECTORS)
        try:
            mo.SECTORS.clear()
            mo.SECTORS.update({s: ("Tech" if s[0] == "T" else "Health") for s, _ in snap})
            tg = mo.sector_capped(snap, 10)                 # cap 30% of 10 slots = 3 per sector
            self.assertEqual(sum(1 for s in tg if s[0] == "T"), 3)
            self.assertEqual(sum(1 for s in tg if s[0] == "H"), 3)
            mo.SECTORS.clear()                              # no sector data -> same as plain momentum
            self.assertEqual(set(mo.sector_capped(snap, 10)), {"T%d" % i for i in range(10)})
        finally:
            mo.SECTORS.clear(); mo.SECTORS.update(old)

class Addendum7(unittest.TestCase):
    def test_tax_lots_short_and_long_term(self):
        b = {"d": ["2024-01-02", "2025-06-02", "2025-12-01"], "o": [10.0, 12.0, 15.0], "c": [10.0, 12.0, 15.0]}
        p = mo.Port(1000.0, 0.0)
        p.rebalance({"A": b}, "2024-01-02", "2024-01-02", {"A": 0.5})       # 50 shares at 10
        p.rebalance({"A": b}, "2025-06-02", "2024-01-02", {"A": 0.0})       # sold 517 days later at 12: long-term +100
        self.assertAlmostEqual(p.realized["2025"][1], 100.0)
        self.assertAlmostEqual(p.realized["2025"][0], 0.0)
        q = mo.Port(1000.0, 0.0)
        q.rebalance({"A": b}, "2025-06-02", "2025-06-02", {"A": 0.6})       # 50 shares at 12
        q.rebalance({"A": b}, "2025-12-01", "2025-06-02", {"A": 0.0})       # sold at 15 within a year: short-term +150
        self.assertAlmostEqual(q.realized["2025"][0], 150.0)

    def test_buffer_keeps_ranked_holdings_and_conserves_value(self):
        n = 40
        data = {s: flatgap(n, 0.001 * (i + 1), i) for i, s in enumerate(["A", "B", "C", "D", "E"])}
        data[mo.SPX] = flatgap(n, 0.0005, 9, start=4000.0)
        d = data["A"]["d"]
        p = mo.Port(10000.0, 0.0)
        p.buffer_rebalance(data, d[10], d[9], ["A", "B", "C", "D", "E"], 2, 0.5, True)
        self.assertEqual(set(p.sh), {"A", "B", mo.SPX})
        before = p.value_at(data, d[20], d[19])
        mo_rank = ["C", "D", "B", "E", "A"]                                   # A and B still inside the top 40 -> kept
        p.buffer_rebalance(data, d[20], d[19], mo_rank, 2, 0.5, True)
        self.assertIn("A", p.sh); self.assertIn("B", p.sh)
        self.assertNotIn("C", p.sh)                                          # no free slot
        self.assertAlmostEqual(p.value_at(data, d[20], d[19]), before, places=6)

    def test_command_line_writes_realized_gains(self):
        root = tempfile.mkdtemp()
        write_cache(root)
        r = subprocess.run([sys.executable, os.path.join(HERE, "momentum.py"), "--out-dir", root, "--days", "0"], capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr[-800:])
        with open(os.path.join(root, "momentum", "realized.csv")) as f:
            rows = f.read().splitlines()
        self.assertEqual(rows[0], "strategy,year,short_term_gain,long_term_gain")
        self.assertTrue(any(x.startswith("l500_combo,") for x in rows))
        with open(os.path.join(root, "momentum", "report.txt")) as f:
            self.assertIn("ADDENDUM 7", f.read())

class Addendum8(unittest.TestCase):
    def test_residual_score_removes_the_market(self):
        n = 300
        d = dates(n)
        mkt = [0.01 * math.sin(i * 0.9) for i in range(n)]
        idx = {"d": d, "c": [4000.0]}
        for r in mkt[1:]:
            idx["c"].append(idx["c"][-1] * (1 + r))
        def stock(beta, alpha, wiggle):
            c = [50.0]
            for i in range(1, n):
                c.append(c[-1] * (1 + beta * mkt[i] + alpha + 0.002 * math.sin(i * 2.3 + wiggle)))
            return {"d": d, "c": c}
        data = {"HIBETA": stock(2.0, 0.0, 0), "ALPHA": stock(1.0, 0.001, 1)}
        mo._IDX_RET.clear()
        sc = mo.residual_scores(data, idx, d[-1], ["HIBETA", "ALPHA"])
        self.assertGreater(sc["ALPHA"], sc["HIBETA"])               # own gains beat market-driven gains
        self.assertGreater(sc["ALPHA"], 0)

if __name__ == "__main__":
    unittest.main()
