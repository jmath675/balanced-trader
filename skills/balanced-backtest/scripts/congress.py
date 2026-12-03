#!/usr/bin/env python3
"""Follow the House members whose disclosed purchases did best (pre-registered: PREREGISTERED.md, Addendum 9). Python 3.8+.

  py congress.py                     # needs trader/congress/trades.csv (house.py) and the 5-year price cache

Each month-end t (trades at the next open):
  member score = average excess return (stock minus S&P 500) over the 63 sessions after each of the member's stock purchases,
                 counting only purchases filed in the 365 days before t whose 63 sessions had ended by t (5 or more needed);
  cong_top = the 20 most recently filed stock purchases (last 90 days) of the 10 best-scoring members, equal weight;
  cong_all = the same rule using every member (control: does picking the best members add anything?);
  cong_spx = cong_top with the res_spx rules (stock exposure min(1, 25% / cong_top's recent volatility), the rest in the S&P).
Positions are entered the session AFTER the filing date became known (no look-ahead). With no eligible names: the S&P.
Writes trader/congress_bt/: report.txt, summary.csv, equity.csv, realized.csv (for aftertax.py --file), members_latest.csv.
Limits: today's stock list, House only (Senate not included), handwritten filings skipped, amounts ignored. Not financial advice.
"""
import argparse, bisect, csv, datetime as dt, io, json, math, os, sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import backtest as bt
import metrics_extra as mx
import momentum as mo

STRATS = ["cong_top", "cong_all", "cong_spx"]
TOP_MEMBERS, MAX_NAMES, LOOKBACK_D, HOLD_D, FWD, MIN_N = 10, 20, 365, 90, 63, 5


def load_trades(path, data, cal):
    raw = open(path, "rb").read().replace(b"\x00", b"").decode("utf-8", "replace")
    out = []
    for r in csv.DictReader(io.StringIO(raw)):
        tk = (r.get("ticker") or "").upper()
        if r.get("type") != "P" or not tk or tk not in data or not r.get("filed"):
            continue
        e = bisect.bisect_right(cal, r["filed"])                  # first session AFTER the filing date
        if e >= len(cal):
            continue
        out.append({"member": r["member"], "ticker": tk, "filed": r["filed"], "entry": e})
    return out


def px_at(b, day, field="c"):
    i = bisect.bisect_left(b["d"], day)
    return b[field][i] if i < len(b["d"]) and b["d"][i] == day else None


def excess(tr, data, idx, cal):
    e = tr["entry"]
    if e + FWD >= len(cal):
        return None
    b, d0, d1 = data[tr["ticker"]], cal[e], cal[e + FWD]
    s0, s1, i0, i1 = px_at(b, d0, "o"), px_at(b, d1), px_at(idx, d0, "o"), px_at(idx, d1)
    if not all((s0, s1, i0, i1)):
        return None
    return (s1 / s0 - 1) - (i1 / i0 - 1)


def scores_at(trades, k, cal, xs):
    t = dt.date.fromisoformat(cal[k])
    lo = (t - dt.timedelta(days=LOOKBACK_D)).isoformat()
    by = {}
    for i, tr in enumerate(trades):
        if lo < tr["filed"] <= cal[k] and tr["entry"] + FWD <= k and xs[i] is not None:
            by.setdefault(tr["member"], []).append(xs[i])
    return {m: (sum(v) / len(v), len(v)) for m, v in by.items() if len(v) >= MIN_N}


def picks(trades, members, data, cal, k):
    t = dt.date.fromisoformat(cal[k])
    lo = (t - dt.timedelta(days=HOLD_D)).isoformat()
    rec = sorted((tr for tr in trades if lo < tr["filed"] <= cal[k] and (members is None or tr["member"] in members)),
                 key=lambda tr: tr["filed"], reverse=True)
    out = []
    for tr in rec:
        b = data[tr["ticker"]]
        p = px_at(b, cal[k])
        if tr["ticker"] not in out and p is not None and p >= 5:
            out.append(tr["ticker"])
        if len(out) == MAX_NAMES:
            break
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out-dir", default="trader")
    ap.add_argument("--end", default="2026-11-20")
    ap.add_argument("--start", default="2024-01-31", help="first month-end signal (needs a year of filings before it)")
    ap.add_argument("--split-date", default="2026-06-04")
    ap.add_argument("--equity", type=float, default=10000.0)
    ap.add_argument("--slippage-pct", type=float, default=0.05)
    a = ap.parse_args(argv)
    data = bt.load_data(os.path.join(a.out_dir, "universe.txt"), os.path.join(a.out_dir, "cache"))
    idx = mo.scan.fetch_bars(bt.INDEX_SYMBOL, os.path.join(a.out_dir, "cache"), cache_hours=24 * 3650)
    data[mo.SPX] = idx
    cal = [d for d in idx["d"] if d <= a.end]
    trades = load_trades(os.path.join(a.out_dir, "congress", "trades.csv"), data, cal)
    xs = [excess(tr, data, idx, cal) for tr in trades]
    k0 = bisect.bisect_left(cal, a.start)
    sim = cal[k0:]
    slip = a.slippage_pct / 100.0
    ports = {n: mo.Port(a.equity, slip) for n in STRATS}
    curves = {n: [] for n in STRATS}
    pending, nnames, last_scores = None, {n: [] for n in STRATS}, {}
    for j, t in enumerate(sim):
        k = k0 + j
        if pending and pending[0] == t:
            for n, tg in pending[1].items():
                ports[n].rebalance(data, t, sim[j - 1], tg)
            pending = None
        if j > 0:
            for n in STRATS:
                curves[n].append(ports[n].value(data, t))
        if j < len(sim) - 1 and (j == 0 or sim[j + 1][:7] != t[:7]):
            sc = scores_at(trades, k, cal, xs)
            last_scores = sc
            best = set(sorted(sc, key=lambda m: -sc[m][0])[:TOP_MEMBERS])
            tg = {}
            for n, mem in (("cong_top", best), ("cong_all", None)):
                names = picks(trades, mem, data, cal, k) if (mem is None or mem) else []
                tg[n] = {s: 1.0 / len(names) for s in names} if names else {mo.SPX: 1.0}
                nnames[n].append(len(names))
            scale = mo.vol_scale([a.equity] + curves["cong_top"])
            tg["cong_spx"] = {s: w * scale for s, w in tg["cong_top"].items() if s != mo.SPX}
            tg["cong_spx"][mo.SPX] = 1 - sum(tg["cong_spx"].values())
            nnames["cong_spx"].append(len(tg["cong_spx"]) - 1)
            pending = (sim[j + 1], tg)
    dates = sim[1:]
    od = os.path.join(a.out_dir, "congress_bt")
    os.makedirs(od, exist_ok=True)
    bench = [idx["c"][bisect.bisect_left(idx["d"], d)] for d in sim]
    spx_curve = [a.equity * v / bench[0] for v in bench[1:]]
    others = {}
    mp = os.path.join(a.out_dir, "momentum", "equity.csv")
    if os.path.exists(mp):
        rows = {r["date"]: r for r in csv.DictReader(open(mp))}
        if all(d in rows for d in (sim[0],)) and "res_spx" in next(iter(rows.values())):
            base = float(rows[sim[0]]["res_spx"])
            cur = [float(rows[d]["res_spx"]) * a.equity / base for d in dates if d in rows]
            if len(cur) == len(dates):
                others["res_spx"] = cur
    allc = dict(curves, **others, **{"S&P 500": spx_curve})
    seg = lambda v, lo, hi: mo.seg(dates, v, a.equity, lo, hi)
    res = {}
    for n, v in allc.items():
        full = mo.seg(dates, v, a.equity, None, None)
        res[n] = (full, seg(v, None, a.split_date), seg(v, a.split_date, None))
    better = lambda x, y: x and y and x["ret"] > y["ret"] and x["sharpe"] > y["sharpe"]
    verdict = {"cong_top": ("cong_all", better(res["cong_top"][1], res["cong_all"][1]))}
    if "res_spx" in res:
        verdict["cong_spx"] = ("res_spx", better(res["cong_spx"][1], res["res_spx"][1]))
    with open(os.path.join(od, "report.txt"), "w") as f:
        p = lambda *x: print(*x, file=f)
        p("CONGRESS (House) BACKTEST, Addendum 9 | %s -> %s | %d purchases usable, %d with a 63-session result | cost %.2f%%/side" % (
            dates[0], dates[-1], len(trades), sum(1 for x in xs if x is not None), a.slippage_pct))
        p("%-10s %8s %7s %8s | %8s %7s %8s | %8s %7s | avg names" % ("strategy", "full ret", "Sharpe", "maxDD", "bef ret", "bef Shp", "bef DD", "aft ret", "aft Shp"))
        for n, (fu, b4, af) in res.items():
            nn = nnames.get(n)
            p("%-10s %7.1f%% %7.2f %7.1f%% | %7.1f%% %7.2f %7.1f%% | %7.1f%% %7.2f | %s" % (
                n, 100 * fu["ret"], fu["sharpe"], 100 * fu["dd"], 100 * b4["ret"], b4["sharpe"], 100 * b4["dd"],
                100 * af["ret"], af["sharpe"], ("%.1f" % (sum(nn) / len(nn))) if nn else ""))
        for n, (c, ok) in verdict.items():
            p("%s vs %s, before the split (higher return AND Sharpe): %s" % (n, c, "PASS" if ok else "NOT PASSED"))
        p("\nMEMBERS ranked at %s (avg excess return 63 sessions after a disclosed purchase, last 365 days, 5+ purchases):" % sim[-2])
        for m in sorted(last_scores, key=lambda m: -last_scores[m][0])[:15]:
            p("  %-35s %+6.1f%%  (%d purchases)" % (m, 100 * last_scores[m][0], last_scores[m][1]))
    with open(os.path.join(od, "members_latest.csv"), "w", newline="") as f:
        w = csv.writer(f); w.writerow(["member", "avg_excess_pct", "purchases"])
        for m in sorted(last_scores, key=lambda m: -last_scores[m][0]):
            w.writerow([m, round(100 * last_scores[m][0], 2), last_scores[m][1]])
    with open(os.path.join(od, "equity.csv"), "w", newline="") as f:
        w = csv.writer(f); w.writerow(["date"] + STRATS + ["spx_scaled"])
        for i, d in enumerate(dates):
            w.writerow([d] + [round(curves[n][i], 2) for n in STRATS] + [round(spx_curve[i], 2)])
    with open(os.path.join(od, "realized.csv"), "w", newline="") as f:
        w = csv.writer(f); w.writerow(["strategy", "year", "short_term_gain", "long_term_gain"])
        for n in STRATS:
            for y in sorted(ports[n].realized):
                w.writerow([n, y] + [round(x, 2) for x in ports[n].realized[y]])
    with open(os.path.join(od, "summary.csv"), "w", newline="") as f:
        w = csv.writer(f); w.writerow(["strategy", "return_pct", "sharpe", "max_drawdown_pct", "before_return_pct", "before_sharpe", "after_return_pct", "pass"])
        for n, (fu, b4, af) in res.items():
            w.writerow([n, round(100 * fu["ret"], 2), round(fu["sharpe"], 3), round(100 * fu["dd"], 2), round(100 * b4["ret"], 2),
                        round(b4["sharpe"], 3), round(100 * af["ret"], 2), ("yes" if verdict[n][1] else "no") if n in verdict else ""])
    print(open(os.path.join(od, "report.txt")).read())


if __name__ == "__main__":
    main()
