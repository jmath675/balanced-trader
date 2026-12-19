import json, os, sys, tempfile, unittest
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import broker as bk, execute as ex

ENV = {"ALPACA_API_KEY_ID": "k", "ALPACA_API_SECRET_KEY": "s"}
PICKS = ("strategy,symbol,sector,weight,dollars_per_10k,momentum_12_1,last_close\n"
         "res_etf_w,^GSPC,,0.5,5000,0,500\nres_etf_w,XLE,,0.5,5000,0,100\nother,ZZZ,,1,1,0,1\n")


class PlanTests(unittest.TestCase):
    def test_sells_first_full_exit_partial(self):
        p = ex.plan_orders({"OLD": 2, "VOO": 10}, {"OLD": 50, "VOO": 500, "XLE": 100}, 0, 10000, {"VOO": 0.5, "XLE": 0.5}, 5, 5000)
        self.assertEqual([(s, f) for s, _, _, f in p["sells"]], [("OLD", True), ("VOO", False)])
        self.assertAlmostEqual(p["sells"][1][1], 10 - 0.5 * 10000 * 0.995 / 500)
        self.assertEqual([s for s, _ in p["buys"]], ["XLE"])

    def test_scaling_when_cash_short(self):
        p = ex.plan_orders({}, {"A": 10, "B": 10}, 100, 1000, {"A": 0.5, "B": 0.5}, 5, 5000)
        self.assertAlmostEqual(sum(d for _, d in p["buys"]), 100)

    def test_min_and_max(self):
        p = ex.plan_orders({"A": 1}, {"A": 100}, 1000, 1000, {"A": 0.1005}, 5, 5000)
        self.assertEqual(p["sells"] + p["buys"], [])
        p = ex.plan_orders({}, {"A": 10}, 5000, 5000, {"A": 1.0}, 5, 1000)
        self.assertTrue(p["review"])


class Fake:
    paper = True
    def __init__(self, open_=True, paper=True):
        self.open_, self.paper, self.placed = open_, paper, []
    def clock_open(self): return self.open_
    def account(self): return {"cash": 1000.0, "equity": 1000.0, "status": "ACTIVE"}
    def positions(self, with_prices=False): return ({}, {}) if with_prices else {}
    def place(self, symbol, side, qty=None, notional=None, client_order_id=None):
        self.placed.append((symbol, side, qty, notional, client_order_id)); return {"id": client_order_id}
    def get_order(self, i): return {"status": "filled"}


class RunTests(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp()
        os.makedirs(os.path.join(self.d, "paper")); os.makedirs(os.path.join(self.d, "live"))
        open(os.path.join(self.d, "paper", "picks_week_2026-12-18.csv"), "w").write(PICKS)
        self.fake = Fake(); self._f = bk.from_env
        bk.from_env = lambda name, env=None: self.fake
    def tearDown(self): bk.from_env = self._f

    def run_(self, *extra):
        return ex.main(["run", "--broker", "alpaca", "--out-dir", self.d] + list(extra), env=ENV, sleep=lambda x: None)

    def test_dry_run_writes_plan(self):
        self.assertEqual(self.run_(), 0)
        self.assertEqual(self.fake.placed, [])
        self.assertTrue(os.path.exists(os.path.join(self.d, "live", "alpaca", "plan_2026-12-18.md")))

    def test_submit_places_and_records(self):
        self.assertEqual(self.run_("--submit"), 0)
        self.assertEqual(sorted(p[0] for p in self.fake.placed), ["VOO", "XLE"])
        self.assertEqual(self.fake.placed[0][4].startswith("bt-2026-12-18-"), True)
        st = json.load(open(os.path.join(self.d, "live", "alpaca", "state.json")))
        self.assertEqual(st["last_signal"], "2026-12-18")
        self.assertTrue(os.path.exists(os.path.join(self.d, "live", "alpaca", "ledger.csv")))
        self.fake.placed.clear()
        self.assertEqual(self.run_("--submit"), 0)           # same signal: nothing more
        self.assertEqual(self.fake.placed, [])

    def test_refusals(self):
        self.fake.paper = False
        self.assertNotEqual(self.run_("--submit"), 0); self.assertEqual(self.fake.placed, [])
        self.fake.paper = True
        open(os.path.join(self.d, "live", "KILL"), "w").write("")
        self.assertNotEqual(self.run_("--submit"), 0); self.assertEqual(self.fake.placed, [])
        os.remove(os.path.join(self.d, "live", "KILL"))
        self.fake.open_ = False
        self.run_("--submit"); self.assertEqual(self.fake.placed, [])

    def test_max_order_aborts(self):
        self.assertEqual(self.run_("--submit", "--max-order", "100"), 1)
        self.assertEqual(self.fake.placed, [])

    def test_missing_secrets_skip(self):
        bk.from_env = self._f
        for argv in (["check", "--broker", "alpaca"], ["check", "--broker", "public"], ["run", "--broker", "alpaca", "--submit", "--out-dir", self.d]):
            self.assertEqual(ex.main(argv, env={}), 0)


class PublicFake(Fake):
    def positions(self, with_prices=False): return ({"OLD": 2.0}, {"OLD": 50.0}) if with_prices else {"OLD": 2.0}


class PublicRunTests(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp()
        os.makedirs(os.path.join(self.d, "paper")); os.makedirs(os.path.join(self.d, "live"))
        open(os.path.join(self.d, "paper", "picks_week_2026-12-18.csv"), "w").write(PICKS)
        self.fake = PublicFake(); self._f = bk.from_env; self._h = bk.http
        bk.from_env = lambda name, env=None: self.fake

    def tearDown(self): bk.from_env = self._f; bk.http = self._h

    def test_dry_run_plan_and_ledger_dedupe(self):
        argv = ["run", "--broker", "public", "--out-dir", self.d]
        self.assertEqual(ex.main(argv, env={}), 0)
        self.assertEqual(ex.main(argv, env={}), 0)
        pd = os.path.join(self.d, "live", "public")
        self.assertIn("OLD", open(os.path.join(pd, "plan_2026-12-18.md")).read())
        rows = open(os.path.join(pd, "ledger.csv")).read().strip().splitlines()
        self.assertEqual(rows[0], "date,equity,cash,n_planned_orders,signal"); self.assertEqual(len(rows), 2)
        self.assertFalse(os.path.exists(os.path.join(self.d, "live", "alpaca")))
        self.assertEqual(self.fake.placed, [])

    def test_submit_refused_without_network(self):
        def boom(*a, **k): raise AssertionError("network call")
        bk.http = boom
        bk.from_env = lambda *a, **k: boom()
        self.assertEqual(ex.main(["run", "--broker", "public", "--submit", "--out-dir", self.d], env={}), 2)

    def test_check_masks_ids(self):
        import io, contextlib
        class B:
            def accounts(s): return [{"accountId": "ABCDEFGH1234", "accountType": "BROKERAGE"}]
            def resolve_account(s): return "ABCDEFGH1234"
            def portfolio(s, aid=None): return {"cash": 1.0, "equity": 2.0, "positions": {"VOO": 1.0}, "prices": {}}
        bk.from_env = lambda *a, **k: B()
        out = io.StringIO()
        with contextlib.redirect_stdout(out): self.assertEqual(ex.main(["check", "--broker", "public"], env={}), 0)
        self.assertIn("1234 (BROKERAGE)", out.getvalue()); self.assertNotIn("ABCDEFGH", out.getvalue())


if __name__ == "__main__":
    unittest.main()
