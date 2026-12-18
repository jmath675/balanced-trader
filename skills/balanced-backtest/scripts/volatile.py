#!/usr/bin/env python3
"""Volatile-market strategies over a recent window (default: the last 12 months, 2025-11-28 -> 2026-11-20). Python 3.8+, stdlib only.

  py volatile.py                                   # uses trader/momentum/equity.csv (already in the repo)
  py volatile.py --start 2025-11-28 --end 2026-11-20 --tbill 3.7

Exploratory, NOT pre-registered: a one-year window is far too short to judge an edge. Compares, with the S&P 500 (price index):
  1. Monthly dollar-cost averaging into the index: money-weighted (IRR) and time-weighted return, plus lump sum.
  2. Low volatility: l500_vol (reference), l500_vol and the S&P with 30% in T-bills, an S&P 15% volatility target,
     and (only when trader/cache exists) lowvol50 = the 50 least volatile of the top 500 stocks with positive 12-1 momentum.
  3. Trend filter: S&P above its 200-day average else T-bills; the same filter on res_spx; res_spx with its own 200-day average.
  4. Buy the dip: l500_dip (reference) and an index dip reserve (80% S&P / 20% T-bills; all in when the S&P is 10% below its
     52-week high; back to 80/20 at a new 52-week high). The stock-level version is dips.py (dip_leader):
     py dips.py backtest --start 2025-11-28 --end 2026-11-20  (this script adds it when trader/dips/equity.csv exists).

Timing: every rule decides from closes through day t-2 and earns day t's return (one full day of lag, no lookahead).
T-bills earn a flat --tbill % a year. 0.05% per side on every change of exposure. Sharpe = mean/stdev of daily returns
x sqrt(252), no risk-free rate subtracted (same as momentum.py). The S&P series is the price index (no dividends, about
1.2%/yr), so the index rows are slightly understated. Not financial advice.
"""
import argparse, bisect, csv, datetime as dt, math, os, sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import metrics_extra as mx

COST = 0.0005
REF = ("l500_vol", "l500_dip", "res_spx")


# ------------------------------------------------------------------ helpers
def load_curves(path):
    rows = list(csv.DictReader(open(path)))
    dates = [r["date"] for r in rows]
    return dates, {k: [float(r[k]) for r in rows] for k in rows[0] if k != "date" and rows[0][k] != ""}


def rets_of(vals):
    return [0.0] + [vals[i] / vals[i - 1] - 1 for i in range(1, len(vals))]


def sma(x, i, n):
    """Average of x[i-n+1..i], or None."""
    return None if i + 1 < n else sum(x[i - n + 1:i + 1]) / n


def overlay(r_risk, rf, expo, lag=2):
    """Daily returns of: expo[t-lag] in the risky asset, the rest in T-bills, 0.05% per side on changes of exposure."""
    out, prev = [], None
    for t in range(len(r_risk)):
        e = expo[t - lag] if t >= lag and expo[t - lag] is not None else 1.0
        c = 0.0 if prev is None else COST * abs(e - prev)
        out.append(e * r_risk[t] + (1 - e) * rf - c)
        prev = e
    return out


def summarize(rets, i0, i1):
    """Total return, max drawdown, Sharpe over returns (i0, i1] (start value at close i0)."""
    r = rets[i0 + 1:i1 + 1]
    vals = [1.0]
    for x in r:
        vals.append(vals[-1] * (1 + x))
    return {"ret": vals[-1] - 1, "mdd": mx.max_drawdown(vals), "sharpe": mx.sharpe(r)}


def xirr(flows):
    """flows = [(date, amount)], negative = money in. Annualized IRR by bisection."""
    d0 = flows[0][0]

    def npv(r):
        return sum(a / (1 + r) ** ((d - d0).days / 365.0) for d, a in flows)
    lo, hi = -0.99, 10.0
    for _ in range(200):
        mid = (lo + hi) / 2
        if npv(mid) > 0:
            lo = mid
        else:
            hi = mid
    return (lo + hi) / 2


def first_days_of_months(dates, i0, i1):
    out, seen = [], set()
    for i in range(i0 + 1, i1 + 1):
        m = dates[i][:7]
        if m not in seen:
            seen.add(m)
            out.append(i)
    return out


def dca(dates, spx, i0, i1, amount):
    """Buy `amount` of the index at the close of the first trading day of each month in the window."""
    buys = first_days_of_months(dates, i0, i1)
    units, paid, flows, gap = 0.0, 0.0, [], 0.0
    for i in range(buys[0], i1 + 1):
        if i in buys:
            units += amount * (1 - COST) / spx[i]
            paid += amount
            flows.append((dt.date.fromisoformat(dates[i]), -amount))
        gap = min(gap, units * spx[i] / paid - 1)          # worst point: value vs money put in so far
    end = units * spx[i1]
    flows.append((dt.date.fromisoformat(dates[i1]), end))
    twr = spx[i1] / spx[buys[0]] * (1 - COST) - 1          # units bought at the first buy, held to the end
    return {"paid": paid, "end": end, "gain": end / paid - 1, "irr": xirr(flows), "twr": twr, "worst": gap,
            "n": len(buys), "first": dates[buys[0]]}


# ------------------------------------------------------------------ stock-level low-vol (needs trader/cache)
def lowvol_stock(out_dir, dates, i0, i1, n_hold=50, look=252):
    uni, cache = os.path.join(out_dir, "universe.txt"), os.path.join(out_dir, "cache")
    if not (os.path.exists(uni) and os.path.isdir(cache)):
        return None
    import backtest as bt
    import momentum as mo
    data = bt.load_data(uni, cache)
    return lowvol_from_data(data, dates, i0, i1, n_hold, look)


def lowvol_from_data(data, dates, i0, i1, n_hold=50, look=252):
    """Month-end: top 500 by 50-day dollar volume, positive 12-1 momentum, hold the n_hold lowest 252-day volatility, equal weight.
    Decided at the month-end close, earns from the next day's close-to-close returns (one day of lag), 0.05% per side."""
    import momentum as mo
    rebal = {i for i in range(i0, i1) if dates[i][:7] != dates[i + 1][:7]} | {i0}
    w, rets = {}, [0.0] * len(dates)
    for i in range(i0, i1 + 1):
        t = dates[i]
        if i > i0:                                                    # earn today's return on yesterday's weights
            r = 0.0
            for s, ws in w.items():
                b = data[s]
                k = bisect.bisect_right(b["d"], t) - 1
                if k >= 1 and b["d"][k] == t:
                    r += ws * (b["c"][k] / b["c"][k - 1] - 1)
            rets[i] = r
        if i in rebal:
            dv = mo.dollar_volumes(data, t)
            big = set(sorted(dv, key=dv.get, reverse=True)[:mo.LARGE_N])
            mom = {s: m for s, m in mo.snapshot(data, t) if s in big and m > 0}
            vol = {}
            for s in mom:
                b = data[s]
                k = bisect.bisect_right(b["d"], t)
                c = b["c"][k - look - 1:k]
                if len(c) == look + 1:
                    vol[s] = mx.stdev([c[j] / c[j - 1] - 1 for j in range(1, len(c))])
            pick = sorted(vol, key=vol.get)[:n_hold]
            nw = {s: 1.0 / len(pick) for s in pick} if pick else {}
            turn = sum(abs(nw.get(s, 0) - w.get(s, 0)) for s in set(nw) | set(w))
            if i > i0:
                rets[i] -= COST * turn
            else:
                rets[i] = 0.0
            w = nw
    for i in range(i0 + 1, min(i0 + 2, i1 + 1)):                     # first-day entry cost
        rets[i] -= COST
    return rets


# ------------------------------------------------------------------ main
def build(dates, cv, i0, i1, tbill, out_dir="trader"):
    rf = (1 + tbill) ** (1 / 252.0) - 1
    spx = cv["spx_scaled"]
    r_spx = rets_of(spx)
    rows = []

    def add(group, name, rets, note=""):
        rows.append((group, name, summarize(rets, i0, i1), note))

    add("0", "S&P 500 (buy and hold)", r_spx, "benchmark, price index")
    add("0", "T-bills", [rf] * len(dates), "%.1f%%/yr assumed" % (100 * tbill))

    # 2. low volatility
    add("2", "l500_vol (reference)", rets_of(cv["l500_vol"]), "existing curve")
    add("2", "l500_vol 70% + T-bills 30%", [0.7 * r + 0.3 * rf for r in rets_of(cv["l500_vol"])], "daily-rebalanced blend")
    add("2", "S&P 70% + T-bills 30%", [0.7 * r + 0.3 * rf for r in r_spx], "daily-rebalanced blend")
    vt = []
    for t in range(len(dates)):
        s = mx.stdev(r_spx[max(1, t - 62):t + 1]) * math.sqrt(252) if t >= 64 else None
        vt.append(None if not s else min(1.0, 0.15 / s))
    add("2", "S&P 15% vol target", overlay(r_spx, rf, vt), "63-day vol, rest in T-bills")
    lv = lowvol_stock(out_dir, dates, i0, i1)
    if lv:
        add("2", "lowvol50 (stocks)", lv, "50 least volatile, top 500, mom > 0")
        add("2", "lowvol50 70% + T-bills 30%", [0.7 * r + 0.3 * rf for r in lv], "")

    # 3. trend filter
    above = [None if sma(spx, t, 200) is None else (1.0 if spx[t] > sma(spx, t, 200) else 0.0) for t in range(len(dates))]
    add("3", "S&P 200-day trend filter", overlay(r_spx, rf, above), "S&P > 200d avg, else T-bills")
    r_res = rets_of(cv["res_spx"])
    add("3", "res_spx (reference)", r_res, "existing curve")
    add("3", "res_spx + S&P trend filter", overlay(r_res, rf, above), "S&P > 200d avg, else T-bills")
    rs = cv["res_spx"]
    own = [None if sma(rs, t, 200) is None else (1.0 if rs[t] > sma(rs, t, 200) else 0.0) for t in range(len(dates))]
    add("3", "res_spx + own 200d filter", overlay(r_res, rf, own), "res_spx > its 200d avg")

    # 4. buy the dip
    add("4", "l500_dip (reference)", rets_of(cv["l500_dip"]), "existing curve")
    expo, cur = [], 0.8
    for t in range(len(dates)):
        hi = max(spx[max(0, t - 251):t + 1])
        if spx[t] <= 0.9 * hi:
            cur = 1.0
        elif spx[t] >= hi:
            cur = 0.8
        expo.append(cur)
    add("4", "S&P dip reserve 80/20", overlay(r_spx, rf, expo), "all in at -10% from 52w high")
    dpath = os.path.join(out_dir, "dips", "equity.csv")
    if os.path.exists(dpath):
        dd, dc = load_curves(dpath)
        if "dip_leader" in dc and dates[i0] in dd and dates[i1] in dd:
            j0, j1 = dd.index(dates[i0]), dd.index(dates[i1])
            rows.append(("4", "dip_leader (dips.py)", summarize(rets_of(dc["dip_leader"]), j0, j1), "stocks, idle money in S&P"))
    return rows, (sum(above[i0:i1]) / max(1, i1 - i0))


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out-dir", default="trader")
    ap.add_argument("--curves", default=None, help="default: <out-dir>/momentum/equity.csv")
    ap.add_argument("--start", default="2025-11-28", help="start close (value = 1 here)")
    ap.add_argument("--end", default="2026-11-20")
    ap.add_argument("--tbill", type=float, default=3.7, help="T-bill yield, %% a year (flat)")
    ap.add_argument("--dca", type=float, default=1000.0, help="monthly DCA amount")
    a = ap.parse_args(argv)
    dates, cv = load_curves(a.curves or os.path.join(a.out_dir, "momentum", "equity.csv"))
    i0 = bisect.bisect_right(dates, a.start) - 1
    i1 = bisect.bisect_right(dates, a.end) - 1
    if i0 < 200 or i1 <= i0:
        raise SystemExit("window must start at least 200 trading days into the curve file")
    rows, pct_on = build(dates, cv, i0, i1, a.tbill / 100.0, a.out_dir)
    d = dca(dates, cv["spx_scaled"], i0, i1, a.dca)
    lump = rows[0][2]

    lines = ["VOLATILE-MARKET STRATEGIES (exploratory, not pre-registered) | %s -> %s | T-bills %.1f%%/yr | 0.05%%/side"
             % (dates[i0], dates[i1], a.tbill), ""]
    names = {"0": "Benchmarks", "2": "2. Low volatility", "3": "3. Trend filter", "4": "4. Buy the dip"}
    hdr = "%-30s %8s %8s %7s  %s" % ("strategy", "return", "maxDD", "Sharpe", "note")
    lines += [hdr, "-" * len(hdr)]
    g = None
    for grp, n, m, note in rows:
        if grp != g:
            lines.append("[%s]" % names[grp])
            g = grp
        lines.append("%-30s %7.1f%% %7.1f%% %7.2f  %s" % (n, 100 * m["ret"], 100 * m["mdd"], m["sharpe"], note))
    lines += ["", "[1. Monthly DCA into the S&P: %d buys of $%.0f, first %s]" % (d["n"], a.dca, d["first"]),
              "  paid $%.0f, worth $%.0f at the end: gain %.1f%% on money put in" % (d["paid"], d["end"], 100 * d["gain"]),
              "  money-weighted return (IRR, annualized): %.1f%%" % (100 * d["irr"]),
              "  time-weighted return (from the first buy): %.1f%%   (lump sum at the start: %.1f%%)" % (100 * d["twr"], 100 * lump["ret"]),
              "  worst point vs money put in: %.1f%%" % (100 * d["worst"]),
              "", "S&P above its 200-day average on %.0f%% of days in the window." % (100 * pct_on)]
    text = "\n".join(lines)
    print(text)
    od = os.path.join(a.out_dir, "volatile")
    os.makedirs(od, exist_ok=True)
    open(os.path.join(od, "report.txt"), "w", encoding="utf-8").write(text + "\n")
    with open(os.path.join(od, "summary.csv"), "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["group", "strategy", "return_pct", "max_drawdown_pct", "sharpe", "note"])
        for grp, n, m, note in rows:
            w.writerow([grp, n, round(100 * m["ret"], 2), round(100 * m["mdd"], 2), round(m["sharpe"], 3), note])
        w.writerow(["1", "DCA monthly (TWR)", round(100 * d["twr"], 2), "", "", "IRR %.2f%%, gain on paid %.2f%%" % (100 * d["irr"], 100 * d["gain"])])
    return rows, d


if __name__ == "__main__":
    main()
