#!/usr/bin/env python3
"""Post-earnings drift test, pre-registered in PREREGISTERED.md (Addendum 4). Python 3.8+, standard library only.

  py earnings_drift.py                 # needs trader/cache, trader/universe.txt and trader/earnings.json
  py earnings_drift.py --hold 20 --gap-pct 5

Question: after a stock reacts strongly to an earnings report, does it keep moving the same way?
Event = the session in which the market reacted (from earnings.json). Reaction = close / previous close - 1.
UP group: reaction >= +gap_pct. DOWN group: reaction <= -gap_pct (informational). Entry at the NEXT open, exit at the close `hold`
sessions after the reaction day, 0.05% cost per side. Abnormal return = stock minus the equal-weighted average of all eligible
stocks over the same window (so market moves and the shared survivorship bias cancel). One event per stock per holding window.
Eligible: price >= $5, 50-day average volume >= 500,000 shares and >= $15M a day, 253+ bars. Entry months are resampled as whole
clusters for the 95% interval. Writes trader/earnings_drift/. Not financial advice.
"""
import argparse, bisect, csv, os, sys, time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import backtest as bt
import metrics_extra as mx

LIQ = {"min_price": 5.0, "min_avg_vol": 500_000, "min_dollar_vol": 15e6}


def eligible(b, i):
    """Bar index i passes the price/liquidity filters using only data through bar i."""
    if i < 252:
        return False
    px = b["c"][i]
    if px < LIQ["min_price"]:
        return False
    av = sum(b["v"][i - 49:i + 1]) / 50
    return av >= LIQ["min_avg_vol"] and av * px >= LIQ["min_dollar_vol"]


def market_window_returns(data, dates, hold):
    """{entry_date: equal-weight mean of (close[r+hold]/open[r+1]-1) over eligible stocks}, keyed by the reaction date r."""
    sums, cnts = {}, {}
    for b in data.values():
        d, n = b["d"], len(b["d"])
        for i in range(252, n - hold - 1):
            if not eligible(b, i):
                continue
            r = b["c"][i + hold] / b["o"][i + 1] - 1
            sums[d[i]] = sums.get(d[i], 0.0) + r
            cnts[d[i]] = cnts.get(d[i], 0) + 1
    return {k: sums[k] / cnts[k] for k in sums if cnts[k] >= 50}


def collect(data, earnings, mkt, hold, gap, slip):
    ev = []
    for s, b in data.items():
        dates = earnings.get(s) or []
        last = -10 ** 9
        for r in sorted(dates):
            i = bisect.bisect_left(b["d"], r)
            if i >= len(b["d"]) or b["d"][i] != r or i < 253 or i + hold >= len(b["d"]) or i - last <= hold:
                continue
            if not eligible(b, i) or r not in mkt:
                continue
            react = b["c"][i] / b["c"][i - 1] - 1
            if abs(react) < gap:
                continue
            gross = b["c"][i + hold] / b["o"][i + 1] - 1
            net = (1 - slip) * (1 + gross) / (1 + slip) - 1
            ev.append({"symbol": s, "reaction_date": r, "entry_date": b["d"][i + 1], "reaction_pct": round(100 * react, 2),
                       "group": "UP" if react > 0 else "DOWN", "stock_ret_pct": round(100 * gross, 3),
                       "market_ret_pct": round(100 * mkt[r], 3), "abnormal_pct": round(100 * (net - mkt[r]), 3)})
            last = i
    return ev


def summarize(rows):
    if not rows:
        return None
    ab = [r["abnormal_pct"] for r in rows]
    by_m = {}
    for r in rows:
        by_m.setdefault(r["entry_date"][:7], []).append(r["abnormal_pct"])
    ci = mx.boot_mean(ab, 2000, 1, groups=list(by_m.values()))
    return {"n": len(rows), "mean": ci["mean"], "lo": ci["lo"], "hi": ci["hi"], "p_pos": ci["p_pos"],
            "win": 100.0 * sum(1 for x in ab if x > 0) / len(ab), "months": len(by_m)}


def passes(sm):
    """Pre-registered rule: 30+... see PREREGISTERED.md: n >= 100, mean > 0, interval excludes zero (before the split)."""
    return bool(sm and sm["n"] >= 100 and sm["mean"] > 0 and sm["lo"] > 0)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--hold", type=int, default=20)
    ap.add_argument("--gap-pct", type=float, default=5.0)
    ap.add_argument("--slippage-pct", type=float, default=0.05)
    ap.add_argument("--split-date", default="2026-06-04")
    ap.add_argument("--out-dir", default="trader")
    a = ap.parse_args(argv)
    uni, cache = os.path.join(a.out_dir, "universe.txt"), os.path.join(a.out_dir, "cache")
    if not os.path.exists(uni) or not os.path.isdir(cache):
        raise SystemExit("Run scan.py universe and a full scan first.")
    earnings = bt.load_earnings(os.path.join(a.out_dir, "earnings.json"))
    if not earnings:
        raise SystemExit("No trader/earnings.json: run earnings.py first.")
    t0 = time.time()
    data = bt.load_data(uni, cache)
    mkt = market_window_returns(data, None, a.hold)
    ev = collect(data, earnings, mkt, a.hold, a.gap_pct / 100.0, a.slippage_pct / 100.0)
    od = os.path.join(a.out_dir, "earnings_drift")
    os.makedirs(od, exist_ok=True)
    if ev:
        with open(os.path.join(od, "events.csv"), "w", newline="") as f:
            w = csv.DictWriter(f, fieldnames=list(ev[0].keys())); w.writeheader(); w.writerows(ev)
    lines = ["EARNINGS DRIFT TEST (pre-registered: PREREGISTERED.md, Addendum 4) | reaction >= %.0f%% either way | hold %d sessions from the next open | cost %.2f%%/side"
             % (a.gap_pct, a.hold, a.slippage_pct),
             "loaded %d symbols (%.0fs); %d events; abnormal = stock minus equal-weight eligible market, same window" % (len(data), time.time() - t0, len(ev)),
             "", "group  period        events  mean abnormal   95%% interval (month clusters)    P(>0)  win%%"]
    rows_csv, verdict = [], {}
    for g in ("UP", "DOWN"):
        for nm, sel in (("before split", lambda r: r["entry_date"] <= a.split_date), ("after split", lambda r: r["entry_date"] > a.split_date),
                        ("full", lambda r: True)):
            sm = summarize([r for r in ev if r["group"] == g and sel(r)])
            if not sm:
                lines.append("%-6s %-12s %7d" % (g, nm, 0)); continue
            lines.append("%-6s %-12s %7d %+11.2f%%   [%+.2f%%, %+.2f%%] %s %5.0f%% %5.0f%%" % (
                g, nm, sm["n"], sm["mean"], sm["lo"], sm["hi"], " " * 8, 100 * sm["p_pos"], sm["win"]))
            rows_csv.append({"group": g, "period": nm, "events": sm["n"], "mean_abnormal_pct": round(sm["mean"], 3),
                             "ci_lo_pct": round(sm["lo"], 3), "ci_hi_pct": round(sm["hi"], 3), "p_positive": round(sm["p_pos"], 3), "win_pct": round(sm["win"], 1)})
            if nm == "before split":
                verdict[g] = passes(sm)
    years = sorted({r["entry_date"][:4] for r in ev})
    lines += ["", "UP group by year (mean abnormal %, events):"]
    for y in years:
        rr = [r["abnormal_pct"] for r in ev if r["group"] == "UP" and r["entry_date"][:4] == y]
        if rr:
            lines.append("  %s  %+.2f%%  (%d)" % (y, sum(rr) / len(rr), len(rr)))
    lines += ["", "PRE-REGISTERED RESULT (UP group, before the split: 100+ events, mean > 0, interval excludes zero): %s" %
              ("PASSED" if verdict.get("UP") else "NOT PASSED"),
              "A pass justifies a paper-traded forward test only. DOWN group is informational (no short selling in this pack).",
              "NOTES: today's stock list (survivorship bias, mostly cancelled by the market comparison); EDGAR filing dates are a proxy for report dates; daily bars."]
    txt = "\n".join(lines).replace("%%", "%")
    with open(os.path.join(od, "report.txt"), "w", encoding="utf-8") as f:
        f.write(txt + "\n")
    if rows_csv:
        with open(os.path.join(od, "summary.csv"), "w", newline="") as f:
            w = csv.DictWriter(f, fieldnames=list(rows_csv[0].keys())); w.writeheader(); w.writerows(rows_csv)
    print("\n".join(txt.splitlines()[:2] + [l for l in txt.splitlines() if l.startswith(("UP ", "DOWN", "PRE-REG"))]))
    print("\nFull report: %s   <- send me this, not screen text" % os.path.join(od, "report.txt"))


if __name__ == "__main__":
    main()
