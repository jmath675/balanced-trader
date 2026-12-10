#!/usr/bin/env python3
"""Regime overlay for res_spx over ~20 years with point-in-time S&P 500 membership, plus the 2008 / 2020 / 2022 crash windows.
Pre-registered: PREREGISTERED.md Addendum 22 (written before this script was built or run). Python 3.8+, stdlib only.

  py regime.py build --members sp500_history.csv [--out-dir trader20]   # universe + 20 years of prices, VIX, T-bill yield
  py regime.py run [--out-dir trader20]                                  # report.txt, equity.csv, summary.csv in <out-dir>/regime

The membership file is github.com/fja05680/sp500 "S&P 500 Historical Components & Changes(...).csv" (columns date, tickers).
Survivorship is reduced, not removed: delisted or renamed tickers have no Yahoo history, so they drop out (coverage is reported).
Daily bars, split-adjusted closes, no dividends, 0.05% per side. Not financial advice.
"""
import argparse, bisect, csv, datetime as dt, json, math, os, sys, time
from concurrent.futures import ThreadPoolExecutor

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import momentum as mo
import metrics_extra as mx

scan = mo.scan
START_DATA = "2005-01-01"
SIM_START, SIM_END = "2006-01-03", "2026-11-20"
TRAIN = ("2007-01-03", "2016-12-30")
HOLD = ("2017-01-03", "2026-11-20")
SPLIT = ("2026-06-04", "2026-11-20")
WINDOWS = [("2008 crash", "2007-10-09", "2009-03-09"), ("2008 recovery", "2009-03-09", "2013-03-28"),
           ("2008 peak to recovery", "2007-10-09", "2013-03-28"),
           ("2020 crash", "2020-02-19", "2020-03-23"), ("2020 recovery", "2020-03-23", "2020-08-18"),
           ("2022 bear", "2022-01-03", "2022-10-12"), ("2022 recovery", "2022-10-12", "2024-01-19")]
SIGNALS = ["own200", "spx200", "vix25", "breadth50", "own200_vix25"]
DEFENSIVE = ["tbill", "spx", "lowvol50"]
SWITCH_COST = 0.001                    # 0.1% per full switch (sell one side, buy the other)
IDX, VIX, IRX = "%5EGSPC", "%5EVIX", "%5EIRX"
LAST_MEMBERS = [""]
URL = "https://query1.finance.yahoo.com/v8/finance/chart/{sym}?period1={p1}&period2={p2}&interval=1d&includePrePost=false"


# ------------------------------------------------------------------ membership + data
def yahoo_sym(t):
    return t.strip().upper().replace(".", "-")


def read_members(path):
    """[(date, set(tickers))] sorted by date, from the fja05680 history file (columns date, tickers)."""
    out = []
    with open(path, newline="", encoding="utf-8-sig") as f:
        rd = csv.DictReader(f)
        cols = {c.lower().strip(): c for c in rd.fieldnames}
        dc, tc = cols["date"], cols["tickers"]
        for r in rd:
            out.append((r[dc][:10], {yahoo_sym(x) for x in r[tc].split(",") if x.strip()}))
    out.sort()
    return out


def members_at(members, t):
    i = bisect.bisect_right([d for d, _ in members], t) - 1
    return members[max(i, 0)][1]


def fetch_range(sym, cache_dir):
    p1 = int(dt.datetime(2005, 1, 1, tzinfo=dt.timezone.utc).timestamp())
    p2 = int(time.time())
    raw = json.loads(scan.http_get(URL.format(sym=sym, p1=p1, p2=p2)))
    res = raw["chart"]["result"][0]
    q = res["indicators"]["quote"][0]
    bars = {"d": [], "o": [], "h": [], "l": [], "c": [], "v": []}
    for i, ts in enumerate(res.get("timestamp") or []):
        vals = [q[k][i] for k in ("open", "high", "low", "close", "volume")]
        if any(v is None for v in vals):
            continue
        bars["d"].append(dt.datetime.fromtimestamp(ts, dt.timezone.utc).strftime("%Y-%m-%d"))
        for k, v in zip("ohlcv", vals):
            bars[k].append(float(v))
    with open(os.path.join(cache_dir, sym + ".json"), "w") as f:
        json.dump(bars, f)
    return len(bars["d"])


def cmd_build(a):
    members = read_members(a.members)
    first = max([i for i, (d, _) in enumerate(members) if d <= "2005-01-01"] or [0])
    members = members[first:]
    os.makedirs(os.path.join(a.out_dir, "cache"), exist_ok=True)
    syms = sorted(set().union(*[s for _, s in members]))
    with open(os.path.join(a.out_dir, "universe.txt"), "w") as f:
        f.write("\n".join(syms) + "\n")
    with open(os.path.join(a.out_dir, "members.json"), "w") as f:
        json.dump([[d, sorted(s)] for d, s in members], f)
    todo = [s for s in syms + [IDX, VIX, IRX] if a.refresh or not os.path.exists(os.path.join(a.out_dir, "cache", s + ".json"))]
    ok, bad = 0, []

    def one(s):
        try:
            return s, fetch_range(s, os.path.join(a.out_dir, "cache"))
        except Exception as e:
            return s, None
    with ThreadPoolExecutor(a.workers) as ex:
        for s, n in ex.map(one, todo):
            if n:
                ok += 1
            else:
                bad.append(s)
    print("membership snapshots %s -> %s" % (members[0][0], members[-1][0]))
    print("members since 2005: %d tickers; downloaded %d, failed %d (delisted/renamed: %s ...)" % (len(syms), ok, len(bad), ",".join(bad[:15])))


def load(out_dir):
    import backtest as bt
    data = bt.load_data(os.path.join(out_dir, "universe.txt"), os.path.join(out_dir, "cache"))
    side = {}
    for s in (IDX, VIX, IRX):
        side[s] = json.load(open(os.path.join(out_dir, "cache", s + ".json")))
    members = [(d, set(s)) for d, s in json.load(open(os.path.join(out_dir, "members.json")))]
    LAST_MEMBERS[0] = members[-1][0]
    return data, side, members


# ------------------------------------------------------------------ engines
def eligible(data, t, mem):
    """Top 500 point-in-time members by 50-day dollar volume, with momentum.py's filters, and their 12-1 momentum."""
    sub = {s: data[s] for s in mem if s in data}
    snap, dv = mo.snapshot(sub, t), mo.dollar_volumes(sub, t)
    snap = sorted(snap, key=lambda x: -dv.get(x[0], 0.0))[:mo.LARGE_N]
    return [s for s, _ in snap], dict(snap)


def simulate(data, idx, members, cal, equity=10000.0, slip=0.0005, top=20, lowvol_n=50):
    """res_spx (Addendum 8 rules, point-in-time members) and lowvol50 on calendar `cal`. Returns curves (len(cal)) + coverage."""
    data = dict(data)
    data[mo.SPX] = idx
    P, U, L = mo.Port(equity, slip), mo.Port(equity, slip), mo.Port(equity, slip)
    cv, cu, cl, cover = [equity], [equity], [equity], {}
    pend = None
    for k, t in enumerate(cal):
        if pend and pend[0] == t:
            P.rebalance(data, t, cal[k - 1], pend[1]); U.rebalance(data, t, cal[k - 1], pend[2]); L.rebalance(data, t, cal[k - 1], pend[3])
            pend = None
        if k > 0:
            cv.append(P.value(data, t)); cu.append(U.value(data, t)); cl.append(L.value(data, t))
        if k >= len(cal) - 1 or not (k == 0 or cal[k + 1][:7] != t[:7]):
            continue
        mem = members_at(members, t)
        cover.setdefault(t[:4], None)
        cover[t[:4]] = cover[t[:4]] or (sum(1 for s in mem if s in data), len(mem))
        names, mom = eligible(data, t, mem)
        rs = mo.residual_scores(data, idx, t, names)
        pick = sorted(rs, key=lambda s: -rs[s])[:top]
        sc = mo.vol_scale(cu)
        tf = {s: sc / len(pick) for s in pick} if pick else {}
        if pick and sc < 1:
            tf[mo.SPX] = 1 - sc
        lv = lowvol_pick(data, t, [s for s in names if mom.get(s, 0) > 0], lowvol_n)
        pend = (cal[k + 1], tf or {mo.SPX: 1.0}, {s: 1.0 / len(pick) for s in pick} or {mo.SPX: 1.0},
                {s: 1.0 / len(lv) for s in lv} or {mo.SPX: 1.0})
    return {"res_spx": cv, "res_raw": cu, "lowvol50": cl}, cover


def lowvol_pick(data, t, names, n, look=252):
    vol = {}
    for s in names:
        b = data[s]
        k = bisect.bisect_right(b["d"], t)
        c = b["c"][k - look - 1:k]
        if len(c) == look + 1:
            vol[s] = mx.stdev([c[j] / c[j - 1] - 1 for j in range(1, len(c))])
    return sorted(vol, key=vol.get)[:n]


# ------------------------------------------------------------------ signals and overlays
def series_on(cal, b):
    """Close of bars `b` on each calendar day (carry the last value forward)."""
    out, j, last = [], 0, None
    for t in cal:
        while j < len(b["d"]) and b["d"][j] <= t:
            last = b["c"][j]; j += 1
        out.append(last)
    return out


def above_avg(x, n=200):
    out, s = [], 0.0
    for i, v in enumerate(x):
        s += v
        if i >= n:
            s -= x[i - n]
        out.append(None if i < n - 1 else v > s / n)
    return out


def breadth(data, members, cal, n=200):
    """Share of point-in-time members (with data) above their own 200-day average, each day."""
    flags = {}
    for s, b in data.items():
        if s.startswith("%") or s.startswith("^"):
            continue
        ab = above_avg(list(b["c"]), n)
        flags[s] = (b["d"], ab)
    mdates = [d for d, _ in members]
    out = []
    for t in cal:
        mem = members[max(bisect.bisect_right(mdates, t) - 1, 0)][1]
        up = tot = 0
        for s in mem:
            f = flags.get(s)
            if not f:
                continue
            i = bisect.bisect_right(f[0], t) - 1
            if i >= 0 and f[0][i] == t and f[1][i] is not None:
                tot += 1; up += f[1][i]
        out.append(up / tot if tot >= 50 else None)
    return out


def signals(cal, res_curve, spx, vix, br):
    own, sp = above_avg(res_curve), above_avg(spx)
    v = [None if x is None else x < 25 for x in vix]
    b = [None if x is None else x >= 0.5 for x in br]
    both = [None if o is None or w is None else (o and w) for o, w in zip(own, v)]
    return {"own200": own, "spx200": sp, "vix25": v, "breadth50": b, "own200_vix25": both}


def rets(x):
    return [0.0] + [x[i] / x[i - 1] - 1 if x[i - 1] else 0.0 for i in range(1, len(x))]


def overlay(r_main, r_def, sig, lag=2):
    """Signal decided at close t earns from day t+lag. None (not enough history) = on."""
    out, prev = [], 1.0
    for t in range(len(r_main)):
        s = sig[t - lag] if t >= lag else None
        e = 1.0 if s is None or s else 0.0
        out.append(e * r_main[t] + (1 - e) * r_def[t] - SWITCH_COST * abs(e - prev))
        prev = e
    return out


def seg_stats(r, cal, lo, hi):
    i0 = bisect.bisect_left(cal, lo)
    i1 = bisect.bisect_right(cal, hi) - 1
    sub = r[i0 + 1:i1 + 1]
    vals = [1.0]
    for x in sub:
        vals.append(vals[-1] * (1 + x))
    return {"ret": vals[-1] - 1, "mdd": mx.max_drawdown(vals), "sharpe": mx.sharpe(sub) if len(sub) > 2 else 0.0}


def analyse(cal, curves, spx, vix, irx, br):
    r_res, r_spx = rets(curves["res_spx"]), rets(spx)
    r_tb = [0.0] + [(irx[i - 1] or 0.0) / 100.0 / 252 for i in range(1, len(cal))]
    defs = {"tbill": r_tb, "spx": r_spx, "lowvol50": rets(curves["lowvol50"])}
    sig = signals(cal, curves["res_spx"], spx, vix, br)
    series = {"S&P 500": r_spx, "res_spx": r_res, "lowvol50": defs["lowvol50"], "T-bills": r_tb}
    for s in SIGNALS:
        for d in DEFENSIVE:
            series["%s>%s" % (s, d)] = overlay(r_res, defs[d], sig[s])
    cands = ["%s>%s" % (s, d) for s in SIGNALS for d in DEFENSIVE]
    train = {c: seg_stats(series[c], cal, *TRAIN) for c in cands}
    chosen = max(cands, key=lambda c: train[c]["sharpe"])
    return series, cands, chosen, sig


def cmd_run(a):
    data, side, members = load(a.out_dir)
    idx = side[IDX]
    cal = [d for d in idx["d"] if SIM_START <= d <= SIM_END]
    curves, cover = simulate(data, idx, members, cal)
    spx = series_on(cal, idx)
    vix, irx = series_on(cal, side[VIX]), series_on(cal, side[IRX])
    br = breadth(data, members, cal)
    series, cands, chosen, sig = analyse(cal, curves, spx, vix, irx, br)
    report(a.out_dir, cal, curves, series, cands, chosen, sig, cover)


def cmd_signals(a):
    """Daily VIX close and breadth (share of point-in-time members above their 200-day average) -> <out-dir>/regime/signals.csv."""
    data, side, members = load(a.out_dir)
    cal = [d for d in side[IDX]["d"] if SIM_START <= d <= SIM_END]
    vix, br = series_on(cal, side[VIX]), breadth(data, members, cal)
    od = os.path.join(a.out_dir, "regime"); os.makedirs(od, exist_ok=True)
    with open(os.path.join(od, "signals.csv"), "w", newline="") as f:
        w = csv.writer(f); w.writerow(["date", "vix", "breadth"])
        for d, v, b in zip(cal, vix, br):
            w.writerow([d, "" if v is None else round(v, 2), "" if b is None else round(b, 4)])


def report(out_dir, cal, curves, series, cands, chosen, sig, cover):
    od = os.path.join(out_dir, "regime")
    os.makedirs(od, exist_ok=True)
    S = lambda n, lo, hi: seg_stats(series[n], cal, lo, hi)
    L = ["RES_SPX REGIME OVERLAY + CRASH TEST (Addendum 22) | %s -> %s | point-in-time S&P 500 members" % (cal[0], cal[-1]), "",
         "Coverage (members with Yahoo history / members, at the first month-end of each year):",
         "  " + "  ".join("%s %d/%d" % (y, c[0], c[1]) for y, c in sorted(cover.items())), ""]
    base = ["S&P 500", "res_spx", "lowvol50", "T-bills"]

    def table(title, lo, hi, names):
        L.append("%s (%s -> %s)" % (title, lo, hi))
        L.append("  %-26s %9s %8s %7s" % ("", "return", "maxDD", "Sharpe"))
        for n in names:
            m = S(n, lo, hi)
            L.append("  %-26s %8.1f%% %7.1f%% %7.2f%s" % (n, 100 * m["ret"], 100 * m["mdd"], m["sharpe"], "   <- selected on TRAIN" if n == chosen else ""))
        L.append("")
    table("TRAIN", TRAIN[0], TRAIN[1], base + cands)
    table("HOLDOUT", HOLD[0], HOLD[1], base + cands)
    h, hr = S(chosen, *HOLD), S("res_spx", *HOLD)
    ok = h["sharpe"] > hr["sharpe"] and h["ret"] > hr["ret"]
    L.append("PASS rule (selected %s beats res_spx in HOLDOUT on Sharpe AND return): %s" % (chosen, "PASS" if ok else "NOT PASSED"))
    L.append("")
    table("Since the split", SPLIT[0], SPLIT[1], base + [chosen])
    for name, lo, hi in WINDOWS:
        table(name, lo, hi, ["S&P 500", "res_spx", chosen, "lowvol50"])
    i0, i1 = bisect.bisect_left(cal, "2022-11-30"), bisect.bisect_right(cal, "2026-11-20") - 1
    L.append("Cross-check: res_spx here 2022-11-30 -> 2026-11-20 = %+.1f%% (repo's momentum.py, today's members: +174.4%%); membership snapshots end %s"
             % (100 * (curves["res_spx"][i1] / curves["res_spx"][i0] - 1), LAST_MEMBERS[0]))
    L.append("")
    L.append("Calendar years (return): year  S&P 500  res_spx  %s" % chosen)
    for y in sorted({d[:4] for d in cal}):
        lo, hi = y + "-01-01", y + "-12-31"
        if y == cal[0][:4]:
            lo = cal[0]
        L.append("  %s %8.1f%% %8.1f%% %8.1f%%" % (y, 100 * S("S&P 500", lo, hi)["ret"], 100 * S("res_spx", lo, hi)["ret"], 100 * S(chosen, lo, hi)["ret"]))
    L.append("")
    L.append("Share of days each signal was ON (hold res_spx): " + "  ".join(
        "%s %.0f%%" % (s, 100 * sum(1 for x in sig[s] if x) / max(1, sum(1 for x in sig[s] if x is not None))) for s in SIGNALS))
    text = "\n".join(L)
    print(text)
    open(os.path.join(od, "report.txt"), "w", encoding="utf-8").write(text + "\n")
    names = ["S&P 500", "res_spx", "lowvol50", "T-bills"] + cands
    vals = {n: [1.0] for n in names}
    for n in names:
        for x in series[n][1:]:
            vals[n].append(vals[n][-1] * (1 + x))
    with open(os.path.join(od, "equity.csv"), "w", newline="") as f:
        w = csv.writer(f); w.writerow(["date"] + names)
        for i, d in enumerate(cal):
            w.writerow([d] + [round(10000 * vals[n][i], 2) for n in names])
    with open(os.path.join(od, "summary.csv"), "w", newline="") as f:
        w = csv.writer(f); w.writerow(["window", "start", "end", "strategy", "return_pct", "max_drawdown_pct", "sharpe", "selected"])
        for wn, lo, hi in [("train",) + TRAIN, ("holdout",) + HOLD, ("since_split",) + SPLIT] + WINDOWS:
            for n in names:
                m = S(n, lo, hi)
                w.writerow([wn, lo, hi, n, round(100 * m["ret"], 2), round(100 * m["mdd"], 2), round(m["sharpe"], 3), "yes" if n == chosen else ""])


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("cmd", choices=["build", "run", "signals"])
    ap.add_argument("--out-dir", default="trader20")
    ap.add_argument("--members", help="build: fja05680 S&P 500 history CSV")
    ap.add_argument("--workers", type=int, default=6)
    ap.add_argument("--refresh", action="store_true")
    a = ap.parse_args(argv)
    {"build": cmd_build, "run": cmd_run, "signals": cmd_signals}[a.cmd](a)


if __name__ == "__main__":
    main()
