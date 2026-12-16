#!/usr/bin/env python3
"""Sub-strategies as sleeves next to the live core, always or only in a market regime (EXPLORATORY, PREREGISTERED.md Addendum 34).
Python 3.8+, standard library only. Research only: never touches paper.py, auto.py, orders.py or the live account.

  py regime_sleeves.py run --out-dir trader10 --start 2017-11-30 --end 2026-11-20 --half 2022-11-30 \\
      --core trader10\\grid2\\equity.csv [--tag 10]
  py regime_sleeves.py judge trader10\\regime_sleeves\\summary.csv trader\\regime_sleeves\\summary.csv --out <dir>
Needs the S&P (%5EGSPC.json) and VIX (%5EVIX.json) in <out-dir>/cache; without the VIX file the vix25 regime is never on.

Sleeves (standalone books on our engine: signal at the close of t, fill at the next open, 0.05% per side, top 500 by dollar volume):
  mom10 rev20 crashdip preearn newsgap ipo small mega beta   (rules in Addendum 34)
Regimes (read at each weekly signal close): always, vix25, dd10, bear200.
Combined book: at each weekly signal, (1 - w) core + w sleeve if the regime is on, else 100% core; applied one session later
(at that close: a conservative stand-in for the next open); money moved between buckets costs 0.1%.
"""
import argparse, bisect, csv, datetime as dt, json, math, os, random, statistics, sys
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import momentum as mo
import metrics_extra as mx

E, SLIP, MOVE_COST = 10000.0, 0.0005, 0.001
SLEEVES = ["mom10", "rev20", "crashdip", "preearn", "newsgap", "ipo", "small", "mega", "beta"]
REGIMES = ["always", "vix25", "dd10", "bear200"]
WEIGHTS = [0.1, 0.2, 0.3]
PRIMARY_W = 0.2
P = {"crash_drop": 0.75, "crash_look": 3, "crash_hold": 40, "crash_slots": 10,
     "pe_vmult": 3.0, "pe_win": 30, "pe_lead_lo": 5, "pe_lead_hi": 9, "pe_min_age": 330, "pe_slots": 20, "pe_gap": 40,
     "ng_vmult": 3.0, "ng_abn": 0.05, "ng_hold": 20, "ng_slots": 20,
     "ipo_min_days": 30, "ipo_age_lo": 21, "ipo_age_hi": 252, "ipo_n": 20, "ipo_dv": 15e6, "ipo_px": 5.0,
     "vix": 25.0, "dd": 0.10, "ma": 200}


# ------------------------------------------------------------------ helpers (each reads bars up to t only)
def at(b, t):
    i = bisect.bisect_right(b["d"], t) - 1
    return i if i >= 0 and b["d"][i] == t else None


def add_days(d, n):
    return (dt.date.fromisoformat(d) + dt.timedelta(days=n)).isoformat()


def week_signal(cal, k):
    """True when cal[k] closes an ISO week or a month (grid2's weekly timing). Never on the last day (no next open)."""
    if k >= len(cal) - 1:
        return False
    t, nx = cal[k], cal[k + 1]
    wk = lambda d: dt.date.fromisoformat(d).isocalendar()[:2]
    return k == 0 or wk(nx) != wk(t) or nx[:7] != t[:7]


def betas(data, idx, t, names, n=252):
    """OLS beta of daily returns on the S&P over the last n sessions ending at t."""
    ir = {idx["d"][i]: idx["c"][i] / idx["c"][i - 1] - 1 for i in range(max(1, at(idx, t) - n - 5), at(idx, t) + 1)}
    out = {}
    for s in names:
        b = data[s]; e = at(b, t)
        if e is None or e < n:
            continue
        xs, ys = [], []
        for i in range(e - n + 1, e + 1):
            x = ir.get(b["d"][i])
            if x is not None:
                xs.append(x); ys.append(b["c"][i] / b["c"][i - 1] - 1)
        if len(xs) < 150:
            continue
        mx_, my_ = sum(xs) / len(xs), sum(ys) / len(ys)
        vx = sum((x - mx_) ** 2 for x in xs)
        if vx > 0:
            out[s] = sum((x - mx_) * (y - my_) for x, y in zip(xs, ys)) / vx
    return out


def ret_n(b, i, n):
    return b["c"][i] / b["c"][i - n] - 1 if i is not None and i >= n and b["c"][i - n] > 0 else None


def vol_shock(b, i, mult, n=50):
    if i is None or i < n:
        return False
    avg = sum(b["v"][i - n:i]) / n
    return avg > 0 and b["v"][i] >= mult * avg


def detect_reports(b, mult=P["pe_vmult"], win=P["pe_win"]):
    """Past report days from volume: volume >= mult x prior 50-day average and the highest volume within win sessions either side.
    Uses bars after D (up to D + win), so a detection may only be used long after D (Addendum 34: D at least 330 days before t)."""
    v, out, acc = b["v"], [], 0.0
    for i in range(len(v)):
        if i >= 50:
            if acc > 0 and v[i] >= mult * acc / 50 and v[i] >= max(v[max(0, i - win):i + win + 1]):
                out.append(b["d"][i])
            acc -= v[i - 50]
        acc += v[i]
    return out


# ------------------------------------------------------------------ books
class Book:
    """A sleeve's portfolio. Idle money sits in the S&P (^GSPC) for the event sleeves."""
    def __init__(self, data):
        self.p, self.data, self.exit = mo.Port(E, SLIP), data, {}

    def _px(self, s, u, prev):
        return mo.px_open(self.data[s], u) or mo.px_close(self.data[s], prev)

    def _trade(self, s, dollars, p, u):
        q = dollars / p; cost = abs(dollars) * SLIP
        if q < 0:
            q = max(q, -self.p.sh.get(s, 0.0))
        self.p._book(s, q, p, cost, u)
        self.p.cash -= q * p + cost; self.p.traded += abs(q * p); self.p.costs += cost
        nq = self.p.sh.get(s, 0.0) + q
        if nq <= 1e-12:
            self.p.sh.pop(s, None)
        else:
            self.p.sh[s] = nq

    def events(self, u, prev, sells, buys, slot):
        """At the open of u: sell `sells`, buy each of `buys` with `slot` x value (selling S&P as needed), park leftovers in the S&P."""
        spx = mo.SPX; sp = mo.px_open(self.data[spx], u)
        for s in sells:
            p = mo.px_open(self.data[s], u)
            if p is not None and self.p.sh.get(s, 0) > 0:
                self._trade(s, -self.p.sh[s] * p, p, u); self.exit.pop(s, None)
        val = self.p.value_at(self.data, u, prev)
        for s, ex in buys:
            p = mo.px_open(self.data[s], u)
            if p is None or s in self.p.sh:
                continue
            want = slot * val
            if self.p.cash < want * (1 + SLIP) and sp and self.p.sh.get(spx, 0) > 0:
                need = min(want * (1 + SLIP) - self.p.cash, self.p.sh[spx] * sp)
                self._trade(spx, -need / (1 + SLIP), sp, u)
            amt = min(want, self.p.cash / (1 + SLIP))
            if amt > 0:
                self._trade(s, amt, p, u); self.exit[s] = ex
        if sp and self.p.cash > 1.0:
            self._trade(spx, self.p.cash / (1 + SLIP), sp, u)


# ------------------------------------------------------------------ simulation
def simulate(data, idx, cal, vix=None, sleeves=SLEEVES):
    """Daily closing values for each sleeve over cal, and regime flags at each weekly signal."""
    data[mo.SPX] = idx
    B = {s: Book(data) for s in sleeves}; cv = {s: [] for s in sleeves}
    pend_w, pend_e = {}, {}
    last_evt = {s: {} for s in ("crashdip", "preearn", "newsgap")}
    uni, ranks = [], []
    idx0 = idx["d"][0]
    first = {s: b["d"][0] for s, b in data.items() if not s.startswith("^")}
    listed = {s for s, f in first.items() if f >= add_days(idx0, P["ipo_min_days"])}
    reports = {}                                             # symbol -> predicted report dates (detected day + 364), built lazily
    flags, sig = {r: [] for r in REGIMES}, []
    for k, t in enumerate(cal):
        prev = cal[k - 1] if k else t
        for s in sleeves:                                    # fills at today's open
            if s in pend_w and pend_w[s][0] == t:
                B[s].p.rebalance(data, t, prev, pend_w.pop(s)[1])
            if s in ("crashdip", "preearn", "newsgap"):
                due = [x for x, ex in B[s].exit.items() if ex <= k]
                buys = pend_e.pop(s, [])
                if due or buys or k == 0:
                    slot = 1.0 / {"crashdip": P["crash_slots"], "preearn": P["pe_slots"], "newsgap": P["ng_slots"]}[s]
                    room = {"crashdip": P["crash_slots"], "preearn": P["pe_slots"], "newsgap": P["ng_slots"]}[s] - (len(B[s].exit) - len(due))
                    B[s].events(t, prev, due, buys[:max(0, room)], slot)
        for s in sleeves:
            cv[s].append(B[s].p.value(data, t))
        if k >= len(cal) - 1:
            continue
        nx = cal[k + 1]
        if k == 0 or nx[:7] != t[:7] or not uni:              # month-end universe refresh (grid2's rule)
            snap, dv = mo.snapshot(data, t), mo.dollar_volumes(data, t)
            order = [x[0] for x in sorted(snap, key=lambda x: -dv.get(x[0], 0.0))]
            uni, ranks = order[:500], order[500:1500]
        ii = at(idx, t); spx_r1 = ret_n(idx, ii, 1)
        # ---- event sleeves: signals every day
        if "crashdip" in sleeves:
            ev = []
            for s in uni:
                b = data[s]; i = at(b, t); r = ret_n(b, i, P["crash_look"])
                if r is not None and r <= P["crash_drop"] - 1 and k - last_evt["crashdip"].get(s, -10**9) >= P["crash_hold"]:
                    ev.append((r, s))
            ev.sort()
            pend_e["crashdip"] = [(s, k + 1 + P["crash_hold"]) for _, s in ev if s not in B["crashdip"].exit or B["crashdip"].exit[s] <= k + 1]
            for _, s in ev:
                if s not in B["crashdip"].exit or B["crashdip"].exit[s] <= k + 1:
                    last_evt["crashdip"][s] = k
        if "newsgap" in sleeves and spx_r1 is not None:
            ev = []
            for s in uni:
                b = data[s]; i = at(b, t); r = ret_n(b, i, 1)
                if r is not None and r - spx_r1 >= P["ng_abn"] and vol_shock(b, i, P["ng_vmult"]) \
                        and k - last_evt["newsgap"].get(s, -10**9) >= P["ng_hold"]:
                    ev.append((-(r - spx_r1), s))
            ev.sort()
            pend_e["newsgap"] = [(s, k + 1 + P["ng_hold"]) for _, s in ev if s not in B["newsgap"].exit or B["newsgap"].exit[s] <= k + 1]
            for _, s in ev:
                if s not in B["newsgap"].exit or B["newsgap"].exit[s] <= k + 1:
                    last_evt["newsgap"][s] = k
        if "preearn" in sleeves:
            ev = []
            lo, hi, old = add_days(t, P["pe_lead_lo"]), add_days(t, P["pe_lead_hi"]), add_days(t, -P["pe_min_age"])
            for s in uni:
                if s not in reports:
                    reports[s] = [add_days(d, 364) for d in detect_reports(data[s])]
                ps = reports[s]
                j = bisect.bisect_left(ps, lo)
                if j < len(ps) and ps[j] <= hi and add_days(ps[j], -364) <= old \
                        and k - last_evt["preearn"].get(s, -10**9) >= P["pe_gap"]:
                    ex = bisect.bisect_right(cal, ps[j]) + 1     # open of the second session after P
                    ev.append((ps[j], s, ex))
            ev.sort()
            pend_e["preearn"] = [(s, ex) for _, s, ex in ev if s not in B["preearn"].exit]
            for _, s, _ in ev:
                last_evt["preearn"][s] = k
        # ---- weekly sleeves and regime flags
        if not week_signal(cal, k):
            continue
        sig.append(k)
        vx = mo.px_close(vix, t) if vix else None
        hi252 = max(idx["c"][max(0, ii - 251):ii + 1])
        ma = sum(idx["c"][ii - P["ma"] + 1:ii + 1]) / P["ma"] if ii >= P["ma"] - 1 else None
        flags["always"].append(True)
        flags["vix25"].append(vx is not None and vx > P["vix"])
        flags["dd10"].append(idx["c"][ii] <= (1 - P["dd"]) * hi252)
        flags["bear200"].append(ma is not None and idx["c"][ii] < ma)
        rs = None
        def ew(names):
            return {s: 1.0 / len(names) for s in names} if names else {mo.SPX: 1.0}
        if any(x in sleeves for x in ("mom10", "mega")):
            rs = mo.residual_scores(data, idx, t, uni)
        if "mom10" in sleeves:
            pend_w["mom10"] = (nx, ew(sorted(rs, key=lambda s: -rs[s])[:10]))
        if "mega" in sleeves:
            top100 = set(uni[:100])
            pend_w["mega"] = (nx, ew([s for s in sorted(rs, key=lambda s: -rs[s]) if s in top100][:10]))
        if "small" in sleeves:
            rsm = mo.residual_scores(data, idx, t, ranks)
            pend_w["small"] = (nx, ew(sorted(rsm, key=lambda s: -rsm[s])[:20]))
        if "rev20" in sleeves:
            r5 = ret_n(idx, ii, 5); sc = {}
            for s in uni:
                x = ret_n(data[s], at(data[s], t), 5)
                if x is not None and r5 is not None:
                    sc[s] = x - r5
            pend_w["rev20"] = (nx, ew(sorted(sc, key=lambda s: sc[s])[:20]))
        if "beta" in sleeves:
            bt_ = betas(data, idx, t, uni)
            pend_w["beta"] = (nx, ew(sorted(bt_, key=lambda s: -bt_[s])[:20]))
        if "ipo" in sleeves:
            yo = []
            for s in listed:
                b = data[s]; i = at(b, t)
                if i is None or not (P["ipo_age_lo"] <= i + 1 <= P["ipo_age_hi"]) or b["c"][i] < P["ipo_px"]:
                    continue
                n = min(50, i + 1)
                dv = sum(b["v"][j] * b["c"][j] for j in range(i - n + 1, i + 1)) / n
                if dv >= P["ipo_dv"]:
                    yo.append((-dv, s))
            pend_w["ipo"] = (nx, ew([s for _, s in sorted(yo)[:P["ipo_n"]]]))
    return cv, B, flags, sig


def combine(core, sleeve, sig, on, w):
    """Combined book value per day. Decision at the close of sig[j] (regime flag on[j]) applies at the close one session later."""
    act = {}
    for j, k in enumerate(sig):
        act[k + 1] = w if on[j] else 0.0
    vc, vs, out, moved = core[0] * 1.0, 0.0, [core[0]], 0.0
    for k in range(1, len(core)):
        vc *= core[k] / core[k - 1]
        vs *= sleeve[k] / sleeve[k - 1] if sleeve[k - 1] > 0 else 1.0
        if k in act:
            v = vc + vs; m = abs(vs - act[k] * v); v -= MOVE_COST * m; moved += m
            vs, vc = act[k] * v, (1 - act[k]) * v
        out.append(vc + vs)
    return out


def seg_stats(dates, vals, lo=None, hi=None):
    """Return, Sharpe, max drawdown of vals between dates lo (exclusive start point = value at lo) and hi."""
    i0 = 0 if lo is None else max(i for i, d in enumerate(dates) if d <= lo)
    i1 = len(dates) - 1 if hi is None else max(i for i, d in enumerate(dates) if d <= hi)
    v = vals[i0:i1 + 1]
    return {"ret": v[-1] / v[0] - 1, "sharpe": mx.sharpe(mx.daily_returns(v)), "dd": mx.max_drawdown(v)}


def weekly_diag(core, sleeve, sig, on, n_boot=2000, seed=34):
    """Mean weekly sleeve-minus-core return over regime-on weeks (same one-session delay as combine), with a bootstrap 95% interval."""
    d = []
    for j in range(len(sig) - 1):
        if on[j]:
            a, b = sig[j] + 1, min(sig[j + 1] + 1, len(core) - 1)
            if b > a:
                d.append(sleeve[b] / sleeve[a] - core[b] / core[a])
    if len(d) < 2:
        return len(d), None, None, None
    rnd = random.Random(seed); n = len(d)
    bs = sorted(sum(d[rnd.randrange(n)] for _ in range(n)) / n for _ in range(n_boot))
    return n, sum(d) / n, bs[int(0.025 * n_boot)], bs[int(0.975 * n_boot) - 1]


def deflated_sharpe(rets, sr_trials, n_trials):
    """Bailey & Lopez de Prado (2014) DSR of a daily return series, given the Sharpe ratios (per day) of all trials."""
    nd = statistics.NormalDist(); T = len(rets)
    if T < 3:
        return None
    m = sum(rets) / T; sd = math.sqrt(sum((x - m) ** 2 for x in rets) / (T - 1))
    if sd == 0:
        return None
    sr = m / sd
    sk = sum((x - m) ** 3 for x in rets) / T / sd ** 3; ku = sum((x - m) ** 4 for x in rets) / T / sd ** 4
    v = statistics.pvariance(sr_trials) if len(sr_trials) > 1 else 0.0
    g = 0.5772156649
    sr0 = math.sqrt(v) * ((1 - g) * nd.inv_cdf(1 - 1.0 / n_trials) + g * nd.inv_cdf(1 - 1.0 / (n_trials * math.e)))
    den = math.sqrt(max(1e-12, 1 - sk * sr + (ku - 1) / 4 * sr * sr))
    return nd.cdf((sr - sr0) * math.sqrt(T - 1) / den)


def daily_excess(a, b):
    return [a[i] / a[i - 1] - b[i] / b[i - 1] for i in range(1, len(a))]


# ------------------------------------------------------------------ commands
def load_core(path, cal, col="fw_u500_etf"):
    r = {row["date"]: float(row[col]) for row in csv.DictReader(open(path))}
    missing = [d for d in cal if d not in r]
    if missing:
        raise SystemExit("core file lacks %d dates, first %s" % (len(missing), missing[0]))
    return [r[d] for d in cal]


def cmd_run(a):
    import dips
    data, idx = dips.load(a.out_dir)
    vp = os.path.join(a.out_dir, "cache", "%5EVIX.json")
    vix = json.load(open(vp)) if os.path.exists(vp) else None
    cal = [d for d in idx["d"] if a.start <= d <= a.end]
    core = load_core(a.core, cal)
    cv, B, flags, sig = simulate(data, idx, cal, vix, a.sleeves.split(","))
    od = os.path.join(a.out_dir, "regime_sleeves"); os.makedirs(od, exist_ok=True)
    with open(os.path.join(od, "equity.csv"), "w", newline="") as fh:
        w = csv.writer(fh); ks = list(cv); w.writerow(["date", "core"] + ks)
        for i, d in enumerate(cal):
            w.writerow([d, round(core[i], 2)] + [round(cv[x][i], 2) for x in ks])
    with open(os.path.join(od, "regimes.csv"), "w", newline="") as fh:
        w = csv.writer(fh); w.writerow(["date"] + REGIMES)
        for j, k in enumerate(sig):
            w.writerow([cal[k]] + [int(flags[r][j]) for r in REGIMES])
    yrs = len(cal) / 252
    L = ["Addendum 34: sleeves next to the live core (fw_u500_etf), %s -> %s, halves split %s, VIX %s" %
         (cal[0], cal[-1], a.half, "loaded" if vix else "MISSING (vix25 never on)"), ""]
    cs = {"full": seg_stats(cal, core), "h1": seg_stats(cal, core, None, a.half), "h2": seg_stats(cal, core, a.half)}
    L.append("Regime-on share of weekly signals: " + ", ".join("%s %.0f%%" % (r, 100.0 * sum(flags[r]) / len(sig)) for r in REGIMES))
    L += ["", "Sleeves alone            ret%   half1%   half2%  sharpe  maxdd%  turnover/y"]
    L.append("  %-18s %8.1f %8.1f %8.1f %7.3f %7.1f" % ("core", 100 * cs["full"]["ret"], 100 * cs["h1"]["ret"], 100 * cs["h2"]["ret"],
                                                       cs["full"]["sharpe"], 100 * cs["full"]["dd"]))
    for s, v in cv.items():
        f, h1, h2 = seg_stats(cal, v), seg_stats(cal, v, None, a.half), seg_stats(cal, v, a.half)
        L.append("  %-18s %8.1f %8.1f %8.1f %7.3f %7.1f %8.1fx" % (s, 100 * f["ret"], 100 * h1["ret"], 100 * h2["ret"], f["sharpe"],
                 100 * f["dd"], B[s].p.traded / (sum(v) / len(v)) / yrs))
    rows, srs = [], {}
    L += ["", "Combined books (w = sleeve share when the regime is on)", "  %-22s %4s %8s %8s %8s %7s %7s   %s" %
          ("sleeve.regime", "w", "ret%", "half1%", "half2%", "sharpe", "maxdd%", "weekly sleeve-core when on: n mean% [95%]")]
    for s in cv:
        for r in REGIMES:
            n, m, lo, hi = weekly_diag(core, cv[s], sig, flags[r])
            for wgt in WEIGHTS:
                c = combine(core, cv[s], sig, flags[r], wgt)
                f, h1, h2 = seg_stats(cal, c), seg_stats(cal, c, None, a.half), seg_stats(cal, c, a.half)
                ex = daily_excess(c, core)
                if wgt == PRIMARY_W:
                    srs["%s.%s" % (s, r)] = ex
                rows.append({"line": "%s.%s" % (s, r), "w": wgt, "ret": f["ret"], "h1": h1["ret"], "h2": h2["ret"], "sharpe": f["sharpe"],
                             "dd": f["dd"], "core_ret": cs["full"]["ret"], "core_h1": cs["h1"]["ret"], "core_h2": cs["h2"]["ret"],
                             "core_sharpe": cs["full"]["sharpe"], "core_dd": cs["full"]["dd"], "on_weeks": n,
                             "diag_mean": m, "diag_lo": lo, "diag_hi": hi})
                L.append("  %-22s %4.0f %8.1f %8.1f %8.1f %7.3f %7.1f   %s" % (
                    "%s.%s" % (s, r), 100 * wgt, 100 * f["ret"], 100 * h1["ret"], 100 * h2["ret"], f["sharpe"], 100 * f["dd"],
                    ("%d %+.2f [%+.2f, %+.2f]" % (n, 100 * m, 100 * lo, 100 * hi)) if (m is not None and wgt == PRIMARY_W) else ""))
    sd = lambda x: (sum(x) / len(x)) / statistics.pstdev(x) if len(x) > 1 and statistics.pstdev(x) > 0 else 0.0
    trial_sr = [sd(x) for x in srs.values()]
    for row in rows:
        if row["w"] == PRIMARY_W:
            ex = srs[row["line"]]
            row["dsr36"] = deflated_sharpe(ex, trial_sr, 36) if any(ex) else None
            row["dsr136"] = deflated_sharpe(ex, trial_sr, 136) if any(ex) else None
    keys = ["line", "w", "ret", "h1", "h2", "sharpe", "dd", "core_ret", "core_h1", "core_h2", "core_sharpe", "core_dd",
            "on_weeks", "diag_mean", "diag_lo", "diag_hi", "dsr36", "dsr136"]
    with open(os.path.join(od, "summary.csv"), "w", newline="") as fh:
        w = csv.DictWriter(fh, keys); w.writeheader()
        for row in rows:
            w.writerow({k: (round(v, 6) if isinstance(v, float) else v) for k, v in row.items()})
    L += ["", "Inside this window at w = 20% (beats core in both halves, Sharpe >= core, maxDD within 3 points): h1 h2 sharpe dd  DSR(36/136)"]
    for row in rows:
        if row["w"] != PRIMARY_W:
            continue
        j = judge_row(row)
        L.append("  %-22s %s  %s  %s" % (row["line"], " ".join("y" if j[x] else "N" for x in ("h1", "h2", "sharpe", "dd")),
                 "%.2f/%.2f" % (row["dsr36"], row["dsr136"]) if row.get("dsr36") is not None else "  -  ", "all yes" if all(j.values()) else ""))
    open(os.path.join(od, "report.txt"), "w").write("\n".join(L) + "\n")
    print("\n".join(L))


def judge_row(row):
    return {"h1": row["h1"] > row["core_h1"], "h2": row["h2"] > row["core_h2"], "sharpe": row["sharpe"] >= row["core_sharpe"],
            "dd": row["dd"] >= row["core_dd"] - 0.03}


def judge_row_v2(row, min_on=8, tol=0.01):
    """Pass rule v2 (Addendum 39): a half is active when the line was ON in >= min_on weekly signals of it (no on_hX columns = active).
    Active half: return > core's. Inactive half: return >= core's - tol. Both halves inactive = "insufficient" (cannot survive)."""
    act = {}
    for h in ("h1", "h2"):
        n = row.get("on_" + h)
        act[h] = True if n in (None, "") else float(n) >= min_on
    out = {}
    for h in ("h1", "h2"):
        out[h] = row[h] > row["core_" + h] if act[h] else row[h] >= row["core_" + h] - tol
    out["sharpe"] = row["sharpe"] >= row["core_sharpe"]; out["dd"] = row["dd"] >= row["core_dd"] - 0.03
    out["insufficient"] = not (act["h1"] or act["h2"])
    return out


def cmd_judge(a):
    def rd(p):
        out = {}
        for row in csv.DictReader(open(p)):
            if abs(float(row["w"]) - PRIMARY_W) < 1e-9:
                out[row["line"]] = {k: (float(v) if v not in ("", None) and k != "line" else v) for k, v in row.items()}
        return out
    A, B_ = rd(a.ten), rd(a.five)
    L = ["Addendum 34 verdict at w = 20%: SURVIVES = both halves of both windows beat the core, Sharpe >= core in both, maxDD within 3 points",
         "", "  %-22s %-12s %-12s %s" % ("sleeve.regime", "10y h1 h2 S D", "5y h1 h2 S D", "verdict")]
    surv = []
    for line in A:
        if line not in B_:
            continue
        ja, jb = judge_row(A[line]), judge_row(B_[line])
        ok = all(ja.values()) and all(jb.values())
        f = lambda j: " ".join("y" if j[x] else "N" for x in ("h1", "h2", "sharpe", "dd"))
        L.append("  %-22s %-12s %-12s %s" % (line, f(ja), f(jb), "SURVIVES" if ok else ""))
        if ok:
            surv.append(line)
    L += ["", "Survivors: " + (", ".join(surv) if surv else "NONE")]
    for line in surv:
        d36, d136 = A[line].get("dsr36"), A[line].get("dsr136")
        L.append("  %s 10y DSR N=36 %s, N=136 %s -> %s" % (line, d36, d136,
                 "could be luck" if d136 is None or d136 == "" or float(d136) < 0.95 else "survives deflation"))
    os.makedirs(a.out, exist_ok=True)
    open(os.path.join(a.out, "verdict.txt"), "w").write("\n".join(L) + "\n")
    print("\n".join(L))


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run"); r.add_argument("--out-dir", default="trader10"); r.add_argument("--start", default="2017-11-30")
    r.add_argument("--end", default="2026-11-20"); r.add_argument("--half", default="2022-11-30")
    r.add_argument("--core", required=True); r.add_argument("--sleeves", default=",".join(SLEEVES))
    j = sub.add_parser("judge"); j.add_argument("ten"); j.add_argument("five"); j.add_argument("--out", default="trader/research/sleeves34")
    a = ap.parse_args(argv)
    (cmd_run if a.cmd == "run" else cmd_judge)(a)


if __name__ == "__main__":
    main()
