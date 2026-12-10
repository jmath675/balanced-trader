#!/usr/bin/env python3
"""Drawdown switch for res_spx: after a 20% fall from its peak, move part of the portfolio into T-bills (SGOV stand-in) until a
re-entry rule fires. Pre-registered: PREREGISTERED.md Addendum 23. Python 3.8+, stdlib only.

  py drawdown.py [--file trader/regime/equity.csv] [--st 0.33]

Reads the 20-year point-in-time res_spx and T-bill curves written by regime.py. Writes trader/drawdown/report.txt and summary.csv.
After tax: aftertax.py's fallback (each year's net gain taxed at the short-term rate, losses carried forward), for every active
strategy; the S&P is buy and hold, taxed once at the long-term rate at the end. Not financial or tax advice.
"""
import argparse, bisect, csv, os, sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import metrics_extra as mx
import regime as rg

DROP = 0.20
FRACS = [0.25, 0.50, 1.00]
REENTRY = ["half", "newhigh", "m3", "m6"]
WAIT = {"m3": 63, "m6": 126}


def switch_signal(c, frac, rule, drop=DROP, ind=None):
    """Exposure to res_spx decided at each close (1 = all in), plus the trigger dates' indexes."""
    out, peak, low, trig, expo, trigs = False, c[0], None, None, [], []
    for t, v in enumerate(c):
        if not out:
            peak = max(peak, v)
            if v <= (1 - drop) * peak:
                out, trig, low = True, t, v
                trigs.append(t)
        else:
            low = min(low, v)
            back = (rule == "half" and v >= low + 0.5 * (peak - low)) or (rule == "newhigh" and v >= peak) or \
                   (rule in WAIT and t - trig >= WAIT[rule]) or (ind is not None and t > trig and bool(ind[t]))
            if back:
                out, peak = False, v
        expo.append(1 - frac if out else 1.0)
    return expo, trigs


def apply(r_main, r_safe, expo, lag=2):
    res, prev = [], 1.0
    for t in range(len(r_main)):
        e = expo[t - lag] if t >= lag else 1.0
        res.append(e * r_main[t] + (1 - e) * r_safe[t] - rg.SWITCH_COST * abs(e - prev))
        prev = e
    return res


def after_tax(r, cal, lo, hi, st, lt=None):
    """After-tax growth of 1 over [lo, hi]. lt given = buy and hold taxed once at the end at that rate."""
    i0 = bisect.bisect_left(cal, lo)
    i1 = bisect.bisect_right(cal, hi) - 1
    eq = start = 1.0
    carry = 0.0
    for i in range(i0 + 1, i1 + 1):
        eq *= 1 + r[i]
        if lt is None and (i == i1 or cal[i + 1][:4] != cal[i][:4]):
            d = eq - start
            taxable = max(0.0, d - carry) if d > 0 else 0.0
            carry = max(0.0, carry - d) if d > 0 else carry - d
            eq -= st * taxable
            start = eq
    if lt is not None:
        eq -= lt * max(0.0, eq - 1.0)
    return eq - 1


def run(cal, res, tb, spx, st=0.33, lt=0.24):
    r_res, r_tb, r_spx = rg.rets(res), rg.rets(tb), rg.rets(spx)
    series, trig = {"S&P 500": r_spx, "res_spx": r_res, "T-bills": r_tb}, {}
    cands = []
    for f in FRACS:
        for rule in REENTRY:
            n = "dd20_%d%%_%s" % (int(100 * f), rule)
            expo, tg = switch_signal(res, f, rule)
            series[n], trig[n] = apply(r_res, r_tb, expo), [cal[i] for i in tg]
            cands.append(n)
    at = lambda n, lo, hi: after_tax(series[n], cal, lo, hi, st, lt if n == "S&P 500" else None)
    chosen = max(cands, key=lambda n: at(n, *rg.TRAIN))
    return series, cands, chosen, trig, at


SWEEP_DROPS = [0.05, 0.10, 0.15, 0.20, 0.25, 0.30, 0.35, 0.40]
SNAPSHOTS = [("2008", "2007-01-03", "2013-12-31"), ("2020", "2020-01-02", "2021-12-31"), ("2026", "2026-01-02", "2026-11-20")]


def sweep(cal, res, tb, windows=SNAPSHOTS):
    """Exploratory (NOT pre-registered): every drop x share x re-entry, pre-tax return in each window, plus leave-one-window-out."""
    r_res, r_tb = rg.rets(res), rg.rets(tb)
    grid = {}
    for d in SWEEP_DROPS:
        for f in FRACS:
            for rule in REENTRY:
                r = apply(r_res, r_tb, switch_signal(res, f, rule, d)[0])
                grid[(d, f, rule)] = {w: rg.seg_stats(r, cal, lo, hi)["ret"] for w, lo, hi in windows}
    base = {w: rg.seg_stats(r_res, cal, lo, hi)["ret"] for w, lo, hi in windows}
    names = [w for w, _, _ in windows]
    best = {w: max(grid, key=lambda k: grid[k][w]) for w in names}
    import math
    geo = lambda k, ws: sum(math.log(1 + grid[k][w]) for w in ws)
    allbest = max(grid, key=lambda k: geo(k, names))
    lowo = {}
    for w in names:
        rest = [x for x in names if x != w]
        k = max(grid, key=lambda k: geo(k, rest))
        lowo[w] = (k, grid[k][w], grid[best[w]][w], base[w])
    return grid, base, best, allbest, lowo


def label(k):
    return "drop %d%%, %d%% to T-bills, re-entry %s" % (round(100 * k[0]), round(100 * k[1]), k[2])


def sweep_text(cal, res, tb):
    grid, base, best, allbest, lowo = sweep(cal, res, tb)
    names = [w for w, _, _ in SNAPSHOTS]
    L = ["", "EXPLORATORY SWEEP (not pre-registered; picked with hindsight): %d settings = drops 5-40%% x share 25/50/100%% x re-entry half/newhigh/m3/m6"
         % len(grid), "Windows: " + ", ".join("%s = %s -> %s" % w for w in SNAPSHOTS), "",
         "  %-48s %s" % ("setting", "  ".join("%8s" % w for w in names))]
    L.append("  %-48s %s" % ("res_spx, no switch", "  ".join("%7.1f%%" % (100 * base[w]) for w in names)))
    for w in names:
        k = best[w]
        L.append("  %-48s %s" % ("best for %s: %s" % (w, label(k)), "  ".join("%7.1f%%" % (100 * grid[k][x]) for x in names)))
    L.append("  %-48s %s" % ("best across all 3: " + label(allbest), "  ".join("%7.1f%%" % (100 * grid[allbest][x]) for x in names)))
    L += ["", "Best drop per window (best share and re-entry for each drop), pre-tax return:",
          "  %-6s %s" % ("drop", "  ".join("%8s" % w for w in names))]
    for d in SWEEP_DROPS:
        L.append("  %4d%%  %s" % (round(100 * d), "  ".join("%7.1f%%" % (100 * max(v[w] for k, v in grid.items() if k[0] == d)) for w in names)))
    L += ["", "Leave one window out (pick the best on the other two by compounded return, score it on the held-out one):",
          "  %-6s %-46s %10s %12s %10s" % ("held", "picked on the other two", "held-out", "best there", "res_spx")]
    for w in names:
        k, got, top, b = lowo[w]
        L.append("  %-6s %-46s %9.1f%% %11.1f%% %9.1f%%" % (w, label(k), 100 * got, 100 * top, 100 * b))
    return "\n".join(L)


IND = ["spx50", "spx200", "breadth50", "vix25", "own50"]


def indicators(cal, res, spx, vix, br):
    """Addendum 24 market-direction re-entry signals (closes through t)."""
    return {"spx50": rg.above_avg(spx, 50), "spx200": rg.above_avg(spx, 200), "own50": rg.above_avg(res, 50),
            "vix25": [None if v is None else v < 25 for v in vix], "breadth50": [None if b is None else b >= 0.5 for b in br]}


def switch_dates(cal, expo):
    out = []
    for t in range(1, len(expo)):
        if expo[t] != expo[t - 1]:
            out.append(("out" if expo[t] < 1 else "back", cal[t]))
    return out


def indicator_text(cal, res, tb, spx, sigfile, st, lt):
    rows = {r["date"]: r for r in csv.DictReader(open(sigfile))}
    vix = [float(rows[d]["vix"]) if d in rows and rows[d]["vix"] else None for d in cal]
    br = [float(rows[d]["breadth"]) if d in rows and rows[d]["breadth"] else None for d in cal]
    ind = indicators(cal, res, spx, vix, br)
    r_res, r_tb, r_spx = rg.rets(res), rg.rets(tb), rg.rets(spx)
    series, dates, cands = {"S&P 500": r_spx, "res_spx": r_res}, {}, []
    for f in FRACS:
        for name in IND + ["m6", "half"]:
            n = "dd20_%d%%_%s" % (int(100 * f), name)
            e = switch_signal(res, f, name, DROP, ind[name] if name in ind else None)[0]
            series[n], dates[n] = apply(r_res, r_tb, e), switch_dates(cal, e)
            if name in ind:
                cands.append(n)
    at = lambda n, lo, hi: after_tax(series[n], cal, lo, hi, st, lt if n == "S&P 500" else None)
    chosen = max(cands, key=lambda n: at(n, *rg.TRAIN))
    S = lambda n, lo, hi: rg.seg_stats(series[n], cal, lo, hi)
    h, hr = S(chosen, *rg.HOLD), S("res_spx", *rg.HOLD)
    ok = at(chosen, *rg.HOLD) > at("res_spx", *rg.HOLD) and h["sharpe"] > hr["sharpe"]
    L = ["", "ADDENDUM 24: MARKET-DIRECTION RE-ENTRY (trigger res_spx -20%; re-enter when the indicator turns up)",
         "PASS rule (selected %s beats res_spx in HOLDOUT on after-tax return AND Sharpe): %s" % (chosen, "PASS" if ok else "NOT PASSED"), "",
         "  %-22s %10s %10s %8s %8s %9s %9s %9s %9s" % ("", "train AT", "hold AT", "hold DD", "hold Shp", "2008 cr", "2008 rec", "2020 cr", "2020 rec")]
    w = {x[0]: x for x in rg.WINDOWS}
    for n in ["S&P 500", "res_spx"] + [c for c in series if c not in ("S&P 500", "res_spx")]:
        L.append("  %-22s %9.1f%% %9.1f%% %7.1f%% %8.2f %8.1f%% %8.1f%% %8.1f%% %8.1f%%%s" % (
            n, 100 * at(n, *rg.TRAIN), 100 * at(n, *rg.HOLD), 100 * S(n, *rg.HOLD)["mdd"], S(n, *rg.HOLD)["sharpe"],
            100 * S(n, *w["2008 crash"][1:])["ret"], 100 * S(n, *w["2008 recovery"][1:])["ret"],
            100 * S(n, *w["2020 crash"][1:])["ret"], 100 * S(n, *w["2020 recovery"][1:])["ret"], "   <- selected" if n == chosen else ""))
    L += ["", "(AT = after tax; cr/rec = Addendum 22 crash and recovery windows, pre-tax)", "", "Switch dates (decided at that close, traded the next day):"]
    for n in [c for c in series if c.startswith("dd20_100%") or c.startswith("dd20_50%_half") or c == chosen]:
        L.append("  %-22s %s" % (n, "  ".join("%s %s" % x for x in dates[n])))
    return "\n".join(L)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--file", default=os.path.join("trader", "regime", "equity.csv"))
    ap.add_argument("--st", type=float, default=0.33)
    ap.add_argument("--lt", type=float, default=0.24)
    ap.add_argument("--out-dir", default=os.path.join("trader", "drawdown"))
    a = ap.parse_args(argv)
    rows = list(csv.DictReader(open(a.file)))
    cal = [r["date"] for r in rows]
    col = lambda k: [float(r[k]) for r in rows]
    series, cands, chosen, trig, at = run(cal, col("res_spx"), col("T-bills"), col("S&P 500"), a.st, a.lt)
    S = lambda n, lo, hi: rg.seg_stats(series[n], cal, lo, hi)
    base = ["S&P 500", "res_spx", "T-bills"]
    L = ["RES_SPX DRAWDOWN SWITCH INTO T-BILLS (Addendum 23) | %s -> %s | trigger: res_spx 20%% below its peak" % (cal[0], cal[-1]),
         "After tax: %.0f%% on each year's net gain (losses carried forward); S&P buy and hold, %.0f%% long-term once at the end." % (100 * a.st, 100 * a.lt), ""]
    rows_out = []
    for title, lo, hi, names, tax in [("TRAIN", rg.TRAIN[0], rg.TRAIN[1], base + cands, True),
                                      ("HOLDOUT", rg.HOLD[0], rg.HOLD[1], base + cands, True),
                                      ("Since the split", rg.SPLIT[0], rg.SPLIT[1], base + cands, False)] + \
                                     [(w, lo, hi, base + [chosen], False) for w, lo, hi in rg.WINDOWS]:
        L.append("%s (%s -> %s)" % (title, lo, hi))
        L.append("  %-22s %9s %9s %8s %7s" % ("", "after-tax", "pre-tax", "maxDD", "Sharpe"))
        for n in names:
            m = S(n, lo, hi)
            atx = at(n, lo, hi)
            L.append("  %-22s %9s %8.1f%% %7.1f%% %7.2f%s" % (n, "%.1f%%" % (100 * atx) if tax else "-", 100 * m["ret"], 100 * m["mdd"], m["sharpe"],
                                                             "   <- selected on TRAIN" if n == chosen else ""))
            rows_out.append([title, lo, hi, n, round(100 * atx, 2), round(100 * m["ret"], 2), round(100 * m["mdd"], 2), round(m["sharpe"], 3), "yes" if n == chosen else ""])
        L.append("")
    h, hr = S(chosen, *rg.HOLD), S("res_spx", *rg.HOLD)
    ok = at(chosen, *rg.HOLD) > at("res_spx", *rg.HOLD) and h["sharpe"] > hr["sharpe"]
    L.insert(3, "PASS rule (selected %s beats res_spx in HOLDOUT on after-tax return AND Sharpe): %s\n" % (chosen, "PASS" if ok else "NOT PASSED"))
    L.append("Trigger dates (res_spx 20% below its peak): " + ", ".join(sorted({d for n in cands if n.endswith("_newhigh") for d in trig[n]})))
    L.append("Triggers per rule: " + "  ".join("%s %d" % (n.replace("dd20_", ""), len(trig[n])) for n in cands))
    text = "\n".join(L) + "\n" + sweep_text(cal, col("res_spx"), col("T-bills"))
    sig = os.path.join(os.path.dirname(a.file), "signals.csv")
    if os.path.exists(sig):
        text += "\n" + indicator_text(cal, col("res_spx"), col("T-bills"), col("S&P 500"), sig, a.st, a.lt)
    print(text)
    os.makedirs(a.out_dir, exist_ok=True)
    open(os.path.join(a.out_dir, "report.txt"), "w", encoding="utf-8").write(text + "\n")
    with open(os.path.join(a.out_dir, "summary.csv"), "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["window", "start", "end", "strategy", "after_tax_pct", "return_pct", "max_drawdown_pct", "sharpe", "selected"])
        w.writerows(rows_out)


if __name__ == "__main__":
    main()
