import unittest, plan

def row(sym, setup, sleeve, tier, score, trig, stop):
    return {"symbol": sym, "setup": setup, "sleeve": sleeve, "tier": tier, "score": score,
            "trigger_above": trig, "stop_atr": stop}

ROWS = [row("AAA", "momentum_breakout", "satellite", "B", 95, 100, 94),
        row("QQQ", "momentum_leader", "core", "A", 99, 500, 480),           # fund: must be skipped
        row("BBB", "momentum_breakout", "satellite", "B", 90, 50, 47),
        row("CCC", "momentum_breakout", "satellite", "B", 88, 20, 19),     # 3rd breakout: per-setup cap
        row("DDD", "momentum_leader", "core", "A", 85, 200, 180),
        row("EEE", "oversold_bounce", "satellite", "C", 80, 30, 28)]

class Plan(unittest.TestCase):
    def test_basic_rules(self):
        p = plan.build_plan(ROWS, 10000, "2026-11-06")
        syms = [t["symbol"] for t in p["trades"]]
        self.assertNotIn("QQQ", syms)
        self.assertEqual(syms, ["AAA", "BBB", "DDD"])           # max 3 new, CCC skipped by per-setup cap
        a = p["trades"][0]
        self.assertEqual((a["shares"], a["position"], a["risk_at_stop"]), (8, 800.0, 48.0))   # 8% cap binds
        self.assertEqual(a["target"], 112.0)                    # entry + 2R
        self.assertIsNone(p["trades"][2]["target"])             # core has no fixed target
        self.assertLessEqual(p["summary"]["open_risk_pct"], 6.0)
        self.assertGreaterEqual(p["summary"]["cash_left"], 500)  # 5% reserve

    def test_dial_025_pauses_buys(self):
        self.assertEqual(plan.build_plan(ROWS, 10000, "d", regime_mult=0.25)["trades"], [])

    def test_dial_05_halves_risk_and_skips_tier_c(self):
        p = plan.build_plan(ROWS, 10000, "d", regime_mult=0.5)
        self.assertLessEqual(len(p["trades"]), 2)
        self.assertNotIn("EEE", [t["symbol"] for t in p["trades"]])

class Rules(unittest.TestCase):
    def test_one_position_per_symbol(self):
        rows = [row("AAA", "momentum_leader", "core", "A", 99, 100, 90),
                row("AAA", "momentum_breakout", "satellite", "B", 98, 100, 94),
                row("BBB", "momentum_breakout", "satellite", "B", 90, 50, 47)]
        self.assertEqual([t["symbol"] for t in plan.build_plan(rows, 10000, "d")["trades"]], ["AAA", "BBB"])

    def test_min_atr_filters_pinned_stocks(self):
        a = row("PIN", "momentum_leader", "core", "A", 99, 72.8, 72.32); a["atr_pct"] = "0.19"
        b = row("OK", "momentum_leader", "core", "A", 90, 50, 45); b["atr_pct"] = "4.0"
        p = plan.build_plan([a, b], 10000, "d")
        self.assertEqual([t["symbol"] for t in p["trades"]], ["OK"])
        self.assertTrue(p["passed_over"])

    def test_trigger_gap_cap_is_optional(self):
        a = row("GAP", "momentum_leader", "core", "A", 99, 106, 95); a["close"] = "100"; a["atr_pct"] = "3"
        self.assertEqual(len(plan.build_plan([a], 10000, "d")["trades"]), 1)
        self.assertEqual(len(plan.build_plan([a], 10000, "d", max_trigger_gap_pct=3.0)["trades"]), 0)

    def test_overnight_gap_filter(self):
        a = row("GAPPY", "momentum_leader", "core", "A", 99, 50, 45); a["max_gap60_pct"] = "14.0"; a["atr_pct"] = "4"
        b = row("CALM", "momentum_leader", "core", "A", 90, 50, 45); b["max_gap60_pct"] = "3.0"; b["atr_pct"] = "4"
        self.assertEqual([t["symbol"] for t in plan.build_plan([a, b], 10000, "d")["trades"]], ["GAPPY", "CALM"])
        p = plan.build_plan([a, b], 10000, "d", max_gap60_pct=10.0)
        self.assertEqual([t["symbol"] for t in p["trades"]], ["CALM"])
        self.assertIn("GAPPY", p["passed_over"][0])

class DailyLimits(unittest.TestCase):
    def test_defaults_and_override_precedence(self):
        d = plan.size.resolve_limits("growth", env={})
        self.assertEqual((d["daily_loss_limit_pct"], d["max_trades_per_day"]), (3.0, 3))
        self.assertEqual(plan.size.resolve_limits("balanced", env={})["daily_loss_limit_pct"], 2.0)
        import json, os, tempfile
        cfg = os.path.join(tempfile.mkdtemp(), "config.json")
        with open(cfg, "w") as f:
            json.dump({"daily_loss_limit_pct": 1.5, "max_trades_per_day": 2}, f)
        c = plan.size.resolve_limits("growth", config_path=cfg, env={})
        self.assertEqual((c["daily_loss_limit_pct"], c["max_trades_per_day"]), (1.5, 2))
        e = plan.size.resolve_limits("growth", config_path=cfg, env={"TRADER_DAILY_LOSS_LIMIT_PCT": "4", "TRADER_MAX_TRADES_PER_DAY": "5"})
        self.assertEqual((e["daily_loss_limit_pct"], e["max_trades_per_day"]), (4.0, 5))
        k = plan.size.resolve_limits("growth", 0, 1, cfg, env={"TRADER_DAILY_LOSS_LIMIT_PCT": "4"})
        self.assertEqual((k["daily_loss_limit_pct"], k["max_trades_per_day"], k["sources"][0]), (0.0, 1, "command line"))

    def test_loss_limit_blocks_new_entries(self):
        self.assertEqual(plan.build_plan(ROWS, 10000, "d", day_pnl_pct=-3.0)["trades"], [])
        self.assertTrue(plan.build_plan(ROWS, 10000, "d", day_pnl_pct=-2.9)["trades"])
        self.assertTrue(plan.build_plan(ROWS, 10000, "d", day_pnl_pct=-9.0, daily_loss_limit_pct=0)["trades"])
        self.assertEqual(plan.build_plan(ROWS, 10000, "d", day_pnl_pct=-1.1, daily_loss_limit_pct=1.0)["trades"], [])

    def test_trades_per_day_counts_what_is_already_done(self):
        self.assertEqual(len(plan.build_plan(ROWS, 10000, "d")["trades"]), 3)
        self.assertEqual(len(plan.build_plan(ROWS, 10000, "d", trades_today=1)["trades"]), 2)
        self.assertEqual(plan.build_plan(ROWS, 10000, "d", trades_today=3)["trades"], [])
        self.assertEqual(len(plan.build_plan(ROWS, 10000, "d", max_trades_per_day=1)["trades"]), 1)
        self.assertEqual(len(plan.build_plan(ROWS, 10000, "d", max_trades_per_day=5)["trades"]), 3)

    def test_size_script_checks(self):
        import subprocess, sys, os, json
        here = os.path.dirname(os.path.abspath(__file__))
        base = [sys.executable, os.path.join(here, "size.py"), "--ticker", "NVDA", "--equity", "10000", "--entry", "100", "--stop", "94", "--sleeve", "satellite"]
        out = json.loads(subprocess.run(base + ["--day-pnl-pct", "-3.5", "--trades-today", "1"], capture_output=True, text=True).stdout)
        self.assertEqual((out["checks"]["daily_loss_limit"], out["checks"]["trades_per_day"]), ("BLOCK", "PASS"))
        out = json.loads(subprocess.run(base + ["--trades-today", "3", "--max-trades-per-day", "4", "--day-pnl-pct", "-1"], capture_output=True, text=True).stdout)
        self.assertEqual((out["checks"]["trades_per_day"], out["checks"]["daily_loss_limit"]), ("PASS", "PASS"))


if __name__ == "__main__":
    unittest.main()
