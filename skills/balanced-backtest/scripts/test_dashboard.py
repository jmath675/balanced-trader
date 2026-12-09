import os, sys, tempfile, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import dashboard as db


class Dashboard(unittest.TestCase):
    def test_live_orders_reads_buys_and_held_shares(self):
        root = tempfile.mkdtemp()
        os.makedirs(os.path.join(root, "live"))
        with open(os.path.join(root, "live", "orders_next.md"), "w") as f:
            f.write("Orders\n\n**Sell:** nothing\n\n**Buy** (dollar amount)\n- VOO: $893.21\n- XLE: $54.84\n- MU: $1,054.80\n")
        with open(os.path.join(root, "live", "state.json"), "w") as f:
            f.write('{"cash": 1, "sh": {"MU": 0.5}}')
        rows = db.live_orders(root)
        self.assertEqual([r["symbol"] for r in rows], ["MU", "VOO", "XLE"])
        self.assertEqual(rows[0]["dollars"], "1054.80")
        self.assertEqual(rows[0]["shares"], "0.5")
        self.assertEqual([r["kind"] for r in rows], ["Stock", "Index fund", "ETF"])

    def test_build_with_missing_results_still_writes_a_page(self):
        out = os.path.join(tempfile.mkdtemp(), "site", "index.html")
        data = db.build(tempfile.mkdtemp(), out)
        html = open(out, encoding="utf-8").read()
        self.assertTrue(html.startswith("<!DOCTYPE html>"))
        self.assertEqual(data["paper_ledger"], [])
        self.assertIn('data-id="momentum_equity"', html)
        self.assertIn("Latest paper mark: none yet", html)

    def test_build_embeds_ledger_rows_as_csv(self):
        root = tempfile.mkdtemp()
        os.makedirs(os.path.join(root, "paper"))
        with open(os.path.join(root, "paper", "ledger.csv"), "w") as f:
            f.write("date,res_spx,spx\n2026-12-01,10010.5,10020.0\n")
        out = os.path.join(root, "index.html")
        db.build(root, out)
        html = open(out, encoding="utf-8").read()
        self.assertIn('data-id="paper_ledger">\ndate,res_spx,spx\n2026-12-01,10010.5,10020.0\n</script>', html)
        self.assertIn("Latest paper mark: 2026-12-01", html)


if __name__ == "__main__":
    unittest.main()
