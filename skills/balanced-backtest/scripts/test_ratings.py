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


class Track(unittest.TestCase):
    def test_track_logs_once_and_writes_digest(self):
        import json, time, argparse
        today = time.strftime("%Y-%m-%d")
        with tempfile.TemporaryDirectory() as td:
            os.makedirs(os.path.join(td, "paper")); os.makedirs(os.path.join(td, "cache", "ratings"))
            json.dump({"ports": {"res_spx_h": {"cash": 0, "sh": {"MPC": 1.0, "^GSPC": 2.0, "XLE": 1.0}}}},
                      open(os.path.join(td, "paper", "state.json"), "w"))
            open(os.path.join(td, "cache", "ratings", "MPC.csv"), "w").write(
                "date,firm,action,from_grade,to_grade,pt_action,pt,pt_prior\n%s,Barclays,down,Overweight,Equal-Weight,Lowers,150.0,170.0\n" % today)
            orig = R.fetch_symbols
            R.fetch_symbols = lambda *a, **k: (0, 0, 0)
            try:
                a = argparse.Namespace(out_dir=td, history_dir=None, scope="held", max_age_days=7, pause=0, slippage_pct=0.05)
                R.cmd_track(a); R.cmd_track(a)
            finally:
                R.fetch_symbols = orig
            log = open(os.path.join(td, "ratings", "log.csv")).read().splitlines()
            self.assertEqual(len(log), 2)                         # header + one row, not duplicated by the second run
            self.assertIn("down", log[1]); self.assertIn("res_spx_h", log[1])
            dg = open(os.path.join(td, "ratings", "digest.md")).read()
            self.assertIn("| MPC | res_spx_h | 0 / 1 (net down)", dg)
            self.assertNotIn("XLE", dg); self.assertNotIn("GSPC", dg)
