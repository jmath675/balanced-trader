import unittest, replay

B = lambda o, h, l, c: {"o": o, "h": h, "l": l, "c": c}

class Replay(unittest.TestCase):
    def test_close_exit(self):
        r = replay.simulate({"symbol": "A", "shares": 10, "entry": "open", "stop": 90, "target": 120}, B(100, 105, 95, 103))
        self.assertEqual((r["entry"], r["exit"], r["pnl"]), (100, 103, 30.0))

    def test_stop_hit(self):
        r = replay.simulate({"symbol": "A", "shares": 10, "entry": "open", "stop": 94, "target": None}, B(100, 101, 90, 92))
        self.assertEqual((r["exit"], r["pnl"]), (94, -60.0))

    def test_gap_through_stop_exits_at_open(self):
        r = replay.simulate({"symbol": "A", "shares": 10, "entry": "open", "stop": 98}, B(95, 96, 90, 91))
        # open already below stop: entry at open is below stop -> never entered
        self.assertTrue(r["status"].startswith("NO FILL"))
        self.assertEqual(r["pnl"], 0.0)

    def test_target_hit(self):
        r = replay.simulate({"symbol": "A", "shares": 5, "entry": "open", "stop": 90, "target": 110}, B(100, 112, 99, 108))
        self.assertEqual((r["exit"], r["pnl"]), (110, 50.0))

    def test_stop_first_when_both_touched(self):
        r = replay.simulate({"symbol": "A", "shares": 5, "entry": "open", "stop": 95, "target": 110}, B(100, 112, 94, 108))
        self.assertEqual(r["exit"], 95)
        self.assertIn("stop assumed first", r["status"])

    def test_trigger_not_reached(self):
        r = replay.simulate({"symbol": "A", "shares": 5, "entry": "trigger", "trigger": 105, "stop": 95}, B(100, 104, 98, 101))
        self.assertEqual(r["pnl"], 0.0)

    def test_trigger_fills_at_trigger_or_gap_open(self):
        r = replay.simulate({"symbol": "A", "shares": 5, "entry": "trigger", "trigger": 105, "stop": 95}, B(100, 108, 100, 107))
        self.assertEqual(r["entry"], 105)
        r2 = replay.simulate({"symbol": "A", "shares": 5, "entry": "trigger", "trigger": 105, "stop": 95}, B(107, 109, 106, 108))
        self.assertEqual(r2["entry"], 107)

if __name__ == "__main__":
    unittest.main()
