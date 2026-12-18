"""Offline tests for academic.py (Addendum 29): signals, no look-ahead, factor/DSR maths, and core == ghtraders core."""
import contextlib, csv, io, json, os, random, tempfile, unittest, zipfile
import academic as ac, ghtraders as gt, momentum as mo
from test_lookahead import crash_after
from test_momentum import dates
from test_ghtraders import walk


class Signals(unittest.TestCase):
    def test_hi52(self):
        n = 300
        b = {"d": dates(n), "c": [100.0 + i for i in range(n)]}
        self.assertAlmostEqual(ac.hi52(b, b["d"][-1]), 1.0)
        b["c"][-1] = b["c"][-2] * 0.8
        self.assertAlmostEqual(ac.hi52(b, b["d"][-1]), 0.8)
        self.assertIsNone(ac.hi52(b, b["d"][100]))

    def test_frog_in_the_pan_id(self):
        n = 300
        steady = {"d": dates(n), "c": [100 * 1.001 ** i for i in range(n)]}             # every day up a little
        self.assertAlmostEqual(ac.fip_id(steady, steady["d"][-1]), -1.0)
        c, x = [], 100.0                                                               # mostly small down days, a few huge jumps
        for i in range(n):
            x *= 1.30 if i % 60 == 0 else 0.999; c.append(x)
        jumpy = {"d": dates(n), "c": c}
        self.assertGreater(ac.fip_id(jumpy, jumpy["d"][-1]), 0.9)
        self.assertIsNone(ac.fip_id(steady, steady["d"][200]))

    def test_picks_ignore_bars_after_t(self):
        n = 330
        data = {"S%d" % i: walk(n, i, drift=0.0002 * i) for i in range(45)}
        idx = walk(n, 99, drift=0.0003, start=4000.0, vol=1e9)
        t = data["S0"]["d"][-30]; names = sorted(data)
        def picks(d, ix):
            mo._IDX_RET.clear()
            rs = mo.residual_scores(d, ix, t, names); ranked = sorted(rs, key=lambda s: -rs[s])
            return {x: ac.pick(x, ranked, None, d, t, {}) for x in ac.LINES[1:]}
        base = picks(data, idx)
        self.assertEqual(len(base["o_hi52"]), 20); self.assertEqual(len(base["o_fip"]), 20)
        self.assertEqual(picks(crash_after(data, t), crash_after({"i": idx}, t)["i"]), base)


class Maths(unittest.TestCase):
    def test_ols_recovers_known_coefficients(self):
        rnd = random.Random(1)
        X = [[rnd.gauss(0, 0.01), rnd.gauss(0, 0.01)] for _ in range(800)]
        y = [0.0004 + 1.5 * a - 0.5 * b + rnd.gauss(0, 0.001) for a, b in X]
        b, t, r2 = ac.ols_nw(y, X)
        self.assertAlmostEqual(b[0], 0.0004, places=4); self.assertAlmostEqual(b[1], 1.5, places=1)
        self.assertAlmostEqual(b[2], -0.5, places=1); self.assertGreater(r2, 0.95); self.assertGreater(t[0], 3)

    def test_deflated_sharpe_falls_with_more_trials(self):
        rnd = random.Random(2); r = [0.0005 + rnd.gauss(0, 0.01) for _ in range(2000)]
        sr, sr0, p1 = ac.deflated_sharpe(r, 0.0004, 1)
        self.assertEqual(sr0, 0.0); self.assertGreater(p1, 0.9)            # one trial = plain probabilistic Sharpe vs 0
        _, sr0b, p100 = ac.deflated_sharpe(r, 0.0004, 100)
        self.assertGreater(sr0b, 0.04); self.assertLess(p100, p1)
        # textbook hurdle: sqrt(V) * ((1-g) z(1-1/N) + g z(1-1/(N e))) with V = 0.0004, N = 100 is about 0.0502
        self.assertAlmostEqual(sr0b, 0.0502, places=3)

    def test_read_french_zip(self):
        txt = ("This file was created by CMPT_ME_BEME_OP_INV_RETS_DAILY.\n\n,Mkt-RF,SMB,HML,RMW,CMA,RF\n"
               "20261118,   1.00,   -0.50,    0.10,   0.00,  0.20,  0.017\n20261119,  -2.00,    0.30,   0.00,  0.10, -0.10,  0.017\n\n"
               "Copyright 2026 Kenneth R. French\n")
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "f.zip")
            with zipfile.ZipFile(p, "w") as z:
                z.writestr("f.csv", txt)
            f = ac.read_french(p)
        self.assertEqual(sorted(f), ["2026-11-18", "2026-11-19"])
        self.assertAlmostEqual(f["2026-11-19"]["Mkt-RF"], -0.02); self.assertAlmostEqual(f["2026-11-18"]["RF"], 0.00017)


class EndToEnd(unittest.TestCase):
    def test_core_matches_ghtraders_and_report_has_every_section(self):
        n = 420
        with tempfile.TemporaryDirectory() as d:
            os.makedirs(os.path.join(d, "cache"))
            syms = ["S%d" % i for i in range(45)] + ["XLK", "GLD"]
            for i, s in enumerate(syms):
                json.dump(walk(n, i, drift=0.0001 * (i % 9)), open(os.path.join(d, "cache", s + ".json"), "w"))
            ix = walk(n, 99, drift=0.0003, start=4000.0, vol=1e9)
            json.dump(ix, open(os.path.join(d, "cache", "%5EGSPC.json"), "w"))
            open(os.path.join(d, "universe.txt"), "w").write("\n".join(syms[:-2]) + "\n")
            rnd = random.Random(5); cal = dates(n)
            with open(os.path.join(d, "ff5.csv"), "w") as f5, open(os.path.join(d, "mom.csv"), "w") as fm:
                f5.write("hdr\n\n,Mkt-RF,SMB,HML,RMW,CMA,RF\n"); fm.write("hdr\n\n,Mom   \n")
                for i in range(1, n):
                    k = cal[i].replace("-", "")
                    f5.write("%s,%.4f,%.4f,%.4f,%.4f,%.4f,0.01\n" % ((k, 100 * (ix["c"][i] / ix["c"][i - 1] - 1))
                             + tuple(rnd.gauss(0, 0.5) for _ in range(4))))
                    fm.write("%s,%.4f\n" % (k, rnd.gauss(0, 0.7)))
            args = ["--out-dir", d, "--start", cal[260], "--end", cal[-1], "--etfs", "XLK GLD", "--half", cal[340]]
            with contextlib.redirect_stdout(io.StringIO()):
                mo._IDX_RET.clear(); gt.main(args)
                mo._IDX_RET.clear(); ac.main(args + ["--ff5", os.path.join(d, "ff5.csv"), "--mom", os.path.join(d, "mom.csv"),
                                                     "--trials", os.path.join(d, "ghtraders", "equity.csv")])
            g = [float(r["core"]) for r in csv.DictReader(open(os.path.join(d, "ghtraders", "equity.csv")))]
            h = [float(r["core"]) for r in csv.DictReader(open(os.path.join(d, "academic", "equity.csv")))]
            self.assertEqual(g, h)
            rep = open(os.path.join(d, "academic", "report.txt")).read()
            for s in ("o_hi52", "o_fip", "FF5+Mom", "CAPM", "DEFLATED SHARPE", "headline"):
                self.assertIn(s, rep)
            self.assertIn("trial set: %d lines" % (len(ac.LINES) + len(gt.LINES) - 1), rep)


if __name__ == "__main__":
    unittest.main()
