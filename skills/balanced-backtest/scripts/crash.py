#!/usr/bin/env python3
"""Momentum-crash guards on res_spx (exploratory, PREREGISTERED.md Addendum 19). Python 3.8+.

  py crash.py [--out-dir trader] [--start 2022-11-30] [--end 2026-11-20]
  then: py aftertax.py --file trader\\crash\\equity.csv --only <columns>

Each guard multiplies the stock share (after the usual 25% volatility dial); the rest goes to the S&P.
  none : no guard (res_spx)
  bear : S&P down over the last 24 months -> 50% stocks (Daniel & Moskowitz "bear state")
  gap  : last month, last year's winners (top 10% by 12-1 momentum) trailed last year's losers (bottom 10%) by 10%+ -> 50% stocks
  self : our own unscaled top-20 portfolio fell 10%+ over the last 21 sessions -> 50% stocks
  fast : volatility dial uses the last 42 sessions instead of 126 (reacts faster to a crash)
Suffix _m = monthly rebalance, _h = also mid-month (as res_spx_h).
"""
import argparse, csv, math, os, statistics as S, sys
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import momentum as mo, dips

GUARDS, FREQS = ["none", "bear", "gap", "self", "fast"], ["m", "h"]


def vol(curve, n):
    c = curve[-(n + 1):]
    if len(c) < 20: return 0.0
    r = [c[i] / c[i - 1] - 1 for i in range(1, len(c))]
    return S.pstdev(r) * math.sqrt(252)


def main(argv=None):
    ap = argparse.ArgumentParser(); ap.add_argument("--out-dir", default="trader")
    ap.add_argument("--start", default="2022-11-30"); ap.add_argument("--end", default="2026-11-20")
    a = ap.parse_args(argv)
    data, idx = dips.load(a.out_dir); data[mo.SPX] = idx
    cal = [d for d in idx["d"] if a.start <= d <= a.end]
    E, slip = 10000.0, 0.0005
    cfg = ["%s_%s" % (g, f) for g in GUARDS for f in FREQS]
    P = {c: mo.Port(E, slip) for c in cfg}; U = {f: mo.Port(E, slip) for f in FREQS}
    cv = {c: [] for c in cfg}; cu = {f: [] for f in FREQS}
    pend, names, flags = {}, None, []
    ix = idx["d"]
    for k, t in enumerate(cal):
        for key in list(pend):
            if pend[key][0] == t:
                tg = pend.pop(key)
                (U[key[2:]] if key.startswith("U_") else P[key]).rebalance(data, t, cal[k - 1], tg[1])
        if k > 0:
            for c in cfg: cv[c].append(P[c].value(data, t))
            for f in FREQS: cu[f].append(U[f].value(data, t))
        if k >= len(cal) - 1: continue
        m_end = k == 0 or cal[k + 1][:7] != t[:7]
        mid = t[8:] <= "15" and cal[k + 1][8:] > "15" and cal[k + 1][:7] == t[:7]
        if not (m_end or mid): continue
        if m_end or names is None: names = dips.universe(data, t)
        rs = mo.residual_scores(data, idx, t, names); top = sorted(rs, key=lambda x: -rs[x])[:20]
        # guard signals at t
        i = ix.index(t)
        bear = i >= 504 and idx["c"][i] / idx["c"][i - 504] - 1 < 0
        t21 = ix[i - 21]
        snap = dict(mo.snapshot(data, t21)); m = sorted((s for s in names if s in snap), key=lambda s: snap[s]); n = len(m) // 10
        def dret(L):
            xs = [mo.px_close(data[s], t) / mo.px_close(data[s], t21) - 1 for s in L if mo.px_close(data[s], t) and mo.px_close(data[s], t21)]
            return S.mean(xs) if xs else 0.0
        gap = n > 5 and dret(m[-n:]) - dret(m[:n]) < -0.10
        for f in FREQS:
            if not m_end and f == "m": continue
            curve = [E] + cu[f]
            selfc = len(curve) > 21 and curve[-1] / curve[-22] - 1 < -0.10
            sc = mo.vol_scale(curve)
            v42 = vol(curve, 42); scf = min(1.0, 0.25 / v42) if v42 > 0 else 1.0
            if f == "h" and m_end: flags.append((t, bear, gap, selfc))
            for g in GUARDS:
                x = {"none": sc, "bear": sc * (0.5 if bear else 1), "gap": sc * (0.5 if gap else 1),
                     "self": sc * (0.5 if selfc else 1), "fast": scf}[g]
                tf = {s: x / 20 for s in top}
                if x < 1: tf[mo.SPX] = 1 - x
                pend["%s_%s" % (g, f)] = (cal[k + 1], tf)
            pend["U_" + f] = (cal[k + 1], {s: 1 / 20 for s in top})
    od = os.path.join(a.out_dir, "crash"); os.makedirs(od, exist_ok=True)
    i0 = mo.px_close(idx, cal[0])
    with open(os.path.join(od, "equity.csv"), "w", newline="") as fh:
        w = csv.writer(fh); w.writerow(["date"] + cfg + ["spx_scaled"]); w.writerow([cal[0]] + [E] * len(cfg) + [E])
        for j, d in enumerate(cal[1:]):
            w.writerow([d] + [round(cv[c][j], 2) for c in cfg] + [round(E * mo.px_close(idx, d) / i0, 2)])
    with open(os.path.join(od, "realized.csv"), "w", newline="") as fh:
        w = csv.writer(fh); w.writerow(["strategy", "year", "short_term_gain", "long_term_gain"])
        for c in cfg:
            for y in sorted(P[c].realized): w.writerow([c, y] + [round(x, 2) for x in P[c].realized[y]])
    print("months flagged (month-end): bear %d, gap %d, self %d of %d" % (sum(x[1] for x in flags), sum(x[2] for x in flags), sum(x[3] for x in flags), len(flags)))
    print("gap months:", " ".join(x[0][:7] for x in flags if x[2]))
    print("self months:", " ".join(x[0][:7] for x in flags if x[3]))


if __name__ == "__main__":
    main()
