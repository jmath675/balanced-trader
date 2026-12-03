#!/usr/bin/env python3
"""Investor-buy overlay on res_spx (pre-registered: PREREGISTERED.md, Addendum 12). SHADOW ONLY. Python 3.8+.

  py overlay.py        # needs trader/momentum/equity.csv (momentum.py), trader/insiders/purchases.csv, trader/congress/trades.csv

When a stock that res_spx holds (top 20 by residual momentum at the last month-end) gets an "investor" buy, we add an extra
tranche of 3% of the portfolio, bought at the next open with money taken from the S&P. Only that tranche is ever sold by this rule;
the momentum shares are untouched. The tranche is sold at the first close 10%+ above its entry, or after 63 sessions, or at the
month-end where momentum drops the stock, whichever comes first. One tranche per stock at a time, at most 5 open (15%).
  insider: a Director/Officer open-market purchase of $100k+ (Form 4, by filing date)
  house:   a House purchase by a member whose last-365-day record (5+ scored buys) beat the S&P on average (by filing date)
  both:    either signal
  control: a tranche in every held stock on the first session of each month (same exits): is the signal better than no signal?
Not financial advice.
"""
import argparse, bisect, csv, os, statistics as S, sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import momentum as mo
import dips
import congress as cg

SIZE, TAKE, MAXHOLD, MAXOPEN, MIN_INS, TOPN = 0.03, 0.10, 63, 5, 100000.0, 20
ST_TAX = 0.33


def held_by_month(data, idx, cal):
    out, cur = {}, None
    for k, t in enumerate(cal):
        if k and cal[k - 1][:7] != t[:7]:
            names = dips.universe(data, cal[k - 1])
            rs = mo.residual_scores(data, idx, cal[k - 1], names)
            cur = set(sorted(rs, key=lambda s: -rs[s])[:TOPN])
        out[k] = cur
    return out


def signals(a, data, idx, cal):
    sig = {"insider": {}, "house": {}}
    for r in csv.DictReader(open(os.path.join(a.out_dir, "insiders", "purchases.csv"))):
        rel = r["relationship"]
        if r["ticker"] in data and r["filed"] and ("Director" in rel or "Officer" in rel) and float(r["value"] or 0) >= MIN_INS:
            e = bisect.bisect_right(cal, r["filed"])
            if e < len(cal):
                sig["insider"].setdefault(e, set()).add(r["ticker"])
    tr = cg.load_trades(os.path.join(a.out_dir, "congress", "trades.csv"), data, cal)
    xs = [cg.excess(t, data, idx, cal) for t in tr]
    cache = {}
    for t in tr:
        k = t["entry"] - 1
        if k not in cache:
            cache[k] = cg.scores_at(tr, k, cal, xs)
        sc = cache[k].get(t["member"])
        if sc and sc[0] > 0:
            sig["house"].setdefault(t["entry"], set()).add(t["ticker"])
    sig["both"] = {e: sig["insider"].get(e, set()) | sig["house"].get(e, set()) for e in set(sig["insider"]) | set(sig["house"])}
    sig["control"] = {k: None for k in range(1, len(cal)) if cal[k - 1][:7] != cal[k][:7]}
    return sig


def simulate(name, sigs, held, data, idx, cal, base, slip):
    open_, done, pnl = {}, [], [0.0] * len(cal)       # pnl[k]: cumulative sleeve profit in dollars (vs keeping the money in the S&P)
    acc = 0.0
    for k in range(1, len(cal)):
        t = cal[k]
        h = held[k] or set()
        for s, p in list(open_.items()):            # exits at the close
            c, ic = mo.px_close(data[s], t), mo.px_close(idx, t)
            if c is None or ic is None:
                continue
            month_drop = k + 1 < len(cal) and cal[k + 1][:7] != t[:7] and s not in (held.get(k + 1) or set())
            if c >= p["px"] * (1 + TAKE) or k - p["k"] >= MAXHOLD - 1 or month_drop:
                x = (c * (1 - slip) / p["px"]) - (ic / p["ix"])
                acc += p["amt"] * x
                done.append((cal[p["k"]][:7], x, k - p["k"] + 1, s))
                del open_[s]
        todays = sigs.get(k, set())
        cand = sorted(h) if todays is None else sorted(s for s in todays if s in h)
        for s in cand:                              # entries at the open
            if s in open_ or len(open_) >= MAXOPEN:
                continue
            o, io = mo.px_open(data[s], t), mo.px_open(idx, t)
            if o and io:
                open_[s] = {"k": k, "px": o * (1 + slip), "ix": io, "amt": SIZE * base[k - 1]}
        pnl[k] = acc
    return done, pnl


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out-dir", default="trader")
    ap.add_argument("--slippage-pct", type=float, default=0.05)
    a = ap.parse_args(argv)
    data, idx = dips.load(a.out_dir)
    data[mo.SPX] = idx
    rows = list(csv.DictReader(open(os.path.join(a.out_dir, "momentum", "equity.csv"))))
    cal = [r["date"] for r in rows]
    base = [float(r["res_spx"]) for r in rows]
    held = held_by_month(data, idx, cal)
    sig = signals(a, data, idx, cal)
    bsg = mo.seg(cal[1:], base[1:], base[0], None, None)
    lines = ["INVESTOR-BUY OVERLAY ON res_spx, Addendum 12 (shadow) | %s -> %s | tranche %d%%, take profit +%d%%, max %d sessions, max %d open"
             % (cal[0], cal[-1], 100 * SIZE, 100 * TAKE, MAXHOLD, MAXOPEN),
             "%-9s %8s %7s %7s | tranches | avg tranche excess vs S&P [95%% interval by month] | hit | avg days | after-tax return*" % ("overlay", "return", "Sharpe", "maxDD"),
             "%-9s %7.1f%% %7.2f %6.1f%% |" % ("none", 100 * bsg["ret"], bsg["sharpe"], 100 * bsg["dd"])]
    ok = {}
    for n in ("insider", "house", "both", "control"):
        done, pnl = simulate(n, sig[n], held, data, idx, cal, base, a.slippage_pct / 100)
        curve = [b + p for b, p in zip(base, pnl)]
        sg = mo.seg(cal[1:], curve[1:], curve[0], None, None)
        months = {}
        for m, x, _, _ in done:
            months.setdefault(m, []).append(x)
        ci = mo.mx.boot_mean([S.mean(v) for v in months.values()], 2000, 1) if months else {"lo": 0, "hi": 0}
        mean = S.mean(x for _, x, _, _ in done) if done else 0.0
        at = (curve[-1] - pnl[-1] * ST_TAX) / curve[0] - 1          # sleeve profit taxed as short-term; base untaxed here
        ok[n] = (ci, sg, mean)
        lines.append("%-9s %7.1f%% %7.2f %6.1f%% | %8d | %+.2f%% [%+.2f%%, %+.2f%%] | %d%% | %.0f | sleeve adds %+.1f%% pre-tax, %+.1f%% after 33%%"
                     % (n, 100 * sg["ret"], sg["sharpe"], 100 * sg["dd"], len(done), 100 * mean, 100 * ci["lo"], 100 * ci["hi"],
                        100 * sum(x > 0 for _, x, _, _ in done) / max(1, len(done)), S.mean(d for _, _, d, _ in done) if done else 0,
                        100 * pnl[-1] / curve[0], 100 * pnl[-1] * (1 - ST_TAX) / curve[0]))
    for n in ("insider", "house", "both"):
        ci, sg, mean = ok[n]
        p = ci["lo"] > 0 and sg["sharpe"] >= bsg["sharpe"] and mean > ok["control"][2]
        lines.append("%s pass (interval above zero AND Sharpe >= no overlay AND beats control): %s" % (n, "PASS" if p else "NOT PASSED"))
    lines.append("* sleeve profit after a 33% short-term tax; the base res_spx is shown pre-tax in every row")
    od = os.path.join(a.out_dir, "overlay"); os.makedirs(od, exist_ok=True)
    open(os.path.join(od, "report.txt"), "w").write("\n".join(lines) + "\n")
    print("\n".join(lines))


if __name__ == "__main__":
    main()
