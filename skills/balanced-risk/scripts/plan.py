#!/usr/bin/env python3
"""Mechanical plan builder: scan CSV -> locked trade plan (JSON) using the growth risk profile. Stdlib only.

  python3 plan.py trader/scan_2026-11-05.csv --equity 10000 --test-date 2026-11-06 --regime-mult 1.0

No discretion: names are taken in score order, subject to the same rules as size.py (risk per trade, position cap,
open-risk cap, cash reserve, sleeve allocation), at most 3 new entries, at most 2 per setup. Longs only, single stocks only.
The plan file feeds replay.py (past days) or is your order checklist for a live paper day. NOT an order.
Earnings dates and sectors are NOT known here: check them before any live entry.
"""
import argparse, csv, json, math, os, sys
import size

TARGET_R = 2.0  # satellite first target (full exit in the one-day replay)


def build_plan(rows, equity, test_date, regime_mult=1.0, profile="growth", max_new=3, max_per_setup=2,
               min_atr_pct=1.5, max_trigger_gap_pct=None, state=None, max_gap60_pct=None,
               max_trades_per_day=None, trades_today=0, day_pnl_pct=None, daily_loss_limit_pct=None):
    prof = size.PROFILES[profile]
    notes = []
    loss_lim = prof["daily_loss_limit_pct"] if daily_loss_limit_pct is None else daily_loss_limit_pct
    cap = prof["max_trades_per_day"] if max_trades_per_day is None else max_trades_per_day
    empty = {"test_date": test_date, "equity": equity, "regime_mult": regime_mult, "profile": profile, "trades": [],
             "summary": {"cash_left": equity, "open_risk_pct": 0.0}}
    if day_pnl_pct is not None and loss_lim > 0 and day_pnl_pct <= -loss_lim:
        return dict(empty, notes=["Daily loss limit hit (%.2f%% <= -%.2f%%): no new entries." % (day_pnl_pct, loss_lim)])
    max_new = min(max_new, cap - trades_today)
    if max_new <= 0:
        return dict(empty, notes=["Trades-per-day limit reached (%d, %d already today): no new entries." % (cap, trades_today)])
    if regime_mult <= 0.25:
        notes.append("Regime dial %.2f: new buys paused." % regime_mult)
        return {"test_date": test_date, "equity": equity, "regime_mult": regime_mult, "profile": profile,
                "trades": [], "notes": notes, "summary": {"cash_left": equity, "open_risk_pct": 0.0}}
    if regime_mult < 1.0:
        max_new = min(max_new, 2)
        notes.append("Regime dial %.2f: tiers A/B only, max %d new entries." % (regime_mult, max_new))
    alloc = {"core": 0.40 * equity, "satellite": 0.60 * equity}
    used = {"core": 0.0, "satellite": 0.0}
    cash, open_risk = equity, 0.0
    counts = {"core": 0, "satellite": 0}
    per_setup, trades, taken, passed = {}, [], set(), []
    if state:   # portfolio-aware: existing cash, open risk, sleeve usage, position counts, held symbols
        cash, open_risk = state["cash"], state["open_risk"]
        used, counts, taken = dict(state["used"]), dict(state["counts"]), set(state["held"])
    for r in sorted(rows, key=lambda r: -float(r["score"])):
        if len(trades) >= max_new:
            break
        sym, setup, sleeve, tier = r["symbol"], r["setup"], r["sleeve"], r["tier"]
        if sym.upper().replace(".", "-") in size.BLOCKED_FUNDS:
            continue
        if sym in taken:                      # one position per stock: two setups on one name is one bet
            continue
        if counts[sleeve] >= prof["max_positions"][sleeve]:
            continue
        atr_pct = r.get("atr_pct")
        if atr_pct not in (None, "") and float(atr_pct) < min_atr_pct:
            passed.append("%s (ATR %.2f%% < %.1f%%: price barely moves, maybe pinned)" % (sym, float(atr_pct), min_atr_pct))
            continue
        if max_gap60_pct is not None and r.get("max_gap60_pct") not in (None, "") and float(r["max_gap60_pct"]) >= max_gap60_pct:
            passed.append("%s (overnight gap of %.0f%% in last 60 sessions)" % (sym, float(r["max_gap60_pct"])))
            continue
        if max_trigger_gap_pct is not None and r.get("close") not in (None, ""):
            gap = 100 * (float(r["trigger_above"]) / float(r["close"]) - 1)
            if gap > max_trigger_gap_pct:
                passed.append("%s (trigger %.1f%% above close)" % (sym, gap))
                continue
        if regime_mult < 1.0 and tier == "C":
            continue
        if per_setup.get(setup, 0) >= max_per_setup:
            continue
        entry, stop = float(r["trigger_above"]), float(r["stop_atr"])
        R = entry - stop
        if R <= 0:
            continue
        lim = prof[sleeve]
        risk_pct = lim["risk_pct"] * regime_mult * (0.5 if tier == "C" else 1.0)
        shares = min(math.floor(equity * risk_pct / 100 / R),
                     math.floor(equity * lim["max_pos_pct"] / 100 / entry),
                     math.floor(max(0.0, cash - equity * prof["min_cash_pct"] / 100) / entry),
                     math.floor(max(0.0, alloc[sleeve] - used[sleeve]) / entry),
                     math.floor(max(0.0, equity * prof["max_open_risk_pct"] / 100 - open_risk) / R))
        if shares < 1:
            continue
        t = {"symbol": sym, "setup": setup, "sleeve": sleeve, "tier": tier, "shares": shares,
             "entry": "trigger", "trigger": round(entry, 2), "stop": round(stop, 2),
             "target": round(entry + TARGET_R * R, 2) if sleeve == "satellite" else None,
             "position": round(shares * entry, 2), "risk_at_stop": round(shares * R, 2),
             "score": float(r["score"])}
        trades.append(t)
        per_setup[setup] = per_setup.get(setup, 0) + 1
        taken.add(sym)
        counts[sleeve] += 1
        cash -= shares * entry; used[sleeve] += shares * entry; open_risk += shares * R
    return {"test_date": test_date, "equity": equity, "regime_mult": regime_mult, "profile": profile,
            "trades": trades, "passed_over": passed, "notes": notes + ["Earnings and sector NOT checked."],
            "summary": {"cash_left": round(cash, 2), "open_risk_pct": round(100 * open_risk / equity, 2)}}


def annotate_odds(plan, cache_dir, sims=3000):
    """Add Monte Carlo odds (from balanced-backtest/scripts/odds.py) to each planned trade."""
    here = os.path.dirname(os.path.abspath(__file__))
    sys.path.insert(0, os.path.join(here, "..", "..", "balanced-backtest", "scripts"))
    try:
        import odds
    except ImportError:
        plan["notes"].append("odds module not found")
        return plan
    for t in plan["trades"]:
        path = os.path.join(cache_dir, t["symbol"] + ".json")
        if not os.path.exists(path):
            t["odds"] = None
            continue
        with open(path) as f:
            b = json.load(f)
        R = t["trigger"] - t["stop"]
        t["odds"] = odds.quick(b, t["trigger"], t["stop"], t["target"] or round(t["trigger"] + 3 * R, 2),
                               7 if t["sleeve"] == "satellite" else 20, sims)
    return plan


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("scan_csv")
    ap.add_argument("--equity", type=float, required=True)
    ap.add_argument("--test-date", required=True)
    ap.add_argument("--regime-mult", type=float, default=1.0)
    ap.add_argument("--profile", choices=size.PROFILES, default="growth")
    ap.add_argument("--min-atr-pct", type=float, default=1.5, help="skip stocks whose ATR%% is below this")
    ap.add_argument("--max-trigger-gap-pct", type=float, default=None, help="optional: skip if trigger is more than this %% above the close")
    ap.add_argument("--max-gap60-pct", type=float, default=None, help="optional: skip stocks with an overnight gap of this %% or more in the last 60 sessions")
    ap.add_argument("--daily-loss-limit-pct", type=float, default=None, help="override the default (growth 3%%, balanced 2%%); 0 = off")
    ap.add_argument("--max-trades-per-day", type=int, default=None, help="override the default (growth 3, balanced 2)")
    ap.add_argument("--day-pnl-pct", type=float, default=None, help="today's P&L %% of start-of-day equity (e.g. -2.4); blocks entries at the limit")
    ap.add_argument("--trades-today", type=int, default=0, help="new entries already made today")
    ap.add_argument("--odds", action="store_true", help="add per-trade Monte Carlo odds (needs the price cache)")
    ap.add_argument("--out")
    a = ap.parse_args()
    rows = list(csv.DictReader(open(a.scan_csv)))
    lim = size.resolve_limits(a.profile, a.daily_loss_limit_pct, a.max_trades_per_day,
                              os.path.join(os.path.dirname(a.scan_csv) or ".", "config.json"))
    plan = build_plan(rows, a.equity, a.test_date, a.regime_mult, a.profile,
                      max_trades_per_day=lim["max_trades_per_day"], trades_today=a.trades_today,
                      day_pnl_pct=a.day_pnl_pct, daily_loss_limit_pct=lim["daily_loss_limit_pct"],
                      min_atr_pct=a.min_atr_pct, max_trigger_gap_pct=a.max_trigger_gap_pct, max_gap60_pct=a.max_gap60_pct)
    if a.odds:
        plan = annotate_odds(plan, os.path.join(os.path.dirname(a.scan_csv) or ".", "cache"))
    out = a.out or os.path.join(os.path.dirname(a.scan_csv) or ".", "plan_%s.json" % a.test_date)
    json.dump(plan, open(out, "w"), indent=2)
    print("LOCKED PLAN for %s | equity $%.0f | dial %.2f | %s profile" % (a.test_date, a.equity, a.regime_mult, a.profile))
    for t in plan["trades"]:
        print("%-6s %-18s %-9s T%s  %4d sh  buy>%-8s stop %-8s target %-8s pos $%-8s risk $%s" % (
            t["symbol"], t["setup"], t["sleeve"], t["tier"], t["shares"], t["trigger"], t["stop"],
            t["target"], t["position"], t["risk_at_stop"]))
    print("limits: daily loss %s%% | %d new entries per day (%s / %s)" % (lim["daily_loss_limit_pct"], lim["max_trades_per_day"], *lim["sources"]))
    for t in plan["trades"]:
        o = t.get("odds")
        if o:
            print("  odds %-6s target first %.0f%% | stop first %.0f%% | still open %.0f%% | expected %+.2fR (drift removed)" % (
                t["symbol"], 100 * o["p_target"], 100 * o["p_stop"], 100 * o["p_open"], o["ev_demeaned"]))
    if plan.get("passed_over"):
        print("passed over (before the 3 picks were filled): " + "; ".join(plan["passed_over"][:8]))
    print("cash left $%.2f | open risk %.2f%% | %s" % (plan["summary"]["cash_left"], plan["summary"]["open_risk_pct"], " ".join(plan["notes"])))
    print("wrote", out)


if __name__ == "__main__":
    main()
