import datetime as dt, unittest
import recovery as rc


def sessions(n, start="2000-01-03"):
    d0 = dt.date.fromisoformat(start)
    return [(d0 + dt.timedelta(days=i)).isoformat() for i in range(n)]


def path(*legs):
    """Piecewise geometric path: legs of (sessions, total return)."""
    c = [100.0]
    for n, r in legs:
        step = (1 + r) ** (1.0 / n)
        c += [c[-1] * step ** (k + 1) for k in range(n)]
    return c


class Bears(unittest.TestCase):
    def test_bear_state_trough_and_rally_end(self):
        c = path((100, 0.10), (50, -0.40), (100, 0.50))
        b = rc.find_bears(c)
        self.assertEqual(len(b), 1)
        self.assertEqual(b[0]["peak"], 100); self.assertEqual(b[0]["low"], 150)
        self.assertLessEqual(c[b[0]["state"]], 0.8 * c[100]); self.assertGreater(c[b[0]["state"] - 1], 0.8 * c[100])
        self.assertGreaterEqual(c[b[0]["end"]], 1.2 * c[150]); self.assertLess(c[b[0]["end"] - 1], 1.2 * c[150])

    def test_open_bear_and_small_dips_ignored(self):
        self.assertEqual(rc.find_bears(path((50, -0.15), (50, 0.10))), [])
        b = rc.find_bears(path((50, -0.30), (20, 0.05)))
        self.assertEqual(len(b), 1); self.assertIsNone(b[0]["end"])

    def test_record_drawdowns(self):
        c = path((10, -0.12), (10, 0.20), (10, -0.05), (10, 0.10))
        dd = rc.record_drawdowns(c)
        self.assertEqual(len(dd), 1)                      # the 5% dip is below the 10% floor
        self.assertEqual(dd[0]["low"], 10); self.assertAlmostEqual(dd[0]["dd"], -0.12, places=6)
        self.assertGreater(dd[0]["rec"], 10)


class Recessions(unittest.TestCase):
    def test_usrec_runs_to_peak_and_trough(self):
        rows = [("2001-%02d-01" % m, 1 if 4 <= m <= 11 else 0) for m in range(1, 13)]
        self.assertEqual(rc.recessions(rows), [("2001-03-01", "2001-11-01")])

    def test_turn_month_ties_go_to_earliest(self):
        rows = [("2001-01-01", 5.0), ("2001-02-01", 7.0), ("2001-03-01", 7.0)]
        self.assertEqual(rc.turn_month(rows, "2001-01-01", "2001-12-01", "max"), "2001-02-01")
        self.assertEqual(rc.turn_month(rows, "2001-01-01", "2001-12-01", "min"), "2001-01-01")


class Signals(unittest.TestCase):
    def test_publication_lags(self):
        m = rc.build_macro({"UNRATE": [("2008-01-01", 5.0)], "BAA": [("2008-01-01", 7.0)], "GS10": [("2008-01-01", 4.0)],
                            "ICSA": [("2008-01-%02d" % (5 + 7 * k), 300000.0 + k) for k in range(4)]})
        self.assertEqual(m["UNRATE"][0], ["2008-03-01"])          # January's rate usable from March 1
        self.assertEqual(m["SPREAD"][0], ["2008-02-01"]); self.assertEqual(m["SPREAD"][1], [3.0])
        self.assertEqual(m["ICSA4"][0], ["2008-02-01"])           # week ending Jan 26 -> Feb 1
        self.assertIsNone(rc.asof(m["UNRATE"], "2008-02-29")); self.assertEqual(rc.asof(m["UNRATE"], "2008-03-01"), 5.0)

    def test_improved_kinds(self):
        self.assertTrue(rc.improved("max_minus", 10.0, 9.7, 0.3)); self.assertFalse(rc.improved("max_minus", 10.0, 9.8, 0.3))
        self.assertTrue(rc.improved("max_pct", 100.0, 90.0, 0.10)); self.assertFalse(rc.improved("min_pct", 100.0, 100.5, 0.01))
        self.assertTrue(rc.is_worse("max_pct", 11, 10)); self.assertTrue(rc.is_worse("min_plus", 9, 10))

    def _run(self, c, macro=None):
        d = sessions(len(c)); b = rc.find_bears(c)[0]
        me = rc.month_ends(d, c); idx = sorted(me.values())
        ctx = {"sma50": rc.sma(c, 50), "sma200": rc.sma(c, 200), "month_end_idx": set(idx[:-1]),
               "m10": {i: sum(c[j] for j in idx[k - 9:k + 1]) / 10 for k, i in enumerate(idx) if k >= 9}}
        return d, b, rc.fire_signals(d, c, b, macro or {}, ctx)

    def test_price_signals_fire_next_session_and_score(self):
        c = path((300, 0.30), (60, -0.40), (300, 0.60))
        d, b, (f, miss) = self._run(c)
        self.assertEqual(f["b_down20"], b["state"] + 1)
        i = f["p_up20"] - 1
        self.assertGreaterEqual(c[i], 1.2 * min(c[b["state"]:i + 1])); self.assertLess(c[i - 1], 1.2 * min(c[b["state"]:i]))
        self.assertIsNone(f["m_unrate"])                           # no data -> not scored
        s = rc.score(c, b, "p_up20", f["p_up20"], miss["p_up20"])
        self.assertAlmostEqual(s["premium"], c[f["p_up20"]] / c[b["low"]] - 1)
        self.assertGreater(s["lag"], 0)
        dca = rc.score(c, b, "b_dca12", f["b_dca12"], False)
        seg = c[f["b_dca12"]:f["b_dca12"] + 252]
        self.assertAlmostEqual(dca["premium"], len(seg) / sum(1 / x for x in seg) / c[b["low"]] - 1)

    def test_macro_signal_uses_only_published_values(self):
        c = path((300, 0.30), (60, -0.40), (300, 0.60))
        d = sessions(len(c))
        b = rc.find_bears(c)[0]
        st = d[b["state"]]
        months = sorted({x[:7] + "-01" for x in d})
        # unemployment 8.0 every month, drops to 7.5 in the month of the trough + 2 months
        drop = rc.add_months(d[b["low"]][:7] + "-01", 2)
        raw = {"UNRATE": [(m, 7.5 if m >= drop else 8.0) for m in months]}
        _, _, (f, miss) = self._run(c, rc.build_macro(raw))
        self.assertFalse(miss["m_unrate"])
        self.assertGreaterEqual(d[f["m_unrate"]], rc.add_months(drop, 2))     # usable two months after the observation
        self.assertLess(d[f["m_unrate"] - 1], rc.add_months(drop, 2))
        self.assertGreaterEqual(d[f["m_unrate"]], st)

    def test_judge_rule(self):
        d = sessions(20); bears = [{"state": k} for k in range(9)]
        rows = {}
        for k in range(9):
            rows[(k, "b_down20")] = {"premium": 0.20, "pain": -0.2, "lag": -50, "fwd12": 0.0, "miss": False}
            rows[(k, "b_dca12")] = {"premium": 0.18, "pain": -0.2, "lag": -50, "fwd12": 0.0, "miss": False}
            rows[(k, "p_200d")] = {"premium": 0.10, "pain": -0.05, "lag": 40, "fwd12": 0.2, "miss": False}
            rows[(k, "p_cross")] = {"premium": 0.10, "pain": -0.15, "lag": 40, "fwd12": 0.2, "miss": False}
        J = rc.judge(rows, bears, d)
        self.assertTrue(J["p_200d"]["pass"]); self.assertFalse(J["p_cross"]["pass"])   # too much pain
        self.assertIsNone(J["b_down20"]["pass"]); self.assertEqual(J["m_unrate"]["n"], 0)


if __name__ == "__main__":
    unittest.main()
