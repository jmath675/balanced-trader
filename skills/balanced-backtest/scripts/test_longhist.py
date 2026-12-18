"""Offline tests for longhist.py (Addendum 35B): regime flags, sleeve selection, no look-ahead, and a tiny end-to-end run."""
import copy, os, tempfile, unittest
import longhist as lh, regime_sleeves as rs
from test_ghtraders import walk
from test_regime_sleeves import perturb_after

N = 700


def bars(c, d):
    o = [c[0]] + c[:-1]
    return {"d": d, "o": o, "h": [max(a, b) for a, b in zip(o, c)], "l": [min(a, b) for a, b in zip(o, c)], "c": list(c), "v": [1e6] * len(c)}


def world():
    idx = walk(N, 99, drift=0.0003, start=4000.0)
    funds = {}
    for i, s in enumerate(lh.SECTORS):
        w = walk(N, i + 1, drift=0.0002, start=50.0)
        c, x, r = [], 50.0, [idx["c"][j] / idx["c"][j - 1] - 1 if j else 0.0 for j in range(N)]
        for j in range(N):
            x *= 1 + (0.3 + 0.2 * i) * r[j] + 0.0002 * ((j * 7 + i) % 5 - 2) / 2
            c.append(x)
        funds[s] = bars(c, idx["d"])
    return idx, funds


class Flags(unittest.TestCase):
    def test_drop_turns_dd10_on_and_dd20_off(self):
        d = walk(400, 1)["d"]; c = [100.0] * 300 + [85.0] * 100
        idx = bars(c, d)
        f = lh.regime_flags(idx, None, None, d[310])
        self.assertTrue(f["dd10"]); self.assertFalse(f["dd20"]); self.assertFalse(f["dji10"])
        self.assertFalse(lh.regime_flags(idx, None, None, d[250])["dd10"])
        c2 = [100.0] * 300 + [75.0] * 100
        self.assertTrue(lh.regime_flags(bars(c2, d), None, None, d[310])["dd20"])

    def test_vix_and_turn_flags(self):
        d = walk(400, 1)["d"]
        idx = bars([100.0] * 300 + [85.0] * 90 + [86.0] * 9 + [87.0], d)
        vx = bars([20.0] * 399 + [31.0], d)
        self.assertTrue(lh.regime_flags(idx, None, vx, d[399])["vixspike"])
        self.assertFalse(lh.regime_flags(idx, None, vx, d[398])["vixspike"])
        self.assertTrue(lh.regime_flags(idx, None, vx, d[399])["dd10_turn"])        # 86 > mean of last 10 closes
        fall = bars([40.0] * 399 + [30.0], d)                                       # 30 <= 0.8 x 40
        self.assertTrue(lh.regime_flags(idx, None, fall, d[399])["dd10_vixfall"])
        self.assertFalse(lh.regime_flags(idx, None, vx, d[399])["dd10_vixfall"])
        dj = bars([100.0] * 300 + [88.0] * 100, d)
        self.assertTrue(lh.regime_flags(idx, dj, None, d[350])["dji10"])


class Sleeves(unittest.TestCase):
    def test_beta3_picks_highest_beta_and_loser3_worst_return(self):
        idx, funds = world()
        t = idx["d"][500]
        self.assertEqual(sorted(lh.pick(funds, idx, t, "sec_beta3")), sorted(lh.SECTORS[-3:]))
        w = lh.pick(funds, idx, t, "sec_loser3")
        self.assertEqual(len(w), 3); self.assertAlmostEqual(sum(w.values()), 1.0)
        r = {s: rs.ret_n(b, rs.at(b, t), 20) for s, b in funds.items()}
        self.assertEqual(sorted(w), sorted(sorted(r, key=lambda s: r[s])[:3]))
        self.assertEqual(len(lh.pick(funds, idx, t, "sec_all")), 9)

    def test_young_funds_are_ineligible_and_fallback_is_the_index(self):
        idx, funds = world()
        young = {"XLK": {k: v[400:] for k, v in funds["XLK"].items()}}
        self.assertEqual(lh.pick(young, idx, idx["d"][500], "sec_beta3"), {"^GSPC": 1.0})           # 100 bars < 253
        self.assertEqual(lh.pick(young, idx, idx["d"][410], "sec_loser3"), {"^GSPC": 1.0})          # 11 bars < 21
        self.assertEqual(lh.pick(young, idx, idx["d"][430], "sec_loser3"), {"XLK": 1.0})            # 31 bars


class NoLookAhead(unittest.TestCase):
    def test_future_bars_do_not_change_the_past(self):
        idx, funds = world()
        cal = idx["d"][260:]; t = cal[200]
        a = lh.simulate(idx, None, None, funds, cal)
        pert = perturb_after({"i": idx, **funds}, t)
        b = lh.simulate(pert.pop("i"), None, None, pert, cal)
        k = cal.index(t)
        self.assertEqual(a[0][:k + 1], b[0][:k + 1])
        for s in lh.SLEEVES:
            self.assertEqual(a[1][s][:k + 1], b[1][s][:k + 1])
        sg = [x for x in a[3] if x < k]
        for r in lh.REGIMES:
            self.assertEqual(a[2][r][:len(sg)], b[2][r][:len(sg)])
        self.assertNotEqual(a[0][-1], b[0][-1])


class EndToEnd(unittest.TestCase):
    def test_run_writes_files(self):
        import json
        idx, funds = world()
        with tempfile.TemporaryDirectory() as d:
            os.makedirs(os.path.join(d, "cache"))
            for s, b in dict(funds, **{"%5EGSPC": idx}).items():
                json.dump(b, open(os.path.join(d, "cache", s + ".json"), "w"))
            out = os.path.join(d, "out")
            lh.main(["run", "--dir", d, "--start", idx["d"][260], "--end", idx["d"][-1], "--half", idx["d"][480], "--out", out])
            for f in ("report.txt", "summary.csv", "sectors.txt"):
                self.assertTrue(os.path.getsize(os.path.join(out, f)) > 0)
            with open(os.path.join(out, "summary.csv")) as fh:
                self.assertEqual(len(fh.read().strip().splitlines()), 19)


if __name__ == "__main__":
    unittest.main()
