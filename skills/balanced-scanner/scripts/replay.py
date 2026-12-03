#!/usr/bin/env python3
"""One-day replay scorer. Reads a locked plan (JSON), fetches that day's real daily bar for each ticker,
and applies fill rules mechanically. Python 3.8+, stdlib only. Long trades only.

  python3 replay.py trader/plan_2026-11-05.json

Plan file:
{"test_date": "2026-11-05", "equity": 10000,
 "trades": [{"symbol": "ABC", "shares": 8, "entry": "open",                 # fill at the open
             "stop": 94.0, "target": 112.0},
            {"symbol": "XYZ", "shares": 5, "entry": "trigger", "trigger": 51.2,  # fill only if price trades above trigger
             "stop": 48.9, "target": null}]}

Rules (conservative, daily-bar only): entry "open" fills at the open; "trigger" fills at max(open, trigger) only if the
day's high reaches it. A gap below the stop exits at the open. If one bar touches both stop and target, the STOP is
assumed to hit first. Otherwise exit at the close (one-day test). Optional --slippage-pct applies to every fill.
Intraday order of events is not known from daily bars, so treat results as approximate.
"""
import argparse, json, os, sys
import scan


def simulate(t, bar, slip=0.0):
    o, h, l, c = bar["o"], bar["h"], bar["l"], bar["c"]
    res = {"symbol": t["symbol"], "shares": t["shares"], "bar": {"o": o, "h": h, "l": l, "c": c}}
    if t.get("entry", "open") == "trigger":
        trig = t["trigger"]
        if h < trig:
            res.update(status="NO FILL (trigger not reached)", pnl=0.0, entry=None, exit=None)
            return res
        entry = max(o, trig)
    else:
        entry = o
    entry *= (1 + slip)
    stop, target = t.get("stop"), t.get("target")
    if stop is not None and entry <= stop:
        res.update(status="NO FILL (gapped through stop before entry)", pnl=0.0, entry=None, exit=None)
        return res
    exit_px, why = c, "closed at the close"
    if stop is not None and o <= stop and t.get("entry", "open") == "open":
        exit_px, why = o, "stopped (gap at open)"
    elif stop is not None and l <= stop:
        exit_px, why = stop, "stopped"
        if target is not None and h >= target:
            why = "stopped (target also touched; stop assumed first)"
    elif target is not None and h >= target:
        exit_px, why = target, "target hit"
    exit_px *= (1 - slip) if why != "closed at the close" else 1.0
    pnl = (exit_px - entry) * t["shares"]
    res.update(status=why, entry=round(entry, 4), exit=round(exit_px, 4), pnl=round(pnl, 2),
               ret_pct=round(100 * (exit_px / entry - 1), 2))
    return res


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("plan")
    ap.add_argument("--out-dir", default="trader")
    ap.add_argument("--slippage-pct", type=float, default=0.0)
    a = ap.parse_args()
    plan = json.load(open(a.plan))
    day, equity = plan["test_date"], float(plan["equity"])
    cache = os.path.join(a.out_dir, "cache")
    results, total = [], 0.0
    for t in plan["trades"]:
        try:
            bars = scan.fetch_bars(t["symbol"], cache, cache_hours=0.01, refresh=True)
            if day not in bars["d"]:
                results.append({"symbol": t["symbol"], "status": "NO BAR for " + day, "pnl": 0.0}); continue
            i = bars["d"].index(day)
            bar = {k: bars[k][i] for k in ("o", "h", "l", "c")}
            r = simulate(t, bar, a.slippage_pct / 100)
        except Exception as e:
            r = {"symbol": t["symbol"], "status": "ERROR %s" % e, "pnl": 0.0}
        results.append(r); total += r["pnl"]
    print("Replay %s | start equity $%.2f" % (day, equity))
    for r in results:
        print("%-6s %-48s entry %-9s exit %-9s P&L %+9.2f" % (
            r["symbol"], r["status"], r.get("entry"), r.get("exit"), r["pnl"]))
    print("TOTAL P&L %+.2f -> end equity $%.2f (%+.2f%%)" % (total, equity + total, 100 * total / equity))


if __name__ == "__main__":
    main()
