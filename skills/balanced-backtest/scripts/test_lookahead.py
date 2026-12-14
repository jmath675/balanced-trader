"""Look-ahead guards listed in LOOKAHEAD.md: changing anything after day t must not change what is decided at t."""
import copy, unittest
import momentum as mo, insiders_bt as ib
from test_momentum import flatgap


def crash_after(data, t):
    out = copy.deepcopy(data)
    for b in out.values():
        for j, d in enumerate(b["d"]):
            if d > t:
                for k in ("o", "h", "l", "c"):
                    b[k][j] *= 0.1
    return out


class LookAhead(unittest.TestCase):
    def setUp(self):
        n = 330
        self.data = {"A%d" % i: flatgap(n, 0.0004 * i, i) for i in range(6)}
        self.idx = flatgap(n, 0.0003, 99, start=4000.0, vol=1e9)
        self.t = self.data["A0"]["d"][-30]

    def test_residual_momentum_ignores_bars_after_t(self):
        names = sorted(self.data)
        base = mo.residual_scores(self.data, self.idx, self.t, names)
        self.assertTrue(base)
        d2, i2 = crash_after(self.data, self.t), crash_after({"i": self.idx}, self.t)["i"]
        mo._IDX_RET.clear()
        self.assertEqual(mo.residual_scores(d2, i2, self.t, names), base)

    def test_dollar_volume_and_vol_scale_ignore_bars_after_t(self):
        self.assertEqual(mo.dollar_volumes(crash_after(self.data, self.t), self.t), mo.dollar_volumes(self.data, self.t))

    def test_insider_buys_count_only_once_filed(self):
        t = self.t
        later = self.data["A0"]["d"][-29]
        ev = sorted([(t, "A1", "c1", 200000.0), (later, "A2", "c2", 900000.0)])
        tg, n = ib.targets(ev, self.data, t, 1)
        self.assertEqual(sorted(tg), ["A1"])                 # A2 is filed the day after t: unknown at t


if __name__ == "__main__":
    unittest.main()
