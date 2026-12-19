import os, sys, unittest
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import broker as bk


class Rec:
    def __init__(self, replies): self.calls = []; self.replies = list(replies)
    def __call__(self, method, url, headers=None, body=None):
        self.calls.append((method, url, headers, body)); return self.replies.pop(0)


class Base(unittest.TestCase):
    def setUp(self): self._h = bk.http
    def tearDown(self): bk.http = self._h


class AlpacaTests(Base):
    def test_paper_default_and_live_url(self):
        self.assertEqual(bk.AlpacaBroker("k", "s").base, "https://paper-api.alpaca.markets")
        self.assertEqual(bk.AlpacaBroker("k", "s", paper=False).base, "https://api.alpaca.markets")

    def test_account_headers_path(self):
        bk.http = Rec([{"cash": "10.5", "equity": "100", "status": "ACTIVE"}])
        self.assertEqual(bk.AlpacaBroker("k", "s").account(), {"cash": 10.5, "equity": 100.0, "status": "ACTIVE"})
        m, u, h, _ = bk.http.calls[0]
        self.assertEqual((m, u), ("GET", "https://paper-api.alpaca.markets/v2/account"))
        self.assertEqual(h, {"APCA-API-KEY-ID": "k", "APCA-API-SECRET-KEY": "s"})

    def test_positions_with_prices(self):
        rows = [{"symbol": "VOO", "qty": "1.5", "current_price": "500"}]
        bk.http = Rec([rows, rows])
        b = bk.AlpacaBroker("k", "s")
        self.assertEqual(b.positions(), {"VOO": 1.5})
        self.assertEqual(b.positions(with_prices=True), ({"VOO": 1.5}, {"VOO": 500.0}))

    def test_place_notional_and_qty(self):
        bk.http = Rec([{"id": "1"}, {"id": "2"}])
        b = bk.AlpacaBroker("k", "s")
        b.place("VOO", "buy", notional=123.456, client_order_id="c1")
        b.place("VOO", "sell", qty=2.5, client_order_id="c2")
        _, u, _, body = bk.http.calls[0]
        self.assertTrue(u.endswith("/v2/orders"))
        self.assertEqual(body, {"symbol": "VOO", "side": "buy", "type": "market", "time_in_force": "day", "notional": "123.46", "client_order_id": "c1"})
        self.assertEqual(bk.http.calls[1][3]["qty"], "2.5"); self.assertNotIn("notional", bk.http.calls[1][3])
        with self.assertRaises(ValueError): b.place("VOO", "buy")

    def test_clock_and_order(self):
        bk.http = Rec([{"is_open": True}, {"id": "x", "status": "filled"}])
        b = bk.AlpacaBroker("k", "s")
        self.assertTrue(b.clock_open()); self.assertEqual(b.get_order("x")["status"], "filled")
        self.assertTrue(bk.http.calls[1][1].endswith("/v2/orders/x"))


class PublicTests(Base):
    def test_token_then_bearer(self):
        bk.http = Rec([{"accessToken": "tok"}, {"accounts": [{"accountId": "A1"}]}])
        self.assertEqual(bk.PublicBroker("sec").accounts(), [{"accountId": "A1"}])
        m, u, h, body = bk.http.calls[0]
        self.assertEqual(u, "https://api.public.com/userapiauthservice/personal/access-tokens")
        self.assertEqual(body, {"secret": "sec", "validityInMinutes": 60})
        self.assertEqual(bk.http.calls[1][2], {"Authorization": "Bearer tok"})

    def test_portfolio(self):
        bk.http = Rec([{"accessToken": "t"}, {"cash": "5", "equity": [{"type": "STOCK", "value": "95"}, {"type": "CASH", "value": "5"}],
                       "positions": [{"instrument": {"symbol": "VOO"}, "quantity": "2"}]}])
        p = bk.PublicBroker("s", "A1").portfolio()
        self.assertEqual(p, {"cash": 5.0, "equity": 100.0, "positions": {"VOO": 2.0}, "prices": {}})
        self.assertTrue(bk.http.calls[1][1].endswith("/userapigateway/trading/A1/portfolio/v2"))

    def test_account_selection(self):
        one = {"accounts": [{"accountId": "A1", "accountType": "BROKERAGE"}]}
        two = {"accounts": [{"accountId": "A1", "accountType": "BROKERAGE"}, {"accountId": "B2", "accountType": "ROTH_IRA"}]}
        bk.http = Rec([{"accessToken": "t"}, one])
        self.assertEqual(bk.PublicBroker("s").resolve_account(), "A1")
        bk.http = Rec([{"accessToken": "t"}, two])
        with self.assertRaises(bk.BrokerError) as c: bk.PublicBroker("s").resolve_account()
        self.assertIn("B2 (ROTH_IRA)", str(c.exception)); self.assertIn("PUBLIC_ACCOUNT_ID", str(c.exception))
        bk.http = Rec([])                       # env account: no network needed
        self.assertEqual(bk.PublicBroker("s", "B2").resolve_account(), "B2")

    def test_price_fallback(self):
        pos = [{"instrument": {"symbol": "A"}, "quantity": "2", "lastPrice": {"lastPrice": "10"}, "currentValue": "99"},
               {"instrument": {"symbol": "B"}, "quantity": "4", "currentValue": "100"},
               {"instrument": {"symbol": "C"}, "quantity": "1"}]
        bk.http = Rec([{"accessToken": "t"}, {"cash": "1", "totalAccountValue": "50", "positions": pos}])
        b = bk.PublicBroker("s", "A1")
        q, px = b.positions(with_prices=True)
        self.assertEqual(q, {"A": 2.0, "B": 4.0, "C": 1.0}); self.assertEqual(px, {"A": 10.0, "B": 25.0})

    def test_place_raises(self):
        with self.assertRaises(NotImplementedError): bk.PublicBroker("s").place("VOO", "buy", notional=5)


class EnvAndHttpTests(Base):
    def test_from_env(self):
        with self.assertRaises(bk.BrokerError): bk.from_env("alpaca", {})
        with self.assertRaises(bk.BrokerError): bk.from_env("public", {})
        e = {"ALPACA_API_KEY_ID": "k", "ALPACA_API_SECRET_KEY": "s"}
        self.assertTrue(bk.from_env("alpaca", e).paper)
        self.assertTrue(bk.from_env("alpaca", dict(e, ALPACA_LIVE="yes")).paper)
        self.assertFalse(bk.from_env("alpaca", dict(e, ALPACA_LIVE="I-UNDERSTAND")).paper)
        self.assertEqual(bk.from_env("public", {"PUBLIC_API_SECRET": "x", "PUBLIC_ACCOUNT_ID": "A"}).account_id, "A")

    def test_retry(self):
        import urllib.error, urllib.request, io
        n = {"c": 0}
        class R:
            def __enter__(s): return s
            def __exit__(s, *a): pass
            def read(s): return b'{"ok": 1}'
        def fake(req, timeout=None):
            n["c"] += 1; self.assertEqual(timeout, 20)
            if n["c"] < 3: raise urllib.error.HTTPError(req.full_url, 503, "x", {}, io.BytesIO(b""))
            return R()
        o, s = urllib.request.urlopen, bk.SLEEP
        urllib.request.urlopen, bk.SLEEP = fake, lambda x: None
        try: self.assertEqual(bk.http("GET", "http://x"), {"ok": 1})
        finally: urllib.request.urlopen, bk.SLEEP = o, s
        self.assertEqual(n["c"], 3)


if __name__ == "__main__":
    unittest.main()
