"""Offline tests for volatile.py (synthetic data)."""
import datetime as dt, math, os, sys, unittest
from array import array

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import volatile as v


def days(n):
    d, out = dt.date(2024, 1, 1), []
    while len(out) < n:
        if d.weekday() < 5:
            out.append(d.isoformat())
        d += dt.timedelta(days=1)
    return out


class TestVolatile(unittest.TestCase):
    def test_overlay_lag_and_cost(self):
        r = [0.0, 0.01, 0.01, 0.01, 0.01]
        out = v.overlay(r, 0.0, [1.0, 0.0, 0.0, 0.0, 0.0], lag=2)
        self.assertAlmostEqual(out[2], 0.01)                  # decided at t-2 = day 0 (exposure 1)
        self.assertAlmostEqual(out[3], -v.COST)               # day 1 signal says 0: switch costs, earns nothing
        self.assertAlmostEqual(out[4], 0.0)

    def test_dca_flat_market(self):
        d = days(300)
        spx = [100.0] * 300
        res = v.dca(d, spx, 10, 299, 1000.0)
        self.assertAlmostEqual(res["twr"], -v.COST, places=9)
        self.assertLess(res["irr"], 0.0)
        self.assertEqual(res["n"], len({x[:7] for x in d[11:300]}))

    def test_xirr(self):
        f = [(dt.date(2025, 1, 1), -100.0), (dt.date(2026, 1, 1), 110.0)]
        self.assertAlmostEqual(v.xirr(f), 0.10, places=4)

    def test_build_rows(self):
        n = 400
        d = days(n)
        g = [100 * math.exp(0.0004 * i + 0.02 * math.sin(i / 9)) for i in range(n)]
        cv = {k: list(g) for k in ("spx_scaled", "l500_vol", "l500_dip", "res_spx")}
        rows, pct = v.build(d, cv, 250, n - 1, 0.04, out_dir="/nonexistent")
        names = [r[1] for r in rows]
        self.assertIn("S&P 200-day trend filter", names)
        self.assertNotIn("lowvol50 (stocks)", names)          # no cache -> skipped
        tb = rows[names.index("T-bills")][2]
        self.assertAlmostEqual(tb["ret"], 1.04 ** (149 / 252.0) - 1, places=6)

    def test_lowvol_picks_calm_stocks(self):
        n = 300
        d = days(n)
        data = {}
        for k in range(8):
            amp = 0.002 * (k + 1)
            c = [50 * (1 + 0.001 * i) * (1 + amp * (-1) ** i) for i in range(n)]
            data["S%d" % k] = {"d": d, "o": array("d", c), "h": array("d", c), "l": array("d", c), "c": array("d", c),
                               "v": array("d", [1e6] * n)}
        rets = v.lowvol_from_data(data, d, 260, n - 1, n_hold=2)
        # the two calmest stocks swing +-0.2% and +-0.4%: their equal-weight daily moves stay small
        self.assertTrue(all(abs(x) < 0.01 for x in rets[262:n]))


if __name__ == "__main__":
    unittest.main()
