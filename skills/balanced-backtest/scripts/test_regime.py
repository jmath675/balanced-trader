"""Offline tests for regime.py (synthetic data)."""
import datetime as dt, math, os, sys, tempfile, unittest
from array import array

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import regime as rg


def days(n, start=dt.date(2006, 1, 2)):
    d, out = start, []
    while len(out) < n:
        if d.weekday() < 5:
            out.append(d.isoformat())
        d += dt.timedelta(days=1)
    return out


def bars(d, f):
    c = [f(i) for i in range(len(d))]
    return {"d": d, "o": array("d", c), "h": array("d", c), "l": array("d", c), "c": array("d", c), "v": array("d", [2e6] * len(d))}


class TestRegime(unittest.TestCase):
    def test_read_members(self):
        with tempfile.NamedTemporaryFile("w", suffix=".csv", delete=False) as f:
            f.write('date,tickers\n2006-01-01,"AAA,BRK.B"\n2005-06-01,"AAA,ZZZ"\n')
        m = rg.read_members(f.name)
        self.assertEqual(m[0][0], "2005-06-01")
        self.assertEqual(rg.members_at(m, "2007-01-01"), {"AAA", "BRK-B"})
        self.assertEqual(rg.members_at(m, "2005-07-01"), {"AAA", "ZZZ"})

    def test_above_avg_and_overlay(self):
        x = [1.0] * 5 + [2.0] * 5
        a = rg.above_avg(x, 3)
        self.assertIsNone(a[1]); self.assertFalse(a[2]); self.assertTrue(a[5])
        out = rg.overlay([0.01] * 6, [0.0] * 6, [True, False, False, False, True, True], lag=2)
        self.assertAlmostEqual(out[2], 0.01)                       # decided on day 0 (on)
        self.assertAlmostEqual(out[3], -rg.SWITCH_COST)            # day 1 said off
        self.assertAlmostEqual(out[5], 0.0)                        # day 3 off; day 4 on earns from day 6

    def test_point_in_time_only(self):
        d = days(420)
        data = {"S%d" % k: bars(d, lambda i, k=k: 50 * (1 + 0.0005 * (k + 1)) ** i * (1 + 0.003 * (-1) ** i)) for k in range(30)}
        data["OUT"] = bars(d, lambda i: 50 * 1.01 ** i)                  # best momentum, never a member
        idx = bars(d, lambda i: 100 * 1.0003 ** i)
        members = [("2005-01-01", {"S%d" % k for k in range(30)})]
        curves, cover = rg.simulate(data, idx, members, d, top=5, lowvol_n=5)
        self.assertEqual(len(curves["res_spx"]), len(d))
        self.assertLess(curves["res_spx"][-1], 10000 * 1.01 ** 160)      # OUT was never bought
        self.assertGreater(curves["res_spx"][-1], 10000)
        self.assertEqual(cover["2007"], (30, 30))

    def test_analyse_selects_on_train(self):
        n = 3000
        d = days(n, dt.date(2005, 1, 3))
        res = [100 * math.exp(0.0004 * i + 0.05 * math.sin(i / 40)) for i in range(n)]
        spx = [100 * math.exp(0.0003 * i) for i in range(n)]
        curves = {"res_spx": res, "lowvol50": spx}
        series, cands, chosen, sig = rg.analyse(d, curves, spx, [20.0] * n, [3.0] * n, [0.6] * n)
        self.assertEqual(len(cands), 15)
        self.assertIn(chosen, cands)
        tr = {c: rg.seg_stats(series[c], d, *rg.TRAIN)["sharpe"] for c in cands}
        self.assertEqual(tr[chosen], max(tr.values()))


if __name__ == "__main__":
    unittest.main()
