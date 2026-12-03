import json, os, subprocess, sys, tempfile, unittest
import odds as od
from test_momentum import flatgap

HERE = os.path.dirname(os.path.abspath(__file__))


class Simulation(unittest.TestCase):
    def test_always_up_hits_the_target(self):
        cs = [(0.0, 0.02, -0.005, 0.01)] * 5
        s = od.simulate(cs, 100.0, 95.0, 105.0, 7, 200, 1)
        self.assertEqual((s["p_target"], s["p_stop"]), (1.0, 0.0))
        self.assertAlmostEqual(s["ev"], 1.0)

    def test_always_down_gaps_through_the_stop(self):
        cs = [(-0.06, -0.05, -0.07, -0.06)] * 5
        s = od.simulate(cs, 100.0, 95.0, 105.0, 7, 200, 1)
        self.assertEqual((s["p_stop"], s["p_gap"]), (1.0, 1.0))
        self.assertAlmostEqual(s["ev"], -1.2)

    def test_flat_times_out_and_drift_removal_works(self):
        s = od.simulate([(0.0, 0.001, -0.001, 0.0)] * 5, 100.0, 95.0, 105.0, 7, 100, 1)
        self.assertEqual(s["p_open"], 1.0)
        self.assertAlmostEqual(s["ev"], 0.0)
        up = [(0.0, 0.02, -0.005, 0.01)] * 5
        self.assertTrue(all(abs(c[3]) < 1e-12 for c in od.demean(up)))

    def test_seed_makes_it_repeatable(self):
        cs = [(0.001, 0.02, -0.02, 0.005), (-0.002, 0.01, -0.03, -0.01), (0.0, 0.03, -0.01, 0.02)]
        self.assertEqual(od.simulate(cs, 100.0, 95.0, 106.0, 7, 500, 19), od.simulate(cs, 100.0, 95.0, 106.0, 7, 500, 19))

    def test_verdict_labels(self):
        self.assertEqual(od.verdict({"ev": 0.0, "p_target": 0.3, "p_stop": 0.3}), "close to a coin flip")
        self.assertEqual(od.verdict({"ev": -0.3, "p_target": 0.2, "p_stop": 0.5}), "tilted against you")
        self.assertTrue(od.verdict({"ev": 0.3, "p_target": 0.5, "p_stop": 0.2}).startswith("tilted your way"))


class History(unittest.TestCase):
    def test_replay_returns_well_formed_trades(self):
        h = od.replay_history(flatgap(520, 0.0015, 0), "momentum_leader", 20)
        for r, kind, d in h:
            self.assertIn(kind, ("target", "stop", "gap", "open"))
        dates = [x[2] for x in h]
        self.assertEqual(dates, sorted(dates))

    def test_quick_summary_has_the_fields_the_plan_needs(self):
        q = od.quick(flatgap(400, 0.001, 1), 100.0, 95.0, 110.0, 7, sims=300)
        self.assertEqual(sorted(q), ["ev_demeaned", "ev_with_drift", "p_open", "p_stop", "p_target"])


class CommandLine(unittest.TestCase):
    def test_runs_and_writes_files(self):
        root = tempfile.mkdtemp()
        os.makedirs(os.path.join(root, "cache"))
        with open(os.path.join(root, "cache", "T00.json"), "w") as f:
            json.dump(flatgap(520, 0.0012, 0), f)
        r = subprocess.run([sys.executable, os.path.join(HERE, "odds.py"), "T00", "--setup", "momentum_leader", "--sims", "400",
                            "--out-dir", root], capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr[-600:])
        self.assertLess(len(r.stdout.strip().splitlines()), 14)
        self.assertIn("VERDICT", r.stdout)
        self.assertTrue([f for f in os.listdir(os.path.join(root, "odds")) if f.endswith(".txt")])


if __name__ == "__main__":
    unittest.main()
