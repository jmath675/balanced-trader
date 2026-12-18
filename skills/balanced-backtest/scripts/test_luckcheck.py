#!/usr/bin/env python3
"""Offline unit tests for luckcheck.py (synthetic data, stdlib only)."""
import os, random, sys, unittest
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import luckcheck as lc


def noise(T, seed, mu=0.0, sd=0.01):
    r = random.Random(seed)
    return [r.gauss(mu, sd) for _ in range(T)]


class T(unittest.TestCase):
    def test_neff_identical(self):
        x = noise(400, 1)
        pr, c = lc.n_eff({"a": x, "b": x[:], "c": [2 * v for v in x]})
        self.assertAlmostEqual(pr, 1.0, 2); self.assertEqual(c, 1)

    def test_neff_independent(self):
        pr, c = lc.n_eff({str(i): noise(3000, i) for i in range(8)})
        self.assertGreater(pr, 7.0); self.assertLessEqual(pr, 8.0 + 1e-6); self.assertGreaterEqual(c, 7)

    def test_holm_bh(self):
        p = {"a": 0.001, "b": 0.011, "c": 0.02, "d": 0.04, "e": 0.5}
        self.assertEqual(lc.holm(p), {"a", "b"})       # 0.001<=.01, 0.011<=.0125, 0.02>.0167 stop
        self.assertEqual(lc.bh(p), {"a", "b", "c", "d"})  # d: 0.04 <= 0.05*4/5

    def test_boot_p(self):
        self.assertLess(lc.stationary_bootstrap_p(noise(1000, 2, mu=0.003), n_boot=500), 0.01)
        self.assertGreater(lc.stationary_bootstrap_p(noise(1000, 3), n_boot=500), 0.05)

    def test_pbo(self):
        ex = {str(i): noise(1600, 10 + i) for i in range(10)}
        self.assertGreater(lc.pbo_cscv(ex), 0.3)
        ex["best"] = noise(1600, 99, mu=0.01)
        self.assertLess(lc.pbo_cscv(ex), 0.05)

    def test_rc_spa(self):
        ex = {str(i): noise(800, 20 + i) for i in range(6)}
        rc, spa = lc.rc_spa(ex, n_boot=300)
        self.assertGreater(rc, 0.05)
        ex["best"] = noise(800, 77, mu=0.004)
        rc, spa = lc.rc_spa(ex, n_boot=300)
        self.assertLess(rc, 0.05); self.assertLess(spa, 0.05)

    def test_dsr_n1_is_psr(self):
        x = noise(500, 5, mu=0.001); srs = [lc.sharpe(noise(500, k)) for k in range(5)]
        self.assertAlmostEqual(lc.dsr(x, srs, 1), lc.psr(x))
        self.assertLess(lc.dsr(x, srs, 10), lc.psr(x))


if __name__ == "__main__":
    unittest.main()
