#!/usr/bin/env python3
"""Capped bull/bear satellite sleeves next to the core (SHADOW ONLY, PREREGISTERED.md Addendum 22). Python 3.8+, standard library only.

  py bullbear.py                                   # 5 years: core + S&P from trader\\momentum\\equity.csv
  py bullbear.py --cache trader10\\cache --start 2017-11-30 --core-file trader10\\grid\\equity.csv --core-col r20_h
                                                   # 10 years: S&P from the price cache (needs ^GSPC there); core from any equity file
                                                   # (no --core-file: the core is the S&P itself)
Writes <out>/report.txt, summary.csv and equity.csv (default out: trader\\bullbear).

Sleeves (each its own bucket, never topped up by the core, so the lifetime cap is its bankroll):
  bull: 3x long S&P fund when the S&P closes above its 50-day average AND is up over 20 sessions; else cash.
  bear: 3x inverse S&P fund when it closes below its 50-day average AND is down over 20 sessions; else cash.
  *_always: the same fund all the time (controls).
Monthly stop: once a sleeve closes L below its value at the start of the month it sits in cash until the next month.
Close-only model: the signal at day t's close sets the position held over day t+1; stops fill at the close that breaches them.
Not advice. Leveraged/inverse funds are blocked by the pack's normal rules; this is research only.
"""
import argparse, csv, json, math, os

SPLIT = "2026-06-04"
LEV = {"bull": 3.0, "bear": -3.0, "bull_always": 3.0, "bear_always": -3.0}
SMA_N, MOM_N = 50, 20


def load(a):
    """-> dates (full history), closes, window start index, core values aligned to dates (None outside the core file)."""
    if a.cache:
        p = os.path.join(a.cache, "%5EGSPC.json")
        if not os.path.exists(p):
            p = os.path.join(a.cache, "^GSPC.json")
        b = json.load(open(p))
        d, c = b["d"], b["c"]
        core = None
        if a.core_file:
            rows = {r["date"]: float(r[a.core_col]) for r in csv.DictReader(open(a.core_file)) if r.get(a.core_col)}
            core = [rows.get(x) for x in d]
    else:
        rows = list(csv.DictReader(open(a.equity_file)))
        d = [r["date"] for r in rows]
        c = [float(r[a.index_col]) for r in rows]
        core = [float(r[a.core_col]) for r in rows]
    end = a.end or d[-1]
    keep = [i for i, x in enumerate(d) if x <= end]
    d, c = d[:keep[-1] + 1], c[:keep[-1] + 1]
    if core is not None:
        core = core[:len(d)]
    s0 = next(i for i, x in enumerate(d) if x >= a.start)
    return d, c, s0, core


def signal(kind, c, i):
    if kind.endswith("_always"):
        return True
    if i < max(SMA_N, MOM_N):
        return False
    sma = sum(c[i - SMA_N + 1:i + 1]) / SMA_N
    mom = c[i] / c[i - MOM_N] - 1
    return (c[i] > sma and mom > 0) if kind == "bull" else (c[i] < sma and mom < 0)


def sleeve(kind, d, c, s0, cap, a):
    """Value path of 1.0 invested at the close of d[s0]; plus stats."""
    lev = LEV[kind]
    val, held, ms, stopped = 1.0, False, 1.0, None
    out, trades, stops, days_in, worst_over = [1.0], 0, 0, 0, 0.0
    held = signal(kind, c, s0)
    if held:
        val *= 1 - a.slip; trades += 1
    for i in range(s0 + 1, len(d)):
        if d[i][:7] != d[i - 1][:7]:
            ms, stopped = val, None
        if held:
            r = c[i] / c[i - 1] - 1 + a.div / 252
            val *= 1 + lev * r + (1 - lev) * a.rf / 252 - a.fee / 252
            days_in += 1
        else:
            val *= 1 + a.rf / 252
        if held and val <= ms * (1 - cap):
            worst_over = min(worst_over, val / ms - 1 + cap)
            stops += 1; stopped = d[i][:7]
        want = signal(kind, c, i) and stopped != d[i][:7] and val > 0
        if want != held:
            val *= 1 - a.slip; trades += 1; held = want
        out.append(max(val, 0.0))
    return out, {"trades": trades, "stops": stops, "days_in": days_in, "worst_overshoot_pct": round(100 * worst_over, 2)}


def stats(d, v):
    r = [v[i] / v[i - 1] - 1 for i in range(1, len(v)) if v[i - 1] > 0]
    m = sum(r) / len(r); sd = math.sqrt(sum((x - m) ** 2 for x in r) / max(1, len(r) - 1))
    peak, dd = v[0], 0.0
    for x in v:
        peak = max(peak, x); dd = min(dd, x / peak - 1)
    k = next((i for i, x in enumerate(d) if x >= SPLIT), len(d) - 1)
    return {"ret": v[-1] / v[0] - 1, "before": v[k] / v[0] - 1, "after": v[-1] / v[k] - 1,
            "sharpe": m / sd * math.sqrt(252) if sd else 0.0, "maxdd": dd}


def after_tax(d, v, rate):
    """Sleeve alone: each year's net gain taxed short-term (losses carried forward); the tax leaves at year end."""
    tv, ys, carry = v[0], 0, 0.0
    for i in range(1, len(d)):
        if i == len(d) - 1 or d[i + 1][:4] != d[i][:4]:
            new = tv * (v[i] / v[ys]) if v[ys] > 0 else 0.0
            gain = new - tv + carry
            carry = min(0.0, gain)
            tv, ys = new - (rate * gain if gain > 0 else 0.0), i
    return tv / v[0]


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--equity-file", default=os.path.join("trader", "momentum", "equity.csv"))
    ap.add_argument("--index-col", default="spx_scaled"); ap.add_argument("--core-col", default="res_spx")
    ap.add_argument("--cache"); ap.add_argument("--core-file")
    ap.add_argument("--start", default="2022-11-30"); ap.add_argument("--end")
    ap.add_argument("--out", default=os.path.join("trader", "bullbear"))
    ap.add_argument("--equity", type=float, default=10000.0)
    ap.add_argument("--rf", type=float, default=0.04); ap.add_argument("--fee", type=float, default=0.01)
    ap.add_argument("--div", type=float, default=0.013); ap.add_argument("--slip", type=float, default=0.0005)
    ap.add_argument("--tax", type=float, default=0.33)
    a = ap.parse_args(argv)
    d, c, s0, core = load(a)
    W = d[s0:]
    spx = [x / c[s0] for x in c[s0:]]
    if core is None:
        corev = spx[:]
    else:
        cw = core[s0:]
        if any(x is None for x in cw):
            raise SystemExit("core file has no value for some dates in the window; pick --start/--end inside it")
        corev = [x / cw[0] for x in cw]
    paths, info = {}, {}
    for kind in LEV:
        for cap in (0.05, 0.10):
            paths[(kind, cap)], info[(kind, cap)] = sleeve(kind, d, c, s0, cap, a)
    rows, eqcols = [], {"date": W, "core": [a.equity * x for x in corev], "spx": [a.equity * x for x in spx]}

    def add(name, parts):
        v = [sum(w * p[i] for w, p in parts) * a.equity for i in range(len(W))]
        st = stats(W, v); rows.append([name] + [round(100 * st[k], 2) for k in ("ret", "before", "after")]
                                      + [round(st["sharpe"], 3), round(100 * st["maxdd"], 2), round(v[-1], 2)])
        return v, st

    _, core_st = add("core (res)", [(1.0, corev)]); add("S&P 500", [(1.0, spx)])
    combos = {}
    for b in (0.05, 0.10):
        for cap in (0.05, 0.10):
            for side in ("both", "bull", "bear"):
                ks = ["bull", "bear"] if side == "both" else [side]
                name = "%s_b%d_L%d" % (side, b * 100, cap * 100)
                combos[name] = add(name, [(1 - b * len(ks), corev)] + [(b, paths[(k, cap)]) for k in ks])
                if name == "both_b10_L10":
                    eqcols[name] = combos[name][0]
    add("always_b10_L10 (control)", [(0.8, corev), (0.1, paths[("bull_always", 0.10)]), (0.1, paths[("bear_always", 0.10)])])
    srows = []
    for (kind, cap), p in sorted(paths.items()):
        st = stats(W, p)
        srows.append([kind, int(cap * 100), round(100 * st["ret"], 2), round(100 * st["before"], 2), round(100 * st["after"], 2),
                      round(st["sharpe"], 3), round(100 * st["maxdd"], 2), round(100 * (after_tax(W, p, a.tax) - 1), 2)]
                     + [info[(kind, cap)][x] for x in ("trades", "stops", "days_in", "worst_overshoot_pct")])
    cash = (1 + a.rf / 252) ** (len(W) - 1) - 1
    # pass rule, primary config
    v, st = combos["both_b10_L10"]
    S = {k: stats(W, paths[(k, 0.10)])["ret"] for k in LEV}
    checks = [("combined > core, full", st["ret"] > core_st["ret"]), ("combined > core, before split", st["before"] > core_st["before"]),
              ("combined > core, after split", st["after"] > core_st["after"]), ("combined Sharpe >= core", st["sharpe"] >= core_st["sharpe"]),
              ("combined maxDD within 2 pts of core", st["maxdd"] >= core_st["maxdd"] - 0.02),
              ("bull > bull_always and > cash", S["bull"] > S["bull_always"] and S["bull"] > cash),
              ("bear > bear_always and > cash", S["bear"] > S["bear_always"] and S["bear"] > cash)]
    os.makedirs(a.out, exist_ok=True)
    H = ["config", "return_pct", "before_pct", "after_pct", "sharpe", "maxdd_pct", "end_value"]
    with open(os.path.join(a.out, "summary.csv"), "w", newline="") as f:
        w = csv.writer(f); w.writerow(H); w.writerows(rows)
    SH = ["sleeve", "cap_pct", "return_pct", "before_pct", "after_pct", "sharpe", "maxdd_pct", "after_tax_return_pct",
          "trades", "stops", "days_in", "worst_overshoot_pct"]
    with open(os.path.join(a.out, "sleeves.csv"), "w", newline="") as f:
        w = csv.writer(f); w.writerow(SH); w.writerows(srows)
    with open(os.path.join(a.out, "equity.csv"), "w", newline="") as f:
        w = csv.writer(f); ks = list(eqcols); w.writerow(ks)
        for i in range(len(W)):
            w.writerow([eqcols[k][i] if k == "date" else round(eqcols[k][i], 2) for k in ks])
    L = ["Addendum 22: capped bull/bear sleeves, %s -> %s (%d sessions), $%.0f, split %s" % (W[0], W[-1], len(W), a.equity, SPLIT),
         "Model: 3x fund = 3 x (S&P + %.1f%%/yr div) + (1-L) x %.1f%%/yr cash - %.1f%%/yr fee; %.2f%%/side; close-only, no taxes unless shown."
         % (100 * a.div, 100 * a.rf, 100 * a.fee, 100 * a.slip), "",
         "Combined books (core gets 1 - sleeves; sleeves never refilled):", "%-28s %8s %8s %8s %7s %8s %11s" % tuple(H)]
    L += ["%-28s %8.2f %8.2f %8.2f %7.3f %8.2f %11.2f" % tuple(r) for r in rows]
    L += ["", "Sleeves alone (1.0 invested; cash alone = %+.2f%%):" % (100 * cash),
          "%-12s %4s %8s %8s %8s %7s %8s %9s %6s %5s %6s %9s" % ("sleeve", "cap", "ret%", "before", "after", "sharpe", "maxdd", "aftertax", "trades", "stops", "days", "overshoot")]
    L += ["%-12s %4d %8.2f %8.2f %8.2f %7.3f %8.2f %9.2f %6d %5d %6d %9.2f" % tuple(r) for r in srows]
    L += ["", "PASS rule (primary both_b10_L10):"] + ["  %-40s %s" % (n, "yes" if ok else "NO") for n, ok in checks]
    L += ["  RESULT: %s" % ("PASS (paper-track only, then the 10-year run decides)" if all(ok for _, ok in checks) else "FAIL")]
    open(os.path.join(a.out, "report.txt"), "w").write("\n".join(L) + "\n")
    print("\n".join(L))


if __name__ == "__main__":
    main()
