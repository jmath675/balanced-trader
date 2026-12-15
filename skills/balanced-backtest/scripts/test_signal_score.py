import csv, json, os, tempfile, unittest
import signal_score as ss


def bars(dates, opens, closes):
    return {"d": dates, "o": opens, "h": closes, "l": opens, "c": closes, "v": [1e6] * len(dates)}


class SignalScore(unittest.TestCase):
    def test_actions_buy_keep_drop(self):
        rows = ss.actions([("2026-01-01", "s", {"A", "B"}), ("2026-02-01", "s", {"B", "C"})])
        self.assertIn(("2026-02-01", "s", "A", "drop"), rows)
        self.assertIn(("2026-02-01", "s", "B", "keep"), rows)
        self.assertIn(("2026-02-01", "s", "C", "buy"), rows)
        self.assertIn(("2026-01-01", "s", "A", "buy"), rows)

    def test_alpha_from_next_open_and_pending(self):
        root = tempfile.mkdtemp(); cache = os.path.join(root, "cache"); paper = os.path.join(root, "paper")
        os.makedirs(cache); os.makedirs(paper)
        d = ["2026-01-02", "2026-01-05", "2026-01-06", "2026-01-07"]
        json.dump(bars(d, [10, 10, 11, 12], [10, 11, 12, 13]), open(os.path.join(cache, "A.json"), "w"))
        json.dump(bars(d, [100] * 4, [100, 100, 101, 102]), open(os.path.join(cache, "%5EGSPC.json"), "w"))
        with open(os.path.join(paper, "picks_2026-01-02.csv"), "w", newline="") as f:
            w = csv.writer(f); w.writerow(["strategy", "symbol", "weight"]); w.writerow(["s", "A", "1"]); w.writerow(["s", "^GSPC", "0"]); w.writerow(["c rank 1", "A", ""])
        open(os.path.join(paper, "unused_picks_mid_2026-01-02.csv"), "w").write("strategy,symbol\ns,ZZZ\n")
        ss.main(["--out-dir", root, "--horizons", "2,5"])
        rows = list(csv.DictReader(open(os.path.join(root, "signal_score", "signals.csv"))))
        self.assertEqual([(r["strategy"], r["symbol"]) for r in rows], [("c_ranked", "A"), ("s", "A")])   # index row, unused picks skipped
        self.assertAlmostEqual(float(rows[1]["alpha_2"]), 12 / 10 - 1 - (101 / 100 - 1), places=5)   # 01-05 open -> 01-06 close
        self.assertEqual(rows[1]["alpha_5"], "")                              # not traded yet: pending, not scored


if __name__ == "__main__":
    unittest.main()
