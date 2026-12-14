import json, os, random, shutil, tempfile, unittest
import ta_check as tc
from test_momentum import write_cache


class TaCheck(unittest.TestCase):
    def test_sharpe_and_cum(self):
        self.assertAlmostEqual(tc.cum([0.1, -0.1]), -0.01)
        self.assertEqual(tc.sharpe([0.01, 0.01]), 0.0)
        self.assertGreater(tc.sharpe([0.01, 0.02, 0.015]), 0)

    def test_random_strategies_never_beat_perfect_foresight(self):
        rets = [0.01, -0.02, 0.005, 0.03, -0.01]
        crs, _ = tc.random_strats(rets, 500, random.Random(1))
        self.assertLessEqual(max(crs), tc.cum([abs(r) for r in rets]) + 1e-12)

    def test_report_on_synthetic_cache(self):
        root = tempfile.mkdtemp()
        write_cache(root, n=1100, k=8)
        for s, src in (("AAPL", "T00"), ("GOOGL", "T01"), ("AMZN", "T02")):
            shutil.copy(os.path.join(root, "cache", src + ".json"), os.path.join(root, "cache", s + ".json"))
        tc.main(["--out-dir", root])
        rep = open(os.path.join(root, "ta_check", "report.txt")).read()
        for s in ("AAPL", "GOOGL", "AMZN", "T1 ", "T4 base rate", "UNVERIFIED"):
            self.assertIn(s, rep)
        self.assertIn("DOES NOT REPRODUCE", rep)          # smooth synthetic prices are not the paper's


if __name__ == "__main__":
    unittest.main()
