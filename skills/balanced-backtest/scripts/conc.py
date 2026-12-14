#!/usr/bin/env python3
"""Concentrated stock-level bull sleeve with a monthly stop (SHADOW ONLY, PREREGISTERED.md Addendum 23). Python 3.8+.

  py conc.py --out-dir trader10 --start 2017-11-30 --end 2026-11-20 --core-file trader10\\grid\\equity.csv [--half 2022-11-30]
Writes <out-dir>/conc/equity.csv and report.txt. Sleeves: c5, c5_stop, c10_stop (see the addendum); combined = 90% core + 10% sleeve.
"""
import argparse, csv, datetime as dt, os, sys
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import momentum as mo, dips
from bullbear import stats as _stats, after_tax

DEFAULT = "c5,c5_stop,c10_stop"          # Addendum 23; Addendum 24 adds names like c7_h_stop (h = month-end + mid-month, m = month-end)


def parse(names):
    out = {}
    for c in names.split(","):
        p = c.split("_")
        freq = p[1] if len(p) > 1 and p[1] in ("w", "h", "m") else "w"
        out[c] = (int(p[0][1:]), c.endswith("_stop"), freq)
    return out
STOP = 0.10


def week(t):
    return dt.date.fromisoformat(t).isocalendar()[:2]


def stats(d, v, half):
    k = next(i for i, x in enumerate(d) if x >= half)
    s = _stats(d, v)
    s["h1"], s["h2"] = v[k] / v[0] - 1, v[-1] / v[k] - 1
    return s


def main(argv=None):
    ap = argparse.ArgumentParser(); ap.add_argument("--out-dir", default="trader10")
    ap.add_argument("--start", default="2017-11-30"); ap.add_argument("--end", default="2026-11-20")
    ap.add_argument("--core-file"); ap.add_argument("--core-col", default="r20_h"); ap.add_argument("--half", default="2022-11-30")
    ap.add_argument("--tax", type=float, default=0.33)
    ap.add_argument("--configs", default=DEFAULT); ap.add_argument("--weights", default="0.1")
    ap.add_argument("--name", default="conc")
    a = ap.parse_args(argv)
    CFG = parse(a.configs); WTS = [float(x) for x in a.weights.split(",")]
    data, idx = dips.load(a.out_dir)
    cal = [d for d in idx["d"] if a.start <= d <= a.end]
    E, slip = 10000.0, 0.0005
    P = {c: mo.Port(E, slip) for c in CFG}
    cv = {c: [E] for c in CFG}
    pend, ms, stopped, nstops = {}, {c: E for c in CFG}, {c: False for c in CFG}, {c: 0 for c in CFG}
    names = None
    for k, t in enumerate(cal):
        prev = cal[k - 1] if k else t
        for c in CFG:
            if c in pend and pend[c][0] == t:
                P[c].rebalance(data, t, prev, pend[c][1]); del pend[c]
        if k > 0:
            if t[:7] != prev[:7]:
                for c in CFG:
                    ms[c], stopped[c] = cv[c][-1], False
            for c in CFG:
                cv[c].append(P[c].value(data, t))
        if k >= len(cal) - 1:
            continue
        nxt = cal[k + 1]
        for c, (n, stop, _) in CFG.items():            # monthly stop at the close -> sell at the next open
            if stop and not stopped[c] and P[c].sh and cv[c][-1] <= ms[c] * (1 - STOP):
                stopped[c] = True; nstops[c] += 1; pend[c] = (nxt, {})
        m_end = nxt[:7] != t[:7]
        if names is None or m_end:
            names = dips.universe(data, t)
        wk = week(nxt) != week(t) or k == 0
        mid = t[8:] <= "15" and nxt[8:] > "15" and not m_end
        due = {"w": wk, "h": m_end or mid or k == 0, "m": m_end or k == 0}
        if not any(due[f] for _, _, f in CFG.values()):
            continue
        rs = mo.residual_scores(data, idx, t, names); r = sorted(rs, key=lambda x: -rs[x])
        for c, (n, stop, f) in CFG.items():
            if not due[f]:
                continue
            if stopped[c] and not m_end:                # stays in cash for the rest of the month
                continue
            pend[c] = (nxt, {s: 1.0 / n for s in r[:n]})
    od = os.path.join(a.out_dir, a.name); os.makedirs(od, exist_ok=True)
    cols = {c: cv[c] for c in CFG}
    rows, lines = [], []
    core = None
    if a.core_file:
        cr = {r["date"]: float(r[a.core_col]) for r in csv.DictReader(open(a.core_file))}
        core = [cr[d] / cr[cal[0]] * E for d in cal]
        cols["core"] = core
        for wt in WTS:
            for c in CFG:
                cols["core%d_%s" % (round(100 * (1 - wt)), c)] = [(1 - wt) * x + wt * y for x, y in zip(core, cv[c])]
    i0 = mo.px_close(idx, cal[0]); cols["spx"] = [E * mo.px_close(idx, d) / i0 for d in cal]
    with open(os.path.join(od, "equity.csv"), "w", newline="") as f:
        w = csv.writer(f); ks = list(cols); w.writerow(["date"] + ks)
        for i, d in enumerate(cal):
            w.writerow([d] + [round(cols[x][i], 2) for x in ks])
    lines.append("Addendum 23/24: concentrated bull sleeve, %s -> %s, halves split %s, $10k each line" % (cal[0], cal[-1], a.half))
    lines.append("%-22s %9s %9s %9s %7s %8s %12s %6s" % ("line", "ret%", "half1%", "half2%", "sharpe", "maxdd%", "aftertax33%", "stops"))
    S = {}
    for x, v in cols.items():
        s = stats(cal, v, a.half); S[x] = s
        at = 100 * (after_tax(cal, v, a.tax) - 1)
        S[x]["at"] = at
        lines.append("%-22s %9.1f %9.1f %9.1f %7.3f %8.1f %12.1f %6s" % (x, 100 * s["ret"], 100 * s["h1"], 100 * s["h2"], s["sharpe"],
                     100 * s["maxdd"], at, nstops.get(x, "")))
    if core and "core90_c5_stop" in S:
        p, c0 = S["core90_c5_stop"], S["core"]
        checks = [("combined > core, full", p["ret"] > c0["ret"]), ("combined > core, half 1", p["h1"] > c0["h1"]),
                  ("combined > core, half 2", p["h2"] > c0["h2"]), ("combined Sharpe >= core", p["sharpe"] >= c0["sharpe"]),
                  ("c5_stop after 33% tax > core after 33% tax", S["c5_stop"]["at"] > c0["at"])]
        lines += ["", "PASS rule (primary core90_c5_stop):"] + ["  %-42s %s" % (n, "yes" if ok else "NO") for n, ok in checks]
        lines.append("  RESULT: %s" % ("PASS (paper-track only)" if all(ok for _, ok in checks) else "FAIL"))
    open(os.path.join(od, "report.txt"), "w").write("\n".join(lines) + "\n")
    print("\n".join(lines))


if __name__ == "__main__":
    main()
