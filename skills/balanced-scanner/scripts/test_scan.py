import math, unittest, datetime as dt
import scan

NASDAQ_TXT = """Symbol|Security Name|Market Category|Test Issue|Financial Status|Round Lot Size|ETF|NextShares
NVDA|NVIDIA Corporation - Common Stock|Q|N|N|100|N|N
QQQ|Invesco QQQ Trust, Series 1|G|N|N|100|Y|N
TQQQ|ProShares UltraPro QQQ|G|N|N|100|Y|N
ZZTEST|Test Stock|G|Y|N|100|N|N
BADCO|Troubled Co - Common Stock|G|N|D|100|N|N
SPAC|Big Acquisition Corp - Units|G|N|N|100|N|N
WARR|Foo Inc - Warrants|G|N|N|100|N|N
File Creation Time: 1105202610:00|||||||
"""
OTHER_TXT = """ACT Symbol|Security Name|Exchange|CQS Symbol|ETF|Round Lot Size|Test Issue|NASDAQ Symbol
SPY|SPDR S&P 500 ETF Trust|P|SPY|Y|100|N|SPY
VOO|Vanguard S&P 500 ETF|P|VOO|Y|100|N|VOO
BRK.B|Berkshire Hathaway Inc. Class B|N|BRK.B|N|100|N|BRK-B
JPM|JPMorgan Chase & Co. Common Stock|N|JPM|N|100|N|JPM
JPM$C|JPMorgan Preferred Series C|N|JPM$C|N|100|N|JPM-PC
XYZ|Some Closed-End Income Fund|N|XYZ|N|100|N|XYZ
File Creation Time: 1105202610:00|||||||
"""


def days(n, end=dt.date(2026, 11, 4)):
    out, d = [], end
    while len(out) < n:
        if d.weekday() < 5:
            out.append(d.isoformat())
        d -= dt.timedelta(days=1)
    return out[::-1]


def trend(n=400, drift=0.0015, vol=1_000_000, start=100.0):
    c = [start * (1 + drift) ** i * (1 + 0.008 * math.sin(i * 0.9)) for i in range(n)]
    return {"d": days(n), "o": c[:], "h": [x * 1.01 for x in c], "l": [x * 0.99 for x in c],
            "c": c, "v": [float(vol)] * n}


def append_bar(b, close, vol=None, hi=1.004, lo=0.99):
    b["d"].append("9999-01-01"); b["o"].append(close); b["c"].append(close)
    b["h"].append(close * hi); b["l"].append(close * lo); b["v"].append(float(vol or b["v"][-1]))


class Universe(unittest.TestCase):
    def test_etfs_funds_and_junk_excluded(self):
        syms, dropped = scan.build_universe([NASDAQ_TXT, OTHER_TXT])
        self.assertEqual(syms, ["BRK-B", "JPM", "NVDA"])
        for bad in ("QQQ", "TQQQ", "SPY", "VOO", "ZZTEST", "BADCO", "SPAC", "WARR", "XYZ", "JPM$C"):
            self.assertNotIn(bad, syms)
        self.assertIn("ETF/ETP flag", dropped)

    def test_blocklist_catches_unflagged_fund(self):
        row = {"Symbol": "VUG", "Security Name": "Growth Thing", "Test Issue": "N", "ETF": "N"}
        self.assertEqual(scan.classify(row)[1], "blocklisted fund")


class Indicators(unittest.TestCase):
    def test_sma_and_rsi(self):
        self.assertAlmostEqual(scan.sma([1, 2, 3, 4], 2), 3.5)
        self.assertEqual(scan.rsi(list(range(1, 40)), 14), 100.0)           # only gains
        self.assertLess(scan.rsi([100 - i for i in range(40)], 14), 1.0)    # only losses
        self.assertIsNone(scan.rsi([1, 2], 14))

    def test_atr_constant_range(self):
        h, l, c = [11.0] * 40, [9.0] * 40, [10.0] * 40
        self.assertAlmostEqual(scan.atr(h, l, c), 2.0)

    def test_percentiles(self):
        self.assertEqual(scan.percentile_ranks([5, 1, 3]), [100.0, 0.0, 50.0])

    def test_short_history_skipped(self):
        self.assertIsNone(scan.features(trend(n=200)))

    def test_asof_truncates(self):
        b = trend(300)
        cut = scan.truncate(b, b["d"][-11])
        self.assertEqual(len(cut["c"]), 290)  # cutoff date is inclusive
        self.assertEqual(cut["d"][-1], b["d"][-11])


class GapFeature(unittest.TestCase):
    def test_max_gap60_sees_a_recent_gap_but_not_an_old_one(self):
        b = trend()
        self.assertLess(scan.features(b)["max_gap60"], 0.03)
        b["o"][-5] = b["c"][-6] * 1.2                     # +20% gap 5 sessions ago
        self.assertGreater(scan.features(b)["max_gap60"], 0.19)
        b2 = trend(); b2["o"][-100] = b2["c"][-101] * 1.2   # same gap 100 sessions ago: outside the 60-session window
        self.assertLess(scan.features(b2)["max_gap60"], 0.03)


class Setups(unittest.TestCase):
    cfg = scan.DEFAULT_CFG

    def fire(self, bars, rs=95.0):
        f = scan.features(bars)
        f["rs_pct"] = rs
        return [s[0] for s in scan.setups_for(f, self.cfg)]

    def test_breakout(self):
        b = trend()
        hi20 = max(b["h"][-20:])
        append_bar(b, hi20 * 1.02, vol=3_000_000, hi=1.003, lo=0.985)
        self.assertIn("momentum_breakout", self.fire(b))

    def test_breakout_needs_volume(self):
        b = trend()
        append_bar(b, max(b["h"][-20:]) * 1.02, vol=1_000_000, hi=1.003, lo=0.985)
        self.assertNotIn("momentum_breakout", self.fire(b))

    def test_oversold_bounce(self):
        b = trend(drift=0.002)
        for _ in range(3):
            append_bar(b, b["c"][-1] * 0.96)
        self.assertIn("oversold_bounce", self.fire(b))

    def test_trend_pullback(self):
        found = False
        for step in [x / 1000 for x in range(2, 30, 2)]:
            for k in range(3, 14):
                b = trend(drift=0.0018)
                for _ in range(k):
                    append_bar(b, b["c"][-1] * (1 - step))
                if "trend_pullback" in self.fire(b, rs=70):
                    found = True
        self.assertTrue(found)

    def test_momentum_leader_and_rank(self):
        strong = trend(drift=0.003)
        fs = scan.features(strong)
        self.assertLessEqual(fs["dist50"], 0.15)
        self.assertIn("momentum_leader", self.fire(strong, rs=100))
        self.assertNotIn("momentum_leader", self.fire(strong, rs=50))

    def test_downtrend_fires_nothing(self):
        self.assertEqual(self.fire(trend(drift=-0.002), rs=100), [])


class FullScan(unittest.TestCase):
    def test_scan_ranks_and_filters(self):
        data = {"STRONG": trend(drift=0.003), "MID": trend(drift=0.001), "WEAK": trend(drift=-0.001),
                "PENNY": trend(start=1.0, drift=0.001), "SHORT": trend(n=100)}
        rows, meta = scan.scan_symbols(list(data) + ["MISSING"], lambda s: data[s], workers=2)
        self.assertEqual(meta["fetch_failed"], 1)           # MISSING raises KeyError
        self.assertEqual(meta["enough_history"], 4)         # SHORT dropped
        self.assertEqual(meta["passed_liquidity"], 3)       # PENNY dropped on price
        self.assertTrue(all(r["symbol"] != "PENNY" for r in rows))
        self.assertTrue(any(r["symbol"] == "STRONG" and r["setup"] == "momentum_leader" for r in rows))
        for r in rows:
            self.assertLess(r["stop_atr"], r["close"])

    def test_asof_ignores_future_bars(self):
        b = trend(400)
        late = {k: v[:] for k, v in b.items()}
        append_bar(late, late["c"][-1] * 0.5)              # crash dated after the cutoff
        late["d"][-1] = "2099-01-01"
        f1 = scan.features(scan.truncate(late, b["d"][-1]))
        f2 = scan.features(b)
        self.assertEqual(f1["close"], f2["close"])


if __name__ == "__main__":
    unittest.main()
