#!/usr/bin/env python3
"""Follow company insiders' open-market purchases (pre-registered: PREREGISTERED.md, Addendum 10). Python 3.8+.

  py insiders_bt.py              # needs trader/insiders/purchases.csv (insiders.py extract) and the 5-year price cache

Each month-end t (trades at the next open). Events = Form 4 open-market purchases (code P) by officers or directors, FILED in the
30 days to t. Per stock: distinct buyers and total $ bought. Eligible: close >= $5 and 50-day average dollar volume >= $5M.
  ins_cluster: stocks with 2+ distinct buyers and $100k+ in total, the 20 largest totals, equal weight;
  ins_single:  stocks with $100k+ in total from any number of buyers (1+), the 20 largest totals (does clustering matter?);
  ins_spx:     ins_cluster with the res_spx rules (stocks min(1, 25% / ins_cluster's recent volatility), the rest in the S&P).
No eligible stock: the S&P. Writes trader/insiders_bt/ (report.txt, summary.csv, equity.csv, realized.csv). Not financial advice.
"""
import argparse, bisect, csv, datetime as dt, os, sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import backtest as bt
import momentum as mo

STRATS = ["ins_cluster", "ins_single", "ins_spx"]
WINDOW_D, MIN_TOTAL, MAX_NAMES, MIN_PX, MIN_DV = 30, 100000.0, 20, 5.0, 5e6


def load(path, data):
    out = []
    for r in csv.DictReader(open(path)):
        rel = r["relationship"]
        if r["ticker"] in data and r["filed"] and ("Director" in rel or "Officer" in rel):
            out.append((r["filed"], r["ticker"], r["owner_cik"], float(r["value"])))
    out.sort()
    return out


def eligible(b, t):
    end = bisect.bisect_right(b["d"], t)
    if end < 50 or b["d"][end - 1] != t or b["c"][end - 1] < MIN_PX:
        return False
    return sum(b["v"][i] * b["c"][i] for i in range(end - 50, end)) / 50 >= MIN_DV


def targets(events, data, t, min_buyers):
    lo = (dt.date.fromisoformat(t) - dt.timedelta(days=WINDOW_D)).isoformat()
    i0, i1 = bisect.bisect_right(events, (lo, "￿")), bisect.bisect_right(events, (t, "￿"))
    agg = {}
    for filed, tk, cik, val in events[i0:i1]:
        a = agg.setdefault(tk, [set(), 0.0]); a[0].add(cik); a[1] += val
    ok = [(v[1], tk) for tk, v in agg.items() if len(v[0]) >= min_buyers and v[1] >= MIN_TOTAL and eligible(data[tk], t)]
    names = [tk for _, tk in sorted(ok, reverse=True)[:MAX_NAMES]]
    return ({s: 1.0 / len(names) for s in names} if names else {mo.SPX: 1.0}), len(names)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out-dir", default="trader")
    ap.add_argument("--start", default="2022-03-31")
    ap.add_argument("--end", default="2026-04-30", help="the SEC data sets end 2026-03-31; one more month of holding")
    ap.add_argument("--equity", type=float, default=10000.0)
    ap.add_argument("--slippage-pct", type=float, default=0.05)
    a = ap.parse_args(argv)
    data = bt.load_data(os.path.join(a.out_dir, "universe.txt"), os.path.join(a.out_dir, "cache"))
    idx = mo.scan.fetch_bars(bt.INDEX_SYMBOL, os.path.join(a.out_dir, "cache"), cache_hours=24 * 3650)
    data[mo.SPX] = idx
    events = load(os.path.join(a.out_dir, "insiders", "purchases.csv"), data)
    sim = [d for d in idx["d"] if a.start <= d <= a.end]
    slip = a.slippage_pct / 100.0
    ports = {n: mo.Port(a.equity, slip) for n in STRATS}
    curves = {n: [] for n in STRATS}
    pending, counts = None, {n: [] for n in STRATS}
    for j, t in enumerate(sim):
        if pending and pending[0] == t:
            for n, tg in pending[1].items():
                ports[n].rebalance(data, t, sim[j - 1], tg)
            pending = None
        if j > 0:
            for n in STRATS:
                curves[n].append(ports[n].value(data, t))
        if j < len(sim) - 1 and (j == 0 or sim[j + 1][:7] != t[:7]):
            tg = {}
            tg["ins_cluster"], c1 = targets(events, data, t, 2)
            tg["ins_single"], c2 = targets(events, data, t, 1)
            sc = mo.vol_scale([a.equity] + curves["ins_cluster"])
            tg["ins_spx"] = {s: w * sc for s, w in tg["ins_cluster"].items() if s != mo.SPX}
            tg["ins_spx"][mo.SPX] = 1 - sum(tg["ins_spx"].values())
            for n, c in (("ins_cluster", c1), ("ins_single", c2), ("ins_spx", c1)):
                counts[n].append(c)
            pending = (sim[j + 1], tg)
    dates = sim[1:]
    bench = [idx["c"][bisect.bisect_left(idx["d"], d)] for d in sim]
    allc = dict(curves)
    mp = os.path.join(a.out_dir, "momentum", "equity.csv")
    if os.path.exists(mp):
        rows = {r["date"]: r for r in csv.DictReader(open(mp))}
        if sim[0] in rows and all(d in rows for d in dates):
            b0 = float(rows[sim[0]]["res_spx"])
            allc["res_spx"] = [float(rows[d]["res_spx"]) * a.equity / b0 for d in dates]
    allc["S&P 500"] = [a.equity * v / bench[0] for v in bench[1:]]
    res = {n: mo.seg(dates, v, a.equity, None, None) for n, v in allc.items()}
    ok = "res_spx" in res and res["ins_spx"]["ret"] > res["res_spx"]["ret"] and res["ins_spx"]["sharpe"] > res["res_spx"]["sharpe"]
    od = os.path.join(a.out_dir, "insiders_bt")
    os.makedirs(od, exist_ok=True)
    lines = ["INSIDER PURCHASES BACKTEST, Addendum 10 | %s -> %s | %d officer/director purchases in the universe | cost %.2f%%/side" % (
        dates[0], dates[-1], len(events), a.slippage_pct),
        "%-12s %8s %7s %8s  avg names (months with none)" % ("strategy", "return", "Sharpe", "maxDD")]
    for n, r in res.items():
        c = counts.get(n)
        lines.append("%-12s %7.1f%% %7.2f %7.1f%%  %s" % (n, 100 * r["ret"], r["sharpe"], 100 * r["dd"],
                     ("%.1f (%d)" % (sum(c) / len(c), sum(1 for x in c if x == 0))) if c else ""))
    lines.append("ins_spx vs res_spx (higher return AND Sharpe, same window): %s" % ("PASS" if ok else "NOT PASSED"))
    open(os.path.join(od, "report.txt"), "w").write("\n".join(lines) + "\n")
    with open(os.path.join(od, "equity.csv"), "w", newline="") as f:
        w = csv.writer(f); w.writerow(["date"] + STRATS + ["spx_scaled"])
        for i, d in enumerate(dates):
            w.writerow([d] + [round(curves[n][i], 2) for n in STRATS] + [round(allc["S&P 500"][i], 2)])
    with open(os.path.join(od, "realized.csv"), "w", newline="") as f:
        w = csv.writer(f); w.writerow(["strategy", "year", "short_term_gain", "long_term_gain"])
        for n in STRATS:
            for y in sorted(ports[n].realized):
                w.writerow([n, y] + [round(x, 2) for x in ports[n].realized[y]])
    with open(os.path.join(od, "summary.csv"), "w", newline="") as f:
        w = csv.writer(f); w.writerow(["strategy", "return_pct", "sharpe", "max_drawdown_pct"])
        for n, r in res.items():
            w.writerow([n, round(100 * r["ret"], 2), round(r["sharpe"], 3), round(100 * r["dd"], 2)])
    print("\n".join(lines))


if __name__ == "__main__":
    main()
