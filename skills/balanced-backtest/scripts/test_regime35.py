"""Offline tests for regime35.py (Addendum 35A): regime flags, sleeve picks and no look-ahead."""
import copy, unittest
import momentum as mo, regime35 as r35, regime_sleeves as rsl
from test_regime_sleeves import market, perturb_after
from test_ghtraders import walk


class Flags(unittest.TestCase):
    def test_drop_turns_on_dd10_and_dow(self):
        idx = walk(400, 5, drift=0.004, start=4000.0, vol=1e9)
        for x in range(380, 400):
            for k in ("o", "h", "l", "c"):
                idx[k][x] *= 0.80
        t = idx["d"][-1]
        f = r35.flags_at(t, idx, None, idx, None, None, {}, [])
        self.assertTrue(f["dd10"]); self.assertTrue(f["dji10"]); self.assertFalse(f["vixspike"]); self.assertFalse(f["credit"])
        f0 = r35.flags_at(idx["d"][300], idx, None, idx, None, None, {}, [])
        self.assertFalse(f0["dd10"])

    def test_near_low(self):
        b = {"c": [100.0 - 0.1 * i for i in range(300)]}
        self.assertTrue(r35.near_low(b, 299)); self.assertFalse(r35.near_low({"c": [100.0 + i for i in range(300)]}, 299))


class Sim(unittest.TestCase):
    def test_runs_and_ignores_bars_after_t(self):
        data, idx = market()
        etfs = {s: walk(700, 50 + i, drift=0.0002 * i) for i, s in enumerate(r35.SECTORS[:4])}
        cal = idx["d"][300:]
        mo._IDX_RET.clear()
        cv, fl = r35.simulate(copy.deepcopy(data), idx, cal, copy.deepcopy(etfs), None, idx, None, None)
        self.assertEqual(len(cv["sect3"]), len(cal)); self.assertGreater(cv["sect3"][-1], 0)
        t = cal[250]; k = cal.index(t)
        d2 = perturb_after(data, t); e2 = perturb_after(etfs, t); i2 = perturb_after({"i": idx}, t)["i"]
        mo._IDX_RET.clear()
        cv2, fl2 = r35.simulate(d2, i2, cal, e2, None, i2, None, None)
        mo._IDX_RET.clear()
        for s in cv:
            self.assertEqual([round(x, 6) for x in cv2[s][:k + 1]], [round(x, 6) for x in cv[s][:k + 1]], s)
        n = sum(1 for j in range(len(cal) - 1) if rsl.week_signal(cal, j) and j <= k)
        for r in r35.REGIMES:
            self.assertEqual(fl2[r][:n], fl[r][:n], r)


if __name__ == "__main__":
    unittest.main()
