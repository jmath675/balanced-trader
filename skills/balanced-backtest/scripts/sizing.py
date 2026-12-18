#!/usr/bin/env python3
"""Position sizing and partial trades vs the live core (EXPLORATORY, PREREGISTERED.md Addendum 40). Python 3.8+, standard library only.

  py sizing.py --out-dir trader10 --start 2017-11-30 --end 2026-11-20 --half 2022-11-30 --etfs "XLK XLF ..." \\
      [--ref trader10/grid2/equity.csv]
Writes <out-dir>/sizing/equity.csv, report.txt and verdict.txt.

Same engine as ghtraders.py (weekly signal at the close, fill at the next open, 0.05% per side, residual 12-1 top 20 with ETFs
competing, top-500 universe, 25% vol dial into the S&P from each line's own undialed sleeve curve). Only the sleeve weights differ.
"""
import argparse, csv, datetime as dt, json, os, random, sys
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import momentum as mo
from ghtraders import at, vol, stats, judge, TOP, SLIP, E

CAP = 0.10
SIZING = ["z_score", "z_rank", "z_tilt", "z_scorevol"]
SLICING = ["x_half", "x_third", "x_scalein", "x_scaleout", "x_ride", "x_band"]
CANDS = SIZING + SLICING
PLACEBOS = ["p_rand_%d" % k for k in range(1, 21)]
LINES = ["core"] + SIZING + ["o_invvol"] + SLICING + PLACEBOS


def normalize(w):
    tot = sum(w.values())
    return {s: x / tot for s, x in w.items()} if tot > 0 else {}


def cap(w, limit=CAP):
    """No weight above limit: excess spread pro rata over the uncapped names, repeated until none exceeds.
    With fewer than 1/limit names the cap cannot bind fully; then the normalized input is returned unchanged."""
    w = normalize({s: x for s, x in w.items() if x > 0})
    if not w or len(w) * limit < 1 - 1e-12:
        return w
    out, fixed = dict(w), set()
    for _ in range(len(w) + 1):
        over = [s for s in out if s not in fixed and out[s] > limit + 1e-12]
        if not over:
            break
        for s in over:
            fixed.add(s); out[s] = limit
        free = [s for s in out if s not in fixed]
        room = 1.0 - limit * len(fixed)
        base = sum(w[s] for s in free)
        if not free or base <= 0:
            break
        for s in free:
            out[s] = room * w[s] / base
    return out


def slice_move(cur, tgt, f):
    """Move each name the fraction f of the way from its current sleeve weight to target; under 0.5% is sold; renormalize."""
    new = {s: cur.get(s, 0.0) + f * (tgt.get(s, 0.0) - cur.get(s, 0.0)) for s in set(cur) | set(tgt)}
    return normalize({s: x for s, x in new.items() if x >= 0.005})


def current_weights(U, data, t):
    """Sleeve weights of the undialed shadow book at the close of t (holdings value / total holdings value)."""
    v = {s: q * mo.px_close(data[s], t) for s, q in U.sh.items() if q > 0 and mo.px_close(data[s], t) is not None}
    tot = sum(v.values())
    return {s: x / tot for s, x in v.items()} if tot > 0 else {}


def raw_weights(line, ranked, rs, cur, state, data, t):
    """Sleeve weights (sum 1, >= 0) for one line at the close of t. state is that line's own dict, mutated here."""
    top = ranked[:TOP]
    if not top:
        return {}
    n = len(top); eq = {s: 1.0 / n for s in top}
    if line == "core":
        return eq
    if line in ("z_score", "z_tilt", "z_scorevol"):
        sc = {s: max(0.0, rs[s]) for s in top}
        if line == "z_scorevol":
            sv = {}
            for s in top:
                i = at(data[s], t); v = vol(data[s]["c"], i, 20) if i is not None else None
                sv[s] = sc[s] / v if v else 0.0
            sc = sv
        z = normalize(sc) or eq
        if line == "z_tilt":
            z = {s: 0.5 * eq[s] + 0.5 * z[s] for s in top}
        return cap(z)
    if line == "z_rank":
        return cap({s: float(n - k) for k, s in enumerate(top)})
    if line == "o_invvol":
        import ghtraders
        return ghtraders.overlay_pick("o_invvol", ranked, None, data, t, {})
    if line in ("x_half", "x_third"):
        return slice_move(cur, eq, 0.5 if line == "x_half" else 1.0 / 3)
    if line == "x_scalein":
        half = state.get("half", set())
        new = {s for s in top if cur.get(s, 0.0) <= 0 and s not in half}
        state["half"] = new
        return normalize({s: (0.5 if s in new else 1.0) / n for s in top})
    if line == "x_scaleout":
        held = {s: 0.5 / n for s in ranked[TOP:40] if cur.get(s, 0.0) > 0}
        tg = dict(eq); tg.update(held)
        return normalize(tg)
    if line == "x_ride":
        w = {s: (cur[s] if cur.get(s, 0.0) > 0 else 1.0 / n) for s in top}
        return cap(w)
    if line == "x_band":
        w = {}
        for s in top:
            c = cur.get(s, 0.0)
            w[s] = c if c > 0 and abs(c * n - 1) <= 0.25 else 1.0 / n
        return normalize(w)
    if line.startswith("p_rand_"):
        rng = state.setdefault("rng", random.Random(int(line[7:])))
        return cap({s: rng.uniform(0, 1) for s in top})
    raise ValueError(line)


def simulate(data, idx, cal, etfs, lines=LINES):
    """Daily loop for every line (ghtraders' core loop). Returns {line: equity list aligned to cal}, {line: Port}."""
    P = {x: mo.Port(E, SLIP) for x in lines}
    U = {x: mo.Port(E, SLIP) for x in lines}
    st = {x: {} for x in lines}
    cv = {x: [E] for x in lines}; cu = {x: [] for x in lines}
    pend, uni = {}, None
    wk = lambda d: dt.date.fromisoformat(d).isocalendar()[:2]
    for k, t in enumerate(cal):
        for x in lines:
            if x in pend and pend[x][0] == t:
                P[x].rebalance(data, t, cal[k - 1], pend[x][1])
                U[x].rebalance(data, t, cal[k - 1], pend[x][2])
                del pend[x]
        if k > 0:
            for x in lines:
                cv[x].append(P[x].value(data, t))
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
        names = uni + [e for e in etfs if len(data[e]["d"]) > 300]
        rs = mo.residual_scores(data, idx, t, names)
        ranked = sorted(rs, key=lambda s: -rs[s])
        for x in lines:
            cur = current_weights(U[x], data, t)
            raw = raw_weights(x, ranked, rs, cur, st[x], data, t)
            sc = mo.vol_scale([E] + cu[x]); tf = {s: sc * w for s, w in raw.items()}
            if sc < 1:
                tf[mo.SPX] = tf.get(mo.SPX, 0) + 1 - sc
            pend[x] = (nx, tf, raw)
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
    od = os.path.join(a.out_dir, "sizing"); os.makedirs(od, exist_ok=True)
    shown = [x for x in cv if x not in PLACEBOS]
    with open(os.path.join(od, "equity.csv"), "w", newline="") as fh:
        w = csv.writer(fh); w.writerow(["date"] + shown)
        for i, d in enumerate(cal):
            w.writerow([d] + [round(cv[x][i], 2) for x in shown])
    yrs = len(cal) / 252
    S = {x: stats(cal, v, a.half) for x, v in cv.items()}
    L = ["Addendum 40: sizing and partial trades vs the live core, %s -> %s, halves split %s, $10k each, ETFs loaded %d"
         % (cal[0], cal[-1], a.half, len(etfs)), ""]
    L.append("%-15s %9s %8s %8s %7s %8s %9s %10s %9s" % ("line", "ret%", "half1%", "half2%", "sharpe", "maxdd%", "aftertax%",
                                                       "turnover/y", "costs$"))
    for x in shown:
        v = cv[x]; s = S[x]; at_ = 100 * (after_tax(cal, v, a.tax) - 1)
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
                  "OK" if ok else "FAILED (results void)")]
    pr = sorted(S[x]["ret"] for x in PLACEBOS)
    p95 = pr[18]
    L += ["", "Placebos (20 random weightings of the core's names), return %%: min %.1f / median %.1f / p95 %.1f / max %.1f"
          % (100 * pr[0], 50 * (pr[9] + pr[10]), 100 * p95, 100 * pr[-1])]
    L += ["", "Rule inside this window (both halves > core, Sharpe >= core, maxDD within 5 points): h1 h2 sharpe dd | beats placebo p95"]
    V = []
    for x in CANDS + ["o_invvol"]:
        j = judge(S, x); bp = S[x]["ret"] > p95; ok = all(j.values()) and bp
        L.append("  %-15s %s | %s  %s" % (x, " ".join("y" if j[k] else "N" for k in ("half1", "half2", "sharpe", "dd")),
                                          "y" if bp else "N", "(reference only)" if x == "o_invvol" else ("pass" if ok else "")))
        if x != "o_invvol":
            V.append("%s pass-in-window %s" % (x, "y" if ok else "N"))
    open(os.path.join(od, "report.txt"), "w").write("\n".join(L) + "\n")
    open(os.path.join(od, "verdict.txt"), "w").write("\n".join(V) + "\n")
    print("\n".join(L))


if __name__ == "__main__":
    main()
