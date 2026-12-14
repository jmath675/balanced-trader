import os, sys, unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ess_proxy as P


class T(unittest.TestCase):
    def test_grade(self):
        self.assertEqual(P.grade("Overweight"), 1); self.assertEqual(P.grade("Equal-Weight"), 0); self.assertEqual(P.grade("Sell"), -1)
        self.assertIsNone(P.grade("Speculative something"))

    def test_point_in_time_and_min_firms(self):
        calls = [("2026-01-0%d" % (i + 1), "A", "F%d" % i, 1, None) for i in range(4)] + \
                [("2026-01-0%d" % (i + 1), "B", "F%d" % i, -1, None) for i in range(4)] + \
                [("2026-01-05", "C", "F0", 1, None)] + \
                [("2026-03-01", "B", "F%d" % i, 1, None) for i in range(4)]      # after t: must be ignored
        dates = [c[0] for c in calls]
        p, c, nf = P.scores_at("2026-02-01", sorted(calls), sorted(dates), {"A", "B", "C"})
        self.assertNotIn("C", p)                                                 # one firm only
        self.assertGreater(c["A"], c["B"])
        self.assertGreater(p["A"], p["B"])


if __name__ == "__main__":
    unittest.main()
