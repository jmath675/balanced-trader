import json, os, subprocess, sys, tempfile, unittest
import earnings_drift as ed
from test_momentum import flatgap

HERE = os.path.dirname(os.path.abspath(__file__))


def stock(n, jump_at=None, up=0.10, drift_after=0.004):
    b = flatgap(n, 0.0, 0, start=50.0, vol=2e6)
    if jump_at is not None:
        for j in range(jump_at, n):
            f = (1 + up) * (1 + drift_after) ** (j - jump_at)
            for k in ("o", "h", "l", "c"):
                b[k][j] *= f
    return b


class Drift(unittest.TestCase):
    def test_summary_and_rule(self):
        rows = [{"entry_date": "2025-%02d-10" % (1 + i % 12), "abnormal_pct": 2.0 + (i % 3) * 0.1} for i in range(120)]
        sm = ed.summarize(rows)
        self.assertEqual(sm["n"], 120)
        self.assertTrue(ed.passes(sm))
        self.assertFalse(ed.passes(ed.summarize(rows[:50])))                 # too few events
        neg = [dict(r, abnormal_pct=-r["abnormal_pct"]) for r in rows]
        self.assertFalse(ed.passes(ed.summarize(neg)))

    def test_collect_finds_the_event_and_measures_drift(self):
        n = 400
        b = stock(n, jump_at=300)
        flat = stock(n)
        data = {"AAA": b, "BBB": flat, "CCC": stock(n)}
        for k in range(60):
            data["F%02d" % k] = stock(n)
        mkt = ed.market_window_returns(data, None, 20)
        r = b["d"][300]
        self.assertIn(r, mkt)
        ev = ed.collect(data, {"AAA": [r, b["d"][305]]}, mkt, 20, 0.05, 0.0005)
        self.assertEqual(len(ev), 1)                                         # the second report inside the window is skipped
        self.assertEqual(ev[0]["group"], "UP")
        self.assertGreater(ev[0]["abnormal_pct"], 5.0)                       # about 4% drift per 20 sessions minus the cost, vs a flat market

    def test_small_reactions_are_ignored(self):
        n = 400
        data = {"AAA": stock(n, jump_at=300, up=0.01), "BBB": stock(n)}
        for k in range(60):
            data["F%02d" % k] = stock(n)
        mkt = ed.market_window_returns(data, None, 20)
        self.assertEqual(ed.collect(data, {"AAA": [data["AAA"]["d"][300]]}, mkt, 20, 0.05, 0.0005), [])


class CommandLine(unittest.TestCase):
    def test_runs_end_to_end(self):
        root = tempfile.mkdtemp()
        os.makedirs(os.path.join(root, "cache"))
        syms = ["AAA"] + ["F%02d" % k for k in range(60)]
        n, d = 400, None
        for s in syms:
            b = stock(n, jump_at=300 if s == "AAA" else None)
            d = b["d"]
            with open(os.path.join(root, "cache", s + ".json"), "w") as f:
                json.dump(b, f)
        with open(os.path.join(root, "universe.txt"), "w") as f:
            f.write("\n".join(syms))
        with open(os.path.join(root, "earnings.json"), "w") as f:
            json.dump({"events": {"AAA": [d[300]]}}, f)
        r = subprocess.run([sys.executable, os.path.join(HERE, "earnings_drift.py"), "--out-dir", root], capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr[-800:])
        self.assertIn("PRE-REG", r.stdout)
        self.assertLess(len(r.stdout.splitlines()), 14)
        self.assertTrue(os.path.exists(os.path.join(root, "earnings_drift", "report.txt")))


if __name__ == "__main__":
    unittest.main()
