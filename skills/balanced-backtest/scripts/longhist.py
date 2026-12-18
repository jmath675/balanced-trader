#!/usr/bin/env python3
"""Long history (1999-2026) with index and sector funds only (EXPLORATORY, PREREGISTERED.md Addendum 35B).
Python 3.8+, standard library only. Research only: never touches paper.py, auto.py, orders.py or the live account.

  py longhist.py fetch --dir trader_long
  py longhist.py run --dir trader_long --start 1999-12-01 --end 2026-11-20 --half 2013-01-01 --out trader/research/longhist35
Fetch: Yahoo range=max daily bars for ^GSPC ^DJI ^VIX and the 9 Select Sector SPDRs into <dir>/cache/<sym>.json (scan.fetch_bars).
Run writes report.txt, summary.csv (one row per sleeve.regime) and sectors.txt (descriptive sector table).

Baseline = 100% S&P price index. Book = 80% S&P + 20% sleeve when the regime is on, else 100% S&P (regime_sleeves.combine: decision at
the weekly signal close, applied one session later, 0.1% on money moved). Sleeves are weekly equal-weight books of sector funds (signal at
the week-end close, fill at the next open, 0.05% per side): sec_beta3 (3 highest 252-session betas), sec_loser3 (3 worst 20-session
returns), sec_all (all funds with a bar; control). Only funds with enough history are eligible (253+ bars for beta, 21+ for the 20-session
return); if none, the sleeve holds ^GSPC. Regimes (read at the signal close, data up to it only): dd10, dd20, dji10, vixspike (VIX >= 1.5x
its 50-session average, today included), dd10_turn (dd10 and S&P close > its 10-day average), dd10_vixfall (dd10 and VIX <= 0.8x its
20-session high). PASS = beats the S&P in both halves, Sharpe >= S&P, maxDD within 3 points, AND beats sec_all in the same regime (full).
"""
import argparse, csv, json, os, random, statistics, sys
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import momentum as mo
import regime_sleeves as rs

SECTORS = ["XLK", "XLF", "XLE", "XLV", "XLI", "XLY", "XLP", "XLU", "XLB"]
FETCH = ["%5EGSPC", "%5EDJI", "%5EVIX"] + SECTORS
SLEEVES = ["sec_beta3", "sec_loser3", "sec_all"]
REGIMES = ["dd10", "dd20", "dji10", "vixspike", "dd10_turn", "dd10_vixfall"]
W, N_TRIALS, AFTER = 0.2, 18, 8


def fetch_daily(scan, sym, cd):
    """Daily bars since 1993 via period1/period2 (Yahoo silently returns MONTHLY bars for range=max, which broke the first run)."""
    import datetime as _dt
    import marketdata
    b = marketdata.bars(sym, since="1993-01-01")           # committed data/ cache first, same window as the download below
    if b and len(b["d"]) > 1:
        n = sum(1 for d in b["d"] if d < "2026-12-01")
        bars = {k: v[:n] for k, v in b.items()}
        os.makedirs(cd, exist_ok=True); json.dump(bars, open(os.path.join(cd, sym + ".json"), "w"))
        return bars
    url = ("https://query1.finance.yahoo.com/v8/finance/chart/%s?period1=725846400&period2=%d&interval=1d&includePrePost=false"
           % (sym, int(_dt.datetime(2026, 12, 1).timestamp())))
    res = json.loads(scan.http_get(url))["chart"]["result"][0]
    q = res["indicators"]["quote"][0]; bars = {k: [] for k in ("d", "o", "h", "l", "c", "v")}
    for i, t in enumerate(res.get("timestamp") or []):
        vals = [q[k][i] for k in ("open", "high", "low", "close", "volume")]
        if any(v is None for v in vals):
            continue
        bars["d"].append(_dt.datetime.fromtimestamp(t, _dt.timezone.utc).strftime("%Y-%m-%d"))
        for k, v in zip(("o", "h", "l", "c", "v"), vals):
            bars[k].append(float(v))
    if len(bars["d"]) > 1 and (_dt.date.fromisoformat(bars["d"][1]) - _dt.date.fromisoformat(bars["d"][0])).days > 5:
        raise RuntimeError("not daily bars")
    os.makedirs(cd, exist_ok=True); json.dump(bars, open(os.path.join(cd, sym + ".json"), "w"))
    return bars


def cmd_fetch(a):
    sys.path.insert(0, os.path.join(HERE, "..", "..", "balanced-scanner", "scripts"))
    import scan
    cd = os.path.join(a.dir, "cache")
    for s in FETCH:
        try:
            b = fetch_daily(scan, s, cd)
            print("%-8s %6d bars %s -> %s" % (s, len(b["d"]), b["d"][0] if b["d"] else "-", b["d"][-1] if b["d"] else "-"))
        except Exception as e:
            print("%-8s FAILED: %s" % (s, e))


def load(d):
    cd = os.path.join(d, "cache")
    g = lambda s: json.load(open(os.path.join(cd, s + ".json"))) if os.path.exists(os.path.join(cd, s + ".json")) else None
    funds = {s: g(s) for s in SECTORS}
    return g("%5EGSPC"), g("%5EDJI"), g("%5EVIX"), {s: b for s, b in funds.items() if b}


def regime_flags(idx, dji, vix, t):
    """The six regime flags at the close of t, from bars dated <= t only."""
    ii = rs.at(idx, t)
    if ii is None:
        return {r: False for r in REGIMES}
    c = idx["c"]; dd = lambda lvl: c[ii] <= lvl * max(c[max(0, ii - 251):ii + 1])
    dd10 = dd(0.9)
    out = {"dd10": dd10, "dd20": dd(0.8), "dji10": False, "vixspike": False, "dd10_turn": False, "dd10_vixfall": False}
    j = rs.at(dji, t) if dji else None
    if j is not None:
        out["dji10"] = dji["c"][j] <= 0.9 * max(dji["c"][max(0, j - 251):j + 1])
    v = rs.at(vix, t) if vix else None
    if v is not None:
        if v >= 49:
            out["vixspike"] = vix["c"][v] >= 1.5 * sum(vix["c"][v - 49:v + 1]) / 50
        if dd10 and v >= 19:
            out["dd10_vixfall"] = vix["c"][v] <= 0.8 * max(vix["c"][v - 19:v + 1])
    if dd10 and ii >= 9:
        out["dd10_turn"] = c[ii] > sum(c[ii - 9:ii + 1]) / 10
    return out


def pick(funds, idx, t, sleeve):
    """Target weights for a sleeve at the close of t (eligible funds only; ^GSPC if none)."""
    if sleeve == "sec_beta3":
        sc = rs.betas(dict(funds), idx, t, list(funds)); names = sorted(sc, key=lambda s: (-sc[s], s))[:3]
    elif sleeve == "sec_loser3":
        sc = {}
        for s, b in funds.items():
            r = rs.ret_n(b, rs.at(b, t), 20)
            if r is not None:
                sc[s] = r
        names = sorted(sc, key=lambda s: (sc[s], s))[:3]
    else:
        names = sorted(s for s, b in funds.items() if rs.at(b, t) is not None)
    return {s: 1.0 / len(names) for s in names} if names else {mo.SPX: 1.0}


def simulate(idx, dji, vix, funds, cal):
    """Daily curves for the baseline and each sleeve over cal, regime flags at each weekly signal, and the signal indices."""
    data = dict(funds); data[mo.SPX] = idx
    ports = {s: mo.Port(rs.E, rs.SLIP) for s in SLEEVES}; cv = {s: [] for s in SLEEVES}; pend = {}
    flags, sig = {r: [] for r in REGIMES}, []
    for k, t in enumerate(cal):
        prev = cal[k - 1] if k else t
        for s in SLEEVES:
            if s in pend and pend[s][0] == t:
                ports[s].rebalance(data, t, prev, pend.pop(s)[1])
            cv[s].append(ports[s].value(data, t))
        if rs.week_signal(cal, k):
            sig.append(k)
            f = regime_flags(idx, dji, vix, t)
            for r in REGIMES:
                flags[r].append(f[r])
            for s in SLEEVES:
                pend[s] = (cal[k + 1], pick(funds, idx, t, s))
    c0 = idx["c"][rs.at(idx, cal[0])]
    base = [idx["c"][rs.at(idx, t)] / c0 * 10000.0 for t in cal]
    return base, cv, flags, sig


def boot(d, seed=35, n_boot=2000):
    if len(d) < 2:
        return None, None, None
    rnd = random.Random(seed); n = len(d)
    bs = sorted(sum(d[rnd.randrange(n)] for _ in range(n)) / n for _ in range(n_boot))
    return sum(d) / n, bs[int(0.025 * n_boot)], bs[int(0.975 * n_boot) - 1]


def sector_tables(idx, funds, cal, sig, dd10):
    """Weekly sector-minus-S&P means by state (in dd10, 8 weeks after a spell, otherwise) and per-episode returns."""
    state, last_end = [], None
    for j in range(len(sig)):
        if dd10[j]:
            state.append("in")
        else:
            if j and dd10[j - 1]:
                last_end = j
            state.append("after" if last_end is not None and j - last_end < AFTER else "other")
    cl = lambda b, t: (lambda i: b["c"][i] if i is not None else None)(rs.at(b, t))
    L = ["Weekly return minus S&P, mean%% [95%% bootstrap, 2000 resamples, seed 35]; weeks = signal close to next signal close, state read at the first close",
         "dd10 = S&P 10%%+ off its 252-session high; after = the %d weeks after a dd10 spell ends; other = rest" % AFTER, "",
         "  %-5s %-34s %-34s %-34s" % ("fund", "dd10 weeks (n)", "%d weeks after (n)" % AFTER, "other weeks (n)")]
    for s, b in funds.items():
        groups = {"in": [], "after": [], "other": []}
        for j in range(len(sig) - 1):
            t0, t1 = cal[sig[j]], cal[sig[j + 1]]
            a0, a1, s0, s1 = cl(b, t0), cl(b, t1), cl(idx, t0), cl(idx, t1)
            if None not in (a0, a1, s0, s1):
                groups[state[j]].append(a1 / a0 - s1 / s0)
        cells = []
        for g in ("in", "after", "other"):
            m, lo, hi = boot(groups[g])
            cells.append("%+.2f [%+.2f, %+.2f] (%d)" % (100 * m, 100 * lo, 100 * hi, len(groups[g])) if m is not None else "n/a (%d)" % len(groups[g]))
        L.append("  %-5s %-34s %-34s %-34s" % (s, *cells))
    eps, j = [], 0
    while j < len(sig):
        if dd10[j]:
            j0 = j
            while j + 1 < len(sig) and dd10[j + 1]:
                j += 1
            eps.append((cal[sig[j0]], cal[sig[j + 1]] if j + 1 < len(sig) else cal[-1]))
        j += 1
    L += ["", "By dd10 episode: fund return minus S&P return from the first dd10 signal close to the close after the last one (points)",
          "  %-10s %-10s %7s " % ("start", "end", "S&P%") + " ".join("%7s" % s for s in funds)]
    for t0, t1 in eps:
        sp = cl(idx, t1) / cl(idx, t0) - 1
        cells = []
        for b in funds.values():
            a0, a1 = cl(b, t0), cl(b, t1)
            cells.append("%7s" % ("%+.1f" % (100 * (a1 / a0 - 1 - sp)) if a0 and a1 else "n/a"))
        L.append("  %-10s %-10s %+7.1f %s" % (t0, t1, 100 * sp, " ".join(cells)))
    return L


def judge(row):
    return {"h1": row["h1"] > row["base_h1"], "h2": row["h2"] > row["base_h2"], "sharpe": row["sharpe"] >= row["base_sharpe"],
            "dd": row["dd"] >= row["base_dd"] - 0.03}


def cmd_run(a):
    idx, dji, vix, funds = load(a.dir)
    if idx is None or not funds:
        raise SystemExit("need %5EGSPC and sector funds in %s/cache (run fetch)" % (a.dir, a.dir))
    cal = [d for d in idx["d"] if a.start <= d <= a.end]
    base, cv, flags, sig = simulate(idx, dji, vix, funds, cal)
    os.makedirs(a.out, exist_ok=True)
    if a.dump:
        with open(os.path.join(a.out, "equity.csv"), "w", newline="") as fh:
            w = csv.writer(fh); w.writerow(["date", "base"] + SLEEVES)
            for i, d in enumerate(cal):
                w.writerow([d, round(base[i], 2)] + [round(cv[s][i], 2) for s in SLEEVES])
        with open(os.path.join(a.out, "regimes.csv"), "w", newline="") as fh:
            w = csv.writer(fh); w.writerow(["date"] + REGIMES)
            for j, k in enumerate(sig):
                w.writerow([cal[k]] + [int(flags[r][j]) for r in REGIMES])
    seg = lambda v: (rs.seg_stats(cal, v), rs.seg_stats(cal, v, None, a.half), rs.seg_stats(cal, v, a.half))
    (bf, b1, b2) = seg(base)
    L = ["Addendum 35B: long history, index + sector funds, %s -> %s, halves split %s, DJI %s, VIX %s, %d sector funds" %
         (cal[0], cal[-1], a.half, "loaded" if dji else "MISSING", "loaded" if vix else "MISSING", len(funds)), "",
         "Regime-on share of weekly signals: " + ", ".join("%s %.0f%%" % (r, 100.0 * sum(flags[r]) / len(sig)) for r in REGIMES), "",
         "Baseline S&P: ret %.1f%% half1 %.1f%% half2 %.1f%% sharpe %.3f maxdd %.1f%%" %
         (100 * bf["ret"], 100 * b1["ret"], 100 * b2["ret"], bf["sharpe"], 100 * bf["dd"]), "", "Sleeves alone      ret%   half1%   half2%  sharpe  maxdd%"]
    for s in SLEEVES:
        f, h1, h2 = seg(cv[s])
        L.append("  %-12s %8.1f %8.1f %8.1f %7.3f %7.1f" % (s, 100 * f["ret"], 100 * h1["ret"], 100 * h2["ret"], f["sharpe"], 100 * f["dd"]))
    rows, ex = [], {}
    for s in SLEEVES:
        for r in REGIMES:
            c = rs.combine(base, cv[s], sig, flags[r], W)
            f, h1, h2 = seg(c)
            n, m, lo, hi = rs.weekly_diag(base, cv[s], sig, flags[r], seed=35)
            ex["%s.%s" % (s, r)] = rs.daily_excess(c, base)
            rows.append({"line": "%s.%s" % (s, r), "ret": f["ret"], "h1": h1["ret"], "h2": h2["ret"], "sharpe": f["sharpe"], "dd": f["dd"],
                         "base_ret": bf["ret"], "base_h1": b1["ret"], "base_h2": b2["ret"], "base_sharpe": bf["sharpe"], "base_dd": bf["dd"],
                         "on_weeks": n, "diag_mean": m, "diag_lo": lo, "diag_hi": hi, "sleeve": s, "regime": r})
    sd = lambda x: (sum(x) / len(x)) / statistics.pstdev(x) if len(x) > 1 and statistics.pstdev(x) > 0 else 0.0
    trial = [sd(x) for x in ex.values()]
    allret = {r["regime"]: r["ret"] for r in rows if r["sleeve"] == "sec_all"}
    for row in rows:
        j = judge(row)
        row["all_ret"] = allret[row["regime"]]
        j["vs_all"] = True if row["sleeve"] == "sec_all" else row["ret"] > row["all_ret"]
        row.update({"pass_" + k: v for k, v in j.items()})
        row["pass"] = all(j.values()) and row["sleeve"] != "sec_all"
        e = ex[row["line"]]
        row["dsr18"] = rs.deflated_sharpe(e, trial, N_TRIALS) if any(e) else None
    keys = ["line", "ret", "h1", "h2", "sharpe", "dd", "base_ret", "base_h1", "base_h2", "base_sharpe", "base_dd", "all_ret", "on_weeks",
            "diag_mean", "diag_lo", "diag_hi", "pass_h1", "pass_h2", "pass_sharpe", "pass_dd", "pass_vs_all", "pass", "dsr18"]
    with open(os.path.join(a.out, "summary.csv"), "w", newline="") as fh:
        w = csv.DictWriter(fh, keys, extrasaction="ignore"); w.writeheader()
        for row in rows:
            w.writerow({k: (round(v, 6) if isinstance(v, float) else v) for k, v in row.items()})
    L += ["", "Books: 80%% S&P + 20%% sleeve when regime on (w=%.0f%%)" % (100 * W),
          "  %-22s %8s %8s %8s %7s %7s  %-5s %s" % ("sleeve.regime", "ret%", "half1%", "half2%", "sharpe", "maxdd%", "pass", "h1 h2 S D vsAll  DSR(18)  weekly sleeve-S&P when on: n mean% [95%]")]
    for row in rows:
        yn = lambda k: "y" if row["pass_" + k] else "N"
        L.append("  %-22s %8.1f %8.1f %8.1f %7.3f %7.1f  %-5s %s  %s  %s" % (
            row["line"], 100 * row["ret"], 100 * row["h1"], 100 * row["h2"], row["sharpe"], 100 * row["dd"],
            "PASS" if row["pass"] else ("ctrl" if row["sleeve"] == "sec_all" else ""),
            " ".join(yn(k) for k in ("h1", "h2", "sharpe", "dd", "vs_all")), "%.2f" % row["dsr18"] if row["dsr18"] is not None else "-",
            "%d %+.2f [%+.2f, %+.2f]" % (row["on_weeks"], 100 * row["diag_mean"], 100 * row["diag_lo"], 100 * row["diag_hi"]) if row["diag_mean"] is not None else ""))
    P_ = [r["line"] for r in rows if r["pass"]]
    L += ["", "PASSES: " + (", ".join(P_) if P_ else "NONE") + "  (baseline S&P price index; dividends ignored on both sides)"]
    open(os.path.join(a.out, "report.txt"), "w").write("\n".join(L) + "\n")
    open(os.path.join(a.out, "sectors.txt"), "w").write("\n".join(sector_tables(idx, funds, cal, sig, flags["dd10"])) + "\n")
    print("\n".join(L))


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    f = sub.add_parser("fetch"); f.add_argument("--dir", default="trader_long")
    r = sub.add_parser("run"); r.add_argument("--dir", default="trader_long"); r.add_argument("--start", default="1999-12-01")
    r.add_argument("--end", default="2026-11-20"); r.add_argument("--half", default="2013-01-01")
    r.add_argument("--out", default="trader/research/longhist35")
    r.add_argument("--dump", action="store_true", help="also write equity.csv and regimes.csv into --out")
    a = ap.parse_args(argv)
    (cmd_fetch if a.cmd == "fetch" else cmd_run)(a)


if __name__ == "__main__":
    main()
