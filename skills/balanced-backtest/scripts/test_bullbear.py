import argparse, unittest
import bullbear as bb


def args(**k):
    a = argparse.Namespace(rf=0.0, fee=0.0, div=0.0, slip=0.0)
    a.__dict__.update(k); return a


def days(n):
    return ["2024-%02d-%02d" % (1 + i // 28, 1 + i % 28) for i in range(n)]


class BullBear(unittest.TestCase):
    def test_uptrend_bull_holds_3x_and_bear_stays_in_cash(self):
        d = days(120); c = [100 * 1.001 ** i for i in range(120)]
        bull, ib = bb.sleeve("bull", d, c, 60, 0.10, args())
        bear, ir = bb.sleeve("bear", d, c, 60, 0.10, args())
        self.assertAlmostEqual(bull[-1], (1 + 3 * 0.001) ** 59, places=6)
        self.assertEqual(bear[-1], 1.0); self.assertEqual(ir["trades"], 0)

    def test_monthly_stop_goes_to_cash_until_next_month(self):
        d = days(84); c = [100.0] * 84
        for i in range(1, 84):
            c[i] = c[i - 1] * (0.99 if 56 <= i < 70 else 1.0)    # 1%/day fall from the third month's start
        v, info = bb.sleeve("bear_always", d, c, 56, 0.05, args())
        self.assertEqual(info["stops"], 0)
        self.assertGreater(v[-1], 1.0)                           # inverse fund gains; no stop
        v, info = bb.sleeve("bull_always", d, c, 56, 0.05, args())
        self.assertEqual(info["stops"], 1)
        self.assertLess(v[-1], 0.95); self.assertGreater(v[-1], 0.90)   # stopped after the first close past -5%
        self.assertLessEqual(info["worst_overshoot_pct"], 0.0)
