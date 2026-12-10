"""Offline tests for dipsweep.py (synthetic data)."""
import datetime as dt, math, os, sys, tempfile, unittest
from array import array

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import dipsweep as ds
from test_regime import days


def bars(d, c):
    return {"d": d, "o": array("d", c), "h": array("d", c), "l": array("d", c), "c": array("d", c), "v": array("d", [2e6] * len(d))}


class TestDipSweep(unittest.TestCase):
    def setUp(self):
        self.d = days(12)
        self.c = [100, 100, 100, 88, 90, 95, 101, 102, 80, 81, 82, 83]
        self.data = {"A": bars(self.d, self.c)}
        self.io = {x: 50.0 for x in self.d}
        self.ic = dict(self.io)
        self.ms = {m: ({"A"}, {"A"}) for m in {x[:7] for x in self.d}}

    def test_events_and_exits(self):
        ev = ds.raw_events(self.data, self.ms, 3, 0.10)
        self.assertEqual([j for j, _ in ev["A"]], [3, 4, 8, 9, 10])   # raw; the cooldown is applied in trades()
        t = ds.trades(self.data, self.io, self.ic, ev, 3, 3, "time", "any")
        self.assertEqual(len(t), 2)
        self.assertAlmostEqual(t[0][1], 101 * (1 - ds.SLIP) / (90 * (1 + ds.SLIP)) - 1)   # buy open day 4, sell close day 6
        r = ds.trades(self.data, self.io, self.ic, ev, 3, 3, "recover", "any")
        self.assertAlmostEqual(r[0][1], 101 * (1 - ds.SLIP) / (90 * (1 + ds.SLIP)) - 1)   # 101 >= 100 on day 6
        s = ds.trades(self.data, self.io, self.ic, ev, 3, 3, "stop", "leader")
        self.assertEqual(s[1][0], self.d[9])                       # second trade entered day 9, no stop hit (83 > 72.9)

    def test_cooldown(self):
        ev = {"A": [(3, True), (4, True), (8, True)]}
        self.assertEqual(len(ds.trades(self.data, self.io, self.ic, ev, 3, 5, "time", "any")), 1)   # day 8 + 5 runs past the data

    def test_score_and_report(self):
        m = ds.monthly([("2008-01-05", 0.02), ("2008-01-09", 0.0), ("2008-02-01", -0.01)])
        sc = ds.score(m, "2008-01-01", "2008-12-31")
        self.assertAlmostEqual(sc["score"], (0.01 - 0.01) / 2)
        self.assertEqual(sc["n"], 3)
        self.assertAlmostEqual(ds.spearman([(1, 2), (2, 3), (3, 5)]), 1.0)


if __name__ == "__main__":
    unittest.main()
