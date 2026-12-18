"""Offline tests for combos38.py (Addendum 38): ranks, composite, no look-ahead, conditions, placebo, F1/F2 logic and an end-to-end smoke run."""
import contextlib, copy, csv, io, json, os, random, tempfile, time, unittest
import combos38 as cb, momentum as mo, regime_sleeves as rs
from test_regime_sleeves import market, perturb_after
from test_ghtraders import walk
from test_momentum import dates


class Ranks(unittest.TestCase):
    def test_rank_inversion_for_low_wanted(self):
        v = {"A": 1.0, "B": 2.0, "C": 3.0}
        hi, lo = cb.pct_rank(v), cb.pct_rank(v, low=True)
        self.assertEqual(hi, {"A": 0.0, "B": 0.5, "C": 1.0}); self.assertEqual(lo, {"A": 1.0, "B": 0.5, "C": 0.0})
        self.assertEqual(cb.pct_rank({"A": 1.0, "B": 1.0, "C": 3.0})["A"], 0.25)       # ties share the average rank
        self.assertEqual(cb.pct_rank({"A": 1.0}), {"A": 0.5})
        self.assertEqual(cb.LOW_WANTED, {"LOW", "REV", "LVOL"})

    def test_composite_picks_the_expected_stock(self):
        names = ["A", "B", "C", "D"]
        raw = {m: {n: float(i) for i, n in enumerate(names)} for m in cb.METRICS}        # D highest on everything
        ranks = {m: cb.pct_rank(raw[m], m in cb.LOW_WANTED) for m in cb.METRICS}
        w = cb.sleeve_weights(ranks, top=1)
        self.assertEqual(w["MOM"], {"D": 1.0}); self.assertEqual(w["LOW"], {"A": 1.0})   # low-wanted: lowest raw value wins
        self.assertEqual(w["C6"], {"D": 1.0})                                            # MOM+HI52 both high
        self.assertEqual(w["C9"], {"A": 1.0})                                            # LVOL and HI52 offset: all 0.5 -> name order
        self.assertEqual(len(cb.SLEEVES), 18)
        w2 = cb.sleeve_weights({m: {} for m in cb.METRICS}); self.assertEqual(w2["C1"], {mo.SPX: 1.0})

    def test_stock_missing_a_metric_is_skipped_for_that_sleeve(self):
        ranks = {m: {"A": 0.9, "B": 0.1} for m in cb.METRICS}; ranks["TURN"] = {"B": 0.5}
        self.assertEqual(cb.sleeve_weights(ranks, top=5)["C3"], {"B": 1.0}); self.assertEqual(set(cb.sleeve_weights(ranks, top=5)["MOM"]), {"A", "B"})

    def test_parent_mapping(self):
        self.assertEqual(len(cb.COMBOS["C4"]), 3); self.assertEqual(len(cb.COMBOS["C8"]), 3)
        self.assertTrue(all(len(v) == 2 for k, v in cb.COMBOS.items() if k not in ("C4", "C8")))
        self.assertTrue(all(m in cb.METRICS for v in cb.COMBOS.values() for m in v))


class Lookahead(unittest.TestCase):
    def test_targets_ignore_bars_after_t(self):
        data, idx = market()
        t = idx["d"][500]; uni = sorted(data)
        mo._IDX_RET.clear(); w1 = cb.week_targets(data, idx, t, uni)
        d2 = perturb_after(data, t); i2 = perturb_after({"i": idx}, t)["i"]
        mo._IDX_RET.clear(); w2 = cb.week_targets(d2, i2, t, uni); mo._IDX_RET.clear()
        self.assertEqual(w1.keys(), w2.keys())
        for s in w1:
            self.assertEqual(w1[s], w2[s], s)
        self.assertTrue(any(k != mo.SPX for k in w1["MOM"]))


def toy_etfs(n=400, spread=0.0):
    e = {}
    for i, s in enumerate(cb.DISP_ETFS):
        b = walk(n, 10 + i, drift=0.0, vol=1e6)
        for x in range(n - 20, n):                          # in the last 20 sessions each fund drifts by its own amount
            for k in ("o", "h", "l", "c"):
                b[k][x] *= 1 + spread * (i - 4) * (x - (n - 21)) / 20.0
        e[s] = b
    return e


class Flags(unittest.TestCase):
    def test_disp_hi(self):
        calm = toy_etfs(400, 0.0); wide = toy_etfs(400, 0.02); idx = walk(400, 1, start=4000.0, vol=1e9)
        for e in (calm, wide):
            for b in e.values():
                b["d"] = idx["d"]
        dc, dw = cb.dispersion_series(idx, calm), cb.dispersion_series(idx, wide)
        self.assertIsNone(dw[10]); self.assertFalse(cb.disp_hi(dw, 100))                  # not enough history
        self.assertGreater(dw[-1], dc[-1]); self.assertTrue(cb.disp_hi(dw, 399))           # wide spread in the last month: above its median
        self.assertEqual(cb.dispersion_series(idx, {}), [None] * 400)

    def test_calm_and_vix25(self):
        idx = walk(300, 5, drift=0.002, start=4000.0, vol=1e9); t = idx["d"][-1]
        vix = {"d": list(idx["d"]), "c": [15.0] * 300}
        f = cb.conditions_at(t, idx, vix, None, None, {}, [None] * 300)
        self.assertTrue(f["calm"]); self.assertFalse(f["vix25"]); self.assertTrue(f["always"])
        vix["c"][-1] = 26.0
        f = cb.conditions_at(t, idx, vix, None, None, {}, [None] * 300)
        self.assertFalse(f["calm"]); self.assertTrue(f["vix25"])
        vix["c"][-1] = 20.0; self.assertFalse(cb.conditions_at(t, idx, vix, None, None, {}, [None] * 300)["calm"])      # < 20 is strict
        f = cb.conditions_at(t, idx, None, None, None, {}, [None] * 300); self.assertFalse(f["calm"] or f["vix25"])
        down = walk(300, 5, drift=-0.003, start=4000.0, vol=1e9)
        self.assertFalse(cb.conditions_at(down["d"][-1], down, {"d": down["d"], "c": [15.0] * 300}, None, None, {}, [None] * 300)["calm"])


def toy_window(n=300, seed=1, n1=150):
    rnd = random.Random(seed)
    gc = [1 + rnd.gauss(0.002, 0.01) for _ in range(n)]
    gs = {s: [1 + rnd.gauss(0.003, 0.02) for _ in range(n)] for s in cb.SLEEVES}
    flags = {c: [rnd.random() < 0.3 for _ in range(n - 1)] for c in cb.CONDITIONS}; flags["always"] = [True] * (n - 1)
    return {"gc": gc, "gs": gs, "flags": flags, "n1": n1, "L": n - 1, "cs": cb.cell_stats(gc, gc, [False] * (n - 1), cb.W, n1)}


class Placebo(unittest.TestCase):
    def test_weekly_stats_match_envregime_final_value(self):
        w = toy_window(); s = cb.SLEEVES[0]; on = w["flags"]["dd10"]
        h1, h2, sh, dd = cb.cell_stats(w["gc"], w["gs"][s], on, cb.W, w["n1"])
        seg = (w["gc"], w["gs"][s], len(on))
        fv = cb.ev.final_value(seg, on, cb.W)
        self.assertAlmostEqual((1 + h1) * (1 + h2), fv, places=9); self.assertLessEqual(dd, 0.0)
        p = cb.book_path(w["gc"], w["gs"][s], on, cb.W); self.assertAlmostEqual(p[-1], fv, places=9); self.assertAlmostEqual(p[w["n1"] - 1], 1 + h1, places=9)

    def test_placebo_in_unit_interval_and_deterministic(self):
        w = toy_window(); s = cb.SLEEVES[3]; on = w["flags"]["credit"]; seg = (w["gc"], w["gs"][s], len(on))
        real = cb.ev.final_value(seg, on, cb.W)
        a = cb.placebo_pct(seg, on, cb.W, real, n=50); b = cb.placebo_pct(seg, on, cb.W, real, n=50)
        self.assertEqual(a, b); self.assertTrue(0.0 <= a <= 1.0)
        self.assertIsNone(cb.placebo_pct(seg, [False] * len(on), cb.W, real, n=5)); self.assertIsNone(cb.placebo_pct(seg, on[:60], cb.W, real, n=5))

    def test_tstat(self):
        gc = [1.0] * 6; gs = [1.0, 1.02, 1.0, 1.04, 1.0, 1.0]
        t = cb.tstat(gc, gs, [True, True, True, True, False])
        d = [0.02, 0.0, 0.04, 0.0]; m = sum(d) / 4; sd = (sum((x - m) ** 2 for x in d) / 3) ** 0.5
        self.assertAlmostEqual(t, m / (sd / 2), places=9)
        self.assertIsNone(cb.tstat(gc, [1.0] * 6, [True] * 5)); self.assertIsNone(cb.tstat(gc, gs, [False] * 5))


class Family(unittest.TestCase):
    def summ(self, line, good):
        r = {"line": line, "h1": 0.6 if good else 0.1, "h2": 0.6 if good else 0.1, "sharpe": 1.0, "dd": -0.2, "core_h1": 0.3, "core_h2": 0.3,
             "core_sharpe": 1.0, "core_dd": -0.2, "ret": 0.5, "placebo_pct": 0.95, "dsr144": 0.5}
        return r

    def test_f1_count_logic_on_toy_weekly(self):
        w10, w5 = toy_window(300, 1, 150), toy_window(200, 2, 100)
        for w in (w10, w5):                       # sleeve MOM wins hugely whenever dd10 is ON, everything else is noise
            n = w["L"]
            w["gs"]["MOM"] = [(1.10 if (j > 0 and w["flags"]["dd10"][j - 1]) else 0.995) for j in range(n + 1)]
            w["summ"] = {"%s.%s" % (s, c): self.summ("%s.%s" % (s, c), s == "MOM" and c == "dd10") for s in cb.SLEEVES for c in cb.CONDITIONS}
        cells = [l for l in w10["summ"] if not l.endswith(".always")]
        r = cb.f1(w10, w5, cells, n=30)
        self.assertGreaterEqual(r["obs_count"], 1); self.assertEqual(r["daily_count"], 1)
        self.assertTrue(0 <= r["p_count"] <= 1 and 0 <= r["p_t"] <= 1); self.assertEqual(len(r["nulls"]), 30)
        self.assertLess(r["p_t"], 0.1)            # real timing is far better than shifted timing
        self.assertEqual(r["p_count"], cb.f1(w10, w5, cells, n=30)["p_count"])          # seed 38 -> deterministic

    def test_f2_parent_mapping(self):
        base = {s: {"ret": 0.5} for s in cb.SLEEVES}
        def win(over):
            summ = {}
            for s in cb.SLEEVES:
                for c in cb.CONDITIONS:
                    summ["%s.%s" % (s, c)] = {"ret": base[s]["ret"] + over.get((s, c), 0.0)}
            return {"summ": summ}
        w = win({("C4", "dd10"): 0.2, ("C4", "vix25"): 0.2, ("BETA", "vix25"): 0.1, ("DD", "vix25"): 0.1, ("TURN", "vix25"): 0.3, ("C1", "calm"): 0.1})
        out = cb.f2(w, w)
        self.assertTrue(out["C4.dd10"][0]); self.assertFalse(out["C4.vix25"][0])         # third parent TURN beats C4 -> fails
        self.assertTrue(out["C1.calm"][1]); self.assertFalse(out["C1.always"][0]); self.assertEqual(len(out), 80)
        self.assertAlmostEqual(cb.binom_tail(80, 0, 0.5), 1.0); self.assertAlmostEqual(cb.binom_tail(2, 2, 0.5), 0.25)


class Smoke(unittest.TestCase):
    def test_run_then_judge_end_to_end(self):
        t0 = time.time()
        n = 1300; data = {"S%02d" % i: walk(n, i, drift=0.0001 * (i % 7)) for i in range(30)}
        idx = walk(n, 99, drift=0.0003, start=4000.0, vol=1e9)
        old = (cb.N_PLACEBO, cb.N_JOINT); cb.N_PLACEBO, cb.N_JOINT = 20, 8
        try:
            with tempfile.TemporaryDirectory() as td:
                cache = os.path.join(td, "cache"); os.makedirs(cache)
                put = lambda name, b: json.dump(b, open(os.path.join(cache, name + ".json"), "w"))
                for s, b in data.items():
                    put(s, b)
                open(os.path.join(td, "universe.txt"), "w").write("\n".join(data) + "\n")
                put("%5EGSPC", idx); put("%5EVIX", walk(n, 5, drift=0.0, start=22.0, vol=0)); put("HYG", walk(n, 6, vol=1e6)); put("IEF", walk(n, 7, vol=1e6))
                for i, s in enumerate(cb.DISP_ETFS):
                    put(s, walk(n, 20 + i, drift=0.0001 * i, vol=1e6))
                core = os.path.join(td, "core.csv")
                with open(core, "w", newline="") as fh:
                    w = csv.writer(fh); w.writerow(["date", "fw_u500_etf"])
                    for d, c in zip(idx["d"], idx["c"]):
                        w.writerow([d, c * 2.5])
                runs = {}
                for tag, i0, half in (("10", 300, 800), ("5", 700, 1000)):
                    od = os.path.join(td, "out" + tag); os.makedirs(os.path.join(od, "cache")); os.makedirs(os.path.join(od, "cache"), exist_ok=True)
                    for f in os.listdir(cache):
                        os.symlink(os.path.join(cache, f), os.path.join(od, "cache", f))
                    os.symlink(os.path.join(td, "universe.txt"), os.path.join(od, "universe.txt"))
                    with contextlib.redirect_stdout(io.StringIO()):
                        cb.main(["run", "--out-dir", od, "--start", idx["d"][i0], "--end", idx["d"][-1], "--half", idx["d"][half], "--core", core])
                    runs[tag] = os.path.join(od, "combos38")
                    for f in ("equity.csv", "regimes.csv", "summary.csv", "weekly.csv", "report.txt"):
                        self.assertTrue(os.path.exists(os.path.join(runs[tag], f)), f)
                rows = list(csv.DictReader(open(os.path.join(runs["10"], "summary.csv"))))
                self.assertEqual(len(rows), 144); self.assertEqual(rows[0]["line"], "MOM.always")
                eq = list(csv.DictReader(open(os.path.join(runs["10"], "equity.csv")))); self.assertEqual(len(eq[0]), 20)
                wk = list(csv.DictReader(open(os.path.join(runs["10"], "weekly.csv")))); reg = list(csv.DictReader(open(os.path.join(runs["10"], "regimes.csv"))))
                self.assertEqual(len(wk), len(reg) + 1); self.assertEqual(wk[-1]["final"], "1")
                self.assertTrue(all(r["placebo_pct"] == "" for r in rows if r["line"].endswith(".always")))
                self.assertTrue(any(r["placebo_pct"] != "" for r in rows))
                outd = os.path.join(td, "res")
                with contextlib.redirect_stdout(io.StringIO()):
                    cb.main(["judge", runs["10"], runs["5"], "--out", outd])
                v = open(os.path.join(outd, "verdict.txt")).read()
                self.assertIn("F1 FAMILY TIMING", v); self.assertIn("F2 COMBINATION VALUE", v); self.assertIn("WALK-FORWARD", v)
                self.assertTrue(os.path.exists(os.path.join(outd, "promising.csv")))
        finally:
            cb.N_PLACEBO, cb.N_JOINT = old
        print("\nsmoke run %.1fs" % (time.time() - t0))


if __name__ == "__main__":
    unittest.main()
