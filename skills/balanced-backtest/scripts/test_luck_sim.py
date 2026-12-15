#!/usr/bin/env python3
"""Offline synthetic tests for luck_sim.py. Run: py test_luck_sim.py"""
import csv, os, random, tempfile, unittest, datetime as dt
import luck_sim as ls, luckcheck as lc, regime_sleeves as rs


def make_set(d, n=700, seed=1, win=False):
    r = random.Random(seed); day = dt.date(2020, 1, 1); cal = []
    while len(cal) < n:
        if day.weekday() < 5:
            cal.append(day.isoformat())
        day += dt.timedelta(1)
    b, s, t, u = [100.0], [100.0], [100.0], [100.0]
    for k in range(1, n):
        x = r.gauss(0.0004, 0.01); b.append(b[-1] * (1 + x)); s.append(s[-1] * (1 + x + (0.004 if win else 0.0) + r.gauss(0, 0.002)))
        t.append(t[-1] * (1 + r.gauss(0.0005, 0.02))); u.append(u[-1] * (1 + r.gauss(0, 0.015)))
    sig = [k for k in range(n - 1) if rs.week_signal(cal, k)]
    with open(os.path.join(d, "equity.csv"), "w", newline="") as fh:
        w = csv.writer(fh); w.writerow(["date", "base", "win", "t", "u"])
        for k in range(n):
            w.writerow([cal[k], b[k], s[k], t[k], u[k]])
    with open(os.path.join(d, "regimes.csv"), "w", newline="") as fh:
        w = csv.writer(fh); w.writerow(["date", "always", "rnd", "rnd2"])
        for k in sig:
            w.writerow([cal[k], 1, int(r.random() < 0.4), int(r.random() < 0.6)])
    return cal


class T(unittest.TestCase):
    def test_fast_equals_combine(self):
        with tempfile.TemporaryDirectory() as d:
            make_set(d); S = lc.load_set(d); F = ls.Fast(S); r = random.Random(5)
            for g in S["flags"]:
                for off in [0] + [r.randrange(1, len(S["flags"][g])) for _ in range(3)]:
                    on = ls.shifted(S["flags"][g], off)
                    for s in S["sleeves"]:
                        ref = rs.combine(S["base"], S["sleeves"][s], S["sig"], on, lc.W); c = F.curve(s, on)
                        self.assertEqual(len(c), len(ref))
                        self.assertTrue(all(abs(x - y) <= 1e-9 * abs(y) for x, y in zip(c, ref)))
                        va, end = F.run(s, on); self.assertAlmostEqual(end / ref[-1], 1, places=9)
                        for k in (0, 5, 300, len(ref) - 1):
                            self.assertAlmostEqual(F.value(s, on, va, k) / ref[k], 1, places=9)

    def test_zero_shift_reproduces_real(self):
        with tempfile.TemporaryDirectory() as d:
            cal = make_set(d, win=True); S = lc.load_set(d); F = ls.Fast(S); half = cal[350]; ref = ls.rule_ref(S, half)
            for g in ("rnd", "rnd2"):
                for s in S["sleeves"]:
                    e0, ok0 = ls.eval_trial(F, s, S["flags"][g], ref); e1, ok1 = ls.eval_trial(F, s, ls.shifted(S["flags"][g], 0), ref)
                    c = rs.combine(S["base"], S["sleeves"][s], S["sig"], S["flags"][g], lc.W)
                    self.assertAlmostEqual(e0, c[-1] / c[0] - S["base"][-1] / S["base"][0], places=9)
                    self.assertEqual((e0, ok0), (e1, ok1))

    def test_psr_raw(self):
        r = random.Random(2); x = [r.gauss(0.001, 0.01) for _ in range(300)] + [0.0] * 200
        sm = [sum(v ** k for v in x) for k in (1, 2, 3, 4)]
        self.assertAlmostEqual(ls.psr_raw(500, *sm), lc.psr(x), places=9)
        self.assertAlmostEqual(ls.psr_raw(500, *sm, sr0=0.05), lc.psr(x, 0.05), places=9)

    def test_holm(self):
        self.assertEqual(ls.holm([0.001, 0.2, 0.015, 0.9]), {0, 2})

    def test_walk_picks_winner_and_cli(self):
        with tempfile.TemporaryDirectory() as d, tempfile.TemporaryDirectory() as o:
            cal = make_set(d, n=1300, win=True)
            ls.main(["walk", d, "--start-oos", cal[600], "--out", o])
            rows = list(csv.DictReader(open(os.path.join(o, "walk.csv"))))
            self.assertTrue(rows and all(int(r["n_P1"]) >= 1 for r in rows))
            self.assertTrue(any("win" in r["best_trial"] for r in rows))
            ls.main(["placebo", d, "--half", cal[650], "--n", "20", "--out", o]); self.assertTrue(os.path.exists(os.path.join(o, "placebo.csv")))
            ls.main(["power", d, "--half", cal[650], "--worlds", "30", "--out", o]); self.assertTrue(os.path.exists(os.path.join(o, "report.txt")))


if __name__ == "__main__":
    unittest.main()
