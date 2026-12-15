"""Offline tests for ghtraders.py (Addendum 28): indicators, no look-ahead, and core == grid2 fw_u500_etf on synthetic data."""
import contextlib, csv, io, json, math, os, random, tempfile, unittest
import ghtraders as gt, grid2, momentum as mo
from test_lookahead import crash_after
from test_momentum import dates


def walk(n, seed, drift=0.0005, start=50.0, vol=2e6):
    rnd = random.Random(seed); c, x = [], start
    for _ in range(n):
        x *= 1 + drift + rnd.gauss(0, 0.015); c.append(x)
    o = [c[0]] + c[:-1]
    return {"d": dates(n), "o": o, "h": [max(a, b) * 1.004 for a, b in zip(o, c)], "l": [min(a, b) * 0.996 for a, b in zip(o, c)],
            "c": c, "v": [float(vol)] * n}


class Indicators(unittest.TestCase):
    def test_clenow_score_of_a_clean_exponential_trend(self):
        c = [100 * 1.001 ** i for i in range(120)]
        self.assertAlmostEqual(gt.clenow_score(c, 119, 90), (1.001 ** 252 - 1) * 100, places=6)   # R^2 = 1
        self.assertIsNone(gt.clenow_score(c, 50, 90))

    def test_sar_rsi_macd_follow_the_trend(self):
        up = walk(300, 1, drift=0.004); dn = walk(300, 2, drift=-0.004)
        self.assertGreater(sum(gt.sar_long(up)[-100:]), 70); self.assertLess(sum(gt.sar_long(dn)[-100:]), 30)
        r = gt.rsi_series([float(i) for i in range(1, 40)]); self.assertEqual(r[-1], 100.0); self.assertIsNone(r[5])
        ind = gt.Ind({"U": up, "D": dn})
        self.assertGreater(sum(ind.series("U")["macd"][-100:]), sum(ind.series("D")["macd"][-100:]))

    def test_rsi_long_enters_below_30_and_leaves_above_70(self):
        c = [100.0] * 20 + [100 - 2 * i for i in range(1, 15)] + [72 + 3 * i for i in range(1, 30)]
        on, r = gt.rsi_long(c), gt.rsi_series(c)
        first_on = on.index(True)
        self.assertLess(r[first_on], 30)
        off = next(i for i in range(first_on, len(c)) if not on[i])
        self.assertGreater(r[off], 70)

    def test_big_move_and_atr(self):
        c = [10.0] * 50; c[40] = 12.0
        self.assertTrue(gt.big_move(c, 49)); self.assertFalse(gt.big_move(c, 39))
        b = walk(60, 3); self.assertGreater(gt.atr(b, 59), 0)


class NoLookAhead(unittest.TestCase):
    def test_every_pick_ignores_bars_after_t(self):
        n = 330
        data = {"S%d" % i: walk(n, i, drift=0.0002 * i) for i in range(30)}
        idx = walk(n, 99, drift=0.0003, start=4000.0, vol=1e9)
        t = data["S0"]["d"][-30]
        names = sorted(data)
        def picks(d, ix):
            mo._IDX_RET.clear()
            ind = gt.Ind(d); rs = mo.residual_scores(d, ix, t, names); ranked = sorted(rs, key=lambda s: -rs[s])
            clen = {s: gt.clenow_score(d[s]["c"], gt.at(d[s], t), 90) for s in names}
            out = {x: gt.overlay_pick(x, ranked, ind, d, t, clen) for x in gt.OVERLAYS}
            out["som"] = gt.som_targets(mo.Port(1e4, 0), d, ix, t, names, ind, True)
            out["te"] = gt.te_targets(mo.Port(1e4, 0), d, t, names)
            out["timing"] = {k: [s for s in names if ind.long(k, s, t)] for k in ("macd", "sar", "ao", "rsi")}
            return out
        base = picks(data, idx)
        self.assertTrue(base["o_macd"]); self.assertTrue(base["te"] or base["som"] is not None)
        self.assertEqual(picks(crash_after(data, t), crash_after({"i": idx}, t)["i"]), base)


class ReproducesGrid2(unittest.TestCase):
    def test_core_equals_grid2_fw_u500_etf(self):
        n = 420
        with tempfile.TemporaryDirectory() as d:
            os.makedirs(os.path.join(d, "cache"))
            syms = ["S%d" % i for i in range(30)] + ["XLK", "GLD"]
            for i, s in enumerate(syms):
                b = walk(n, i, drift=0.0001 * (i % 9))
                if not s.startswith("X") and s != "GLD":      # stocks reach 253 bars ~8 sessions after the start, ETFs have more
                    b = {k: v[260 - 245:] for k, v in b.items()}
                json.dump(b, open(os.path.join(d, "cache", s + ".json"), "w"))
            json.dump(walk(n, 99, drift=0.0003, start=4000.0, vol=1e9), open(os.path.join(d, "cache", "%5EGSPC.json"), "w"))
            open(os.path.join(d, "universe.txt"), "w").write("\n".join(syms[:-2]) + "\n")
            cal = dates(n)
            args = ["--out-dir", d, "--start", cal[260], "--end", cal[-1], "--etfs", "XLK GLD"]
            with contextlib.redirect_stdout(io.StringIO()):
                mo._IDX_RET.clear(); grid2.main(args)
                mo._IDX_RET.clear(); gt.main(args + ["--half", cal[340], "--ref", os.path.join(d, "grid2", "equity.csv")])
            g = [float(r["fw_u500_etf"]) for r in csv.DictReader(open(os.path.join(d, "grid2", "equity.csv")))]
            h = [float(r["core"]) for r in csv.DictReader(open(os.path.join(d, "ghtraders", "equity.csv")))]
            self.assertEqual(len(g), len(h))
            for a, b in zip(g, h):
                self.assertAlmostEqual(a, b, places=1)
            rep = open(os.path.join(d, "ghtraders", "report.txt")).read()
            self.assertIn("-> OK", rep)
            for x in gt.LINES:
                self.assertIn(x, rep)


if __name__ == "__main__":
    unittest.main()
