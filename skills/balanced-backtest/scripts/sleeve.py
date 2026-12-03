#!/usr/bin/env python3
"""res_spx + a dip sleeve (exploratory, PREREGISTERED.md Addendum 17). Python 3.8+.

  py sleeve.py [--out-dir trader] [--start 2022-11-30] [--end 2026-11-20] [--sleeve 0.2]
  then: py aftertax.py --file trader\\sleeve\\equity.csv --only res_spx,res_dip,spx_scaled

res_spx: the current strategy on 100% of the money.
res_dip: (1 - sleeve) runs res_spx; the sleeve buys dips in momentum leaders (top 100 residual momentum at the prior month-end that
fell 10%+ over 5 sessions) at the next open, 5 slots of 1/5 of the sleeve each, sells the moment it is +5% (daily high) or at the close
20 sessions after entry. Sleeve money not in a dip sits in the S&P. Taxes: every sale is booked (tax lots), so aftertax.py works.
"""
import argparse, bisect, csv, os, sys
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import momentum as mo, dips

TP, HOLD, SLOTS, DROP, LEAD = 0.05, 20, 5, -0.10, 100


def sell(p, s, q, px, u):
    tv = q * px; c = tv * p.slip
    p._book(s, -q, px, c, u); p.cash += tv - c; p.traded += tv; p.costs += c
    p.sh[s] -= q
    if p.sh[s] <= 1e-12: p.sh.pop(s)


def buy(p, s, amt, px, u):
    amt = min(amt, p.cash / (1 + p.slip))
    if amt <= 0: return 0.0
    q = amt / px; c = amt * p.slip
    p._book(s, q, px, c, u); p.cash -= amt + c; p.traded += amt; p.costs += c
    p.sh[s] = p.sh.get(s, 0.0) + q
    return q


def main(argv=None):
    ap = argparse.ArgumentParser(); ap.add_argument("--out-dir", default="trader")
    ap.add_argument("--start", default="2022-11-30"); ap.add_argument("--end", default="2026-11-20"); ap.add_argument("--sleeve", type=float, default=0.2)
    a = ap.parse_args(argv)
    data, idx = dips.load(a.out_dir); data[mo.SPX] = idx
    cal = [d for d in idx["d"] if a.start <= d <= a.end]
    E, slip = 10000.0, 0.0005
    full, core, unsc = mo.Port(E, slip), mo.Port(E * (1 - a.sleeve), slip), mo.Port(E, slip)
    sl = mo.Port(E * a.sleeve, slip)
    cf, cc, cu, cs = [], [], [], []
    pending, lead, names, open_, last = None, set(), [], {}, {}
    nd = hit = 0
    for k, t in enumerate(cal):
        if pending and pending[0] == t:
            for p, tg in zip((full, core, unsc), pending[1]):
                p.rebalance(data, t, cal[k - 1], tg)
            pending = None
        # sleeve: entries at the open (sell S&P as needed), then take-profit / time exits during the day
        for s in [s for s, v in open_.items() if v.get("todo")]:
            o = mo.px_open(data[s], t)
            if o is None or len(open_) > SLOTS:
                open_.pop(s); continue
            val = sl.cash + sum(q * (mo.px_open(data[x], t) or mo.px_close(data[x], cal[k - 1])) for x, q in sl.sh.items())
            amt = val / SLOTS
            io = mo.px_open(idx, t)
            if sl.cash < amt * (1 + slip) and mo.SPX in sl.sh and io:
                sell(sl, mo.SPX, min(sl.sh[mo.SPX], (amt * (1 + slip) - sl.cash) / io / (1 - slip) + 1e-9), io, t)
            q = buy(sl, s, amt, o, t)
            if q <= 0: open_.pop(s); continue
            open_[s] = {"k": k, "px": o, "q": q}; nd += 1
        for s, v in list(open_.items()):
            b = data[s]; i = bisect.bisect_left(b["d"], t)
            if i >= len(b["d"]) or b["d"][i] != t: continue
            tgt = v["px"] * (1 + TP)
            if b["h"][i] >= tgt:
                sell(sl, s, v["q"], max(b["o"][i], tgt) if v["k"] < k else tgt, t); open_.pop(s); hit += 1
            elif k - v["k"] >= HOLD - 1:
                sell(sl, s, v["q"], b["c"][i], t); open_.pop(s)
        ic = mo.px_close(idx, t)
        if sl.cash > 1 and ic:                      # idle sleeve cash back into the S&P at the close
            buy(sl, mo.SPX, sl.cash / (1 + slip) - 0.01, ic, t)
        if k > 0:
            cf.append(full.value(data, t)); cc.append(core.value(data, t)); cu.append(unsc.value(data, t)); cs.append(sl.value(data, t))
        if k == 0 or cal[k - 1][:7] != t[:7] or not names:
            m = cal[k - 1] if k else t
            names = dips.universe(data, m)
            rs = mo.residual_scores(data, idx, m, names); r = sorted(rs, key=lambda x: -rs[x])
            lead = set(r[:LEAD]); top = r[:20]
        if k < len(cal) - 1:
            for s in lead:
                r5 = dips.ret5(data[s], t)
                if r5 is not None and r5 <= DROP and s not in open_ and k - last.get(s, -99) >= HOLD and len(open_) < SLOTS:
                    open_[s] = {"todo": True}; last[s] = k
        if k < len(cal) - 1 and (k == 0 or cal[k + 1][:7] != t[:7]):
            sc = mo.vol_scale([E] + cu)
            tu = {s: 1.0 / len(top) for s in top}
            tf = {s: sc / len(top) for s in top}
            if sc < 1: tf[mo.SPX] = 1 - sc
            pending = (cal[k + 1], (tf, dict(tf), tu))
    od = os.path.join(a.out_dir, "sleeve"); os.makedirs(od, exist_ok=True)
    i0 = mo.px_close(idx, cal[0])
    with open(os.path.join(od, "equity.csv"), "w", newline="") as f:
        w = csv.writer(f); w.writerow(["date", "res_spx", "res_dip", "dip_sleeve_x5", "spx_scaled"])
        w.writerow([cal[0], E, E, E, E])
        for i, d in enumerate(cal[1:]):
            w.writerow([d, round(cf[i], 2), round(cc[i] + cs[i], 2), round(cs[i] / a.sleeve, 2), round(E * mo.px_close(idx, d) / i0, 2)])
    with open(os.path.join(od, "realized.csv"), "w", newline="") as f:
        w = csv.writer(f); w.writerow(["strategy", "year", "short_term_gain", "long_term_gain"])
        ys = sorted(set(full.realized) | set(core.realized) | set(sl.realized))
        for y in ys:
            w.writerow(["res_spx", y] + [round(x, 2) for x in full.realized.get(y, [0, 0])])
            c1, c2 = core.realized.get(y, [0, 0]), sl.realized.get(y, [0, 0])
            w.writerow(["res_dip", y, round(c1[0] + c2[0], 2), round(c1[1] + c2[1], 2)])
            w.writerow(["dip_sleeve_x5", y] + [round(x / a.sleeve, 2) for x in c2])
    print("dip trades %d, hit +5%% %.0f%%" % (nd, 100 * hit / max(1, nd)))


if __name__ == "__main__":
    main()
