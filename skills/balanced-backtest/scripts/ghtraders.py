#!/usr/bin/env python3
"""Open-source GitHub traders vs the live core (EXPLORATORY, PREREGISTERED.md Addendum 28). Python 3.8+, standard library only.

  py ghtraders.py --out-dir trader10 --start 2017-11-30 --end 2026-11-20 --half 2022-11-30 --etfs "XLK XLF ..." \\
      [--ref trader\\research\\add25_10\\grid2_equity.csv]
Writes <out-dir>/ghtraders/equity.csv and report.txt.

Lines (all on our engine: signal at the close of t, fill at the next open, 0.05% per side, top 500 stocks by dollar volume):
  core            rebuild of the live res_etf_w (grid2 fw_u500_etf): weekly residual top 20, ETFs in the ranking, 25% vol dial
  o_*             the core with one piece swapped for a GitHub strategy's indicator (rank, filter or weights)
  s_som, s_te     Clenow's Stocks on the Move and Trading Evolved momentum models, standalone
  s_macd/sar/ao/rsi  je-suis-tm/quant-trading indicators as timing books (equal weight across every top-500 stock that is "long")
  ew500_w         control for the timing books: all top-500 stocks, equal weight, weekly
Indicator code here is our own; the repositories were read for their rules and parameters only.
"""
import argparse, bisect, csv, datetime as dt, json, math, os, sys
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import momentum as mo

TOP, SLIP, E = 20, 0.0005, 10000.0
OVERLAYS = ["o_clenow_rank", "o_clenow_filt", "o_invvol", "o_macd", "o_sar", "o_ao", "o_rsi"]
TIMING = ["s_macd", "s_sar", "s_ao", "s_rsi"]
LINES = ["core"] + OVERLAYS + ["s_som", "s_te"] + TIMING + ["ew500_w"]
SOM = {"window": 90, "ma": 100, "gap": 0.15, "keep_top": 100, "risk": 0.001, "atr": 20, "index_ma": 200}
TE = {"window": 125, "min_score": 40.0, "n": 30, "vol": 20}


# ------------------------------------------------------------------ indicators (each reads bars up to index i only)
def at(b, t):
    """Index of day t in b, or None when b has no bar on t."""
    i = bisect.bisect_right(b["d"], t) - 1
    return i if i >= 0 and b["d"][i] == t else None


def sma(x, i, n):
    return sum(x[i - n + 1:i + 1]) / n if i >= n - 1 else None


def clenow_score(c, i, n):
    """Annualized exponential-regression slope of the last n closes x R^2 (in percent), as in Clenow's books."""
    if i < n - 1:
        return None
    ys = [math.log(v) for v in c[i - n + 1:i + 1] if v > 0]
    if len(ys) < n:
        return None
    mx_, my_ = (n - 1) / 2.0, sum(ys) / n
    sxx = sum((k - mx_) ** 2 for k in range(n))
    sxy = sum((k - mx_) * (y - my_) for k, y in enumerate(ys))
    syy = sum((y - my_) ** 2 for y in ys)
    slope = sxy / sxx
    r2 = sxy * sxy / (sxx * syy) if syy > 0 else 0.0
    return (math.exp(slope) ** 252 - 1) * 100 * r2


def big_move(c, i, n=90, lim=0.15):
    """True if any one-day close-to-close move in the last n sessions exceeded lim."""
    return any(abs(c[k] / c[k - 1] - 1) > lim for k in range(max(1, i - n + 1), i + 1) if c[k - 1] > 0)


def atr(b, i, n=20):
    if i < n:
        return None
    return sum(max(b["h"][k], b["c"][k - 1]) - min(b["l"][k], b["c"][k - 1]) for k in range(i - n + 1, i + 1)) / n


def vol(c, i, n=20):
    if i < n:
        return None
    r = [c[k] / c[k - 1] - 1 for k in range(i - n + 1, i + 1)]
    m = sum(r) / n
    return math.sqrt(sum((x - m) ** 2 for x in r) / (n - 1))


def sar_long(b):
    """Parabolic SAR (Wilder; AF 0.02 step 0.02 max 0.20): list of True where the trend is up (SAR below price)."""
    h, l, c = b["h"], b["l"], b["c"]
    n = len(c); out = [False] * n
    if n < 3:
        return out
    up = c[1] >= c[0]; s = l[0] if up else h[0]; ep = h[1] if up else l[1]; af = 0.02
    out[1] = up
    for i in range(2, n):
        s = s + af * (ep - s)
        if up:
            s = min(s, l[i - 1], l[i - 2])
            if l[i] < s:
                up, s, ep, af = False, ep, l[i], 0.02
            elif h[i] > ep:
                ep, af = h[i], min(0.2, af + 0.02)
        else:
            s = max(s, h[i - 1], h[i - 2])
            if h[i] > s:
                up, s, ep, af = True, ep, h[i], 0.02
            elif l[i] < ep:
                ep, af = l[i], min(0.2, af + 0.02)
        out[i] = up
    return out


def rsi_series(c, n=14):
    """Wilder RSI; None for the first n bars."""
    out = [None] * len(c)
    if len(c) <= n:
        return out
    g = [max(0.0, c[k] - c[k - 1]) for k in range(1, len(c))]
    d = [max(0.0, c[k - 1] - c[k]) for k in range(1, len(c))]
    ag, ad = sum(g[:n]) / n, sum(d[:n]) / n
    for i in range(n, len(c)):
        if i > n:
            ag = (ag * (n - 1) + g[i - 1]) / n; ad = (ad * (n - 1) + d[i - 1]) / n
        out[i] = 100.0 if ad == 0 else 100 - 100 / (1 + ag / ad)
    return out


def rsi_long(c):
    """je-suis-tm style: go long when RSI(14) < 30, stay long until RSI(14) > 70."""
    r, on, out = rsi_series(c), False, []
    for x in r:
        if x is not None:
            if x < 30:
                on = True
            elif x > 70:
                on = False
        out.append(on)
    return out


class Ind:
    """Per-symbol indicator cache. Series are computed causally (value at i uses bars <= i), so whole-history caching is safe."""
    def __init__(self, data):
        self.data, self.memo = data, {}

    def series(self, s):
        if s not in self.memo:
            b = self.data[s]; c = b["c"]
            mid = [(h + l) / 2 for h, l in zip(b["h"], b["l"])]
            n = len(c)
            def roll(x, k):
                out, acc = [None] * n, 0.0
                for i in range(n):
                    acc += x[i]
                    if i >= k:
                        acc -= x[i - k]
                    if i >= k - 1:
                        out[i] = acc / k
                return out
            s10, s21, a5, a34 = roll(c, 10), roll(c, 21), roll(mid, 5), roll(mid, 34)
            rs = rsi_series(c)
            self.memo[s] = {"macd": [a is not None and b_ is not None and a >= b_ for a, b_ in zip(s10, s21)],
                            "ao": [a is not None and b_ is not None and a > b_ for a, b_ in zip(a5, a34)],
                            "sar": sar_long(b), "rsi_ok": [x is None or x <= 70 for x in rs], "rsi_long": rsi_long(c)}
        return self.memo[s]

    def ok(self, kind, s, t):
        """Overlay filter: False drops the pick. No bar on t = keep (no information)."""
        b = self.data[s]; i = at(b, t)
        if i is None:
            return True
        if kind == "clenow_filt":
            m = sma(b["c"], i, SOM["ma"])
            return (m is None or b["c"][i] >= m) and not big_move(b["c"], i, SOM["window"], SOM["gap"])
        key = {"macd": "macd", "sar": "sar", "ao": "ao", "rsi": "rsi_ok"}[kind]
        return self.series(s)[key][i]

    def long(self, kind, s, t):
        b = self.data[s]; i = at(b, t)
        if i is None:
            return False
        return self.series(s)["rsi_long" if kind == "rsi" else kind][i]


# ------------------------------------------------------------------ portfolios
def weights_now(P, data, t):
    v = P.value(data, t)
    return {s: q * mo.px_close(data[s], t) / v for s, q in P.sh.items()} if v > 0 else {}


def som_targets(P, data, idx, t, names, ind, resize):
    """Stocks on the Move at the close of t. Returns target weights (missing = sell)."""
    elig = []
    for s in names:
        b = data[s]; i = at(b, t)
        if i is None:
            continue
        m = sma(b["c"], i, SOM["ma"])
        if m is None or b["c"][i] < m or big_move(b["c"], i, SOM["window"], SOM["gap"]):
            continue
        sc = clenow_score(b["c"], i, SOM["window"])
        if sc is not None:
            elig.append((sc, s))
    elig.sort(reverse=True)
    keep_set = {s for _, s in elig[:SOM["keep_top"]]}
    cur = weights_now(P, data, t)
    def size(s):
        b = data[s]; i = at(b, t); a = atr(b, i, SOM["atr"])
        return SOM["risk"] * b["c"][i] / a if a else 0.0
    tg = {}
    for s, w in cur.items():
        if s in keep_set:
            tg[s] = size(s) if resize else w
    ii = at(idx, t)
    m200 = sma(idx["c"], ii, SOM["index_ma"]) if ii is not None else None
    if m200 is None or idx["c"][ii] > m200:
        room = 1.0 - sum(tg.values())
        for _, s in elig:
            if s in tg:
                continue
            w = size(s)
            if w <= 0:
                continue
            if w > room:
                break
            tg[s] = w; room -= w
    tot = sum(tg.values())
    if tot > 1.0:
        tg = {s: w / tot for s, w in tg.items()}
    return tg


def te_targets(P, data, t, names):
    """Trading Evolved momentum model at the close of t."""
    sc = {}
    for s in names:
        b = data[s]; i = at(b, t)
        if i is None:
            continue
        x = clenow_score(b["c"], i, TE["window"])
        if x is not None:
            sc[s] = x
    keep = [s for s in P.sh if s in sc and sc[s] >= TE["min_score"]]
    buy = [s for s in sorted(sc, key=lambda s: -sc[s]) if s not in keep and sc[s] > TE["min_score"]][:max(0, TE["n"] - len(keep))]
    port = keep + buy
    iv = {}
    for s in port:
        b = data[s]; v = vol(b["c"], at(b, t), TE["vol"])
        if v:
            iv[s] = 1 / v
    tot = sum(iv.values())
    return {s: x / tot for s, x in iv.items()} if tot else {}


def overlay_pick(line, ranked, ind, data, t, clen):
    """The core's top-20 pick with one piece swapped. Returns (names, weights before the dial)."""
    if line == "o_clenow_rank":
        ranked = sorted(clen, key=lambda s: -clen[s])
    kind = line[2:]
    if kind in ("clenow_filt", "macd", "sar", "ao", "rsi"):
        top = [s for s in ranked if ind.ok(kind, s, t)][:TOP]
    else:
        top = ranked[:TOP]
    if not top:
        return {}
    if line == "o_invvol":
        iv = {}
        for s in top:
            b = data[s]; i = at(b, t); v = vol(b["c"], i, 20) if i is not None else None
            if v:
                iv[s] = 1 / v
        tot = sum(iv.values())
        if tot:
            return {s: x / tot for s, x in iv.items()}
    return {s: 1.0 / len(top) for s in top}


def stats(d, v, half):
    r = [v[i] / v[i - 1] - 1 for i in range(1, len(v)) if v[i - 1] > 0]
    m = sum(r) / len(r); sd = math.sqrt(sum((x - m) ** 2 for x in r) / max(1, len(r) - 1))
    peak, dd = v[0], 0.0
    for x in v:
        peak = max(peak, x); dd = min(dd, x / peak - 1)
    k = next(i for i, x in enumerate(d) if x >= half)
    return {"ret": v[-1] / v[0] - 1, "h1": v[k] / v[0] - 1, "h2": v[-1] / v[k] - 1,
            "sharpe": m / sd * math.sqrt(252) if sd else 0.0, "maxdd": dd}


def judge(S, line, ref="core"):
    """Addendum 28 rule inside one window: both halves beat the core, Sharpe >= core, maxDD no more than 5 points deeper."""
    p, c = S[line], S[ref]
    return {"half1": p["h1"] > c["h1"], "half2": p["h2"] > c["h2"], "sharpe": p["sharpe"] >= c["sharpe"],
            "dd": p["maxdd"] >= c["maxdd"] - 0.05}


def simulate(data, idx, cal, etfs, lines=LINES, pick=None):
    """Daily loop for every line. Returns {line: equity list aligned to cal}, {line: Port}.
    pick(line, ranked, ind, data, t, clen) builds an o_* line's raw weights (default overlay_pick; academic.py passes its own)."""
    pick = pick or overlay_pick
    ind = Ind(data)
    P = {x: mo.Port(E, SLIP) for x in lines}
    U = {x: mo.Port(E, SLIP) for x in lines if x == "core" or x.startswith("o_")}
    cv = {x: [E] for x in lines}; cu = {x: [] for x in U}
    pend, uni, nweek = {}, None, 0
    wk = lambda d: dt.date.fromisoformat(d).isocalendar()[:2]
    for k, t in enumerate(cal):
        for x in lines:
            if x in pend and pend[x][0] == t:
                P[x].rebalance(data, t, cal[k - 1], pend[x][1])
                if x in U:
                    U[x].rebalance(data, t, cal[k - 1], pend[x][2])
                del pend[x]
        if k > 0:
            for x in lines:
                cv[x].append(P[x].value(data, t))
            for x in U:
                cu[x].append(U[x].value(data, t))
        if k >= len(cal) - 1:
            continue
        nx = cal[k + 1]
        m_end = k == 0 or nx[:7] != t[:7]
        w_end = k == 0 or wk(nx) != wk(t)
        if not (m_end or w_end):
            continue
        if m_end or uni is None:       # as grid2: refreshed at month-end only, even if empty at the start (short history)
            snap, dv = mo.snapshot(data, t), mo.dollar_volumes(data, t)
            uni = [x[0] for x in sorted(snap, key=lambda x: -dv.get(x[0], 0.0)) if x[0] not in etfs][:mo.LARGE_N]
        nweek += 1
        names = uni + [e for e in etfs if len(data[e]["d"]) > 300]
        rs = mo.residual_scores(data, idx, t, names)
        ranked = sorted(rs, key=lambda s: -rs[s])
        clen = {}
        if "o_clenow_rank" in lines:
            for s in names:
                i = at(data[s], t)
                sc = clenow_score(data[s]["c"], i, SOM["window"]) if i is not None else None
                if sc is not None:
                    clen[s] = sc
        for x in lines:
            if x in U:
                raw = {s: 1.0 / len(ranked[:TOP]) for s in ranked[:TOP]} if x == "core" else pick(x, ranked, ind, data, t, clen)
                sc = mo.vol_scale([E] + cu[x]); tf = {s: sc * w for s, w in raw.items()}
                if sc < 1:
                    tf[mo.SPX] = tf.get(mo.SPX, 0) + 1 - sc
                pend[x] = (nx, tf, raw)
            elif x == "s_som":
                pend[x] = (nx, som_targets(P[x], data, idx, t, uni, ind, nweek % 2 == 0))
            elif x == "s_te":
                if m_end:
                    pend[x] = (nx, te_targets(P[x], data, t, uni))
            elif x == "ew500_w":
                pend[x] = (nx, {s: 1.0 / len(uni) for s in uni} if uni else {})
            elif x in TIMING:
                on = [s for s in uni if ind.long(x[2:], s, t)]
                pend[x] = (nx, {s: 1.0 / len(on) for s in on} if on else {})
    return cv, P


def main(argv=None):
    ap = argparse.ArgumentParser(); ap.add_argument("--out-dir", default="trader10")
    ap.add_argument("--start", default="2017-11-30"); ap.add_argument("--end", default="2026-11-20")
    ap.add_argument("--half", default="2022-11-30"); ap.add_argument("--etfs", default="")
    ap.add_argument("--ref", default="", help="grid2 equity.csv with fw_u500_etf for the reproduction check")
    ap.add_argument("--tax", type=float, default=0.33)
    a = ap.parse_args(argv)
    import dips
    from bullbear import after_tax
    data, idx = dips.load(a.out_dir); data[mo.SPX] = idx
    etfs = []
    for t in a.etfs.split():
        p = os.path.join(a.out_dir, "cache", t + ".json")
        if os.path.exists(p):
            b = json.load(open(p)); data[t] = {k: b[k] for k in ("d", "o", "h", "l", "c", "v")}; etfs.append(t)
    cal = [d for d in idx["d"] if a.start <= d <= a.end]
    cv, P = simulate(data, idx, cal, etfs)
    i0 = mo.px_close(idx, cal[0]); cv["spx"] = [E * mo.px_close(idx, d) / i0 for d in cal]
    od = os.path.join(a.out_dir, "ghtraders"); os.makedirs(od, exist_ok=True)
    with open(os.path.join(od, "equity.csv"), "w", newline="") as fh:
        w = csv.writer(fh); ks = list(cv); w.writerow(["date"] + ks)
        for i, d in enumerate(cal):
            w.writerow([d] + [round(cv[x][i], 2) for x in ks])
    yrs = len(cal) / 252
    S = {x: stats(cal, v, a.half) for x, v in cv.items()}
    L = ["Addendum 28: GitHub traders vs the live core, %s -> %s, halves split %s, $10k each, ETFs loaded %d"
         % (cal[0], cal[-1], a.half, len(etfs)), ""]
    L.append("%-15s %9s %8s %8s %7s %8s %9s %10s %9s" % ("line", "ret%", "half1%", "half2%", "sharpe", "maxdd%", "aftertax%",
                                                       "turnover/y", "costs$"))
    for x, v in cv.items():
        s = S[x]; at_ = 100 * (after_tax(cal, v, a.tax) - 1)
        p = P.get(x)
        to = "%.1fx" % (p.traded / (sum(v) / len(v)) / yrs) if p else ""
        L.append("%-15s %9.1f %8.1f %8.1f %7.3f %8.1f %9.1f %10s %9s" % (x, 100 * s["ret"], 100 * s["h1"], 100 * s["h2"], s["sharpe"],
                 100 * s["maxdd"], at_, to, "%.0f" % p.costs if p else ""))
    if a.ref and os.path.exists(a.ref):
        r = {row["date"]: float(row["fw_u500_etf"]) for row in csv.DictReader(open(a.ref))}
        if cal[0] in r and cal[-1] in r:
            ref = 100 * (r[cal[-1]] / r[cal[0]] - 1)
            ok = abs(ref - 100 * S["core"]["ret"]) <= 1.0
            L += ["", "Reproduction: core %.1f%% vs committed fw_u500_etf %.1f%% -> %s" % (100 * S["core"]["ret"], ref,
                  "OK" if ok else "FAILED (overlay results void)")]
    L += ["", "Rule inside this window (both halves > core, Sharpe >= core, maxDD within 5 points): h1 h2 sharpe dd"]
    for x in LINES[1:]:
        j = judge(S, x)
        L.append("  %-15s %s  %s" % (x, " ".join("y" if j[k] else "N" for k in ("half1", "half2", "sharpe", "dd")),
                                       "all yes" if all(j.values()) else ""))
    L += ["", "Timing books vs ew500_w (same stocks, no indicator): return / Sharpe"]
    for x in TIMING:
        L.append("  %-10s %+8.1f pts  %+.3f" % (x, 100 * (S[x]["ret"] - S["ew500_w"]["ret"]), S[x]["sharpe"] - S["ew500_w"]["sharpe"]))
    open(os.path.join(od, "report.txt"), "w").write("\n".join(L) + "\n")
    print("\n".join(L))


if __name__ == "__main__":
    main()
