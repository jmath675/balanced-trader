"""Offline tests for envregime.py (Addendum 37): publication lags, regime state machines, picks, the fast combiner and no look-ahead."""
import copy, unittest
import envregime as er, regime_sleeves as rsl
from test_ghtraders import walk


def fred_daily(dates, f):
    return [(d, f(i)) for i, d in enumerate(dates)]


def month_starts(dates):
    out, seen = [], set()
    for d in dates:
        if d[:7] not in seen:
            seen.add(d[:7]); out.append(d[:7] + "-01")
    return out


def setup(n=900):
    idx = walk(n, 7, drift=0.0004, start=1000.0, vol=1e9)
    funds = {s: walk(n, 20 + i, drift=0.0002 * i) for i, s in enumerate(er.FUNDS)}
    return idx, funds


class Lags(unittest.TestCase):
    def test_daily_value_used_next_day_monthly_after_release(self):
        p = er.pit_daily([("2020-01-02", 1.0), ("2020-01-03", 2.0)])
        self.assertIsNone(p.val("2020-01-02")); self.assertEqual(p.val("2020-01-03"), 1.0); self.assertEqual(p.val("2020-01-06"), 2.0)
        m = er.pit_monthly([("2020-01-01", 5.0), ("2020-12-01", 6.0)], 12)
        self.assertIsNone(m.val("2020-02-11")); self.assertEqual(m.val("2020-02-12"), 5.0)
        self.assertEqual(m.val("2021-01-11"), 5.0); self.assertEqual(m.val("2021-01-12"), 6.0)

    def test_parse_fred_skips_missing(self):
        self.assertEqual(er.parse_fred("observation_date,X\n2020-01-01,1.5\n2020-01-02,.\n2020-01-03,\n2020-01-06,2"),
                         [("2020-01-01", 1.5), ("2020-01-06", 2.0)])


class Flags(unittest.TestCase):
    def test_curve_inversion_then_steepening_spell(self):
        idx, funds = setup(); d = idx["d"]
        fred = {"T10Y3M": fred_daily(d, lambda i: -0.5 if 100 <= i < 200 else 0.5)}
        F = er.flags_daily(d, idx, {}, funds, fred)
        self.assertFalse(F["curve_inv"][90]); self.assertTrue(F["curve_inv"][150]); self.assertFalse(F["curve_inv"][230])
        self.assertTrue(F["curve_steep"][230]); self.assertTrue(F["curve_steep"][400]); self.assertFalse(F["curve_steep"][500])
        self.assertFalse(F["curve_steep"][150])

    def test_sahm_hysteresis_and_recovery(self):
        idx, funds = setup(); d = idx["d"]; ms = month_starts(d)
        vals = [0.1] * 6 + [0.6, 0.8, 0.45, 0.4, 0.2] + [0.1] * (len(ms) - 11)
        F = er.flags_daily(d, idx, {}, funds, {"SAHMREALTIME": list(zip(ms, vals))})
        on_months = sorted({t[:7] for t, x in zip(d, F["sahm"]) if x})
        self.assertEqual(on_months[0], ms[7][:7])                       # month 6's value is used from day 12 of month 7
        rec = [t for t, x in zip(d, F["sahm_recover"]) if x]
        self.assertTrue(rec and rec[0] >= ms[9][:8] + "12")

    def test_vix_clear_needs_three_calm_closes_after_panic(self):
        idx, funds = setup(); d = idx["d"]
        vix = {"d": d, "c": [30.0 if 300 <= i < 305 else 15.0 for i in range(len(d))]}
        v3 = {"d": d, "c": [20.0] * len(d)}
        F = er.flags_daily(d, idx, {"vix": vix, "vix3m": v3}, funds, {})
        self.assertFalse(any(F["vix_clear"][:307])); self.assertTrue(F["vix_clear"][307]); self.assertTrue(F["vix_clear"][369])
        self.assertFalse(F["vix_clear"][370])

    def test_rate_shock_hysteresis(self):
        idx, funds = setup(); d = idx["d"]
        F = er.flags_daily(d, idx, {}, funds, {"DGS10": fred_daily(d, lambda i: 2.0 + (1.2 if i >= 400 else 0.0))})
        self.assertFalse(F["rate_shock"][399]); self.assertTrue(F["rate_shock"][401]); self.assertFalse(F["rate_shock"][660])

    def test_flags_ignore_data_after_t(self):
        idx, funds = setup(); d = idx["d"]
        fred = {"T10Y3M": fred_daily(d, lambda i: (i % 300) / 100 - 1.0), "BAA10Y": fred_daily(d, lambda i: 2 + (i % 200) / 50),
                "DGS10": fred_daily(d, lambda i: 2 + (i % 400) / 150), "DCOILWTICO": fred_daily(d, lambda i: 50 + (i % 250) / 3)}
        F = er.flags_daily(d, idx, {}, funds, fred)
        k = 600; t = d[k]
        idx2 = copy.deepcopy(idx); f2 = copy.deepcopy(funds); fr2 = copy.deepcopy(fred)
        for b in [idx2] + list(f2.values()):
            for j in range(k + 1, len(d)):
                b["c"][j] *= 3.0
        for s in fr2:
            fr2[s] = [(x, v * (5 if x > t else 1)) for x, v in fr2[s]]
        F2 = er.flags_daily(d, idx2, {}, f2, fr2)
        for r in er.REGIMES:
            self.assertEqual(F[r][:k + 1], F2[r][:k + 1], r)


class Picks(unittest.TestCase):
    def test_baskets_losers_leaders(self):
        idx, funds = setup(); t = idx["d"][-1]
        self.assertEqual(er.fund_picks(funds, t, "DEF"), ["XLP", "XLV", "XLU"])
        r60 = {s: b["c"][-1] / b["c"][-61] for s, b in funds.items()}
        self.assertEqual(sorted(er.fund_picks(funds, t, "LOSER3")), sorted(sorted(r60, key=r60.get)[:3]))
        self.assertEqual(len(er.fund_picks(funds, t, "LEAD2")), 2)
        self.assertEqual(len(er.fund_picks(funds, t, "ALL")), 9)


class Combiner(unittest.TestCase):
    def test_fast_final_value_matches_combine(self):
        idx, funds = setup(900)
        core = idx["c"]; sl = funds["XLK"]["c"]; cal = idx["d"]
        sig = [k for k in range(len(cal)) if rsl.week_signal(cal, k)]
        on = [(j // 7) % 2 == 0 for j in range(len(sig))]
        ref = rsl.combine(core, sl, sig, on, 0.2)
        self.assertAlmostEqual(er.final_value(er.segments(core, sl, sig), on, 0.2) * core[0], ref[-1], places=6)
        p = er.placebo_pct(er.segments(core, sl, sig), on, 0.2, ref[-1] / core[0], n=50)
        self.assertTrue(0.0 <= p <= 1.0)


if __name__ == "__main__":
    unittest.main()


class Round2(unittest.TestCase):
    def test_effr_events_find_steps_once(self):
        idx, _ = setup(); d = idx["d"]
        effr = er.pit_daily([(t, 1.0 if i < 300 else (1.5 if i < 600 else 0.1)) for i, t in enumerate(d)])
        ev = er.effr_events(d, effr)
        self.assertEqual([x[1] for x in ev], [1, -1])
        self.assertTrue(300 < ev[0][0] < 320 and 600 < ev[1][0] < 620)

    def test_pivot_and_first_hike(self):
        idx, funds = setup(1600); d = idx["d"]
        lvl = lambda i: 2.0 if i < 400 else (2.5 if i < 700 else (2.0 if i < 1300 else 2.5))
        F = er.flags_daily2(d, idx, {}, funds, {"EFFR": [(t, lvl(i)) for i, t in enumerate(d)]})
        self.assertTrue(F["fed_first_hike"][420]); self.assertFalse(F["fed_pivot_cut"][420])
        self.assertTrue(F["fed_pivot_cut"][720]); self.assertTrue(F["fed_first_hike"][1320])

    def test_claims_yoy_and_sahm(self):
        idx, funds = setup(1600); d = idx["d"]
        weeks = [er.add_days(d[0], 7 * k) for k in range(len(d) // 5)]
        claims = [(w, 300e3 * (1.5 if 160 <= k < 170 else 1.0)) for k, w in enumerate(weeks)]
        ms = month_starts(d); un = [(m, 4.0 if j < 40 else 5.0) for j, m in enumerate(ms)]
        F = er.flags_daily2(d, idx, {}, funds, {"CLAIMS_DOL": claims, "UNRATE_BLS": un})
        on = [t for t, x in zip(d, F["claims_yoy"]) if x]
        self.assertTrue(on and weeks[163] <= on[0] <= er.add_days(weeks[163], 20))
        self.assertTrue(any(F["sahm"]))
        first = [t for t, x in zip(d, F["sahm"]) if x][0]
        self.assertGreaterEqual(first, ms[40][:8] + "12")

    def test_round2_flags_ignore_data_after_t(self):
        idx, funds = setup(1200); d = idx["d"]
        ex = lambda s: {"d": d, "c": [s * (1 + 0.1 * ((i % 97) / 97)) for i in range(len(d))]}
        yb = {"hyg": ex(80), "ief": ex(100), "vix": ex(20), "vix3m": ex(21), "dxy": ex(95), "cl": ex(60)}
        fred = {"EFFR": [(t, 1 + (i // 200) % 3 * 0.5) for i, t in enumerate(d)], "CPI_BLS": [(m, 100 + j) for j, m in enumerate(month_starts(d))]}
        F = er.flags_daily2(d, idx, yb, funds, fred)
        k = 800; t = d[k]
        idx2, f2, y2 = copy.deepcopy(idx), copy.deepcopy(funds), copy.deepcopy(yb)
        for b in [idx2] + list(f2.values()) + list(y2.values()):
            for j in range(k + 1, len(d)):
                b["c"][j] *= 0.5
        fr2 = {s: [(x, v * (3 if x > t else 1)) for x, v in o] for s, o in fred.items()}
        F2 = er.flags_daily2(d, idx2, y2, f2, fr2)
        for r in er.TILT2:
            self.assertEqual(F[r][:k + 1], F2[r][:k + 1], r)
