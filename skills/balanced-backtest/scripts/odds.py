#!/usr/bin/env python3
"""Per-trade odds for a daily-bar swing trade (the "Time Machine" idea). Python 3.8+, standard library only.

  py odds.py NVDA --setup momentum_leader                      # uses the stock's latest signal levels
  py odds.py NVDA --setup momentum_breakout --entry 120 --stop 112 --target 136 --days 7

Method, adapted for DAILY bars from the day-trader-skill README (Jake Schincariol, MIT licence), which does it on 5-minute bars:
 1. Simulation: 10,000 paths drawn from the stock's own last 250 daily candles (each candle is expressed against the previous
    close), run through our stop / target / time-stop rules. Shown twice: with the stock's own past drift removed (the
    sober view) and with it left in (flattering for stocks that just rose).
 2. History: every past day this rule fired on THIS stock (relative-strength thresholds ignored, one trade per holding
    period), replayed on the real bars that followed.
 3. Base rate: how the same setup did across all stocks in your backtest trades, if trader/backtest/growth_trades.csv exists.
It is a reality check, not a prediction: the next days can do things the last 250 never did (earnings, halts, news).
Writes trader/odds/. Not financial advice.
"""
import argparse, csv, json, os, random, sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import backtest as bt

scan = bt.scan
SLEEVE = {"trend_pullback": "core", "momentum_leader": "core", "momentum_breakout": "satellite", "oversold_bounce": "satellite"}
TARGET_R = {"satellite": 2.0, "core": 3.0}
DAYS = {"satellite": 7, "core": 20}


def candles(b, end, n):
    """Last n daily candles as (open, high, low, close) relative to the previous close."""
    out = []
    for i in range(max(1, end - n), end):
        pc = b["c"][i - 1]
        out.append((b["o"][i] / pc - 1, b["h"][i] / pc - 1, b["l"][i] / pc - 1, b["c"][i] / pc - 1))
    return out


def demean(cs):
    m = sum(c[3] for c in cs) / len(cs)
    return [(o - m, h - m, l - m, c - m) for o, h, l, c in cs]


def _stats(rs, kinds):
    n = len(rs)
    srt = sorted(rs)
    return {"p_target": kinds.count("target") / n, "p_stop": (kinds.count("stop") + kinds.count("gap")) / n,
            "p_gap": kinds.count("gap") / n, "p_open": kinds.count("open") / n, "ev": sum(rs) / n,
            "median": srt[n // 2], "p5": srt[int(0.05 * n)], "p95": srt[min(n - 1, int(0.95 * n))],
            "p_pos": sum(1 for r in rs if r > 0) / n, "n": n}


def simulate(cs, entry, stop, target, days, sims, seed):
    rng, R, rs, kinds = random.Random(seed), entry - stop, [], []
    for _ in range(sims):
        pc, out = entry, None
        for _d in range(days):
            ro, rh, rl, rc = cs[rng.randrange(len(cs))]
            o, h, l = pc * (1 + ro), pc * (1 + rh), pc * (1 + rl)
            if o <= stop:
                out = (o, "gap"); break
            if l <= stop:
                out = (stop, "stop"); break
            if target is not None and h >= target:
                out = (target, "target"); break
            pc = pc * (1 + rc)
        if out is None:
            out = (pc, "open")
        rs.append((out[0] - entry) / R)
        kinds.append(out[1])
    return _stats(rs, kinds)


def quick(bars, entry, stop, target, days, sims=3000, seed=19, n_hist=250):
    """Compact odds for the plan builder: simulation with and without the stock's own drift."""
    cs = candles(bars, len(bars["c"]), n_hist)
    if len(cs) < 60:
        return None
    a = simulate(demean(cs), entry, stop, target, days, sims, seed)
    r = simulate(cs, entry, stop, target, days, sims, seed)
    return {"p_target": a["p_target"], "p_stop": a["p_stop"], "p_open": a["p_open"], "ev_demeaned": a["ev"], "ev_with_drift": r["ev"]}


def replay_history(b, setup, days, tmult=None):
    """Past firings of `setup` on this stock, replayed on the real bars that followed (RS thresholds ignored)."""
    sleeve = SLEEVE[setup]
    tm = tmult or TARGET_R[sleeve]
    res, i, n = [], 253, len(b["c"])
    while i < n - 2:
        f = scan.features(bt.window(b, i + 1))
        if f is None:
            i += 1
            continue
        f["rs_pct"] = 100.0
        hit = [s for s in scan.setups_for(f, scan.DEFAULT_CFG) if s[0] == setup]
        if not hit:
            i += 1
            continue
        row = scan.make_row("X", f, *hit[0])
        trig, stop = row["trigger_above"], row["stop_atr"]
        if b["h"][i + 1] < trig or stop >= trig:
            i += 1
            continue
        entry = max(b["o"][i + 1], trig)
        if entry <= stop or i + days >= n:
            i += 1
            continue
        R, target, out = entry - stop, entry + tm * (entry - stop), None
        for j in range(i + 1, i + 1 + days):
            if j > i + 1 and b["o"][j] <= stop:
                out = (b["o"][j], "gap"); break
            if b["l"][j] <= stop:
                out = (stop, "stop"); break
            if b["h"][j] >= target:
                out = (target, "target"); break
        if out is None:
            out = (b["c"][i + days], "open")
        res.append(((out[0] - entry) / R, out[1], b["d"][i]))
        i += days
    return res


def verdict(sim):
    edge = sim["p_target"] - sim["p_stop"]
    if sim["ev"] > 0.10 and edge > 0.05:
        return "tilted your way (small and fragile: treat as a reality check)"
    if sim["ev"] < -0.10 or edge < -0.05:
        return "tilted against you"
    return "close to a coin flip"


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("symbol")
    ap.add_argument("--setup", required=True, choices=list(SLEEVE))
    ap.add_argument("--entry", type=float)
    ap.add_argument("--stop", type=float)
    ap.add_argument("--target", type=float)
    ap.add_argument("--days", type=int, help="holding window in sessions (default: satellite 7, core 20)")
    ap.add_argument("--sims", type=int, default=10000)
    ap.add_argument("--seed", type=int, default=19)
    ap.add_argument("--history", type=int, default=250, help="daily candles to draw from")
    ap.add_argument("--asof", help="use only bars up to this date (YYYY-MM-DD)")
    ap.add_argument("--out-dir", default="trader")
    a = ap.parse_args(argv)
    sym = a.symbol.upper()
    path = os.path.join(a.out_dir, "cache", sym + ".json")
    if not os.path.exists(path):
        raise SystemExit("No price data for %s in %s (run scan.py first)." % (sym, path))
    with open(path) as f:
        b = scan.truncate(json.load(f), a.asof)
    sleeve, days = SLEEVE[a.setup], a.days or DAYS[SLEEVE[a.setup]]
    note = ""
    if a.entry is None or a.stop is None:
        f = scan.features(bt.window(b, len(b["c"])))
        if f is None:
            raise SystemExit("Not enough history for %s." % sym)
        f["rs_pct"] = 100.0
        fires = any(s[0] == a.setup for s in scan.setups_for(f, scan.DEFAULT_CFG))
        row = scan.make_row(sym, f, a.setup, sleeve, "A")
        a.entry, a.stop = a.entry or row["trigger_above"], a.stop or row["stop_atr"]
        note = "" if fires else " (setup is NOT firing on the latest bar; levels shown anyway)"
    R = a.entry - a.stop
    if R <= 0:
        raise SystemExit("Stop must be below entry.")
    target = a.target or round(a.entry + TARGET_R[sleeve] * R, 2)
    cs = candles(b, len(b["c"]), a.history)
    sim_d = simulate(demean(cs), a.entry, a.stop, target, days, a.sims, a.seed)
    sim_r = simulate(cs, a.entry, a.stop, target, days, a.sims, a.seed)
    hist = replay_history(b, a.setup, days)
    lines = ["ODDS %s | %s (%s) | entry %.2f stop %.2f target %.2f | 1R = %.2f (%.1f%%) | %d-session window | seed %d%s" % (
        sym, a.setup, sleeve, a.entry, a.stop, target, R, 100 * R / a.entry, days, a.seed, note),
        "", "SIMULATION: %d paths from this stock's last %d daily candles" % (a.sims, len(cs)),
        "                    target first  stop first (of which gap)  still open  expected R  median R  P(R>0)  5%..95% R"]
    for nm, s in (("drift removed", sim_d), ("own past drift", sim_r)):
        lines.append("  %-16s %8.0f%% %12.0f%% (%3.0f%%) %13.0f%% %+11.2f %+9.2f %6.0f%%  %+.1f..%+.1f" % (
            nm, 100 * s["p_target"], 100 * s["p_stop"], 100 * s["p_gap"], 100 * s["p_open"], s["ev"], s["median"], 100 * s["p_pos"], s["p5"], s["p95"]))
    if hist:
        k = [h[1] for h in hist]
        lines.append("\nHISTORY ON THIS STOCK (same rule, RS ignored, one trade per window): %d trades | target %d, stop %d (gap %d), still open %d | average %+.2fR%s" % (
            len(hist), k.count("target"), k.count("stop") + k.count("gap"), k.count("gap"), k.count("open"),
            sum(h[0] for h in hist) / len(hist), "  <- fewer than 10 trades: too few to trust" if len(hist) < 10 else ""))
    else:
        lines.append("\nHISTORY ON THIS STOCK: the rule never fired and filled in the cached history")
    tp = os.path.join(a.out_dir, "backtest", "growth_trades.csv")
    if os.path.exists(tp):
        with open(tp) as f:
            rows = [r for r in csv.DictReader(f) if r["setup"] == a.setup]
        if rows:
            rr = [float(r["r_multiple"]) for r in rows]
            lines.append("ALL STOCKS, same setup (your backtest trades): %d trades | win %.0f%% | average %+.2fR" % (
                len(rr), 100.0 * sum(1 for r in rr if r > 0) / len(rr), sum(rr) / len(rr)))
    lines += ["", "VERDICT: %s  (simulation with drift removed: expected %+.2fR)" % (verdict(sim_d), sim_d["ev"]),
              "A simulation of the past, not a prediction. Earnings, halts and news are not in it. Not financial advice."]
    od = os.path.join(a.out_dir, "odds")
    os.makedirs(od, exist_ok=True)
    stamp = a.asof or b["d"][-1]
    with open(os.path.join(od, "odds_%s_%s.txt" % (sym, stamp)), "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    with open(os.path.join(od, "odds_%s_%s.json" % (sym, stamp)), "w") as f:
        json.dump({"symbol": sym, "setup": a.setup, "entry": a.entry, "stop": a.stop, "target": target, "days": days,
                   "drift_removed": sim_d, "own_drift": sim_r, "history_n": len(hist),
                   "history_avg_R": sum(h[0] for h in hist) / len(hist) if hist else None}, f, indent=2)
    print("\n".join(lines))


if __name__ == "__main__":
    main()
