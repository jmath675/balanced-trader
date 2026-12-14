import json, os, tempfile, unittest
import event_study as es
import earnings_watch as ew
from test_momentum import flatgap


def stock(n, jump_at=None, up=0.10, drift_after=0.004, vol=2e6):
    b = flatgap(n, 0.0, 0, start=50.0, vol=vol)
    if jump_at is not None:
        for j in range(jump_at, n):
            f = (1 + up) * (1 + drift_after) ** (j - jump_at)
            for k in ("o", "h", "l", "c"):
                b[k][j] *= f
    return b


def universe(n=400, k=60):
    return {"F%02d" % i: stock(n) for i in range(k)}


def quarterly(vals, first_year=2020):
    """[[start, end, val]] calendar quarters from first_year Q1."""
    ends = ["03-31", "06-30", "09-30", "12-31"]
    starts = ["01-01", "04-01", "07-01", "10-01"]
    return [["%d-%s" % (first_year + q // 4, starts[q % 4]), "%d-%s" % (first_year + q // 4, ends[q % 4]), v] for q, v in enumerate(vals)]


class Sue(unittest.TestCase):
    def test_value_and_point_in_time(self):
        vals = [1.0, 1.0, 1.0, 1.0, 1.1, 0.9, 1.1, 0.9, 1.2, 1.0, 1.0, 1.0, 2.0]     # last quarter = 2023 Q1, a big beat
        s = quarterly(vals)
        diffs = [s[j][2] - s[j - 4][2] for j in range(4, 12)][::-1][:8]
        sd = es.mx.stdev(diffs)
        self.assertAlmostEqual(es.sue_at(s, "2023-04-25"), (2.0 - 1.2) / sd)
        self.assertNotAlmostEqual(es.sue_at(s, "2023-03-31") or 0, (2.0 - 1.2) / sd)   # Q1 2023 not over: must not see it
        self.assertIsNone(es.sue_at(s, "2023-09-30"))        # newest quarter more than 100 days old
        self.assertIsNone(es.sue_at(s[:6], "2021-07-20"))    # not enough history

    def test_share_change(self):
        ser = [["2024-04-20", 100.0], ["2024-07-20", 99.0], ["2025-04-20", 95.0]]
        self.assertAlmostEqual(es.share_change(ser, "2025-05-30"), -0.05)
        self.assertIsNone(es.share_change(ser, "2025-04-30"))          # 2025 count not yet known (15-day lag); 2024-07 has no year-ago pair
        self.assertIsNone(es.share_change(ser, "2025-10-31"))          # stale
        self.assertIsNone(es.share_change([["2024-04-20", 100.0], ["2025-04-20", 200.0]], "2025-05-30"))   # a 2:1 split, excluded


class Moves(unittest.TestCase):
    def test_pure_move_event_and_earnings_exclusion(self):
        n = 400
        data = universe(n)
        data["AAA"] = stock(n, jump_at=350)
        data["BBB"] = stock(n, jump_at=350)
        info = es.prep(data)
        mkt, day = es.market_returns(data, info, [20, 60])
        d = data["AAA"]["d"]
        items = {"AAA": [[d[350], "1.01,9.01"], [d[360], "1.01"]],            # second filing inside the 20-session window
                 "BBB": [[d[349], "2.02"], [d[350], "1.01"]]}                  # next to an earnings report: not pure
        ev = es.move_events(data, info, items, mkt, 20, 60)
        self.assertEqual([(r["symbol"], r["family"]) for r in ev], [("AAA", "m_agreement")])
        self.assertGreater(ev[0]["abnormal_pct"], 5.0)                         # 0.4%/day drift for 20 sessions
        self.assertEqual(ev[0]["abnormal_alt_pct"], "")                        # 60 sessions run past the data

    def test_sue_events(self):
        n = 400
        data = universe(n)
        data["AAA"] = stock(n, jump_at=300)
        info = es.prep(data)
        mkt, day = es.market_returns(data, info, [20, 60])
        d = data["AAA"]["d"][300]
        y, m = int(d[:4]), int(d[5:7])
        # quarters ending in the 3 months before the report, with a big beat in the newest one
        vals = [1.0, 1.0, 1.0, 1.0, 1.1, 0.9, 1.1, 0.9, 1.2, 1.0, 1.0, 1.0, 2.0]
        q_end_year = y if m > 3 else y - 1
        first = q_end_year - 3
        s = quarterly(vals, first)
        s = [x for x in s if x[1] < d]
        ev = es.sue_events(data, info, {"AAA": [[d, "2.02"]]}, {"7": s}, {"AAA": 7}, mkt, day, 20, 60)
        fams = sorted(r["family"] for r in ev)
        self.assertGreaterEqual(es.sue_at(s, d), 2)
        self.assertEqual(fams, ["sue_confirm", "sue_pos"])                     # +10% day vs a flat market confirms
        ev = es.sue_events(data, info, {"AAA": [[d, "2.02"]]}, {"7": s[:-1]}, {"AAA": 7}, mkt, day, 20, 60)
        self.assertEqual(ev, [])                                               # newest quarter too old: no SUE


class Verdict(unittest.TestCase):
    def sm(self, n, mean, lo, hi):
        return {"n": n, "mean": mean, "lo": lo, "hi": hi}

    def test_rule(self):
        b, a = self.sm(150, 1.0, 0.2, 1.8), self.sm(40, 0.5, -1, 2)
        self.assertEqual(es.verdict(b, a), "buy-side")
        self.assertEqual(es.verdict(self.sm(150, -1.0, -1.8, -0.2), self.sm(40, -0.1, -1, 1)), "avoid-side")
        self.assertIsNone(es.verdict(self.sm(90, 1.0, 0.2, 1.8), a))           # too few before
        self.assertIsNone(es.verdict(self.sm(150, 1.0, -0.1, 1.8), a))         # interval spans zero
        self.assertIsNone(es.verdict(b, self.sm(40, -0.5, -1, 1)))             # flips sign after
        self.assertIsNone(es.verdict(b, self.sm(20, 0.5, -1, 2)))              # too few after
        self.assertIsNone(es.verdict(b, a, self.sm(500, -1.2, -2, -0.5)))       # not bigger than the placebo


class EndToEnd(unittest.TestCase):
    def test_main_writes_report_and_watch(self):
        n = 400
        data = universe(n)
        data["AAA"] = stock(n, jump_at=300)
        with tempfile.TemporaryDirectory() as tmp:
            os.makedirs(os.path.join(tmp, "cache"))
            for s, b in data.items():
                json.dump(b, open(os.path.join(tmp, "cache", s + ".json"), "w"))
            open(os.path.join(tmp, "universe.txt"), "w").write("\n".join(data) + "\n")
            d = data["AAA"]["d"]
            json.dump({"events": {"AAA": [[d[200], "2.02"], [d[263], "2.02"], [d[300], "5.02"], [d[326], "2.02"]]}},
                      open(os.path.join(tmp, "events8k.json"), "w"))
            os.makedirs(os.path.join(tmp, "paper"))
            json.dump({"ports": {"res_spx_h": {"sh": {"AAA": 1.0, "F01": 2.0}}}}, open(os.path.join(tmp, "paper", "state.json"), "w"))
            es.main(["--out-dir", tmp])
            rep = open(os.path.join(tmp, "events", "report.txt")).read()
            self.assertIn("m_exec_change", rep)
            self.assertIn("PRE-REGISTERED RESULT", rep)
            ew.main(["--out-dir", tmp, "--asof", d[330], "--books", "res_spx_h"])
            w = open(os.path.join(tmp, "events", "watch.md")).read()
            self.assertIn("| AAA | res_spx_h | %s |" % d[326], w)


class Watch(unittest.TestCase):
    def test_next_report(self):
        last, nxt = ew.next_report(["2025-01-30", "2025-04-29", "2025-07-30", "2025-10-29"], "2025-11-15")
        self.assertEqual(last, "2025-10-29")
        self.assertEqual(nxt, "2026-01-28")                    # +91 days (median gap), a Wednesday
        self.assertEqual(ew.next_report([], "2025-11-15"), (None, None))
        self.assertEqual(ew.next_report(["2025-10-29"], "2025-11-15"), ("2025-10-29", None))


if __name__ == "__main__":
    unittest.main()
