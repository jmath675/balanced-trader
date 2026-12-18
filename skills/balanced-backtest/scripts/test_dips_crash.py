"""Offline tests for the crash-dip paper log in dips.py."""
import datetime as dt, os, sys, unittest
from array import array
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import dips


def days(n):
    d, out = dt.date(2026, 1, 1), []
    while len(out) < n:
        if d.weekday() < 5:
            out.append(d.isoformat())
        d += dt.timedelta(days=1)
    return out


def bars(d, c):
    return {"d": d, "o": array("d", c), "h": array("d", c), "l": array("d", c), "c": array("d", c), "v": array("d", [1e6] * len(d))}


class TestCrash(unittest.TestCase):
    def test_events_and_cooldown(self):
        d = days(10)
        data = {"A": bars(d, [100, 100, 100, 100, 70, 70, 70, 70, 70, 70]), "B": bars(d, [100] * 10)}
        ev = dips.crash_events(data, d[4], ["A", "B"], d, {})
        self.assertEqual([(s, round(r, 2), p) for s, r, p in ev], [("A", -0.3, 100.0)])
        self.assertEqual(dips.crash_events(data, d[4], ["A"], d, {"A": d[2]}), [])   # logged 2 sessions ago

    def test_score(self):
        d = days(50)
        c = [70.0] * 5 + [80.0] * 10 + [101.0] + [90.0] * 34
        b, idx = bars(d, c), bars(d, [100.0] * 50)
        self.assertIsNone(dips.crash_score(b, idx, d, d[20], 100.0))                 # not 40 sessions yet
        t, rec = dips.crash_score(b, idx, d, d[4], 100.0)
        self.assertAlmostEqual(t, 90 / 80 - 1)                                       # bought open of day 5 at 80, day 44 close 90
        self.assertAlmostEqual(rec, 101 / 80 - 1)                                    # first close >= 100 on day 15


if __name__ == "__main__":
    unittest.main()
