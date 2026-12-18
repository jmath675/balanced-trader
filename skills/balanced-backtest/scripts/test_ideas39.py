"""Offline tests for ideas39.py and judge_row_v2 (Addendum 39)."""
import unittest
import ideas39 as i39, regime_sleeves as rsl
from test_ghtraders import walk


def row(h1, h2, o1=None, o2=None, sh=1.0, dd=-0.3):
    r = {"h1": h1, "h2": h2, "core_h1": 0.5, "core_h2": 0.5, "sharpe": sh, "core_sharpe": 1.0, "dd": dd, "core_dd": -0.3}
    if o1 is not None:
        r["on_h1"], r["on_h2"] = o1, o2
    return r


class RuleV2(unittest.TestCase):
    def test_inactive_half_within_tolerance_passes(self):
        j = rsl.judge_row_v2(row(0.495, 0.6, 3, 40))
        self.assertTrue(j["h1"] and j["h2"] and not j["insufficient"])
        self.assertFalse(rsl.judge_row(row(0.495, 0.6))["h1"])          # v1 fails the same row

    def test_inactive_half_outside_tolerance_fails(self):
        self.assertFalse(rsl.judge_row_v2(row(0.48, 0.6, 3, 40))["h1"])

    def test_active_half_must_beat_core(self):
        self.assertFalse(rsl.judge_row_v2(row(0.5, 0.6, 20, 40))["h1"])
        self.assertTrue(rsl.judge_row_v2(row(0.51, 0.6, 8, 40))["h1"])

    def test_no_active_half_is_insufficient_and_no_columns_means_active(self):
        self.assertTrue(rsl.judge_row_v2(row(0.6, 0.6, 7, 0))["insufficient"])
        j = rsl.judge_row_v2(row(0.49, 0.6)); self.assertFalse(j["insufficient"]); self.assertFalse(j["h1"])


class Pickers(unittest.TestCase):
    def test_split_even(self):
        r = {"A": list("a1 a2 a3 a4 a5 a6 a7 a8".split()), "B": list("b1 b2 b3 b4 b5 b6 b7 b8".split()), "C": list("c1 c2 c3 c4 c5 c6 c7 c8".split())}
        out = i39.split_even(r, 20); cnt = {k: sum(1 for x in out if x[0] == k.lower()) for k in r}
        self.assertEqual(len(out), 20); self.assertEqual(sorted(cnt.values()), [6, 7, 7])
        self.assertEqual(i39.split_even({"A": ["a1", "a2"], "B": ["b1", "b2", "b3", "b4"]}, 5), ["a1", "b1", "a2", "b2", "b3"])

    def test_big_picks_even_across_wanted_sectors_by_dollar_volume(self):
        n = 120; data, sect = {}, {}
        sectors = ["Consumer Staples", "Health Care", "Energy", "Technology"]
        for i in range(48):
            data["S%d" % i] = walk(n, i, vol=1e6 * (i + 1)); sect["S%d" % i] = sectors[i % 4]
        funds = {}
        t = data["S0"]["d"][-1]
        got = i39.big_picks(data, t, list(data), sect, funds, "DEFE", 20)       # DEFE needs fund bars: none live -> no wanted sectors
        self.assertEqual(got, [])
        funds = {s: walk(n, 100 + k) for k, s in enumerate(["XLP", "XLV", "XLE"])}
        got = i39.big_picks(data, t, list(data), sect, funds, "DEFE", 20)
        self.assertEqual(len(got), 20); self.assertFalse(any(sect[s] == "Technology" for s in got))
        cnt = sorted(sum(1 for s in got if sect[s] == k) for k in sectors[:3]); self.assertEqual(cnt, [6, 7, 7])
        self.assertTrue(all(int(s[1:]) >= 12 for s in got))                      # the 12 smallest-volume names (4 per sector) are skipped first


class Judging(unittest.TestCase):
    def test_cushion_rule(self):
        ok = {"sharpe": 1.0, "core_sharpe": 1.0, "dd": -0.25, "core_dd": -0.30, "ret": 0.9, "core_ret": 1.0}
        self.assertTrue(i39.cushion_ok(ok))
        self.assertFalse(i39.cushion_ok(dict(ok, dd=-0.29)))
        self.assertFalse(i39.cushion_ok(dict(ok, ret=0.89)))
        self.assertFalse(i39.cushion_ok(dict(ok, sharpe=0.99)))

    def test_spell_table(self):
        cal = ["d%02d" % i for i in range(40)]; sig = [4, 9, 14, 19, 24, 29]
        on = [False, True, True, False, True, False]
        base = [100.0] * 40; sl = [100.0 + i for i in range(40)]
        sp = i39.spell_table(cal, sig, on, sl, base)
        self.assertEqual([(s["start"], s["end"], s["weeks"]) for s in sp], [("d09", "d14", 2), ("d24", "d24", 1)])
        self.assertAlmostEqual(sp[0]["excess"], 110.0 / 100.0 * 0 + (120 - 110) / 110.0, places=6)    # switch in d10, out d20
        self.assertAlmostEqual(sp[1]["excess"], (130 - 125) / 125.0, places=6)


    def test_judge_runs_on_synthetic_summaries(self):
        import csv, tempfile, os
        d = tempfile.mkdtemp()
        keys = ["line", "ret", "h1", "h2", "sharpe", "dd", "core_ret", "core_h1", "core_h2", "core_sharpe", "core_dd", "on_h1", "on_h2", "dsr", "placebo_pct"]
        def w(name, lines):
            p = os.path.join(d, name)
            with open(p, "w", newline="") as fh:
                wr = csv.DictWriter(fh, keys); wr.writeheader()
                for ln in lines:
                    wr.writerow(dict(line=ln, ret=1.0, h1=0.6, h2=0.6, sharpe=1.1, dd=-0.2, core_ret=1.0, core_h1=0.5, core_h2=0.5, core_sharpe=1.0,
                                     core_dd=-0.3, on_h1=20, on_h2=20, dsr=0.5, placebo_pct=0.9))
            return p
        ideas = ["%s.%s" % (i, v) for i in i39.IDEAS for v in i39.VERSIONS]
        t, f = w("t.csv", ideas), w("f.csv", ideas)
        e = [w("e10.csv", ["sahm.etf", "sahm.stk"]), w("e5.csv", ["sahm.etf", "sahm.stk"])]
        lp = os.path.join(d, "l.csv")
        with open(lp, "w", newline="") as fh:
            wr = csv.writer(fh); wr.writerow(["line", "kind", "start", "end", "ret"]); wr.writerow(["infl_fall.spell", "spell", "2000-01-07", "2000-03-03", 0.02])
        i39.main(["judge", t, f, "--long", lp, "--env37", e[0], e[1], "--out", d])
        v = open(os.path.join(d, "verdict.txt")).read()
        self.assertIn("worst_sectors.stk_big", v); self.assertIn("could be luck", v); self.assertIn("every spell positive", v)
        self.assertIn("(reference only)", v)


if __name__ == "__main__":
    unittest.main()
