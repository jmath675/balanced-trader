import csv, json, os, subprocess, sys, tempfile, unittest
from test_momentum import write_cache, dates, HERE


def run(root, *args):
    r = subprocess.run([sys.executable, os.path.join(HERE, "paper.py"), "--out-dir", root] + list(args), capture_output=True, text=True)
    if r.returncode != 0:
        raise AssertionError(r.stderr[-800:])
    return r.stdout


class Paper(unittest.TestCase):
    def test_rebalance_then_update_fills_at_next_open_and_tracks_spx(self):
        root = tempfile.mkdtemp()
        write_cache(root)
        cal = dates(420)
        out = run(root, "rebalance", "--asof", cal[-5])
        self.assertIn("picks ->", out)
        st = json.load(open(os.path.join(root, "paper", "state.json")))
        self.assertEqual(st["pending"]["signal_date"], cal[-5])
        with self.assertRaises(AssertionError):                 # cannot redo the same or an earlier signal on pending orders
            run(root, "rebalance", "--asof", cal[-5])
        self.assertIn("replacing the unfilled", run(root, "rebalance", "--asof", cal[-4]))   # a later signal replaces it
        st = json.load(open(os.path.join(root, "paper", "state.json")))
        self.assertEqual(st["pending"]["signal_date"], cal[-4])
        out = run(root, "update")
        self.assertIn("filled the %s orders at the %s open" % (cal[-4], cal[-3]), out)
        st = json.load(open(os.path.join(root, "paper", "state.json")))
        self.assertIsNone(st["pending"])
        self.assertEqual(st["start"], cal[-3])
        self.assertEqual(st["last_mark"], cal[-1])
        for n, v in st["last_values"].items():
            self.assertGreater(v, 9000.0)
            self.assertLess(v, 11000.0)
        self.assertEqual(len(st["ports"]["l500_vol"]["sh"]), 20)
        self.assertGreater(st["last_spx"], 0)
        self.assertGreaterEqual(len([s for s in st["ports"]["l500_combo"]["sh"] if s != "^GSPC"]), 1)
        self.assertTrue(os.path.exists(os.path.join(root, "paper", "holdings_%s.csv" % cal[-3])))
        st2 = st["ports"]["l500_combo"]
        self.assertIn("basis", st2)
        rows = list(csv.reader(open(os.path.join(root, "paper", "ledger.csv"))))
        self.assertEqual(rows[0], ["date", "l500_vol", "l500_spx", "l500_combo", "l500_combo40", "res_spx", "res_spx_h", "res_etf_w", "spx"])
        self.assertEqual(len(rows), 2)
        self.assertIn("S&P 500", run(root, "status"))


class Switches(unittest.TestCase):
    def test_config_turns_strategies_on_and_off(self):
        root = tempfile.mkdtemp()
        write_cache(root)
        cal = dates(420)
        with open(os.path.join(root, "config.json"), "w") as f:
            json.dump({"paper_strategies": ["res_spx", "l500_spx"]}, f)
        run(root, "rebalance", "--asof", cal[-5])
        run(root, "update")
        with open(os.path.join(root, "paper", "state.json")) as f:
            st = json.load(f)
        self.assertEqual(sorted(st["ports"]), ["l500_spx", "res_spx"])
        with open(os.path.join(root, "config.json"), "w") as f:          # switch one more on later
            json.dump({"paper_strategies": ["res_spx", "l500_spx", "l500_combo"]}, f)
        out = run(root, "status")
        self.assertIn("l500_combo switched on", out)
        with open(os.path.join(root, "config.json"), "w") as f:
            json.dump({"paper_strategies": ["nope"]}, f)
        with self.assertRaises(AssertionError):
            run(root, "status")


class AfterTax(unittest.TestCase):
    def test_losses_carry_forward_and_tax_compounds(self):
        root = tempfile.mkdtemp()
        p = os.path.join(root, "eq.csv")
        with open(p, "w", newline="") as f:
            w = csv.writer(f); w.writerow(["date", "x", "spx_scaled"])
            w.writerow(["2024-12-31", 9000, 10000])      # year 1: -1000 (carried)
            w.writerow(["2025-12-31", 12000, 11000])     # year 2: +3000, taxable 2000 -> tax 600 at 30%
        r = subprocess.run([sys.executable, os.path.join(HERE, "aftertax.py"), "--file", p, "--only", "x,spx_scaled", "--st", "0.3", "--lt", "0.2"],
                           capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)
        line = [l for l in r.stdout.splitlines() if l.startswith("x ")][0].split()
        self.assertAlmostEqual(float(line[3]), 11400, places=0)
        spx = [l for l in r.stdout.splitlines() if l.startswith("S&P")][0].split()
        self.assertAlmostEqual(float(spx[-3]), 10800, places=0)


if __name__ == "__main__":
    unittest.main()
