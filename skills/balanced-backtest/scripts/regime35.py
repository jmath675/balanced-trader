#!/usr/bin/env python3
"""Addendum 35A: stock sleeves x new regime indicators next to the live core (EXPLORATORY). Python 3.8+, standard library only.

  py regime35.py run --out-dir trader10 --start 2017-11-30 --end 2026-11-20 --half 2022-11-30 --core trader10\\grid2\\equity.csv
  py regime35.py judge trader10\\regime35\\summary.csv trader\\regime35\\summary.csv --out trader\\research\\regime35
Needs %5EGSPC, %5EVIX, %5EDJI, HYG, IEF and the Select Sector SPDRs in <out-dir>/cache. Same engine, combiner and rule as Addendum 34.
"""
import argparse, bisect, csv, json, os, statistics, sys
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import momentum as mo
import regime_sleeves as rs

SECTORS = "XLK XLF XLE XLV XLI XLY XLP XLU XLB XLRE XLC".split()
SLEEVES = ["beta", "rev20", "lows52", "sect3"]
REGIMES = ["dd10", "dji10", "vixspike", "breadth30", "lows10", "dd10_turn", "dd10_vixfall", "credit"]


def load_json(p):
    if not os.path.exists(p):
        return None
    b = json.load(open(p)); return {k: b[k] for k in ("d", "o", "h", "l", "c", "v")}


def near_low(b, i, n=252, tol=0.02):
    return i is not None and i >= n - 1 and b["c"][i] <= (1 + tol) * min(b["c"][i - n + 1:i + 1])


def above_ma(b, i, n=200):
    return i is not None and i >= n - 1 and b["c"][i] > sum(b["c"][i - n + 1:i + 1]) / n


def last_i(b, t):
    """Index of the last bar on or before t (series like the Dow or VIX can miss a day the S&P has)."""
    return bisect.bisect_right(b["d"], t) - 1 if b else -1


def off_high(b, t, x):
    i = last_i(b, t)
    return i >= 0 and b["c"][i] <= (1 - x) * max(b["c"][max(0, i - 251):i + 1])


def flags_at(t, idx, vix, dji, hyg, ief, data, uni):
    ii = rs.at(idx, t); c = idx["c"]
    dd10 = c[ii] <= 0.9 * max(c[max(0, ii - 251):ii + 1])
    f = {"dd10": dd10, "dji10": off_high(dji, t, 0.10) if dji else False}
    vi = last_i(vix, t)
    f["vixspike"] = bool(vix) and vi >= 50 and vix["c"][vi] >= 1.5 * sum(vix["c"][vi - 50:vi]) / 50
    f["dd10_vixfall"] = dd10 and bool(vix) and vi >= 19 and vix["c"][vi] <= 0.8 * max(vix["c"][vi - 19:vi + 1])
    f["dd10_turn"] = dd10 and ii >= 9 and c[ii] > sum(c[ii - 9:ii + 1]) / 10
    n = ab = lo = 0
    for s in uni:
        b = data[s]; i = rs.at(b, t)
        if i is None:
            continue
        n += 1; ab += above_ma(b, i); lo += near_low(b, i)
    f["breadth30"] = n > 0 and ab < 0.30 * n
    f["lows10"] = n > 0 and lo >= 0.10 * n
    f["credit"] = False
    if hyg and ief:
        h, e = rs.at(hyg, t), rs.at(ief, t)
        if h is not None and e is not None and h >= 20 and e >= 20:
            r_now = hyg["c"][h] / ief["c"][e]; r_then = hyg["c"][h - 20] / ief["c"][e - 20]
            f["credit"] = r_now / r_then - 1 <= -0.02
    return f


def simulate(data, idx, cal, etfs, vix, dji, hyg, ief):
    """lows52 and sect3 books plus regime flags at each weekly signal (beta and rev20 come from regime_sleeves.simulate)."""
    allb = dict(data); allb.update(etfs); allb[mo.SPX] = idx
    P = {s: mo.Port(rs.E, rs.SLIP) for s in ("lows52", "sect3")}; cv = {s: [] for s in P}; pend = {}
    flags = {r: [] for r in REGIMES}; uni = []
    for k, t in enumerate(cal):
        prev = cal[k - 1] if k else t
        for s in P:
            if s in pend and pend[s][0] == t:
                P[s].rebalance(allb, t, prev, pend.pop(s)[1])
        for s in P:
            cv[s].append(P[s].value(allb, t))
        if k >= len(cal) - 1:
            continue
        nx = cal[k + 1]
        if k == 0 or nx[:7] != t[:7] or not uni:
            snap, dv = mo.snapshot(data, t), mo.dollar_volumes(data, t)
            uni = [x[0] for x in sorted(snap, key=lambda x: -dv.get(x[0], 0.0))][:500]
        if not rs.week_signal(cal, k):
            continue
        f = flags_at(t, idx, vix, dji, hyg, ief, data, uni)
        for r in REGIMES:
            flags[r].append(f[r])
        ew = lambda names: {s: 1.0 / len(names) for s in names} if names else {mo.SPX: 1.0}
        lows = [s for s in uni if near_low(data[s], rs.at(data[s], t))]
        bl = rs.betas(data, idx, t, lows)
        pend["lows52"] = (nx, ew(sorted(bl, key=lambda s: -bl[s])[:20]))
        elig = [s for s in etfs if (rs.at(etfs[s], t) or 0) >= 252]
        be = rs.betas(etfs, idx, t, elig)
        pend["sect3"] = (nx, ew(sorted(be, key=lambda s: -be[s])[:3]))
    return cv, flags


def cmd_run(a):
    import dips
    data, idx = dips.load(a.out_dir)
    c = lambda s: load_json(os.path.join(a.out_dir, "cache", s + ".json"))
    vix, dji, hyg, ief = c("%5EVIX"), c("%5EDJI"), c("HYG"), c("IEF")
    etfs = {s: c(s) for s in SECTORS if c(s)}
    cal = [d for d in idx["d"] if a.start <= d <= a.end]
    core = rs.load_core(a.core, cal)
    cv1, _, _, sig = rs.simulate(dict(data), idx, cal, vix, ["beta", "rev20"])
    mo._IDX_RET.clear()
    cv2, flags = simulate(data, idx, cal, etfs, vix, dji, hyg, ief)
    cv = {**cv1, **cv2}
    od = os.path.join(a.out_dir, "regime35"); os.makedirs(od, exist_ok=True)
    if a.dump:
        with open(os.path.join(od, "equity.csv"), "w", newline="") as fh:
            w = csv.writer(fh); w.writerow(["date", "core"] + SLEEVES)
            for i, d in enumerate(cal):
                w.writerow([d, round(core[i], 2)] + [round(cv[s][i], 2) for s in SLEEVES])
    with open(os.path.join(od, "regimes.csv"), "w", newline="") as fh:
        w = csv.writer(fh); w.writerow(["date"] + REGIMES)
        for j, k in enumerate(sig):
            w.writerow([cal[k]] + [int(flags[r][j]) for r in REGIMES])
    cs = {"full": rs.seg_stats(cal, core), "h1": rs.seg_stats(cal, core, None, a.half), "h2": rs.seg_stats(cal, core, a.half)}
    L = ["Addendum 35A: %s -> %s, halves split %s; loaded VIX %s, Dow %s, HYG/IEF %s, sector funds %d" % (
        cal[0], cal[-1], a.half, bool(vix), bool(dji), bool(hyg and ief), len(etfs)), "",
        "Regime-on share of weekly signals: " + ", ".join("%s %.0f%%" % (r, 100.0 * sum(flags[r]) / len(sig)) for r in REGIMES), "",
        "core %.1f%% (h1 %.1f, h2 %.1f) Sharpe %.3f maxDD %.1f%%" % (100 * cs["full"]["ret"], 100 * cs["h1"]["ret"], 100 * cs["h2"]["ret"],
                                                                  cs["full"]["sharpe"], 100 * cs["full"]["dd"])]
    for s in cv2:
        f = rs.seg_stats(cal, cv[s]); L.append("sleeve %s alone %.1f%% Sharpe %.3f maxDD %.1f%%" % (s, 100 * f["ret"], f["sharpe"], 100 * f["dd"]))
    L += ["", "  %-20s %8s %8s %8s %7s %7s  %s" % ("sleeve.regime", "ret%", "half1%", "half2%", "sharpe", "maxdd%", "weekly sleeve-core when on")]
    rows, ex = [], {}
    for s in SLEEVES:
        for r in REGIMES:
            cb = rs.combine(core, cv[s], sig, flags[r], rs.PRIMARY_W)
            f, h1, h2 = rs.seg_stats(cal, cb), rs.seg_stats(cal, cb, None, a.half), rs.seg_stats(cal, cb, a.half)
            n, m, lo, hi = rs.weekly_diag(core, cv[s], sig, flags[r])
            ex["%s.%s" % (s, r)] = rs.daily_excess(cb, core)
            rows.append({"line": "%s.%s" % (s, r), "w": rs.PRIMARY_W, "ret": f["ret"], "h1": h1["ret"], "h2": h2["ret"], "sharpe": f["sharpe"],
                         "dd": f["dd"], "core_ret": cs["full"]["ret"], "core_h1": cs["h1"]["ret"], "core_h2": cs["h2"]["ret"],
                         "core_sharpe": cs["full"]["sharpe"], "core_dd": cs["full"]["dd"], "on_weeks": n, "diag_mean": m, "diag_lo": lo, "diag_hi": hi})
            L.append("  %-20s %8.1f %8.1f %8.1f %7.3f %7.1f  %s" % (rows[-1]["line"], 100 * f["ret"], 100 * h1["ret"], 100 * h2["ret"],
                     f["sharpe"], 100 * f["dd"], "%d %+.2f [%+.2f, %+.2f]" % (n, 100 * m, 100 * lo, 100 * hi) if m is not None else "%d" % n))
    sd = lambda x: (sum(x) / len(x)) / statistics.pstdev(x) if len(x) > 1 and statistics.pstdev(x) > 0 else 0.0
    trial = [sd(x) for x in ex.values()]
    for row in rows:
        e = ex[row["line"]]
        row["dsr36"] = rs.deflated_sharpe(e, trial, 32) if any(e) else None     # column names kept from Addendum 34: N = 32 here
        row["dsr136"] = rs.deflated_sharpe(e, trial, 168) if any(e) else None   # and N = 168
    keys = list(rows[0].keys())
    with open(os.path.join(od, "summary.csv"), "w", newline="") as fh:
        w = csv.DictWriter(fh, keys); w.writeheader()
        for row in rows:
            w.writerow({k: (round(v, 6) if isinstance(v, float) else v) for k, v in row.items()})
    open(os.path.join(od, "report.txt"), "w").write("\n".join(L) + "\n")
    print("\n".join(L))


def cmd_judge(a):
    rs.cmd_judge(argparse.Namespace(ten=a.ten, five=a.five, out=a.out))
    rd = lambda p: {r["line"]: r for r in csv.DictReader(open(p))}
    A, B = rd(a.ten), rd(a.five)
    L = ["", "Improvement on Addendum 34 (also beats the same sleeve's dd10 version over full 10y AND 5y); DSR columns are N=32 / N=168:"]
    for line in A:
        s = line.split(".")[0]; ref = s + ".dd10"
        if line == ref or line not in B:
            continue
        better = float(A[line]["ret"]) > float(A[ref]["ret"]) and float(B[line]["ret"]) > float(B[ref]["ret"])
        L.append("  %-20s %s" % (line, "beats dd10" if better else ""))
    open(os.path.join(a.out, "verdict.txt"), "a").write("\n".join(L) + "\n")
    print("\n".join(L))


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run"); r.add_argument("--out-dir", default="trader10"); r.add_argument("--start", default="2017-11-30")
    r.add_argument("--end", default="2026-11-20"); r.add_argument("--half", default="2022-11-30"); r.add_argument("--core", required=True)
    r.add_argument("--dump", action="store_true", help="also write regime35/equity.csv (date, core, sleeves)")
    j = sub.add_parser("judge"); j.add_argument("ten"); j.add_argument("five"); j.add_argument("--out", default="trader/research/regime35")
    a = ap.parse_args(argv)
    (cmd_run if a.cmd == "run" else cmd_judge)(a)


if __name__ == "__main__":
    main()
