#!/usr/bin/env python3
"""Challenge the luck check (deflated Sharpe), PREREGISTERED.md Addendum 36. EXPLORATORY, research only, stdlib only.

A "trial set" is a directory holding
  equity.csv   date, <baseline>, <sleeve1>, <sleeve2>, ...   daily values; column 2 is ALWAYS the baseline (core or S&P)
  regimes.csv  date, <regime1>, ...                           one row per weekly signal date, 0/1 flags
Every sleeve x regime pair is a trial: the combined book (1 - w) baseline + w sleeve while the regime is on (regime_sleeves.combine).
"""
import argparse, csv, itertools, math, operator, os, random, statistics, sys, time
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import regime_sleeves as rs

W = rs.PRIMARY_W
ND = statistics.NormalDist()


# ------------------------------------------------------------------ loading
def load_set(d, regimes=None, sleeves=None):
    """-> dict(cal, base, base_name, sleeves {name: curve}, sig [day index], flags {regime: [bool per sig]})."""
    rows = list(csv.DictReader(open(os.path.join(d, "equity.csv"))))
    cols = list(rows[0].keys()); base_name = cols[1]
    cal = [r["date"] for r in rows]; pos = {t: k for k, t in enumerate(cal)}
    base = [float(r[base_name]) for r in rows]
    names = [c for c in cols[2:] if sleeves is None or c in sleeves]
    sl = {s: [float(r[s]) for r in rows] for s in names}
    reg = list(csv.DictReader(open(os.path.join(d, "regimes.csv"))))
    sig = [pos[r["date"]] for r in reg if r["date"] in pos]
    rnames = [c for c in reg[0].keys() if c != "date" and (regimes is None or c in regimes)]
    flags = {g: [r[g] == "1" for r in reg if r["date"] in pos] for g in rnames}
    return {"cal": cal, "base": base, "base_name": base_name, "sleeves": sl, "sig": sig, "flags": flags}


def trials(S, w=W, flags=None):
    """{"sleeve.regime": combined daily curve}. flags overrides S["flags"] (e.g. placebo-shifted)."""
    fl = flags or S["flags"]
    return {"%s.%s" % (s, g): rs.combine(S["base"], v, S["sig"], fl[g], w) for s, v in S["sleeves"].items() for g in fl}


def excess(curve, base):
    return rs.daily_excess(curve, base)


# ------------------------------------------------------------------ Sharpe-based checks
def sharpe(r):
    s = statistics.pstdev(r) if len(r) > 1 else 0.0
    return (sum(r) / len(r)) / s if s > 0 else 0.0


def moments(r):
    T = len(r); m = sum(r) / T; sd = math.sqrt(sum((x - m) ** 2 for x in r) / (T - 1))
    sk = sum((x - m) ** 3 for x in r) / T / sd ** 3; ku = sum((x - m) ** 4 for x in r) / T / sd ** 4
    return T, m / sd, sk, ku


def psr(r, sr0=0.0):
    """Probabilistic Sharpe ratio: P(true per-period Sharpe > sr0)."""
    T, sr, sk, ku = moments(r)
    den = math.sqrt(max(1e-12, 1 - sk * sr + (ku - 1) / 4 * sr * sr))
    return ND.cdf((sr - sr0) * math.sqrt(T - 1) / den)


def expected_max_sr(var_trials, n):
    """Expected maximum per-period Sharpe of n independent null trials with the given cross-trial variance (DSR's SR0)."""
    if n <= 1:
        return 0.0
    g = 0.5772156649
    return math.sqrt(var_trials) * ((1 - g) * ND.inv_cdf(1 - 1.0 / n) + g * ND.inv_cdf(1 - 1.0 / (n * math.e)))


def dsr(r, sr_trials, n):
    """Same formula as regime_sleeves.deflated_sharpe but n may be fractional (N_eff) and n <= 1 means no deflation."""
    return psr(r, expected_max_sr(statistics.pvariance(sr_trials) if len(sr_trials) > 1 else 0.0, n))


def min_trl_years(r, sr0=0.0, conf=0.95, per_year=252):
    """Minimum track record length (Bailey & Lopez de Prado 2012) in years for PSR(sr0) >= conf at the observed moments."""
    T, sr, sk, ku = moments(r)
    if sr <= sr0:
        return float("inf")
    z = ND.inv_cdf(conf)
    return (1 + (1 - sk * sr + (ku - 1) / 4 * sr * sr) * (z / (sr - sr0)) ** 2) / per_year


# ------------------------------------------------------------------ effective number of trials
def _jacobi_eigs(A, sweeps=60, tol=1e-12):
    """Eigenvalues of a symmetric matrix (list of lists) by cyclic Jacobi rotations."""
    n = len(A); A = [row[:] for row in A]
    for _ in range(sweeps):
        off = sum(A[i][j] ** 2 for i in range(n) for j in range(i + 1, n))
        if off < tol:
            break
        for p in range(n - 1):
            for q in range(p + 1, n):
                if abs(A[p][q]) < 1e-15:
                    continue
                th = (A[q][q] - A[p][p]) / (2 * A[p][q])
                t = (1.0 if th >= 0 else -1.0) / (abs(th) + math.sqrt(th * th + 1))
                c = 1 / math.sqrt(t * t + 1); s = t * c
                for k in range(n):
                    akp, akq = A[k][p], A[k][q]
                    A[k][p] = c * akp - s * akq; A[k][q] = s * akp + c * akq
                for k in range(n):
                    apk, aqk = A[p][k], A[q][k]
                    A[p][k] = c * apk - s * aqk; A[q][k] = s * apk + c * aqk
    return sorted((A[i][i] for i in range(n)), reverse=True)


def corr_matrix(series):
    n = len(series[0]); Z = []
    for x in series:
        m = sum(x) / n; sd = math.sqrt(sum((v - m) ** 2 for v in x))
        Z.append([(v - m) / sd for v in x])
    k = len(Z); C = [[1.0] * k for _ in range(k)]
    for i in range(k):
        for j in range(i + 1, k):
            C[i][j] = C[j][i] = sum(map(operator.mul, Z[i], Z[j]))
    return C


def n_eff(ex):
    """(participation ratio, eigenvalue count for 95% of variance) of the correlation matrix of the trials' daily excess series."""
    ser = [v for v in ex.values() if any(v) and statistics.pstdev(v) > 0]
    if not ser:
        return 0.0, 0
    ev = [max(0.0, e) for e in _jacobi_eigs(corr_matrix(ser))]
    tot = sum(ev); pr = tot * tot / sum(e * e for e in ev)
    cum, cnt = 0.0, 0
    for e in ev:
        cum += e; cnt += 1
        if cum >= 0.95 * tot - 1e-9:
            break
    return pr, cnt


# ------------------------------------------------------------------ stationary bootstrap, multiple-testing families
def _boot_means(X, n_boot, block, seed):
    """X list of series (same length T). Politis-Romano stationary bootstrap, ONE index path per resample shared by all series.
    -> M[k][b] = mean of series k along path b."""
    T = len(X[0]); rnd = random.Random(seed); rr = rnd.random; ri = rnd.randrange; p = 1.0 / block
    M = [[0.0] * n_boot for _ in X]
    for b in range(n_boot):
        i = ri(T); path = []
        for _ in range(T):
            if rr() < p:
                i = ri(T)
            else:
                i += 1
                if i == T:
                    i = 0
            path.append(i)
        g = operator.itemgetter(*path)
        for k, x in enumerate(X):
            M[k][b] = sum(g(x)) / T
    return M


def _demean(x):
    m = sum(x) / len(x)
    return [v - m for v in x]


def boot_p_all(ex, n_boot=2000, block=20, seed=36):
    """{name: one-sided p of mean > 0}; all trials share the same resample paths. All-zero series get p = 1."""
    names = [k for k, v in ex.items() if any(v)]
    M = _boot_means([_demean(ex[k]) for k in names], n_boot, block, seed)
    out = {k: 1.0 for k in ex}
    for k, m in zip(names, M):
        mu = sum(ex[k]) / len(ex[k])
        out[k] = sum(1 for v in m if v >= mu) / n_boot
    return out


def stationary_bootstrap_p(r, n_boot=2000, block=20, seed=36):
    """One-sided p-value of mean(r) > 0 (resample the demeaned series, p = share of bootstrap means >= observed mean)."""
    return boot_p_all({"x": r}, n_boot, block, seed)["x"]


def holm(pvals, alpha=0.05):
    rej = set()
    m = len(pvals)
    for i, (k, p) in enumerate(sorted(pvals.items(), key=lambda kv: kv[1])):
        if p <= alpha / (m - i):
            rej.add(k)
        else:
            break
    return rej


def bh(pvals, alpha=0.05):
    items = sorted(pvals.items(), key=lambda kv: kv[1]); m = len(items); last = -1
    for i, (k, p) in enumerate(items):
        if p <= alpha * (i + 1) / m:
            last = i
    return {k for k, _ in items[:last + 1]}


def rc_spa(ex, n_boot=2000, block=20, seed=36):
    """(White RC p, Hansen SPA p): H0 = no trial has mean excess > 0. Joint stationary bootstrap, same paths for all trials."""
    names = [k for k, v in ex.items() if any(v) and statistics.pstdev(v) > 0]
    X = [ex[k] for k in names]; n = len(X[0]); sn = math.sqrt(n)
    mu = [sum(x) / n for x in X]
    M = _boot_means([_demean(x) for x in X], n_boot, block, seed)   # M[k][b] ~ bootstrap deviation of the mean
    om = [sn * statistics.pstdev(m) for m in M]
    # White: max sqrt(n) mean, non-studentized
    V = max(sn * m for m in mu)
    rc = sum(1 for b in range(n_boot) if max(sn * M[k][b] for k in range(len(X))) >= V) / n_boot
    # Hansen SPA, consistent: studentized, recentre only clearly negative trials
    th = -math.sqrt(2 * math.log(math.log(n)))
    t = [sn * mu[k] / om[k] if om[k] > 0 else 0.0 for k in range(len(X))]
    T = max(0.0, max(t))
    g = [mu[k] if t[k] <= th else 0.0 for k in range(len(X))]
    cnt = 0
    for b in range(n_boot):
        z = max(sn * (M[k][b] + g[k]) / om[k] for k in range(len(X)) if om[k] > 0)
        if max(0.0, z) >= T:
            cnt += 1
    return rc, cnt / n_boot


def white_rc(ex, n_boot=2000, block=20, seed=36):
    return rc_spa(ex, n_boot, block, seed)[0]


def hansen_spa(ex, n_boot=2000, block=20, seed=36):
    return rc_spa(ex, n_boot, block, seed)[1]


# ------------------------------------------------------------------ probability of backtest overfitting (CSCV)
def pbo_cscv(ex, blocks=16):
    """Bailey, Borwein, Lopez de Prado, Zhu (2017). Performance = Sharpe of daily excess. All C(blocks, blocks/2) IS/OOS splits."""
    ser = [v for v in ex.values() if any(v) and statistics.pstdev(v) > 0]
    N = len(ser)
    if N < 2:
        return None
    L = len(ser[0]) // blocks
    S = [[sum(x[b * L:(b + 1) * L]) for b in range(blocks)] for x in ser]
    Q = [[sum(v * v for v in x[b * L:(b + 1) * L]) for b in range(blocks)] for x in ser]
    TS = [sum(s) for s in S]; TQ = [sum(q) for q in Q]
    h = blocks // 2; nI = h * L; nO = (blocks - h) * L
    sr = lambda s, q, n: (s / n) / math.sqrt(max(1e-18, q / n - (s / n) ** 2))
    below = tot = 0
    for c in itertools.combinations(range(blocks), h):
        g = operator.itemgetter(*c)
        si = [sum(g(s)) for s in S]; qi = [sum(g(q)) for q in Q]
        isr = [sr(si[k], qi[k], nI) for k in range(N)]
        best = max(range(N), key=isr.__getitem__)
        osr = [sr(TS[k] - si[k], TQ[k] - qi[k], nO) for k in range(N)]
        rank = sum(1 for v in osr if v <= osr[best])
        w = rank / (N + 1.0)
        tot += 1
        if math.log(w / (1 - w)) <= 0:
            below += 1
    return below / tot


# ------------------------------------------------------------------ audit CLI
def _trial_rows(S, half):
    """{name: dict(curve, excess, ret, judge row)} for one set at w = W."""
    cal, base = S["cal"], S["base"]
    cs = {"ret": rs.seg_stats(cal, base), "h1": rs.seg_stats(cal, base, None, half), "h2": rs.seg_stats(cal, base, half)}
    out = {}
    for nm, c in trials(S).items():
        f, h1, h2 = rs.seg_stats(cal, c), rs.seg_stats(cal, c, None, half), rs.seg_stats(cal, c, half)
        row = {"h1": h1["ret"], "h2": h2["ret"], "sharpe": f["sharpe"], "dd": f["dd"], "core_h1": cs["h1"]["ret"], "core_h2": cs["h2"]["ret"],
               "core_sharpe": cs["ret"]["sharpe"], "core_dd": cs["ret"]["dd"]}
        out[nm] = {"ret": f["ret"], "ex": excess(c, base), "ok": all(rs.judge_row(row).values())}
    return out


def audit(a):
    t0 = time.time()
    A = _trial_rows(load_set(a.set), a.half)
    ok = {k: v["ok"] for k, v in A.items()}
    if a.set2:
        B = _trial_rows(load_set(a.set2), a.half2 or a.half)
        ok = {k: v and B[k]["ok"] if k in B else False for k, v in ok.items()}
    ex = {k: v["ex"] for k, v in A.items()}
    live = {k: v for k, v in ex.items() if any(v)}
    srs = [(sum(v) / len(v)) / statistics.pstdev(v) if any(v) and statistics.pstdev(v) > 0 else 0.0 for v in ex.values()]
    var = statistics.pvariance(srs)
    pr, c95 = n_eff(ex)
    pb = boot_p_all(ex, a.n_boot)
    hs, bs = holm(pb), bh(pb)
    rc, spa = rc_spa(ex, a.n_boot)
    pbo = pbo_cscv(ex)
    Ns = [("1", 1), ("2", 2), ("5", 5), ("10", 10), ("neff", pr), ("ntr", len(ex))] + ([("nprev", a.n_prev)] if a.n_prev else [])
    rows = []
    for k, v in ex.items():
        r = {"trial": k, "ret": A[k]["ret"], "rule": int(ok[k])}
        if any(v):
            r["psr"] = psr(v)
            for lab, n in Ns:
                r["dsr_" + lab] = dsr(v, srs, n)
            r["mintrl_y"] = min_trl_years(v)
        else:
            r["psr"] = None
        r.update(boot_p=pb[k], holm=int(k in hs), bh=int(k in bs))
        rows.append(r)
    keys = ["trial", "ret", "rule", "psr"] + ["dsr_" + l for l, _ in Ns] + ["mintrl_y", "boot_p", "holm", "bh"]
    os.makedirs(a.out, exist_ok=True)
    with open(os.path.join(a.out, "audit.csv"), "w", newline="") as fh:
        w = csv.DictWriter(fh, keys, restval=""); w.writeheader()
        for r in rows:
            w.writerow({k: (round(x, 6) if isinstance(x, float) else x) for k, x in r.items()})
    f3 = lambda x: "  -  " if x is None else "%.3f" % x
    L = ["Luck-check audit: %s%s, w=%.0f%%, %d trials (%d non-zero)" % (a.set, " + " + a.set2 if a.set2 else "", 100 * W, len(ex), len(live)),
         "N_eff participation ratio %.2f, eigenvalues for 95%% variance %d" % (pr, c95),
         "Trial-Sharpe variance (per day) %.3e, sd %.4f" % (var, math.sqrt(var)),
         "SR0 (per day) " + ", ".join("N=%s %.4f" % (("%.1f" % n if lab == "neff" else lab if lab not in ("ntr",) else str(n)) if lab != "nprev" else str(n),
                                                       expected_max_sr(var, n)) for lab, n in Ns),
         "White RC p %.3f, Hansen SPA p %.3f, PBO %s" % (rc, spa, f3(pbo)),
         "Bootstrap p<=0.05: %d trials; Holm rejects %d, BH rejects %d" % (sum(1 for p in pb.values() if p <= 0.05), len(hs), len(bs)),
         "DSR columns: " + " ".join(l for l, _ in Ns), ""]
    surv = [r for r in rows if r["rule"]]
    L.append("Rule survivors: " + (", ".join(r["trial"] for r in surv) if surv else "NONE"))
    for r in surv:
        L.append("%s ret %.0f%%  PSR %s  DSR %s  MinTRL %.1fy  boot p %.3f  Holm %s BH %s" % (
            r["trial"], 100 * r["ret"], f3(r["psr"]), " ".join("%s=%s" % (l, f3(r.get("dsr_" + l))) for l, _ in Ns),
            r["mintrl_y"], r["boot_p"], "y" if r["holm"] else "n", "y" if r["bh"] else "n"))
    L.append("")
    L.append("Lowest bootstrap p: " + ", ".join("%s %.3f" % (k, p) for k, p in sorted(pb.items(), key=lambda kv: kv[1])[:5]))
    L.append("Runtime %.0f s" % (time.time() - t0))
    open(os.path.join(a.out, "report.txt"), "w").write("\n".join(L) + "\n")
    print("\n".join(L))


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    u = sub.add_parser("audit"); u.add_argument("set"); u.add_argument("--set2"); u.add_argument("--half", default="2022-11-30")
    u.add_argument("--half2"); u.add_argument("--n-prev", type=int, default=None); u.add_argument("--n-boot", type=int, default=2000)
    u.add_argument("--out", required=True)
    a = ap.parse_args(argv)
    audit(a)


if __name__ == "__main__":
    main()
