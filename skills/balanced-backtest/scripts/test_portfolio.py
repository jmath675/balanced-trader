import csv, datetime as dt, os, tempfile, unittest
import portfolio as pf

ASOF = dt.date(2026, 12, 18)


def lot(sym, qty, basis, acq, price, acct="main"):
    return {"symbol": sym, "qty": qty, "basis": basis, "acquired": acq, "price": price, "account": acct}


def tmp_csv(name, header, rows):
    p = os.path.join(tempfile.mkdtemp(), name)
    with open(p, "w", newline="") as f:
        w = csv.writer(f); w.writerow(header); w.writerows(rows)
    return p


class Portfolio(unittest.TestCase):
    def test_lt_boundary(self):
        a = ASOF - dt.timedelta(days=365)
        self.assertFalse(pf.is_lt(a, ASOF))
        self.assertTrue(pf.is_lt(a - dt.timedelta(days=1), ASOF))
        self.assertEqual(pf.days_to_lt(a, ASOF), 1)
        self.assertEqual(pf.days_to_lt(a - dt.timedelta(days=1), ASOF), 0)

    def test_weak_loss_sells_with_wash_flag(self):
        c = pf.classify([lot("XYZ", 10, 200, ASOF - dt.timedelta(days=100), 15)], {"VOO": 1.0}, ASOF, other=["XYZ"])[0]
        self.assertEqual((c["status"], c["action"]), ("WEAK", "SELL"))
        self.assertIn("wash-sale risk", c["flags"])
        self.assertLess(c["tax"], 0)
        c2 = pf.classify([lot("XYZ", 10, 200, ASOF - dt.timedelta(days=100), 15)], {"VOO": 1.0}, ASOF)[0]
        self.assertEqual(c2["flags"], [])

    def test_weak_st_gain_near_lt_waits(self):
        acq = ASOF - dt.timedelta(days=336)                  # LT date = acq+366 = 30 days out
        c = pf.classify([lot("XYZ", 10, 100, acq, 20)], {"VOO": 1.0}, ASOF)[0]
        self.assertEqual(c["action"], "WAIT")
        self.assertEqual(c["wait_date"], ASOF + dt.timedelta(days=30))
        self.assertAlmostEqual(c["tax_saved"], 100 * (0.32 - 0.188))
        far = pf.classify([lot("XYZ", 10, 100, ASOF - dt.timedelta(days=100), 20)], {"VOO": 1.0}, ASOF)[0]
        self.assertEqual(far["action"], "SELL")

    def test_strong_kept_and_topped_up(self):
        old = ASOF - dt.timedelta(days=400)
        p = pf.plan([lot("AAA", 10, 500, old, 50)], {"AAA": 0.5, "BBB": 0.5}, ASOF, cash=1500)
        self.assertEqual(p["lots"][0]["action"], "HOLD")
        self.assertEqual(p["sells"], [])
        b = {x["symbol"]: x["dollars"] for x in p["buys"]}
        self.assertAlmostEqual(b["AAA"], 0.5 * 2000 * 0.995 - 500)
        self.assertAlmostEqual(b["BBB"], 0.5 * 2000 * 0.995)

    def test_strong_trimmed_highest_basis_first(self):
        old = ASOF - dt.timedelta(days=400)
        p = pf.plan([lot("AAA", 10, 100, old, 50), lot("AAA", 10, 450, old, 50)], {"AAA": 0.5, "BBB": 0.5}, ASOF)
        t = [x for x in p["sells"] if x["kind"] == "trim"]
        self.assertAlmostEqual(sum(x["dollars"] for x in t), 1000 - 0.5 * 1000 * 0.995)
        self.assertAlmostEqual(t[0]["dollars"], 500)         # the $450-basis lot goes first (lowest gain), whole
        self.assertAlmostEqual(t[0]["gain"], 50)
        self.assertAlmostEqual(t[1]["gain"], t[1]["dollars"] * 0.8)   # then a sliver of the $100-basis lot

    def test_gspc_mapped_to_fund(self):
        pk = tmp_csv("p.csv", "strategy,symbol,sector,weight,dollars_per_10k,momentum_12_1,last_close".split(","),
                     [["res_etf_w", "^GSPC", "", 0.6, 1, 0, 1], ["res_etf_w", "MPC", "", 0.4, 1, 0, 1], ["other", "ZZZ", "", 1, 1, 0, 1]])
        w = pf.load_picks(pk, "res_etf_w", "VOO")
        self.assertEqual(w, {"VOO": 0.6, "MPC": 0.4})
        c = pf.classify([lot("VOO", 1, 100, ASOF, 100)], w, ASOF)[0]
        self.assertEqual(c["status"], "STRONG")

    def test_load_lots_default_account(self):
        p = tmp_csv("l.csv", ["symbol", "quantity", "cost_basis", "acquired", "price"], [["aaa", 2, 10, "2025-01-02", 7]])
        l = pf.load_lots(p)[0]
        self.assertEqual((l["symbol"], l["account"], l["qty"]), ("AAA", "main", 2.0))

    def test_sell_all_tax_is_sum_of_lot_taxes(self):
        lots = [lot("A", 10, 100, ASOF - dt.timedelta(days=400), 20), lot("B", 5, 100, ASOF - dt.timedelta(days=10), 10),
                lot("C", 1, 50, ASOF - dt.timedelta(days=500), 30)]
        p = pf.plan(lots, {"VOO": 1.0}, ASOF)
        exp = 100 * 0.188 + (-50) * 0.32 + (-20) * 0.188
        self.assertAlmostEqual(p["sell_all"]["tax"], exp)
        self.assertAlmostEqual(p["sell_all"]["tax"], sum(c["tax"] for c in p["lots"]))
        self.assertAlmostEqual(p["sell_all"]["proceeds"], 280)
        self.assertAlmostEqual(p["sell_all"]["st_gain"], -50)
        self.assertAlmostEqual(p["sell_all"]["lt_gain"], 80)

    def test_buys_scaled_when_cash_short(self):
        # WAIT lot keeps $200 invested, so only the sold proceeds are available for $995 of targets
        waitlot = lot("W", 10, 100, ASOF - dt.timedelta(days=336), 20)
        sell = lot("S", 10, 100, ASOF - dt.timedelta(days=100), 80 / 10)
        p = pf.plan([waitlot, sell], {"AAA": 1.0}, ASOF)
        self.assertEqual(sum(x["dollars"] for x in p["buys"]), 80 * 1.0)
        self.assertLess(p["scale"], 1)
        self.assertAlmostEqual(sum(b["dollars"] for b in p["buys"]), sum(x["dollars"] for x in p["sells"]))

    def test_small_orders_skipped_and_report_written(self):
        old = ASOF - dt.timedelta(days=400)
        lp = tmp_csv("l.csv", ["symbol", "quantity", "cost_basis", "acquired", "price"],
                     [["AAA", 10, 500, old.isoformat(), 100], ["ZZZ", 1, 3, old.isoformat(), 2]])
        pk = tmp_csv("p.csv", "strategy,symbol,sector,weight,dollars_per_10k,momentum_12_1,last_close".split(","),
                     [["res_etf_w", "AAA", "", 1.0, 1, 0, 1]])
        out = os.path.join(tempfile.mkdtemp(), "x", "r.md")
        pf.main(["--lots", lp, "--picks", pk, "--asof", ASOF.isoformat(), "--out", out])
        md = open(out).read()
        self.assertIn("SELL EVERYTHING", md)
        self.assertIn("SELL ZZZ", md)
        self.assertNotIn("BUY AAA", md)                      # 1002*0.995 - 1000 < $5 -> skipped


if __name__ == "__main__":
    unittest.main()
