#!/usr/bin/env python3
"""Aggressive res_spx_h variants with per-stock loss caps (exploratory, PREREGISTERED.md Addendum 20). Python 3.8+.

  py aggro.py [--out-dir trader] [--start 2017-11-30] [--end 2026-11-20]
  then: py aftertax.py --file trader\\aggro\\equity.csv --st 0.33 --lt 0.19 --only <columns>

Base: top 20 by residual momentum, rebalanced at month-end and mid-month (res_spx_h). Column = <exposure>_<weights>_<cap>:
  exposure: v25 = the 25% volatility dial (rest in the S&P) | full = always 100% stocks
  weights : eq = equal | tilt = by rank (rank 1 gets 20 shares, rank 20 gets 1: top name ~9.5%, last ~0.5%)
  cap     : none | t15 / t25 = sell a stock at the next open after it closes 15% / 25% below its highest close since the last rebalance |
            sma = sell after it closes below its 50-day average. Sold money waits in the S&P until the next rebalance.
"""
import argparse, bisect, csv, os, sys
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import momentum as mo, dips

EXPO, WTS, CAPS = ["v25", "full"], ["eq", "tilt"], ["none", "t15", "t25", "sma"]


def main(argv=None):
    ap = argparse.ArgumentParser(); ap.add_argument("--out-dir", default="trader")
    ap.add_argument("--start", default="2017-11-30"); ap.add_argument("--end", default="2026-11-20")
    a = ap.parse_args(argv)
    data, idx = dips.load(a.out_dir); data[mo.SPX] = idx
    cal = [d for d in idx["d"] if a.start <= d <= a.end]
    E, slip = 10000.0, 0.0005
    cfg = ["%s_%s_%s" % (e, w, c) for e in EXPO for w in WTS for c in CAPS]
    P = {c: mo.Port(E, slip) for c in cfg}; U = mo.Port(E, slip)
    cv = {c: [] for c in cfg}; cu = []
    peak = {c: {} for c in cfg}; sells = {c: [] for c in cfg}; pend = None; names = None; stops = {c: 0 for c in cfg}
    for k, t in enumerate(cal):
        prev = cal[k - 1] if k else t
        if pend and pend[0] == t:
            U.rebalance(data, t, prev, pend[1])
            for c in cfg:
                P[c].rebalance(data, t, prev, pend[2][c]); sells[c] = []
                peak[c] = {s: mo.px_open(data[s], t) or 0 for s in P[c].sh if s != mo.SPX}
            pend = None
        for c in cfg:                                   # loss-cap sales at the open
            if sells[c]:
                sv = [s for s in sells[c] if s in P[c].sh and mo.px_open(data[s], t)]
                before = P[c].cash
                P[c].trade_names(data, t, sv, {}, prev)
                cash = P[c].cash - before
                val = P[c].value_at(data, t, prev)
                if cash > 0 and mo.px_open(idx, t):
                    P[c].trade_names(data, t, [], {mo.SPX: cash / val / (1 + slip)}, prev) if mo.SPX not in P[c].sh else _add_spx(P[c], data, t, cash, slip)
                stops[c] += len(sv); sells[c] = []
                for s in sv: peak[c].pop(s, None)
        if k > 0:
            cu.append(U.value(data, t))
            for c in cfg: cv[c].append(P[c].value(data, t))
        if k >= len(cal) - 1: continue
        for c in cfg:                                   # loss-cap checks at the close
            cap = c.split("_")[2]
            if cap == "none": continue
            for s in list(peak[c]):
                b = data[s]; i = bisect.bisect_right(b["d"], t) - 1
                if i < 0 or b["d"][i] != t: continue
                px = b["c"][i]; peak[c][s] = max(peak[c][s], px)
                hit = (cap == "t15" and px <= 0.85 * peak[c][s]) or (cap == "t25" and px <= 0.75 * peak[c][s]) or \
                      (cap == "sma" and i >= 50 and px < sum(b["c"][i - 49:i + 1]) / 50)
                if hit and s not in sells[c]: sells[c].append(s)
        m_end = k == 0 or cal[k + 1][:7] != t[:7]
        mid = t[8:] <= "15" and cal[k + 1][8:] > "15" and cal[k + 1][:7] == t[:7]
        if not (m_end or mid): continue
        if m_end or names is None: names = dips.universe(data, t)
        rs = mo.residual_scores(data, idx, t, names); top = sorted(rs, key=lambda x: -rs[x])[:20]
        n = len(top); sc = mo.vol_scale([E] + cu)
        tg = {}
        for c in cfg:
            e, w, _ = c.split("_")
            x = sc if e == "v25" else 1.0
            ws = [1.0] * n if w == "eq" else [float(n - r) for r in range(n)]
            tot = sum(ws)
            d = {s: x * wi / tot for s, wi in zip(top, ws)}
            if x < 1: d[mo.SPX] = 1 - x
            tg[c] = d
        pend = (cal[k + 1], {s: 1.0 / n for s in top}, tg)
    od = os.path.join(a.out_dir, "aggro"); os.makedirs(od, exist_ok=True)
    i0 = mo.px_close(idx, cal[0])
    with open(os.path.join(od, "equity.csv"), "w", newline="") as fh:
        w = csv.writer(fh); w.writerow(["date"] + cfg + ["spx_scaled"]); w.writerow([cal[0]] + [E] * len(cfg) + [E])
        for j, d in enumerate(cal[1:]):
            w.writerow([d] + [round(cv[c][j], 2) for c in cfg] + [round(E * mo.px_close(idx, d) / i0, 2)])
    with open(os.path.join(od, "realized.csv"), "w", newline="") as fh:
        w = csv.writer(fh); w.writerow(["strategy", "year", "short_term_gain", "long_term_gain"])
        for c in cfg:
            for y in sorted(P[c].realized): w.writerow([c, y] + [round(x, 2) for x in P[c].realized[y]])
    print("loss-cap sales:", ", ".join("%s %d" % (c, stops[c]) for c in cfg if stops[c]))


def _add_spx(p, data, t, cash, slip):
    o = mo.px_open(data[mo.SPX], t); amt = cash / (1 + slip)
    p._book(mo.SPX, amt / o, o, amt * slip, t); p.cash -= amt * (1 + slip); p.traded += amt; p.costs += amt * slip
    p.sh[mo.SPX] += amt / o


if __name__ == "__main__":
    main()
