"""Offline tests for drawdown.py."""
import os, sys, unittest
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import drawdown as dd


class TestDrawdown(unittest.TestCase):
    def test_trigger_and_reentry(self):
        c = [100, 110, 95, 88, 80, 90, 99, 111, 112]
        e, tg = dd.switch_signal(c, 0.5, "half")
        self.assertEqual(tg, [3])                       # 88 <= 0.8 x 110
        self.assertEqual(e[3], 0.5)
        self.assertEqual(e[4], 0.5)                     # low 80
        self.assertEqual(e[5], 0.5)                     # 90 < 80 + 0.5 x (110 - 80) = 95: still out
        self.assertEqual(e[6], 1.0)                     # 99 >= 95: back in
    def test_reentry_rules(self):
        c = [100, 110, 88, 80, 96, 100, 111]
        self.assertEqual(dd.switch_signal(c, 1.0, "half")[0], [1, 1, 0, 0, 1, 1, 1])
        self.assertEqual(dd.switch_signal(c, 1.0, "newhigh")[0], [1, 1, 0, 0, 0, 0, 1])
        self.assertEqual(dd.switch_signal(c, 0.25, "newhigh", drop=0.05)[1], [2])

    def test_indicator_reentry(self):
        c = [100, 110, 88, 80, 85, 90]
        ind = [True, True, True, False, True, False]        # on at the trigger day itself does not count
        self.assertEqual(dd.switch_signal(c, 1.0, "spx50", ind=ind)[0], [1, 1, 0, 0, 1, 1])

    def test_after_tax_carry(self):
        cal = ["2020-06-01", "2020-12-31", "2021-06-01", "2021-12-31"]
        r = [0.0, -0.10, 0.0, 0.20]                     # lose 10%, then gain 0.18 on 0.9: carry 0.1 offsets
        got = dd.after_tax(r, cal, cal[0], cal[-1], 0.5)
        self.assertAlmostEqual(got, 0.9 * 1.2 - 1 - 0.5 * (0.18 - 0.10))


if __name__ == "__main__":
    unittest.main()
