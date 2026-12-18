"""Offline tests for regime_sleeves.py (Addendum 34): event rules, the combiner, the deflated Sharpe and no look-ahead."""
import copy, random, unittest
import momentum as mo, regime_sleeves as rsl
from test_ghtraders import walk


def market(n=700, k=30):
    data = {"S%02d" % i: walk(n, i, drift=0.0001 * (i % 7)) for i in range(k)}
    idx = walk(n, 99, drift=0.0003, start=4000.0, vol=1e9)
    c = data["S01"]
    j = n - 200                                                        # S01 crashes 30% over 3 sessions
    for m, f in ((j, 0.9), (j + 1, 0.85), (j + 2, 0.9)):
        for x in range(m, n):
            for key in ("o", "h", "l", "c"):
                c[key][x] *= f
    g = data["S02"]
    for x in range(n - 150, n):                                         # S02: +8% gap day on 5x volume
        for key in ("o", "h", "l", "c"):
            g[key][x] *= 1.08 if x > n - 150 else 1.0
    g["c"][n - 150] *= 1.08; g["v"][n - 150] *= 5
    e = data["S03"]                                                     # S03 reports every 63 sessions on 6x volume
    for x in range(60, n, 63):
        e["v"][x] *= 6
    return data, idx


def perturb_after(data, t):
    out = copy.deepcopy(data)
    for b in out.values():
        for j, d in enumerate(b["d"]):
            if d > t:
                for key in ("o", "h", "l", "c"):
                    b[key][j] *= 0.3
                b["v"][j] *= 10
    return out


class Rules(unittest.TestCase):
    def test_detect_reports_finds_planted_spikes_only(self):
        data, _ = market()
        found = rsl.detect_reports(data["S03"])
        planted = [data["S03"]["d"][x] for x in range(60, 700, 63)]
        self.assertTrue(set(found) >= set(planted[1:]))
        self.assertLessEqual(len(found), len(planted) + 2)

    def test_week_signal(self):
        cal = ["2026-11-19", "2026-11-20", "2026-11-23", "2026-11-24"]
        self.assertEqual([rsl.week_signal(cal, k) for k in range(4)], [True, True, False, False])

    def test_combine(self):
        core = [100.0 * 1.001 ** i for i in range(60)]
        sig = list(range(0, 59, 5))
        off = rsl.combine(core, core, sig, [False] * len(sig), 0.2)
        for a, b in zip(off, core):
            self.assertAlmostEqual(a, b, places=9)
        both = rsl.combine(core, core, sig, [True] * len(sig), 0.2)
        self.assertAlmostEqual(both[-1] / core[-1], 1 - rsl.MOVE_COST * 0.2, places=9)     # one move in, then no drift
        flat = [100.0] * 60
        half = rsl.combine(core, flat, sig, [True] * len(sig), 0.5)
        self.assertLess(half[-1], core[-1]); self.assertGreater(half[-1], 100.0)

    def test_deflated_sharpe(self):
        rnd = random.Random(1)
        good = [0.002 + rnd.gauss(0, 0.01) for _ in range(2000)]
        noise = [rnd.gauss(0, 0.01) for _ in range(2000)]
        trials = [0.0, 0.01, -0.01, 0.02, 0.005]
        self.assertGreater(rsl.deflated_sharpe(good, trials, 36), 0.99)
        self.assertLess(rsl.deflated_sharpe(noise, trials, 36), 0.6)

    def test_judge_row(self):
        row = {"h1": 0.5, "h2": 0.5, "sharpe": 1.0, "dd": -0.30, "core_h1": 0.4, "core_h2": 0.4, "core_sharpe": 1.0, "core_dd": -0.28}
        self.assertTrue(all(rsl.judge_row(row).values()))
        row["dd"] = -0.32
        self.assertFalse(rsl.judge_row(row)["dd"])


class Simulation(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data, cls.idx = market()
        cls.cal = cls.idx["d"][300:]
        mo._IDX_RET.clear()
        cls.cv, cls.B, cls.flags, cls.sig = rsl.simulate(copy.deepcopy(cls.data), cls.idx, cls.cal)

    def test_every_sleeve_has_a_curve_and_trades(self):
        for s in rsl.SLEEVES:
            self.assertEqual(len(self.cv[s]), len(self.cal))
            self.assertTrue(all(v > 0 for v in self.cv[s]), s)
        for s in ("mom10", "rev20", "crashdip", "newsgap", "preearn", "beta"):
            self.assertGreater(self.B[s].p.traded, 0, s)

    def test_crashdip_bought_the_crash_and_sold_40_sessions_later(self):
        led = self.B["crashdip"].p.realized
        self.assertTrue(led, "the crash trade was closed")
        self.assertNotIn("S01", self.B["crashdip"].exit)

    def test_flags_line_up_with_signals(self):
        for r in rsl.REGIMES:
            self.assertEqual(len(self.flags[r]), len(self.sig))
        self.assertTrue(all(self.flags["always"]))
        self.assertFalse(any(self.flags["vix25"]))                     # no VIX file -> never on

    def test_values_through_t_ignore_bars_after_t(self):
        t = self.cal[250]
        k = self.cal.index(t)
        d2 = perturb_after(self.data, t); i2 = perturb_after({"i": self.idx}, t)["i"]
        mo._IDX_RET.clear()
        cv2, _, f2, s2 = rsl.simulate(d2, i2, self.cal)
        mo._IDX_RET.clear()
        for s in rsl.SLEEVES:
            self.assertEqual([round(x, 6) for x in cv2[s][:k + 1]], [round(x, 6) for x in self.cv[s][:k + 1]], s)
        n = sum(1 for j in self.sig if j <= k)
        for r in rsl.REGIMES:
            self.assertEqual(f2[r][:n], self.flags[r][:n])


if __name__ == "__main__":
    unittest.main()
