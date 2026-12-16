"""Offline tests for sizing.py (Addendum 40): cap, raw weights per line, no look-ahead, core == ghtraders core on synthetic data."""
import contextlib, io, json, os, random, tempfile, unittest
import ghtraders as gt, momentum as mo, sizing as sz
from test_ghtraders import walk
from test_lookahead import crash_after
from test_momentum import dates


def world(n=330, k=60):
    data = {"S%d" % i: walk(n, i, drift=0.0002 * (i % 10)) for i in range(k)}
    idx = walk(n, 99, drift=0.0003, start=4000.0, vol=1e9)
    t = data["S0"]["d"][-30]
    names = sorted(data)
    rs = mo.residual_scores(data, idx, t, names)
    return data, idx, t, rs, sorted(rs, key=lambda s: -rs[s])


class Cap(unittest.TestCase):
    def test_cap_limits_and_sums(self):
        rnd = random.Random(1)
        for n in (10, 12, 20, 40):
            for _ in range(20):
                w = {i: rnd.random() ** 4 for i in range(n)}
                c = sz.cap(w, 0.10)
                self.assertLessEqual(max(c.values()), 0.10 + 1e-9)
                self.assertAlmostEqual(sum(c.values()), 1.0, places=9)

    def test_few_names_terminates_and_normalizes(self):
        c = sz.cap({"a": 3.0, "b": 1.0}, 0.10)
        self.assertAlmostEqual(sum(c.values()), 1.0); self.assertAlmostEqual(c["a"], 0.75)
        self.assertEqual(sz.cap({}, 0.10), {})


class RawWeights(unittest.TestCase):
    def setUp(self):
        mo._IDX_RET.clear()
        self.data, self.idx, self.t, self.rs, self.ranked = world()
        self.top = self.ranked[:20]
        self.eq = {s: 0.05 for s in self.top}

    def rw(self, line, cur=None, state=None):
        return sz.raw_weights(line, self.ranked, self.rs, cur or {}, {} if state is None else state, self.data, self.t)

    def test_every_line_sums_to_one_nonnegative(self):
        cur = {s: 1.0 / 20 for s in self.ranked[3:23]}
        for x in sz.LINES:
            w = self.rw(x, cur)
            self.assertAlmostEqual(sum(w.values()), 1.0, places=9, msg=x)
            self.assertTrue(all(v >= 0 for v in w.values()), x)
        self.assertEqual(self.rw("core"), self.eq)

    def test_slice_move_full_step_equals_target(self):
        cur = {s: 1.0 / 20 for s in self.ranked[5:25]}
        w = sz.slice_move(cur, self.eq, 1.0)
        for s in set(w) | set(self.eq):
            self.assertAlmostEqual(w.get(s, 0.0), self.eq.get(s, 0.0))
        h = sz.slice_move(cur, self.eq, 0.5)
        self.assertAlmostEqual(h[self.ranked[0]], 0.025 / 1.0, places=9)   # new name: half way up, total stays 1
        self.assertAlmostEqual(sum(h.values()), 1.0)
        w0 = self.rw("x_half")                                               # empty book: first week lands on target
        self.assertEqual(set(w0), set(self.eq))
        for s in w0:
            self.assertAlmostEqual(w0[s], self.eq[s], places=12)   # float sums depend on set order (hash seed)

    def test_scalein_half_slice_then_full(self):
        cur = {s: 1.0 / 19 for s in self.top[1:]}
        st = {}
        w = self.rw("x_scalein", cur, st)
        self.assertAlmostEqual(w[self.top[0]] / w[self.top[1]], 0.5)
        self.assertEqual(st["half"], {self.top[0]})
        cur2 = dict(w)
        w2 = self.rw("x_scalein", cur2, st)
        self.assertAlmostEqual(w2[self.top[0]], 0.05); self.assertAlmostEqual(w2[self.top[1]], 0.05)

    def test_scaleout_keeps_rank_21_to_40_at_half(self):
        s21, s30, s45 = self.ranked[20], self.ranked[29], self.ranked[44]
        cur = {s: 0.05 for s in self.top[:17]}; cur.update({s21: 0.05, s30: 0.05, s45: 0.05})
        w = self.rw("x_scaleout", cur)
        self.assertAlmostEqual(w[s21] / w[self.top[0]], 0.5); self.assertAlmostEqual(w[s30] / w[self.top[0]], 0.5)
        self.assertNotIn(s45, w)
        self.assertNotIn(self.ranked[21], w)                               # ranked 22 never held: not bought

    def test_band_and_ride(self):
        a, b = self.top[0], self.top[1]
        cur = {s: 0.05 for s in self.top}; cur[a] = 0.06; cur[b] = 0.08
        w = self.rw("x_band", cur)
        self.assertAlmostEqual(w[b] / w[self.top[2]], 1.0)                 # 60% off slice: reset
        self.assertAlmostEqual(w[a] / w[self.top[2]], 1.2)                 # 20% off: left alone
        r = self.rw("x_ride", {**{s: 0.05 for s in self.top[2:]}, a: 0.5})
        self.assertLessEqual(max(r.values()), 0.10 + 1e-9)

    def test_placebo_is_seeded_and_consumed_once_per_call(self):
        s1, s2 = {}, {}
        a1, a2 = self.rw("p_rand_3", None, s1), self.rw("p_rand_3", None, s2)
        self.assertEqual(a1, a2)
        self.assertNotEqual(self.rw("p_rand_3", None, s1), a1)
        self.assertLessEqual(max(a1.values()), 0.10 + 1e-9)


class NoLookAhead(unittest.TestCase):
    def test_weights_ignore_bars_after_t(self):
        data, idx, t, _, _ = world()
        names = sorted(data)
        cur = {"S1": 0.3, "S2": 0.7}
        def run(d, ix):
            mo._IDX_RET.clear()
            rs = mo.residual_scores(d, ix, t, names); ranked = sorted(rs, key=lambda s: -rs[s])
            return {x: sz.raw_weights(x, ranked, rs, cur, {}, d, t) for x in sz.LINES}
        base = run(data, idx)
        self.assertEqual(run(crash_after(data, t), crash_after({"i": idx}, t)["i"]), base)


class CoreMatchesGhtraders(unittest.TestCase):
    def test_core_equals_ghtraders_core(self):
        n = 420
        data = {}
        for i, s in enumerate(["S%d" % i for i in range(30)] + ["XLK", "GLD"]):
            b = walk(n, i, drift=0.0001 * (i % 9))
            if not s.startswith("X") and s != "GLD":
                b = {k: v[15:] for k, v in b.items()}
            data[s] = b
        idx = walk(n, 99, drift=0.0003, start=4000.0, vol=1e9); data[mo.SPX] = idx
        cal = dates(n)[260:]
        mo._IDX_RET.clear(); a, _ = gt.simulate(data, idx, cal, ["XLK", "GLD"], ["core"])
        mo._IDX_RET.clear(); b, _ = sz.simulate(data, idx, cal, ["XLK", "GLD"], ["core", "x_half", "p_rand_1"])
        self.assertEqual(len(a["core"]), len(b["core"]))
        for x, y in zip(a["core"], b["core"]):
            self.assertAlmostEqual(x, y, places=6)
        self.assertNotEqual(b["x_half"][-1], b["core"][-1])


if __name__ == "__main__":
    unittest.main()
