import os, sys, tempfile, unittest
from array import array

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ratings as R


def bars(d, c):
    return {"d": d, "o": array("d", c), "h": array("d", c), "l": array("d", c), "c": array("d", c), "v": array("d", [1e6] * len(c))}


class T(unittest.TestCase):
    def test_classify(self):
        self.assertEqual(R.classify("up", "Buy", ""), "up")
        self.assertEqual(R.classify("down", "Hold", ""), "down")
        self.assertEqual(R.classify("init", "Overweight", ""), "init_bull")
        self.assertEqual(R.classify("init", "Underperform", ""), "init_bear")
        self.assertIsNone(R.classify("init", "Neutral", ""))
        self.assertEqual(R.classify("main", "Buy", "Raises"), "pt_raise")
        self.assertEqual(R.classify("reit", "Buy", "Lowers"), "pt_cut")
        self.assertIsNone(R.classify("main", "Buy", "Maintains"))

    def test_entry_is_after_rating_date_and_excess(self):
        d = ["2025-01-0%d" % i for i in range(2, 9)]
        idx = bars(d, [100] * 7)
        s = bars(d, [10, 10, 11, 12, 12, 12, 12])
        with tempfile.TemporaryDirectory() as td:
            open(os.path.join(td, "X.csv"), "w").write("date,firm,action,from_grade,to_grade,pt_action,pt,pt_prior\n"
                                                         "2025-01-03,F,up,Hold,Buy,,,\n2025-01-03,G,up,Hold,Buy,,,\n")
            ev, firms = R.load_events(td, {"X": s}, d)
        self.assertEqual(len(ev), 1)                      # two firms the same day = one event
        k, sym, day, e = ev[0]
        self.assertEqual(d[e], "2025-01-04")              # first session strictly after the rating date
        x = R.excess(s, idx, d, e, 2, 0.0)                # open 11 -> close 12 over 2 sessions, index flat
        self.assertAlmostEqual(x, 12 / 11 - 1)
        self.assertAlmostEqual(R.day0(s, idx, "2025-01-03"), 0.0)

    def test_month_ends(self):
        self.assertEqual(R.month_ends(["2025-01-30", "2025-01-31", "2025-02-03", "2025-02-04"]), ["2025-01-31"])


if __name__ == "__main__":
    unittest.main()
