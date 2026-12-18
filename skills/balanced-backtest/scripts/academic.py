#!/usr/bin/env python3
"""University research ideas vs the live core (EXPLORATORY, PREREGISTERED.md Addendum 29). Python 3.8+, standard library only.

  py academic.py --out-dir trader10 --start 2017-11-30 --end 2026-11-20 --half 2022-11-30 --etfs "XLK XLF ..." \\
      [--ff5 F-F_Research_Data_5_Factors_2x3_daily_CSV.zip --mom F-F_Momentum_Factor_daily_CSV.zip] \\
      [--trials trader\\research\\ghtraders_10\\equity.csv]
Writes <out-dir>/academic/equity.csv and report.txt.

Lines (same engine as ghtraders.py: signal at the close of t, fill at the next open, 0.05% per side, top 500 stocks + ETFs, 25% vol dial):
  core      rebuild of the live res_etf_w (grid2 fw_u500_etf)
  o_hi52    George & Hwang (J. Finance 2004): rank by close / highest close of the last 252 sessions instead of residual momentum
  o_fip     Da, Gurun & Warachka (RFS 2014) "frog in the pan": of the top 40 by residual momentum, hold the 20 whose gains came
            most continuously (lowest information discreteness)
Diagnostics (no pass rule, they change nothing):
  factors   OLS of each line's daily excess return on Fama-French 5 factors + momentum (Ken French data library), Newey-West t-stats
  dsr       Bailey & Lopez de Prado deflated Sharpe ratio of core's daily return over the S&P 500, haircut for the number of trials
"""
import argparse, bisect, csv, io, json, math, os, statistics, sys, zipfile
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import ghtraders as gt
import momentum as mo

TOP, E = gt.TOP, gt.E
LINES = ["core", "o_hi52", "o_fip"]
HI_WIN, FIP_POOL = 252, 40
TRIALS = (25, 100, 400)          # 100 = headline count of variants tried across Addenda 1-29 (fixed before the run)
NW_LAGS = 5
FACTORS = ["Mkt-RF", "SMB", "HML", "RMW", "CMA", "Mom"]


# ------------------------------------------------------------------ signals (each reads bars up to t only)
def hi52(b, t):
    """Close on t / highest close over the last 252 sessions (George & Hwang). None with less history or no bar on t."""
    i = gt.at(b, t)
    if i is None or i < HI_WIN - 1:
        return None
    hi = max(b["c"][i - HI_WIN + 1:i + 1])
    return b["c"][i] / hi if hi > 0 else None


def fip_id(b, t):
    """Information discreteness over the residual-momentum window (sessions t-252 .. t-21):
    ID = sign(past return) x (share of down days - share of up days). Lower = gains came in many small steps. None if too short."""
    end = bisect.bisect_right(b["d"], t)
    lo, hi = end - 253, end - 22
    if lo < 0 or hi <= lo:
        return None
    c = b["c"]
    r = [c[i] / c[i - 1] - 1 for i in range(lo + 1, hi + 1)]
    pret = c[hi] / c[lo] - 1
    n = len(r)
    pos = sum(1 for x in r if x > 0) / n
    neg = sum(1 for x in r if x < 0) / n
    return (1 if pret > 0 else -1 if pret < 0 else 0) * (neg - pos)


def pick(line, ranked, ind, data, t, clen):
    """Raw weights for an Addendum 29 line (before the vol dial). `ranked` = names by residual momentum, best first."""
    if line == "o_hi52":
        h = {s: hi52(data[s], t) for s in ranked}
        top = sorted([s for s in ranked if h[s] is not None], key=lambda s: -h[s])[:TOP]   # stable: ties keep residual order
    elif line == "o_fip":
        pool = ranked[:FIP_POOL]
        idv = {s: fip_id(data[s], t) for s in pool}
        top = sorted(pool, key=lambda s: (idv[s] is None, idv[s] if idv[s] is not None else 0.0))[:TOP]
    else:
        raise ValueError(line)
    return {s: 1.0 / len(top) for s in top} if top else {}


# ------------------------------------------------------------------ Ken French factors
def read_french(path):
    """{iso date: {column: decimal return}} from a Ken French daily CSV (zipped or plain). Values in the file are percent."""
    if path.lower().endswith(".zip"):
        with zipfile.ZipFile(path) as z:
            txt = z.read(z.namelist()[0]).decode("latin-1")
    else:
        txt = open(path, encoding="latin-1").read()
    out, head = {}, None
    for line in io.StringIO(txt):
        p = [x.strip() for x in line.split(",")]
        if len(p) > 1 and p[0] == "" and any(p[1:]):
            head = p[1:]
        elif head and len(p[0]) == 8 and p[0].isdigit():
            if out and len(p) - 1 != len(head):
                break
            d = "%s-%s-%s" % (p[0][:4], p[0][4:6], p[0][6:])
            out[d] = {k: float(v) / 100 for k, v in zip(head, p[1:]) if v not in ("", "-99.99", "-999")}
        elif out and head:
            break                                             # a second table (annual etc.) would start here
    return out


def solve(A, b):
    """Gaussian elimination with partial pivoting; A is k x k (list of lists)."""
    k = len(A); M = [row[:] + [b[i]] for i, row in enumerate(A)]
    for c in range(k):
        p = max(range(c, k), key=lambda r: abs(M[r][c])); M[c], M[p] = M[p], M[c]
        if abs(M[c][c]) < 1e-18:
            raise ValueError("singular")
        for r in range(k):
            if r != c:
                f = M[r][c] / M[c][c]
                M[r] = [x - f * y for x, y in zip(M[r], M[c])]
    return [M[i][k] / M[i][i] for i in range(k)]


def inverse(A):
    k = len(A)
    cols = [solve(A, [1.0 if i == j else 0.0 for i in range(k)]) for j in range(k)]
    return [[cols[j][i] for j in range(k)] for i in range(k)]


def ols_nw(y, X, lags=NW_LAGS):
    """OLS of y on [1, X] with Newey-West (Bartlett) standard errors. Returns coef, t-stats, R^2 (coef[0] = intercept)."""
    Z = [[1.0] + list(x) for x in X]; n, k = len(Z), len(Z[0])
    ZZ = [[sum(z[i] * z[j] for z in Z) for j in range(k)] for i in range(k)]
    Zy = [sum(z[i] * yy for z, yy in zip(Z, y)) for i in range(k)]
    b = solve(ZZ, Zy)
    e = [yy - sum(bi * zi for bi, zi in zip(b, z)) for z, yy in zip(Z, y)]
    S = [[sum(Z[t][i] * Z[t][j] * e[t] ** 2 for t in range(n)) for j in range(k)] for i in range(k)]
    for L in range(1, lags + 1):
        w = 1 - L / (lags + 1)
        for i in range(k):
            for j in range(k):
                g = sum(Z[t][i] * Z[t - L][j] * e[t] * e[t - L] for t in range(L, n))
                g2 = sum(Z[t - L][i] * Z[t][j] * e[t] * e[t - L] for t in range(L, n))
                S[i][j] += w * (g + g2)
    Q = inverse(ZZ)
    V = [[sum(Q[i][a] * S[a][c] * Q[c][j] for a in range(k) for c in range(k)) for j in range(k)] for i in range(k)]
    tstat = [b[i] / math.sqrt(V[i][i]) if V[i][i] > 0 else 0.0 for i in range(k)]
    my = sum(y) / n; sst = sum((v - my) ** 2 for v in y); sse = sum(v * v for v in e)
    return b, tstat, (1 - sse / sst) if sst else 0.0


def factor_table(cal, v, ff):
    """Rows [(model, alpha %/yr, alpha t, betas dict, R^2, n, first, last)] for CAPM and FF5+Mom."""
    y, X, ds = [], [], []
    for i in range(1, len(cal)):
        f = ff.get(cal[i])
        if f and all(k in f for k in FACTORS + ["RF"]) and v[i - 1] > 0:
            y.append(v[i] / v[i - 1] - 1 - f["RF"]); X.append([f[k] for k in FACTORS]); ds.append(cal[i])
    if len(y) < 60:
        return []
    out = []
    for name, cols in (("CAPM", [0]), ("FF5+Mom", list(range(len(FACTORS))))):
        b, ts, r2 = ols_nw(y, [[x[c] for c in cols] for x in X])
        out.append((name, 100 * 252 * b[0], ts[0], {FACTORS[c]: (b[1 + j], ts[1 + j]) for j, c in enumerate(cols)}, r2, len(y), ds[0], ds[-1]))
    return out


# ------------------------------------------------------------------ deflated Sharpe
EULER = 0.5772156649


def sharpe_d(r):
    sd = statistics.stdev(r)
    return statistics.mean(r) / sd if sd > 0 else 0.0


def deflated_sharpe(r, var_sr, n_trials):
    """Bailey & Lopez de Prado (2014). r = per-period returns of the chosen line, var_sr = variance of per-period Sharpe across
    the trials, n_trials = number of independent tries. Returns (SR, SR0 = best Sharpe expected from luck alone, DSR probability)."""
    nd = statistics.NormalDist()
    T = len(r); sr = sharpe_d(r); m = statistics.mean(r); sd = statistics.pstdev(r)
    g3 = sum((x - m) ** 3 for x in r) / T / sd ** 3
    g4 = sum((x - m) ** 4 for x in r) / T / sd ** 4
    sr0 = 0.0
    if n_trials > 1:
        sr0 = math.sqrt(var_sr) * ((1 - EULER) * nd.inv_cdf(1 - 1.0 / n_trials) + EULER * nd.inv_cdf(1 - 1.0 / (n_trials * math.e)))
    den = math.sqrt(max(1e-12, 1 - g3 * sr + (g4 - 1) / 4 * sr * sr))
    return sr, sr0, nd.cdf((sr - sr0) * math.sqrt(T - 1) / den)


def rets(v):
    return [v[i] / v[i - 1] - 1 for i in range(1, len(v))]


def trial_sharpes(curves, spx):
    """Per-period Sharpe of each line's daily return over the S&P 500."""
    rs = rets(spx)
    return {x: sharpe_d([a - b for a, b in zip(rets(v), rs)]) for x, v in curves.items()}


def load_trials(path, cal):
    """Equity curves of an earlier run (e.g. ghtraders equity.csv), aligned to cal. Returns {line: list}, or {} if unusable."""
    if not path or not os.path.exists(path):
        return {}
    rows = {r["date"]: r for r in csv.DictReader(open(path))}
    if not all(d in rows for d in cal):
        return {}
    keys = [k for k in rows[cal[0]] if k not in ("date", "spx", "core")]
    return {"gh_" + k: [float(rows[d][k]) for d in cal] for k in keys}


# ------------------------------------------------------------------ main
def main(argv=None):
    ap = argparse.ArgumentParser(); ap.add_argument("--out-dir", default="trader10")
    ap.add_argument("--start", default="2017-11-30"); ap.add_argument("--end", default="2026-11-20")
    ap.add_argument("--half", default="2022-11-30"); ap.add_argument("--etfs", default="")
    ap.add_argument("--ff5", default=""); ap.add_argument("--mom", default="")
    ap.add_argument("--trials", default="", help="equity.csv of earlier lines in the same window (adds them to the DSR trial set)")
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
    cv, P = gt.simulate(data, idx, cal, etfs, lines=LINES, pick=pick)
    i0 = mo.px_close(idx, cal[0]); spx = [E * mo.px_close(idx, d) / i0 for d in cal]
    od = os.path.join(a.out_dir, "academic"); os.makedirs(od, exist_ok=True)
    allc = dict(cv); allc["spx"] = spx
    with open(os.path.join(od, "equity.csv"), "w", newline="") as fh:
        w = csv.writer(fh); ks = list(allc); w.writerow(["date"] + ks)
        for i, d in enumerate(cal):
            w.writerow([d] + [round(allc[x][i], 2) for x in ks])
    yrs = len(cal) / 252
    S = {x: gt.stats(cal, v, a.half) for x, v in allc.items()}
    L = ["Addendum 29: university research ideas vs the live core, %s -> %s, halves split %s, $10k each, ETFs loaded %d"
         % (cal[0], cal[-1], a.half, len(etfs)), ""]
    L.append("%-8s %9s %8s %8s %7s %8s %9s %10s" % ("line", "ret%", "half1%", "half2%", "sharpe", "maxdd%", "aftertax%", "turnover/y"))
    for x, v in allc.items():
        s = S[x]; p = P.get(x)
        to = "%.1fx" % (p.traded / (sum(v) / len(v)) / yrs) if p else ""
        L.append("%-8s %9.1f %8.1f %8.1f %7.3f %8.1f %9.1f %10s" % (x, 100 * s["ret"], 100 * s["h1"], 100 * s["h2"], s["sharpe"],
                 100 * s["maxdd"], 100 * (after_tax(cal, v, a.tax) - 1), to))
    L += ["", "Rule inside this window (both halves > core, Sharpe >= core, maxDD within 5 points): h1 h2 sharpe dd"]
    for x in LINES[1:]:
        j = gt.judge(S, x)
        L.append("  %-8s %s  %s" % (x, " ".join("y" if j[k] else "N" for k in ("half1", "half2", "sharpe", "dd")),
                                     "all yes" if all(j.values()) else ""))

    L += ["", "FACTOR REGRESSION (daily excess return; Newey-West %d lags; alpha in %%/yr)" % NW_LAGS]
    ff = {}
    if a.ff5 and os.path.exists(a.ff5) and a.mom and os.path.exists(a.mom):
        f5, fm = read_french(a.ff5), read_french(a.mom)
        mk = next((k for k in next(iter(fm.values()), {}) if k.lower().startswith("mom")), None)
        ff = {d: dict(f5[d], Mom=fm[d][mk]) for d in f5 if d in fm and mk}
    if not ff:
        L.append("  Ken French files not available: skipped.")
    for x in ["core"] + LINES[1:] + ["spx"]:
        for name, al, at_, betas, r2, n, d0, d1 in (factor_table(cal, allc[x], ff) if ff else []):
            L.append("  %-8s %-8s alpha %+6.2f (t %+5.2f)  %s  R2 %.2f  n %d (%s..%s)" % (
                x, name, al, at_, " ".join("%s %+.2f(%+.1f)" % (k, bb, tt) for k, (bb, tt) in betas.items()), r2, n, d0, d1))

    L += ["", "DEFLATED SHARPE of core's daily return over the S&P 500 (Bailey & Lopez de Prado)"]
    trials = dict(cv); earlier = load_trials(a.trials, cal); trials.update(earlier)
    if a.trials and not earlier:
        L.append("  WARNING: %s missing or not aligned to this calendar; trial set = this run's lines only" % a.trials)
    ts = trial_sharpes(trials, spx)
    var_sr = statistics.variance(list(ts.values())) if len(ts) > 1 else 0.0
    act = [x - y for x, y in zip(rets(cv["core"]), rets(spx))]
    L.append("  trial set: %d lines (variance of their daily active Sharpe %.3g); annualized active Sharpe of core %.3f"
             % (len(ts), var_sr, sharpe_d(act) * math.sqrt(252)))
    for n in TRIALS:
        sr, sr0, p = deflated_sharpe(act, var_sr, n)
        L.append("  N=%-4d luck hurdle (annualized) %.3f  core %.3f  DSR %.3f  %s%s" % (
            n, sr0 * math.sqrt(252), sr * math.sqrt(252), p, "PASS (>= 0.95)" if p >= 0.95 else "not significant",
            "  <- headline" if n == 100 else ""))
    open(os.path.join(od, "report.txt"), "w").write("\n".join(L) + "\n")
    print("\n".join(L))


if __name__ == "__main__":
    main()
