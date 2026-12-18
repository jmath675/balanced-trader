#!/usr/bin/env python3
"""Addendum 38: stock-metric combinations judged by market condition, with a family-level placebo (EXPLORATORY).
Python 3.8+, standard library only. Research only: never touches paper.py, auto.py, orders.py or the live account.

  py combos38.py run --out-dir trader10 --start 2017-11-30 --end 2026-11-20 --half 2022-11-30 --core trader10\\grid2\\equity.csv
  py combos38.py judge trader10\\combos38 trader\\combos38 --out trader\\research\\combos38
Needs %5EGSPC, %5EVIX, HYG, IEF and the Select Sector SPDRs (XLK XLF XLE XLV XLI XLY XLP XLU XLB) in <out-dir>/cache.
Engine, universe, costs, combiner as Addendum 35A. 8 stock metrics (percentile ranks within the week's top-500), 8 single-metric sleeves
and 10 combinations (top 20 by mean rank, equal weight, weekly), 8 conditions -> 144 cells at w = 20%.
"""
import argparse, bisect, csv, math, os, random, statistics, sys
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import momentum as mo
import regime_sleeves as rs
import regime35 as r35
import envregime as ev

N_PLACEBO, N_JOINT, SEED, MIN_SHIFT = 500, 200, 38, 52          # tests override these
TOP_N, W = 20, rs.PRIMARY_W
METRICS = ["MOM", "BETA", "LOW", "DD", "REV", "TURN", "LVOL", "HI52"]
LOW_WANTED = {"LOW", "REV", "LVOL"}                              # for these, low raw value = wanted (rank inverted)
COMBOS = {"C1": ["BETA", "LOW"], "C2": ["BETA", "REV"], "C3": ["DD", "TURN"], "C4": ["BETA", "DD", "TURN"], "C5": ["MOM", "LVOL"],
          "C6": ["MOM", "HI52"], "C7": ["MOM", "REV"], "C8": ["LOW", "REV", "TURN"], "C9": ["LVOL", "HI52"], "C10": ["MOM", "BETA"]}
SLEEVE_METRICS = {**{m: [m] for m in METRICS}, **COMBOS}
SLEEVES = list(SLEEVE_METRICS)
CONDITIONS = ["always", "dd10", "dd10_turn", "dd10_vixfall", "credit", "vix25", "calm", "disp_hi"]
DISP_ETFS = "XLK XLF XLE XLV XLI XLY XLP XLU XLB".split()
KEYS = ["line", "w", "ret", "h1", "h2", "sharpe", "dd", "core_ret", "core_h1", "core_h2", "core_sharpe", "core_dd", "on_weeks",
        "diag_mean", "diag_lo", "diag_hi", "tstat", "placebo_pct", "dsr144", "dsr312"]


# ------------------------------------------------------------------ metrics and ranks (bars up to t only)
def pct_rank(vals, low=False):
    """{name: rank in 0..1} (average rank for ties, 0 = smallest); low=True inverts so that a LOW raw value gets the HIGH rank."""
    items = sorted(vals.items(), key=lambda x: (x[1], x[0])); n = len(items); out = {}; i = 0
    while i < n:
        j = i
        while j + 1 < n and items[j + 1][1] == items[i][1]:
            j += 1
        r = 0.5 if n == 1 else (i + j) / 2.0 / (n - 1)
        for x in range(i, j + 1):
            out[items[x][0]] = 1.0 - r if low else r
        i = j + 1
    return out


def raw_metrics(data, idx, t, uni):
    """{metric: {symbol: raw value}} for the stocks of uni that have a bar on t. Each stock's metrics are computed once per signal."""
    ii = rs.at(idx, t); r5 = rs.ret_n(idx, ii, 5)
    mom, bet = mo.residual_scores(data, idx, t, uni), rs.betas(data, idx, t, uni)
    raw = {m: {} for m in METRICS}
    for s in uni:
        b = data[s]; i = rs.at(b, t)
        if i is None or i < 252 or s not in mom or s not in bet or r5 is None:
            continue
        c = b["c"]; win = c[i - 251:i + 1]; lo, hi = min(win), max(win); x = c[i]
        rets = [c[j] / c[j - 1] - 1 for j in range(i - 62, i + 1)]
        m_ = sum(rets) / 63
        raw["MOM"][s], raw["BETA"][s] = mom[s], bet[s]
        raw["LOW"][s], raw["DD"][s], raw["HI52"][s] = x / lo - 1, 1 - x / hi, x / hi
        raw["REV"][s] = x / c[i - 5] - 1 - r5
        raw["TURN"][s] = x / (sum(c[i - 9:i + 1]) / 10) - 1
        raw["LVOL"][s] = math.sqrt(sum((r - m_) ** 2 for r in rets) / 62)
    return raw


def sleeve_weights(ranks, top=TOP_N):
    """{sleeve: {symbol: weight}} from per-metric rank dicts: top `top` by mean rank over the sleeve's metrics, equal weight; none -> S&P."""
    out = {}
    for s, ms in SLEEVE_METRICS.items():
        names = set(ranks[ms[0]])
        for m in ms[1:]:
            names &= set(ranks[m])
        comp = {n: sum(ranks[m][n] for m in ms) / len(ms) for n in names}
        pick = sorted(comp, key=lambda n: (-comp[n], n))[:top]
        out[s] = {n: 1.0 / len(pick) for n in pick} if pick else {mo.SPX: 1.0}
    return out


def week_targets(data, idx, t, uni):
    raw = raw_metrics(data, idx, t, uni)
    return sleeve_weights({m: pct_rank(raw[m], m in LOW_WANTED) for m in METRICS})


# ------------------------------------------------------------------ conditions
def dispersion_series(idx, etfs):
    """Per S&P session: st.dev. across the 9 sector funds of their 20-session returns (None when any fund lacks history)."""
    out = []
    if any(s not in etfs for s in DISP_ETFS):
        return [None] * len(idx["d"])
    for d in idx["d"]:
        rr = []
        for s in DISP_ETFS:
            e = etfs[s]; i = r35.last_i(e, d)
            r = rs.ret_n(e, i, 20) if i >= 0 else None
            if r is None:
                break
            rr.append(r)
        out.append(statistics.stdev(rr) if len(rr) == len(DISP_ETFS) else None)
    return out


def disp_hi(disp, ii):
    w = disp[max(0, ii - 251):ii + 1]
    return ii >= 251 and len(w) == 252 and None not in w and disp[ii] > statistics.median(w)


def conditions_at(t, idx, vix, hyg, ief, data, disp):
    f = r35.flags_at(t, idx, vix, None, hyg, ief, data, [])
    ii = rs.at(idx, t); c = idx["c"]; vi = r35.last_i(vix, t)
    vx = vix["c"][vi] if vix and vi >= 0 else None
    out = {"always": True, "dd10": f["dd10"], "dd10_turn": f["dd10_turn"], "dd10_vixfall": f["dd10_vixfall"], "credit": f["credit"],
           "vix25": vx is not None and vx > 25.0,
           "calm": ii >= 199 and c[ii] > sum(c[ii - 199:ii + 1]) / 200 and vx is not None and vx < 20.0,
           "disp_hi": disp_hi(disp, ii)}
    return {k: bool(v) for k, v in out.items()}


# ------------------------------------------------------------------ simulation
def simulate(data, idx, cal, etfs, vix, hyg, ief):
    """All 18 sleeve books (daily closing values), the 8 condition flags and the weekly signal indices."""
    allb = dict(data); allb[mo.SPX] = idx
    P = {s: mo.Port(rs.E, rs.SLIP) for s in SLEEVES}; cv = {s: [] for s in SLEEVES}; pend = {}
    flags = {c: [] for c in CONDITIONS}; sig = []; uni = []
    disp = dispersion_series(idx, etfs)
    for k, t in enumerate(cal):
        prev = cal[k - 1] if k else t
        if pend and pend["d"] == t:
            for s in SLEEVES:
                P[s].rebalance(allb, t, prev, pend["w"][s])
            pend = {}
        for s in SLEEVES:
            cv[s].append(P[s].value(allb, t))
        if k >= len(cal) - 1:
            continue
        nx = cal[k + 1]
        if k == 0 or nx[:7] != t[:7] or not uni:
            snap, dv = mo.snapshot(data, t), mo.dollar_volumes(data, t)
            uni = [x[0] for x in sorted(snap, key=lambda x: -dv.get(x[0], 0.0))][:500]
        if not rs.week_signal(cal, k):
            continue
        sig.append(k)
        f = conditions_at(t, idx, vix, hyg, ief, data, disp)
        for c in CONDITIONS:
            flags[c].append(f[c])
        pend = {"d": nx, "w": week_targets(data, idx, t, uni)}
    return cv, flags, sig


# ------------------------------------------------------------------ weekly-segment arithmetic (shared by run and judge)
def cell_stats(gc, gs, on, w, n1):
    """(h1 return, h2 return, weekly Sharpe, maxDD) of the combined book from weekly growth segments; same arithmetic as rs.combine.
    on[j] decides after segment j (one-session delay). n1 = number of segments in the first half."""
    na = len(on); vc, vs, prev, peak, dd, s1, s2, vh = 1.0, 0.0, 1.0, 1.0, 0.0, 0.0, 0.0, 1.0
    for j in range(len(gc)):
        vc *= gc[j]; vs *= gs[j]
        if j < na:
            tw = w if on[j] else 0.0; v = vc + vs; m = abs(vs - tw * v); v -= rs.MOVE_COST * m
            vs, vc = tw * v, (1 - tw) * v
        v = vc + vs; r = v / prev - 1; s1 += r; s2 += r * r; prev = v
        if v > peak:
            peak = v
        elif v / peak - 1 < dd:
            dd = v / peak - 1
        if j == n1 - 1:
            vh = v
    n = len(gc); mean = s1 / n; var = (s2 - n * mean * mean) / (n - 1) if n > 1 else 0.0
    return vh - 1.0, prev / vh - 1.0, (mean / math.sqrt(var) * math.sqrt(52) if var > 1e-18 else 0.0), dd


def tstat(gc, gs, on):
    """In-condition weekly mean of (sleeve - core) growth over its standard error (the weekly_diag weeks)."""
    d = [gs[j + 1] - gc[j + 1] for j in range(len(on) - 1) if on[j]]
    if len(d) < 2:
        return None
    m = sum(d) / len(d); sd = math.sqrt(sum((x - m) ** 2 for x in d) / (len(d) - 1))
    return m / (sd / math.sqrt(len(d))) if sd > 0 else None


def placebo_pct(seg, on, w, real, n=None, seed=None):
    """Share of circular shifts (>= 52 weeks) of the ON series whose final value is below the real one (envregime's rule)."""
    n = N_PLACEBO if n is None else n; L = len(on)
    if L < 2 * MIN_SHIFT + 6 or not any(on):
        return None
    rnd = random.Random(SEED if seed is None else seed); below = 0
    for _ in range(n):
        s = rnd.randrange(MIN_SHIFT, L - MIN_SHIFT); below += ev.final_value(seg, on[s:] + on[:s], w) < real
    return below / n


def passes(st, cs):
    """RULE34 on (h1, h2, sharpe, dd) tuples."""
    return st[0] > cs[0] and st[1] > cs[1] and st[2] >= cs[2] and st[3] >= cs[3] - 0.03


# ------------------------------------------------------------------ run
def cmd_run(a):
    import dips
    data, idx = dips.load(a.out_dir)
    c = lambda s: r35.load_json(os.path.join(a.out_dir, "cache", s + ".json"))
    vix, hyg, ief = c("%5EVIX"), c("HYG"), c("IEF")
    etfs = {s: c(s) for s in DISP_ETFS if c(s)}
    cal = [d for d in idx["d"] if a.start <= d <= a.end]
    core = rs.load_core(a.core, cal)
    mo._IDX_RET.clear()
    cv, flags, sig = simulate(data, idx, cal, etfs, vix, hyg, ief)
    od = os.path.join(a.out_dir, "combos38"); os.makedirs(od, exist_ok=True)
    wr = lambda name, header, rows: csv.writer(open(os.path.join(od, name), "w", newline="")).writerows([header] + rows)
    wr("equity.csv", ["date", "core"] + SLEEVES, [[d, round(core[i], 2)] + [round(cv[s][i], 2) for s in SLEEVES] for i, d in enumerate(cal)])
    wr("regimes.csv", ["date"] + CONDITIONS, [[cal[k]] + [int(flags[x][j]) for x in CONDITIONS] for j, k in enumerate(sig)])
    segs = {s: ev.segments(core, cv[s], sig) for s in SLEEVES}
    gc = segs[SLEEVES[0]][0]; acts = [k + 1 for k in sig] + [len(cal) - 1]
    wr("weekly.csv", ["date", "end", "final", "h2", "core"] + SLEEVES,
       [[cal[sig[j]] if j < len(sig) else cal[-1], cal[acts[j]], int(j == len(sig)), int(cal[acts[j]] > a.half), repr(gc[j])] +
        [repr(segs[s][1][j]) for s in SLEEVES] for j in range(len(acts))])
    cs = {"full": rs.seg_stats(cal, core), "h1": rs.seg_stats(cal, core, None, a.half), "h2": rs.seg_stats(cal, core, a.half)}
    rows, ex = [], {}
    for s in SLEEVES:
        for cd in CONDITIONS:
            on = flags[cd]; cb = rs.combine(core, cv[s], sig, on, W)
            f, h1, h2 = rs.seg_stats(cal, cb), rs.seg_stats(cal, cb, None, a.half), rs.seg_stats(cal, cb, a.half)
            n, m, lo, hi = rs.weekly_diag(core, cv[s], sig, on)
            real = ev.final_value(segs[s], on, W)
            ex["%s.%s" % (s, cd)] = rs.daily_excess(cb, core)
            rows.append({"line": "%s.%s" % (s, cd), "w": W, "ret": f["ret"], "h1": h1["ret"], "h2": h2["ret"], "sharpe": f["sharpe"],
                         "dd": f["dd"], "core_ret": cs["full"]["ret"], "core_h1": cs["h1"]["ret"], "core_h2": cs["h2"]["ret"],
                         "core_sharpe": cs["full"]["sharpe"], "core_dd": cs["full"]["dd"], "on_weeks": n, "diag_mean": m,
                         "diag_lo": lo, "diag_hi": hi, "tstat": tstat(segs[s][0], segs[s][1], on),
                         "placebo_pct": None if cd == "always" else placebo_pct(segs[s], on, W, real)})
    sd = lambda x: (sum(x) / len(x)) / statistics.pstdev(x) if len(x) > 1 and statistics.pstdev(x) > 0 else 0.0
    trial = [sd(x) for x in ex.values()]
    for row in rows:
        e = ex[row["line"]]
        row["dsr144"] = rs.deflated_sharpe(e, trial, 144) if any(e) else None
        row["dsr312"] = rs.deflated_sharpe(e, trial, 312) if any(e) else None
    with open(os.path.join(od, "summary.csv"), "w", newline="") as fh:
        w = csv.DictWriter(fh, KEYS); w.writeheader()
        for row in rows:
            w.writerow({k: ("" if v is None else round(v, 6) if isinstance(v, float) else v) for k, v in row.items()})
    L = ["Addendum 38: %d sleeves x %d conditions at w = 20%%, %s -> %s, halves split %s, VIX %s, HYG/IEF %s, sector funds %d" %
         (len(SLEEVES), len(CONDITIONS), cal[0], cal[-1], a.half, bool(vix), bool(hyg and ief), len(etfs)), "",
         "Condition-on share of weekly signals: " + ", ".join("%s %.0f%%" % (x, 100.0 * sum(flags[x]) / len(sig)) for x in CONDITIONS),
         "core %.1f%% (h1 %.1f, h2 %.1f) Sharpe %.3f maxDD %.1f%%" % (100 * cs["full"]["ret"], 100 * cs["h1"]["ret"], 100 * cs["h2"]["ret"],
                                                                   cs["full"]["sharpe"], 100 * cs["full"]["dd"]), "",
         "Sleeves alone               ret%   sharpe  maxdd%"]
    for s in SLEEVES:
        f = rs.seg_stats(cal, cv[s]); L.append("  %-6s %12.1f %8.3f %7.1f" % (s, 100 * f["ret"], f["sharpe"], 100 * f["dd"]))
    L += ["", "  %-18s %8s %8s %8s %7s %7s %6s %7s %7s  R34" % ("sleeve.condition", "ret%", "half1%", "half2%", "sharpe", "maxdd%", "on", "t", "plac")]
    for row in rows:
        j = rs.judge_row(row)
        L.append("  %-18s %8.1f %8.1f %8.1f %7.3f %7.1f %6d %7s %7s  %s" % (
            row["line"], 100 * row["ret"], 100 * row["h1"], 100 * row["h2"], row["sharpe"], 100 * row["dd"], row["on_weeks"],
            "-" if row["tstat"] is None else "%.2f" % row["tstat"], "-" if row["placebo_pct"] is None else "%.2f" % row["placebo_pct"],
            "yes" if all(j.values()) else ""))
    open(os.path.join(od, "report.txt"), "w").write("\n".join(L) + "\n")
    print("\n".join(L))


# ------------------------------------------------------------------ judge
def load_window(d):
    """Read a run's summary.csv, regimes.csv and weekly.csv into the arrays the judge needs."""
    num = lambda v: None if v in ("", None, "None") else float(v)
    summ = {r["line"]: {k: (r[k] if k == "line" else num(r[k])) for k in r} for r in csv.DictReader(open(os.path.join(d, "summary.csv")))}
    reg = list(csv.DictReader(open(os.path.join(d, "regimes.csv"))))
    wk = list(csv.DictReader(open(os.path.join(d, "weekly.csv"))))
    flags = {c: [bool(int(r[c])) for r in reg] for c in CONDITIONS}
    gs = {s: [float(r[s]) for r in wk] for s in SLEEVES}
    gc = [float(r["core"]) for r in wk]
    n1 = sum(1 for r in wk if r["h2"] == "0")
    w = {"summ": summ, "flags": flags, "gc": gc, "gs": gs, "n1": n1, "L": len(reg), "end": [r["end"] for r in wk]}
    w["cs"] = cell_stats(gc, gc, [False] * len(gc), W, n1)
    return w


def split_line(line):
    s, c = line.split(".", 1); return s, c


def f1_stats(w10, w5, cells, on10, on5):
    """(weekly-recount number of cells passing RULE34 in both windows, mean 10y t-stat) for the given ON series per condition."""
    cnt, ts = 0, []
    for line in cells:
        s, c = split_line(line)
        t = tstat(w10["gc"], w10["gs"][s], on10[c])
        if t is not None:
            ts.append(t)
        if passes(cell_stats(w10["gc"], w10["gs"][s], on10[c], W, w10["n1"]), w10["cs"]) and \
                passes(cell_stats(w5["gc"], w5["gs"][s], on5[c], W, w5["n1"]), w5["cs"]):
            cnt += 1
    return cnt, (sum(ts) / len(ts) if ts else 0.0)


def f1(w10, w5, cells, n=None, seed=None):
    """F1 family timing: observed (weekly) count and mean t versus n joint circular shifts. One shift per window per draw, applied to all
    conditions; s10 in [52, L10-52], s5 in [52, L5-52], drawn in that order from one RNG."""
    n = N_JOINT if n is None else n
    obs_c, obs_t = f1_stats(w10, w5, cells, w10["flags"], w5["flags"])
    rnd = random.Random(SEED if seed is None else seed); nc, nt, nulls = 0, 0, []
    for _ in range(n):
        s10 = rnd.randrange(MIN_SHIFT, w10["L"] - MIN_SHIFT); s5 = rnd.randrange(MIN_SHIFT, w5["L"] - MIN_SHIFT)
        sh = lambda fl, s: {c: v[s:] + v[:s] for c, v in fl.items()}
        c_, t_ = f1_stats(w10, w5, cells, sh(w10["flags"], s10), sh(w5["flags"], s5))
        nulls.append((c_, t_)); nc += c_ >= obs_c; nt += t_ >= obs_t - 1e-12
    daily = sum(1 for l in cells if all(rs.judge_row(w10["summ"][l]).values()) and all(rs.judge_row(w5["summ"][l]).values()))
    return {"obs_count": obs_c, "obs_t": obs_t, "daily_count": daily, "p_count": nc / n, "p_t": nt / n, "nulls": nulls, "n": n}


def binom_tail(n, k, p):
    return sum(math.comb(n, i) * p ** i * (1 - p) ** (n - i) for i in range(k, n + 1))


def f2(w10, w5):
    """{line: (beats all parents in 10y, in 5y)} for the 10 combinations x 8 conditions, by daily combined-book return."""
    out = {}
    for cb, parents in COMBOS.items():
        for c in CONDITIONS:
            out["%s.%s" % (cb, c)] = tuple(all(w["summ"]["%s.%s" % (cb, c)]["ret"] > w["summ"]["%s.%s" % (p, c)]["ret"] for p in parents)
                                           for w in (w10, w5))
    return out


def book_path(gc, gs, on, w):
    """Combined-book value after each weekly segment (and its action)."""
    vc, vs, out = 1.0, 0.0, []
    for j in range(len(gc)):
        vc *= gc[j]; vs *= gs[j]
        if j < len(on):
            tw = w if on[j] else 0.0; v = vc + vs; m = abs(vs - tw * v); v -= rs.MOVE_COST * m; vs, vc = tw * v, (1 - tw) * v
        out.append(vc + vs)
    return out


def walk_forward(w10, cells, first=2020):
    """Each January: pick the non-always cell with the best combined-book return to date, hold it for the year. Also the equal-weight of
    every cell that passes RULE34 on the trailing data alone (halves = the trailing segments split in two). Returns [(year, ...)]."""
    paths = {l: book_path(w10["gc"], w10["gs"][split_line(l)[0]], w10["flags"][split_line(l)[1]], W) for l in cells}
    cp = book_path(w10["gc"], w10["gc"], [False] * len(w10["gc"]), W); end = w10["end"]; rows = []
    for y in range(first, int(end[-1][:4]) + 1):
        c0 = sum(1 for e in end if e < "%d-01-01" % y); c1 = sum(1 for e in end if e < "%d-01-01" % (y + 1))
        if c0 < 20 or c1 <= c0:
            continue
        a, b = c0 - 1, c1 - 1
        best = max(cells, key=lambda l: (paths[l][a], l))
        cst = cell_stats(w10["gc"][:c0], w10["gc"][:c0], [False] * c0, W, c0 // 2); okc = []
        for l in cells:
            s, c = split_line(l)
            if passes(cell_stats(w10["gc"][:c0], w10["gs"][s][:c0], w10["flags"][c][:c0], W, c0 // 2), cst):
                okc.append(l)
        g_best = paths[best][b] / paths[best][a]; g_core = cp[b] / cp[a]
        g_ew = sum(paths[l][b] / paths[l][a] for l in okc) / len(okc) if okc else g_core
        rows.append((y, best, g_best - 1, g_core - 1, len(okc), g_ew - 1))
    return rows


def cmd_judge(a):
    w10, w5 = load_window(a.ten), load_window(a.five)
    cells = [l for l in w10["summ"] if l in w5["summ"] and not l.endswith(".always")]
    L = ["Addendum 38 verdict (cells at w = 20%%; %d non-always cells in both windows)" % len(cells), ""]
    r = f1(w10, w5, cells)
    L += ["F1 FAMILY TIMING: statistic 1 = non-always cells passing RULE34 in BOTH windows; statistic 2 = mean 10y in-condition weekly t-stat.",
          "  Null: %d joint circular shifts, seed %d. One shift per window per draw (the windows have different lengths, so s10 in [52, L10-52] and"
          % (r["n"], SEED),
          "  s5 in [52, L5-52] are drawn from the same RNG, in that order), applied to all conditions at once in that window.",
          "  The observed count is recomputed at WEEKLY granularity (same footing as the shifted null); the p-value uses that count.",
          "  count: observed weekly %d (daily-based %d), null mean %.2f, max %d, p = %.3f" % (
              r["obs_count"], r["daily_count"], sum(x[0] for x in r["nulls"]) / r["n"], max(x[0] for x in r["nulls"]), r["p_count"]),
          "  mean t: observed %.3f, null mean %.3f, p = %.3f" % (r["obs_t"], sum(x[1] for x in r["nulls"]) / r["n"], r["p_t"]),
          "  F1: " + ("SUPPORTED" if r["p_count"] <= 0.05 or r["p_t"] <= 0.05 else
                      "condition timing not distinguishable from random timing in this data"), ""]
    F2 = f2(w10, w5)
    n10, n5, nb = sum(v[0] for v in F2.values()), sum(v[1] for v in F2.values()), sum(v[0] and v[1] for v in F2.values())
    N = len(F2)
    L += ["F2 COMBINATION VALUE: combination beats all its parents (daily combined-book return, same condition), %d cells." % N,
          "  10y %d (coin-flip expectation %.0f, P(>=) %.3f); 5y %d (%.0f, %.3f); both %d (%.0f, %.3f)  [binomial; cells correlated: indicative]" % (
              n10, N / 2.0, binom_tail(N, n10, 0.5), n5, N / 2.0, binom_tail(N, n5, 0.5), nb, N / 4.0, binom_tail(N, nb, 0.25)), ""]
    rows = []
    for l in cells:
        s, c = split_line(l)
        r34 = (all(rs.judge_row(w10["summ"][l]).values()), all(rs.judge_row(w5["summ"][l]).values()))
        pl = w10["summ"][l]["placebo_pct"]; f2v = F2.get(l, (True, True))
        rows.append({"line": l, "rule34_10y": int(r34[0]), "rule34_5y": int(r34[1]), "placebo_pct": pl, "f2_10y": int(f2v[0]), "f2_5y": int(f2v[1]),
                     "dsr144": w10["summ"][l]["dsr144"],
                     "promising": int(all(r34) and pl is not None and pl >= 0.90 and f2v[0] and f2v[1])})
    rule = [x for x in rows if x["rule34_10y"] and x["rule34_5y"]]
    prom = [x for x in rows if x["promising"]]
    L += ["RULE34 in both windows (daily): %d cells; PROMISING (RULE34 both + placebo >= 0.90 + F2 both for combinations): %d" % (len(rule), len(prom))]
    show = prom if prom else sorted(rule, key=lambda x: (-(x["placebo_pct"] or 0), x["line"]))[:3]
    L.append("  " + ("PROMISING cells" if prom else "none PROMISING; 3 best RULE34-both cells by 10y placebo percentile"))
    for x in show:
        L.append("    %-20s placebo %s F2 %d/%d DSR144 %s" % (x["line"], x["placebo_pct"], x["f2_10y"], x["f2_5y"], x["dsr144"]))
    L += ["", "WALK-FORWARD (descriptive, 10y weekly books): year, best-to-date cell, its return, core, #trailing-RULE34 cells, their equal-weight return"]
    for y, b, g, gc_, n, ge in walk_forward(w10, cells):
        L.append("  %d %-20s %+7.1f%% core %+7.1f%%  %3d cells %+7.1f%%" % (y, b, 100 * g, 100 * gc_, n, 100 * ge))
    os.makedirs(a.out, exist_ok=True)
    open(os.path.join(a.out, "verdict.txt"), "w").write("\n".join(L) + "\n")
    with open(os.path.join(a.out, "promising.csv"), "w", newline="") as fh:
        w = csv.DictWriter(fh, list(rows[0].keys()) if rows else ["line"]); w.writeheader()
        for x in sorted(rule, key=lambda x: (-x["promising"], -(x["placebo_pct"] or 0), x["line"])):
            w.writerow({k: ("" if v is None else v) for k, v in x.items()})
    print("\n".join(L))


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run"); r.add_argument("--out-dir", default="trader10"); r.add_argument("--start", default="2017-11-30")
    r.add_argument("--end", default="2026-11-20"); r.add_argument("--half", default="2022-11-30"); r.add_argument("--core", required=True)
    j = sub.add_parser("judge"); j.add_argument("ten"); j.add_argument("five"); j.add_argument("--out", default="trader/research/combos38")
    a = ap.parse_args(argv)
    (cmd_run if a.cmd == "run" else cmd_judge)(a)


if __name__ == "__main__":
    main()
