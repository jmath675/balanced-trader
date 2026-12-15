#!/usr/bin/env python3
"""Challenge the luck check, PREREGISTERED.md Addendum 36 Q4-Q6: placebo timing, power, walk-forward. EXPLORATORY, research only, stdlib only.

  py luck_sim.py placebo <set> --half 2022-11-30 [--n 1000] --out dir     Q4: circularly shifted regime flags, 1,000 shifts
  py luck_sim.py power   <set> --half 2022-11-30 --out dir                Q5: synthetic worlds, PSR/DSR power at 1x and 3x length
  py luck_sim.py walk    <set> --start-oos 2020-11-30 --out dir           Q6: yearly re-selection policies P0..P5
<set> is a trial-set dir (equity.csv, regimes.csv; see luckcheck.py). Seed 36 everywhere.
"""
import argparse, bisect, csv, math, os, random, statistics, sys
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import luckcheck as lc
import regime_sleeves as rs
import metrics_extra as mx

SEED, ND = 36, statistics.NormalDist()


# ------------------------------------------------------------------ fast combiner (placebo)
class Fast:
    """rs.combine for many on/off patterns. Sig dates are fixed, so each weekly segment's growth path of the core and of a sleeve is
    precomputed once; a pattern only chooses the sleeve share (0 or w) per segment. Same one-session delay and 0.1% move cost as combine."""
    def __init__(self, S, w=lc.W):
        self.S, self.w, base = S, w, S["base"]; n = self.n = len(base)
        self.acts = [k + 1 for k in S["sig"] if k + 1 < n]; self.J = len(self.acts)
        self.hi = [self.acts[j + 1] if j + 1 < self.J else n - 1 for j in range(self.J)]
        self.pc = [self._path(base, j) for j in range(self.J)]
        self.ps, self.pw, self.gs = {}, {}, {}
        for s, v in S["sleeves"].items():
            self.ps[s] = [self._path(v, j, True) for j in range(self.J)]
            self.pw[s] = [[(1 - w) * c + w * x for c, x in zip(self.pc[j], self.ps[s][j])] for j in range(self.J)]
        self.gc = [p[-1] for p in self.pc]
        self.gs = {s: [p[-1] for p in ps] for s, ps in self.ps.items()}

    def _path(self, v, j, guard=False):
        out, x = [1.0], 1.0
        for k in range(self.acts[j] + 1, self.hi[j] + 1):
            x *= (v[k] / v[k - 1] if v[k - 1] > 0 else 1.0) if guard else v[k] / v[k - 1]
            out.append(x)
        return out

    def run(self, s, on):
        """-> (value after the action of each segment, final value)."""
        w, base, J = self.w, self.S["base"], self.J
        if not J:
            return [], base[-1]
        gcs, gss = self.gc, self.gs[s]; va = [0.0] * J
        v, frac = base[self.acts[0]], 0.0
        for j in range(J):
            a = w if on[j] else 0.0
            v -= rs.MOVE_COST * abs(frac * v - a * v); va[j] = v
            p = (1 - a) * gcs[j] + a * gss[j]; v *= p; frac = a * gss[j] / p
        return va, v

    def value(self, s, on, va, d):
        if not self.J or d < self.acts[0]:
            return self.S["base"][d]
        j = bisect.bisect_right(self.acts, d) - 1
        return va[j] * (self.pw[s][j] if on[j] else self.pc[j])[d - self.acts[j]]

    def curve(self, s, on, va=None):
        va = va or self.run(s, on)[0]; out = list(self.S["base"][:self.acts[0]] if self.J else self.S["base"])
        for j in range(self.J):
            p = self.pw[s][j] if on[j] else self.pc[j]
            out += [va[j] * x for x in (p if j == self.J - 1 else p[:-1])]
        return out


def shifted(f, off):
    off %= len(f)
    return f[-off:] + f[:-off] if off else list(f)


def rule_ref(S, half):
    cal, b = S["cal"], S["base"]
    return {"h1": rs.seg_stats(cal, b, None, half)["ret"], "h2": rs.seg_stats(cal, b, half)["ret"],
            "sh": rs.seg_stats(cal, b)["sharpe"], "dd": rs.seg_stats(cal, b)["dd"], "ih": max(i for i, d in enumerate(cal) if d <= half)}


def eval_trial(F, s, on, ref):
    """-> (full-window excess return, passes the Addendum 34 rule). Daily Sharpe and maxDD only when both halves already beat the core."""
    b, ih, n = F.S["base"], ref["ih"], F.n
    va, vend = F.run(s, on)
    exc = vend / b[0] - b[-1] / b[0]
    vh = F.value(s, on, va, ih)
    if not (vh / b[0] - 1 > ref["h1"] and vend / vh - 1 > ref["h2"]):
        return exc, False
    c = F.curve(s, on, va)
    j = rs.judge_row({"h1": vh / b[0] - 1, "h2": vend / vh - 1, "sharpe": mx.sharpe(mx.daily_returns(c)), "dd": mx.max_drawdown(c),
                      "core_h1": ref["h1"], "core_h2": ref["h2"], "core_sharpe": ref["sh"], "core_dd": ref["dd"]})
    return exc, all(j.values())


def cmd_placebo(a):
    S = lc.load_set(a.set); F = Fast(S); ref = rule_ref(S, a.half); rnd = random.Random(SEED)
    regs = [g for g in S["flags"] if g != "always"]; sl = list(S["sleeves"]); keys = [(s, g) for s in sl for g in regs]
    real = {k: eval_trial(F, k[0], S["flags"][k[1]], ref) for k in keys}
    cnt = {k: [0, 0] for k in keys}; any_pass = 0; any_pass_rows = []
    for it in range(a.n):
        fl = {g: shifted(S["flags"][g], rnd.randrange(1, len(S["flags"][g]))) for g in regs}
        anyp = False
        for k in keys:
            e, ok = eval_trial(F, k[0], fl[k[1]], ref)
            cnt[k][0] += e >= real[k][0] - 1e-12; cnt[k][1] += ok; anyp = anyp or ok
        any_pass += anyp
    rows = [{"trial": "%s.%s" % k, "real_excess": real[k][0], "real_passes_rule": int(real[k][1]), "placebo_p": cnt[k][0] / a.n,
             "placebo_pass_rate": cnt[k][1] / a.n} for k in keys]
    os.makedirs(a.out, exist_ok=True); write_csv(os.path.join(a.out, "placebo.csv"), rows)
    nreal = sum(r["real_passes_rule"] for r in rows)
    L = ["Q4 placebo timing: %s, %d shifts of non-'always' regime flags (offset 1..n-1, one per regime per shift), seed %d, half %s" % (a.set, a.n, SEED, a.half),
         "trials %d (always-regime trials unshiftable, left out); rule = both halves beat baseline, Sharpe >= baseline, maxDD within 3 points" % len(rows),
         "real trials passing the rule: %d" % nreal,
         "FAMILY false-positive rate (share of shifts where ANY trial passes the rule): %.3f" % (any_pass / a.n),
         "mean per-trial placebo pass rate: %.3f, max %.3f" % (statistics.mean(r["placebo_pass_rate"] for r in rows), max(r["placebo_pass_rate"] for r in rows)),
         "trials with placebo p <= 0.05: %d of %d (about %.1f expected by chance)" % (sum(r["placebo_p"] <= 0.05 for r in rows), len(rows), 0.05 * len(rows)),
         "", "%-22s %9s %5s %7s %9s" % ("trial", "real_exc%", "pass", "p", "plc_pass")]
    for r in sorted(rows, key=lambda r: r["placebo_p"]):
        L.append("%-22s %9.2f %5d %7.3f %9.3f" % (r["trial"], 100 * r["real_excess"], r["real_passes_rule"], r["placebo_p"], r["placebo_pass_rate"]))
    finish(a.out, L)


# ------------------------------------------------------------------ helpers
def write_csv(p, rows):
    with open(p, "w", newline="") as fh:
        w = csv.DictWriter(fh, list(rows[0])); w.writeheader()
        for r in rows:
            w.writerow({k: (round(v, 6) if isinstance(v, float) else v) for k, v in r.items()})


def finish(out, L):
    open(os.path.join(out, "report.txt"), "w").write("\n".join(L) + "\n"); print("\n".join(L))


def sb_idx(n, mean_block, size, rnd):
    """Stationary bootstrap (Politis-Romano) indices into a circular series of length n."""
    q, i, out = 1.0 / mean_block, rnd.randrange(n), []
    for _ in range(size):
        out.append(i)
        i = rnd.randrange(n) if rnd.random() < q else (i + 1) % n
    return out


def psr_raw(T, s1, s2, s3, s4, sr0=0.0):
    """PSR (as luckcheck.psr) from raw power sums of a length-T series (zeros need not be listed)."""
    m = s1 / T; v = s2 / T - m * m
    if v <= 1e-18:
        return 0.0
    sd = math.sqrt(v * T / (T - 1)); sdp = math.sqrt(v)
    c3 = s3 / T - 3 * m * s2 / T + 2 * m ** 3; c4 = s4 / T - 4 * m * s3 / T + 6 * m * m * s2 / T - 3 * m ** 4
    sr, sk, ku = m / sd, c3 / sd ** 3, c4 / sd ** 4
    den = math.sqrt(max(1e-12, 1 - sk * sr + (ku - 1) / 4 * sr * sr))
    return ND.cdf((sr - sr0) * math.sqrt(T - 1) / den)


def holm(ps, alpha=0.05):
    """Holm step-down at alpha; returns the set of rejected indices."""
    m, rej = len(ps), set()
    for r, i in enumerate(sorted(range(m), key=lambda i: ps[i])):
        if ps[i] <= alpha / (m - r):
            rej.add(i)
        else:
            break
    return rej


def sb_pvalues(series, mean_block, B, rnd):
    """One-sided stationary-bootstrap p-values of mean > 0, one set of resamples shared by all series (prefix sums over blocks)."""
    T = len(series[0]); q = 1.0 / mean_block; lq = math.log(1 - q) if q < 1 else None
    pre = []
    for x in series:
        p = [0.0]
        for v in x + x:
            p.append(p[-1] + v)
        pre.append(p)
    mu = [sum(x) / T for x in series]; cnt = [0] * len(series)
    for _ in range(B):
        blocks, tot = [], 0
        while tot < T:
            l = min(T - tot, 1 + (int(math.log(1 - rnd.random()) / lq) if lq else 0))
            blocks.append((rnd.randrange(T), l)); tot += l
        for i, p in enumerate(pre):
            if sum(p[s + l] - p[s] for s, l in blocks) / T - mu[i] >= mu[i]:
                cnt[i] += 1
    return [(1 + c) / (B + 1) for c in cnt]


# ------------------------------------------------------------------ Q5 power
def cmd_power(a):
    S = lc.load_set(a.set); rnd = random.Random(SEED); base, sig, n = S["base"], S["sig"], len(S["base"]); J = len(sig) - 1
    ih = max(i for i, d in enumerate(S["cal"]) if d <= a.half); jh = sum(1 for j in range(J) if sig[j] <= ih)
    wk, d_on, series = {}, {}, {}
    for s, v in S["sleeves"].items():
        for g, on in S["flags"].items():
            pos, d = [], []
            for j in range(J):
                x = v[min(sig[j + 1] + 1, n - 1)] / v[sig[j] + 1] - base[min(sig[j + 1] + 1, n - 1)] / base[sig[j] + 1] if on[j] and min(sig[j + 1] + 1, n - 1) > sig[j] + 1 else None
                if x is not None:
                    pos.append(j); d.append(x)
            wk["%s.%s" % (s, g)] = pos; d_on["%s.%s" % (s, g)] = d
            ser = [0.0] * J
            for j, x in zip(pos, d):
                ser[j] = lc.W * x
            series["%s.%s" % (s, g)] = ser
    N = len(series); var = statistics.pvariance([lc.sharpe(x) for x in series.values()]); rows = []
    cand = [t for t in series if d_on[t] and sum(d_on[t]) > 0]
    for t in cand:
        d, pos = d_on[t], wk[t]; n_on = len(d); mu = sum(d) / n_on
        row = {"trial": t, "on_weeks": n_on, "mean_weekly_excess": mu}
        for m in (1, 3):
            T, n1 = m * J, m * sum(1 for j in pos if j < jh)
            vm = var / m; sr0 = {"N": lc.expected_max_sr(vm, N), "136": lc.expected_max_sr(vm, 136)}
            res = {h: {"psr": 0, "dsrN": 0, "dsr136": 0, "half": 0, "psr_half": 0} for h in ("H0", "H1")}
            for _ in range(a.worlds):
                y = [d[i] for i in sb_idx(n_on, 4.0, m * n_on, rnd)]
                p1, p2, p3, p4 = sum(y), sum(v * v for v in y), sum(v ** 3 for v in y), sum(v ** 4 for v in y); f1 = sum(y[:n1])
                for h, c in (("H1", 0.0), ("H0", mu)):
                    k = m * n_on
                    s1, s2 = p1 - k * c, p2 - 2 * c * p1 + k * c * c
                    s3, s4 = p3 - 3 * c * p2 + 3 * c * c * p1 - k * c ** 3, p4 - 4 * c * p3 + 6 * c * c * p2 - 4 * c ** 3 * p1 + k * c ** 4
                    r = res[h]; ps = psr_raw(T, s1, s2, s3, s4)
                    hp = (f1 - n1 * c > 0) and (s1 - (f1 - n1 * c) > 0)
                    r["psr"] += ps >= 0.95; r["half"] += hp; r["psr_half"] += (ps >= 0.95) and hp
                    r["dsrN"] += psr_raw(T, s1, s2, s3, s4, sr0["N"]) >= 0.95; r["dsr136"] += psr_raw(T, s1, s2, s3, s4, sr0["136"]) >= 0.95
            for h in res:
                for k, v in res[h].items():
                    row["%dx_%s_%s" % (m, h, k)] = v / a.worlds
        rows.append(row)
    os.makedirs(a.out, exist_ok=True)
    if rows:
        write_csv(os.path.join(a.out, "power.csv"), rows)
    L = ["Q5 power: %s, %d worlds per cell, seed %d, half %s. WEEKLY approximation: combined weekly excess = 20%% x (sleeve - baseline weekly) on on-weeks, 0 off-weeks" % (a.set, a.worlds, SEED, a.half),
         "(no move cost, week = signal-to-signal). Stationary bootstrap of on-weeks (mean block 4). H1 keeps the observed mean, H0 demeans. 1x = %d weeks, 3x = tiled x3 (cross-trial Sharpe variance for the DSR divided by 3)." % J,
         "DSR cutoff: N = %d trials in the set and N = 136; trial-Sharpe variance from the real weekly series of all trials. Trials with real in-regime mean > 0: %d of %d." % (N, len(rows), N), ""]
    if rows:
        med = lambda k: statistics.median(r[k] for r in rows)
        L.append("%-4s %-3s %8s %8s %8s %8s %8s   (median share of worlds over trials)" % ("len", "hyp", "PSR>=.95", "DSR(N)", "DSR(136)", "halves+", "PSR&half"))
        for m in (1, 3):
            for h in ("H1", "H0"):
                L.append("%-4s %-3s %8.3f %8.3f %8.3f %8.3f %8.3f" % ("%dx" % m, h, *[med("%dx_%s_%s" % (m, h, k)) for k in ("psr", "dsrN", "dsr136", "half", "psr_half")]))
        top = max(rows, key=lambda r: r["mean_weekly_excess"]); L += ["", "largest real edge: %s mean weekly excess %.4f%%, on-weeks %d" % (top["trial"], 100 * top["mean_weekly_excess"], top["on_weeks"])]
        for m in (1, 3):
            L.append("  %dx H1: PSR %.3f DSR(N) %.3f DSR(136) %.3f halves+ %.3f | H0: PSR %.3f DSR(N) %.3f halves+ %.3f" % (
                m, top["%dx_H1_psr" % m], top["%dx_H1_dsrN" % m], top["%dx_H1_dsr136" % m], top["%dx_H1_half" % m], top["%dx_H0_psr" % m], top["%dx_H0_dsrN" % m], top["%dx_H0_half" % m]))
        L.append("trials with H1 DSR(N) power < 20%% at 1x: %d of %d; at 3x: %d of %d" % (sum(r["1x_H1_dsrN"] < .2 for r in rows), len(rows), sum(r["3x_H1_dsrN"] < .2 for r in rows), len(rows)))
    finish(a.out, L)


# ------------------------------------------------------------------ Q6 walk-forward
def safe(f, *x):
    try:
        return f(*x)
    except (ZeroDivisionError, ValueError):
        return None


def cmd_walk(a):
    S = lc.load_set(a.set); cal, base, n = S["cal"], S["base"], len(S["cal"]); rnd = random.Random(SEED)
    T = lc.trials(S); names = list(T); N = len(names)
    cuts = []
    for y in range(int(a.start_oos[:4]), int(cal[-1][:4]) + 1):
        i = bisect.bisect_left(cal, "%d-%s" % (y, a.start_oos[5:]))
        if i < n - 1:
            cuts.append(i)
    periods = [(cuts[k], cuts[k + 1] if k + 1 < len(cuts) else n - 1) for k in range(len(cuts))]
    periods = [p for p in periods if p[1] - p[0] >= 200]
    pols = ["P0", "P1", "P2", "P3", "P4", "P5"]; ret = {p: [] for p in pols}; rows = []; daily = {p: [] for p in pols}
    for i, e in periods:
        b = base[:i + 1]; m = i // 2; bsh, bdd = mx.sharpe(mx.daily_returns(b)), mx.max_drawdown(b)
        P1, ex, best = [], {}, (None, -9)
        for t in names:
            c = T[t][:i + 1]; ex[t] = lc.excess(c, b)
            r = c[-1] / c[0]
            if r > best[1]:
                best = (t, r)
            if (c[m] / c[0] > b[m] / b[0] and c[-1] / c[m] > b[-1] / b[m] and mx.sharpe(mx.daily_returns(c)) >= bsh and mx.max_drawdown(c) >= bdd - 0.03):
                P1.append(t)
        srs = [lc.sharpe(ex[t]) for t in names]
        P2 = [t for t in P1 if (safe(lc.dsr, ex[t], srs, N) or 0) >= 0.95]
        P3 = [t for t in P1 if (safe(lc.psr, ex[t]) or 0) >= 0.95]
        pv = sb_pvalues([ex[t] for t in names], 20, 500, rnd); rej = holm(pv); hs = {names[k] for k in rej}
        P4 = [t for t in P1 if t in hs]; chosen = {"P0": [], "P1": P1, "P2": P2, "P3": P3, "P4": P4, "P5": [best[0]]}
        row = {"year": cal[i][:4], "cutoff": cal[i], "oos_end": cal[e], "best_trial": best[0]}
        for p in pols:
            cs = chosen[p]
            r = [(sum(T[t][k] / T[t][k - 1] - 1 for t in cs) / len(cs)) if cs else base[k] / base[k - 1] - 1 for k in range(i + 1, e + 1)]
            daily[p] += r; g = 1.0
            for x in r:
                g *= 1 + x
            ret[p].append(g - 1); row["ret_" + p] = g - 1; row["n_" + p] = len(cs)
        rows.append(row)
    os.makedirs(a.out, exist_ok=True)
    if not rows:
        finish(a.out, ["no out-of-sample period (need data after %s)" % a.start_oos]); return
    write_csv(os.path.join(a.out, "walk.csv"), rows)

    def stats(r):
        c = [1.0]
        for x in r:
            c.append(c[-1] * (1 + x))
        w12 = min((c[k + 252] / c[k] - 1 for k in range(len(c) - 252)), default=c[-1] - 1)
        return c[-1] - 1, mx.sharpe(r), mx.max_drawdown(c), w12
    def ci(d):
        bs = sorted(sum(d[rnd.randrange(len(d))] for _ in d) / len(d) for _ in range(2000))
        return sum(d) / len(d), bs[50], bs[1949]
    L = ["Q6 walk-forward: %s, %d trials, yearly re-selection from %s, %d out-of-sample years (%s -> %s), seed %d" % (
         a.set, N, a.start_oos, len(rows), cal[periods[0][0]], cal[periods[-1][1]], SEED),
         "in-sample rule uses the in-sample midpoint as half split; DSR N = %d; Holm 5%% on stationary-bootstrap (block 20, 500 resamples) p-values of all trials; equal weight across chosen books; baseline when none chosen; P5 = best in-sample return, no rule" % N,
         "periods shorter than 200 sessions are dropped; the combined books are the full-sample curves (combiner is causal)", "",
         "%-3s %9s %7s %8s %9s %6s" % ("pol", "OOS ret%", "Sharpe", "maxDD%", "worst12m%", "years")]
    sm = []
    for p in pols:
        r, sh, dd, w12 = stats(daily[p]); held = sum(1 for x in rows if x["n_" + p])
        L.append("%-3s %9.1f %7.2f %8.1f %9.1f %3d/%d" % (p, 100 * r, sh, 100 * dd, 100 * w12, held, len(rows)))
        sm.append({"policy": p, "oos_return": r, "sharpe": sh, "maxdd": dd, "worst12m": w12, "years_holding": held})
    write_csv(os.path.join(a.out, "walk_summary.csv"), sm)
    L += ["", "yearly return difference, mean [95%% bootstrap over %d years], percentage points" % len(rows)]
    for p in pols[1:]:
        m_, lo, hi = ci([x - y for x, y in zip(ret[p], ret["P0"])]); L.append("  %s - P0: %+.2f [%+.2f, %+.2f]" % (p, 100 * m_, 100 * lo, 100 * hi))
    m_, lo, hi = ci([x - y for x, y in zip(ret["P1"], ret["P2"])]); L.append("  P1 - P2: %+.2f [%+.2f, %+.2f]" % (100 * m_, 100 * lo, 100 * hi))
    dd1, dd2 = stats(daily["P1"])[2], stats(daily["P2"])[2]
    L.append("mechanical verdict rule: " + ("DSR COSTING RETURN" if lo > 0 and dd1 >= dd2 - 0.03 else "DSR LIMITING LOSSES" if hi < 0 and dd2 >= dd1 - 0.03 else "NOT DECISIVE")
             + " (P1 maxDD %.1f%%, P2 maxDD %.1f%%)" % (100 * dd1, 100 * dd2))
    L += ["", "per year: cutoff, trials chosen P1/P2/P3/P4, returns P0 P1 P2 P5 (%)"]
    for r in rows:
        L.append("  %s %2d/%2d/%2d/%2d  %6.1f %6.1f %6.1f %6.1f" % (r["cutoff"], r["n_P1"], r["n_P2"], r["n_P3"], r["n_P4"], 100 * r["ret_P0"], 100 * r["ret_P1"], 100 * r["ret_P2"], 100 * r["ret_P5"]))
    finish(a.out, L)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__); sub = ap.add_subparsers(dest="cmd", required=True)
    for name, fn in (("placebo", cmd_placebo), ("power", cmd_power), ("walk", cmd_walk)):
        p = sub.add_parser(name); p.add_argument("set"); p.add_argument("--out", required=True); p.set_defaults(fn=fn)
        if name != "walk":
            p.add_argument("--half", required=True)
        if name == "placebo":
            p.add_argument("--n", type=int, default=1000)
        if name == "power":
            p.add_argument("--worlds", type=int, default=1000)
        if name == "walk":
            p.add_argument("--start-oos", required=True)
    a = ap.parse_args(argv); a.fn(a)


if __name__ == "__main__":
    main()
