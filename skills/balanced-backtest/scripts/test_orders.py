import json, os, tempfile, unittest
import orders
from test_momentum import write_cache


def setup(stale=None):
    root = tempfile.mkdtemp()
    write_cache(root)
    cache = os.path.join(root, "cache")
    voo = json.load(open(os.path.join(cache, "%5EGSPC.json")))
    json.dump(voo, open(os.path.join(cache, "VOO.json"), "w"))
    if stale:                                           # drop the last 10 bars of one symbol: its price is stale at t
        b = json.load(open(os.path.join(cache, stale + ".json")))
        json.dump({k: v[:-10] for k, v in b.items()}, open(os.path.join(cache, stale + ".json"), "w"))
    t = voo["d"][-1]
    os.makedirs(os.path.join(root, "paper"))
    json.dump({"pending": {"signal_date": t, "targets": {"res_spx_h": {"T00": 0.3, "T01": 0.3, "^GSPC": 0.4}}}},
              open(os.path.join(root, "paper", "state.json"), "w"))
    return root, t


class Orders(unittest.TestCase):
    def test_plan_writes_orders_when_prices_are_current(self):
        root, t = setup()
        self.assertIsNone(orders.main(["plan", "--out-dir", root]))
        live = json.load(open(os.path.join(root, "live", "state.json")))
        self.assertEqual(live["last_signal"], t)
        self.assertEqual(sorted(live["sh"]), ["T00", "T01", "VOO"])
        self.assertTrue(open(os.path.join(root, "live", "ISSUE.md")).readline().startswith("Orders for"))

    def test_stale_price_gives_review_and_leaves_the_book_alone(self):
        root, t = setup(stale="T01")
        orders.main(["plan", "--out-dir", root])
        self.assertFalse(os.path.exists(os.path.join(root, "live", "state.json")))
        issue = open(os.path.join(root, "live", "ISSUE.md")).read()
        self.assertTrue(issue.startswith("REVIEW:"))
        self.assertIn("T01: last close", issue)
        self.assertFalse([f for f in os.listdir(os.path.join(root, "live")) if f.startswith("orders_")])

    def test_price_never_uses_a_close_after_t(self):
        root, t = setup()
        data = {"X": {"d": ["2026-01-05", "2026-01-06"], "c": [10.0, 99.0]}}
        probs = []
        self.assertIsNone(orders.price(data, os.path.join(root, "cache"), "X", "2026-01-02", probs))   # old code returned 99.0
        self.assertIn("no price on or before", probs[0])
        self.assertEqual(orders.price(data, "", "X", "2026-01-06"), 99.0)


if __name__ == "__main__":
    unittest.main()
