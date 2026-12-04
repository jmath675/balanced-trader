#!/usr/bin/env python3
"""res_spx variants: number of stocks x rebalance frequency (exploratory, PREREGISTERED.md Addendum 18). Python 3.8+.

  py grid.py [--out-dir trader] [--start 2022-11-30] [--end 2026-11-20]
  then: py aftertax.py --file trader\\grid\\equity.csv --only <columns>
Columns: r<N>_m (monthly, the live rule for N=20) and r<N>_h (also mid-month: first session after the 15th).
"""
import argparse, csv, os, sys
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import momentum as mo, dips

TOPS, FREQS = [10, 15, 20], ["m", "h"]


def main(argv=None):
    ap = argparse.ArgumentParser(); ap.add_argument("--out-dir", default="trader")
    ap.add_argument("--start", default="2022-11-30"); ap.add_argument("--end", default="2026-11-20")
    ap.add_argument("--sleeve-symbol", help="park the volatility-dial remainder in this fund instead of the S&P 500 (e.g. VTI; needs <out-dir>/cache/<SYM>.json)")
    a = ap.parse_args(argv)
    data, idx = dips.load(a.out_dir); data[mo.SPX] = idx
    if a.sleeve_symbol:
        import json
        data[mo.SPX] = json.load(open(os.path.join(a.out_dir, "cache", a.sleeve_symbol + ".json")))
    cal = [d for d in idx["d"] if a.start <= d <= a.end]
    E, slip = 10000.0, 0.0005
    cfg = ["r%d_%s" % (n, f) for n in TOPS for f in FREQS]
    P = {c: mo.Port(E, slip) for c in cfg}; U = {c: mo.Port(E, slip) for c in cfg}
    cv = {c: [] for c in cfg}; cu = {c: [] for c in cfg}
    pend = {}
    names = None
    for k, t in enumerate(cal):
        for c in cfg:
            if c in pend and pend[c][0] == t:
                P[c].rebalance(data, t, cal[k - 1], pend[c][1]); U[c].rebalance(data, t, cal[k - 1], pend[c][2]); del pend[c]
        if k > 0:
            for c in cfg:
                cv[c].append(P[c].value(data, t)); cu[c].append(U[c].value(data, t))
        if k >= len(cal) - 1:
            continue
        m_end = k == 0 or cal[k + 1][:7] != t[:7]
        mid = t[8:] <= "15" and cal[k + 1][8:] > "15" and cal[k + 1][:7] == t[:7]
        if not (m_end or mid):
            continue
        if m_end or names is None:
            names = dips.universe(data, t)
        rs = mo.residual_scores(data, idx, t, names); r = sorted(rs, key=lambda x: -rs[x])
        for c in cfg:
            n, f = int(c[1:].split("_")[0]), c[-1]
            if not m_end and f == "m":
                continue
            top = r[:n]; sc = mo.vol_scale([E] + cu[c])
            tf = {s: sc / n for s in top}
            if sc < 1: tf[mo.SPX] = 1 - sc
            pend[c] = (cal[k + 1], tf, {s: 1.0 / n for s in top})
    od = os.path.join(a.out_dir, "grid" + ("_" + a.sleeve_symbol if a.sleeve_symbol else "")); os.makedirs(od, exist_ok=True)
    i0 = mo.px_close(idx, cal[0])
    with open(os.path.join(od, "equity.csv"), "w", newline="") as f:
        w = csv.writer(f); w.writerow(["date"] + cfg + ["spx_scaled"]); w.writerow([cal[0]] + [E] * len(cfg) + [E])
        for i, d in enumerate(cal[1:]):
            w.writerow([d] + [round(cv[c][i], 2) for c in cfg] + [round(E * mo.px_close(idx, d) / i0, 2)])
    with open(os.path.join(od, "realized.csv"), "w", newline="") as f:
        w = csv.writer(f); w.writerow(["strategy", "year", "short_term_gain", "long_term_gain"])
        for c in cfg:
            for y in sorted(P[c].realized):
                w.writerow([c, y] + [round(x, 2) for x in P[c].realized[y]])
    print("done", od)


if __name__ == "__main__":
    main()
