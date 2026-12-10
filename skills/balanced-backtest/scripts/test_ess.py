import os, sys, tempfile, unittest
from array import array

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ess as E


def bars(d, c):
    return {"d": d, "o": array("d", c), "h": array("d", c), "l": array("d", c), "c": array("d", c), "v": array("d", [1e6] * len(c))}


class T(unittest.TestCase):
    def test_parse_with_preamble_and_text_scores(self):
        with tempfile.TemporaryDirectory() as td:
            p = os.path.join(td, "x.csv")
            open(p, "w").write('"Screen results as of 12/10/2026"\n\nSymbol,Company Name,Equity Summary Score (from LSEG StarMine)\n'
                               'AAPL,Apple,8.7 Bullish\nBRK.B,Berkshire,"5.0 (Neutral)"\nXYZ,None,--\n\n"Disclaimer text"\n')
            self.assertEqual(E.parse_export(p), {"AAPL": 8.7, "BRK-B": 5.0})

    def test_band(self):
        self.assertEqual(E.band(1.0), "very_bearish"); self.assertEqual(E.band(3.0), "bearish")
        self.assertEqual(E.band(7.0), "neutral"); self.assertEqual(E.band(7.1), "bullish"); self.assertEqual(E.band(9.1), "very_bullish")

    def test_ingest_moves_file_and_dedups(self):
        with tempfile.TemporaryDirectory() as td:
            ib = os.path.join(td, "ess", "inbox"); os.makedirs(ib)
            for n in ("ess_2026-12-10.csv", "again_2026-12-10.csv"):
                open(os.path.join(ib, n), "w").write("Symbol,Equity Summary Score\nAAPL,8.7\nMSFT,2.0\n")
            added, msgs = E.ingest(td)
            self.assertEqual(added, 2)
            self.assertEqual(os.listdir(ib), [])
            self.assertEqual(E.load_scores(td), {"2026-12-10": {"AAPL": 8.7, "MSFT": 2.0}})

    def test_spearman(self):
        self.assertAlmostEqual(E.spearman([1, 2, 3, 4], [10, 20, 30, 40]), 1.0)
        self.assertAlmostEqual(E.spearman([1, 2, 3, 4], [4, 3, 2, 1]), -1.0)

    def test_evaluate_perfect_signal(self):
        d = ["2026-01-%02d" % i for i in range(2, 31)] + ["2026-02-%02d" % i for i in range(2, 28)] + \
            ["2026-03-%02d" % i for i in range(2, 31)] + ["2026-04-%02d" % i for i in range(1, 30)]
        idx = bars(d, [100.0] * len(d))
        data, snap = {}, {}
        for k in range(40):                                    # higher score -> steadier climb
            data["S%d" % k] = bars(d, [10 * (1 + 0.001 * k) ** i for i in range(len(d))])
            snap["S%d" % k] = 0.2 + k * 0.24
        rows = E.evaluate({"2026-01-05": snap}, data, idx, 0.0, lambda x: {"S0", "S39"})
        self.assertEqual(len(rows), 1)
        self.assertAlmostEqual(rows[0]["ic21"], 1.0)
        self.assertGreater(rows[0]["tmb63"], 0)
        self.assertLess(rows[0]["lead_low21"], 0)              # the low-score pick lagged the high-score pick


if __name__ == "__main__":
    unittest.main()
