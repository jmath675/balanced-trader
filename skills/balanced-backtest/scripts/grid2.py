#!/usr/bin/env python3
"""res_spx variants: rebalance frequency x universe size x ETFs in the ranking (exploratory, PREREGISTERED.md Addendum 21).

  py grid2.py [--out-dir trader10] [--start 2017-11-30] [--end 2026-11-20] [--etfs "XLK XLF ..."]
  then: py aftertax.py --file <out-dir>\\grid2\\equity.csv --st 0.33 --lt 0.19 --only <columns>
Columns f<freq>_u<size>[_etf]: freq m = month-end, h = + mid-month, w = every week's last trading day; size = top N stocks by
50-day dollar volume; _etf = the listed ETFs also compete in the residual-momentum ranking (same top-20 pick, same 25% dial).
"""
import argparse, csv, json, os, sys
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import momentum as mo
import datetime as dt


def main(argv=None):
    ap = argparse.ArgumentParser(); ap.add_argument("--out-dir", default="trader10")
    ap.add_argument("--start", default="2017-11-30"); ap.add_argument("--end", default="2026-11-20"); ap.add_argument("--etfs", default="")
    a = ap.parse_args(argv)
    import dips
    data, idx = dips.load(a.out_dir); data[mo.SPX] = idx
    etfs = []
    for t in a.etfs.split():
        p = os.path.join(a.out_dir, "cache", t + ".json")
        if os.path.exists(p): data[t] = json.load(open(p)); etfs.append(t)
    cal = [d for d in idx["d"] if a.start <= d <= a.end]
    E, slip = 10000.0, 0.0005
    cfg = ["f%s_u%d" % (f, u) for f in "mhw" for u in (500, 1000)] + (["f%s_u500_etf" % f for f in "mhw"] if etfs else [])
    P = {c: mo.Port(E, slip) for c in cfg}; U = {c: mo.Port(E, slip) for c in cfg}
    cv = {c: [] for c in cfg}; cu = {c: [] for c in cfg}; pend = {}; uni = {}
    wk = lambda d: dt.date.fromisoformat(d).isocalendar()[:2]
    for k, t in enumerate(cal):
        for c in cfg:
            if c in pend and pend[c][0] == t:
                P[c].rebalance(data, t, cal[k - 1], pend[c][1]); U[c].rebalance(data, t, cal[k - 1], pend[c][2]); del pend[c]
        if k > 0:
            for c in cfg: cv[c].append(P[c].value(data, t)); cu[c].append(U[c].value(data, t))
        if k >= len(cal) - 1: continue
        nx = cal[k + 1]
        m_end = k == 0 or nx[:7] != t[:7]
        mid = t[8:] <= "15" and nx[8:] > "15" and nx[:7] == t[:7]
        w_end = k == 0 or wk(nx) != wk(t)
        if not (m_end or mid or w_end): continue
        if m_end or not uni:
            snap, dv = mo.snapshot(data, t), mo.dollar_volumes(data, t)
            order = [x[0] for x in sorted(snap, key=lambda x: -dv.get(x[0], 0.0)) if x[0] not in etfs]
            uni = {500: order[:500], 1000: order[:1000]}
        scores = {}
        for c in cfg:
            f = c[1]
            if not ((f == "m" and m_end) or (f == "h" and (m_end or mid)) or (f == "w" and (w_end or m_end))): continue
            u = 1000 if "_u1000" in c else 500
            names = uni[u] + ([e for e in etfs if len(data[e]["d"]) > 300] if c.endswith("_etf") else [])
            key = (u, c.endswith("_etf"))
            if key not in scores: scores[key] = mo.residual_scores(data, idx, t, names)
            rs = scores[key]; top = sorted(rs, key=lambda x: -rs[x])[:20]
            sc = mo.vol_scale([E] + cu[c]); tf = {s: sc / len(top) for s in top}
            if sc < 1: tf[mo.SPX] = tf.get(mo.SPX, 0) + 1 - sc
            pend[c] = (nx, tf, {s: 1.0 / len(top) for s in top})
    od = os.path.join(a.out_dir, "grid2"); os.makedirs(od, exist_ok=True)
    i0 = mo.px_close(idx, cal[0])
    with open(os.path.join(od, "equity.csv"), "w", newline="") as fh:
        w = csv.writer(fh); w.writerow(["date"] + cfg + ["spx_scaled"]); w.writerow([cal[0]] + [E] * len(cfg) + [E])
        for j, d in enumerate(cal[1:]): w.writerow([d] + [round(cv[c][j], 2) for c in cfg] + [round(E * mo.px_close(idx, d) / i0, 2)])
    with open(os.path.join(od, "realized.csv"), "w", newline="") as fh:
        w = csv.writer(fh); w.writerow(["strategy", "year", "short_term_gain", "long_term_gain"])
        for c in cfg:
            for y in sorted(P[c].realized): w.writerow([c, y] + [round(x, 2) for x in P[c].realized[y]])
    with open(os.path.join(od, "etf_picks.txt"), "w") as fh:
        fh.write("ETFs loaded: %s\n" % " ".join(etfs))
    print("done", od, "etfs", len(etfs))


if __name__ == "__main__":
    main()
