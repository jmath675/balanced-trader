#!/usr/bin/env python3
"""Addendum 39: five follow-ups (worst sectors, tightening tilt, defensive cushion, cyclicals after inflation peaks, pass rule v2).
EXPLORATORY. Python 3.8+, standard library only. Research only: never touches paper.py, auto.py, orders.py or the live account.

  py ideas39.py longrun --dir trader_long --start 1999-12-01 --end 2026-11-20 --half 2013-01-01 --out trader/research/ideas39_long
  py ideas39.py corerun --out-dir trader10 --long-dir trader_long --core trader10/grid2/equity.csv --start 2017-11-30 --end 2026-11-20 \\
      --half 2022-11-30 --sectors trader/sectors.json                                  # writes <out-dir>/ideas39/
  py ideas39.py judge TEN_SUMMARY FIVE_SUMMARY --long LONG_SUMMARY --env37 ENV10 ENV5 --out trader/research/ideas39
Engine, universe refresh, costs and combiner as envregime.py (Addendum 37 round 2).
"""
import argparse, bisect, csv, json, os, sys
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import momentum as mo
import regime_sleeves as rs
import envregime as er

W, N_PLACEBO, SEED, N_TRIALS, N_STK = 0.2, 500, 39, 39, 20
# idea -> (tilt, regime flag(s) or None for always ON)
IDEAS = {"worst_sectors": ("LOSER3", None), "tight": ("DEFE", ("fed_first_hike", "infl_high")), "cushion": ("DEFE", None),
         "infl_fall": ("CYC", ("infl_fall",))}
DIAG = {"tight_hike": ("DEFE", ("fed_first_hike",)), "tight_infl": ("DEFE", ("infl_high",))}
VERSIONS = ["etf", "stk_big", "stk_mom"]
RETURN_IDEAS = ["worst_sectors", "tight", "infl_fall"]


def flag_on(F, names, at):
    """Regime state at a session index: None = always on, else the OR of the named flags."""
    return True if names is None else any(F[n][at] for n in names)


# ------------------------------------------------------------------ stock pickers
def split_even(ranked, n):
    """ranked = {sector: [names, best first]}. Take names round-robin over the sectors (sector name order) until n are chosen,
    so the split is as even as the supply allows (a sector with too few names leaves its share to the others)."""
    out, depth, secs = [], 0, sorted(ranked)
    while len(out) < n and any(len(ranked[s]) > depth for s in secs):
        for s in secs:
            if len(out) < n and len(ranked[s]) > depth:
                out.append(ranked[s][depth])
        depth += 1
    return out


def wanted_sectors(funds, t, tilt):
    return {er.FUND_SECTOR[f] for f in er.fund_picks(funds, t, tilt)}


def big_picks(data, t, uni, sect, funds, tilt, n=N_STK):
    """stk_big: the wanted sectors' largest names by 63-session mean dollar volume, split evenly across the wanted sectors."""
    want = wanted_sectors(funds, t, tilt); ranked = {s: [] for s in want}
    for s in uni:
        sc = sect.get(s)
        if sc in want:
            b = data[s]; i = rs.at(b, t)
            if i is not None and i >= 62:
                ranked[sc].append((sum(b["c"][j] * b["v"][j] for j in range(i - 62, i + 1)) / 63.0, s))
    return split_even({k: [s for _, s in sorted(v, key=lambda x: (-x[0], x[1]))] for k, v in ranked.items()}, n)


def mom_picks(data, idx, t, uni, sect, funds, tilt, n=N_STK):
    """stk_mom: Addendum 37's stock_picks; for LOSER3 (whose stock rule there is a beta rule) top 126-session return inside the wanted sectors."""
    if tilt != "LOSER3":
        return er.stock_picks(data, idx, t, uni, sect, funds, tilt, n)
    want = wanted_sectors(funds, t, tilt); sc = {}
    for s in uni:
        if sect.get(s) in want:
            b = data[s]; i = rs.at(b, t)
            if i is not None and i >= 126:
                sc[s] = b["c"][i] / b["c"][i - 126] - 1
    return sorted(sc, key=lambda s: (-sc[s], s))[:n]


def sim_core_sleeves39(data, idx, funds, cal, sect, tilts):
    """As envregime.sim_core_sleeves (same monthly top-500 refresh, weekly signal, one-session delay) with the versions etf / big / mom."""
    allb = dict(data); allb.update(funds); allb[mo.SPX] = idx
    names = ["%s:%s" % (v, x) for v in ("etf", "big", "mom") for x in tilts]
    P = {x: mo.Port(rs.E, rs.SLIP) for x in names}; cv = {x: [] for x in names}; pend, sig, uni = {}, [], []
    for k, t in enumerate(cal):
        prev = cal[k - 1] if k else t
        for x in names:
            if x in pend and pend[x][0] == t:
                P[x].rebalance(allb, t, prev, pend.pop(x)[1])
            cv[x].append(P[x].value(allb, t))
        if k >= len(cal) - 1:
            continue
        nx = cal[k + 1]
        if k == 0 or nx[:7] != t[:7] or not uni:
            snap, dv = mo.snapshot(data, t), mo.dollar_volumes(data, t)
            uni = [x[0] for x in sorted(snap, key=lambda x: -dv.get(x[0], 0.0))][:500]
        if not rs.week_signal(cal, k):
            continue
        sig.append(k)
        for x in tilts:
            pend["etf:" + x] = (nx, er.ew(er.fund_picks(funds, t, x)))
            pend["big:" + x] = (nx, er.ew(big_picks(data, t, uni, sect, funds, x)))
            pend["mom:" + x] = (nx, er.ew(mom_picks(data, idx, t, uni, sect, funds, x)))
    return cv, sig


# ------------------------------------------------------------------ helpers
def on_halves(cal, sig, on, half):
    return (sum(1 for j, k in enumerate(sig) if on[j] and cal[k] < half), sum(1 for j, k in enumerate(sig) if on[j] and cal[k] >= half))


def spell_table(cal, sig, on, sleeve, base):
    """ON spells of a regime: start/end signal dates and the sleeve-minus-base return from the first switch-in to the switch-out
    after the last ON signal (capped at the end of the window)."""
    out, j = [], 0
    while j < len(on):
        if on[j]:
            j0 = j
            while j + 1 < len(on) and on[j + 1]:
                j += 1
            a = sig[j0] + 1; b = min(sig[j + 1] + 1, len(cal) - 1) if j + 1 < len(sig) else len(cal) - 1
            ex = sleeve[b] / sleeve[a] - base[b] / base[a] if b > a else 0.0
            out.append({"start": cal[sig[j0]], "end": cal[sig[j]], "weeks": j - j0 + 1, "excess": ex})
        j += 1
    return out


def write_rows(p, rows):
    keys = []
    for r in rows:
        keys += [k for k in r if k not in keys]
    with open(p, "w", newline="") as fh:
        w = csv.DictWriter(fh, keys); w.writeheader()
        for row in rows:
            w.writerow({k: (round(v, 6) if isinstance(v, float) else v) for k, v in row.items()})


def num(x):
    if x in (None, ""):
        return None
    try:
        return float(x)
    except ValueError:
        return x                                   # text columns such as tilt


def read_rows(p):
    out = []
    for row in csv.DictReader(open(p)):
        out.append({k: (v if k in ("line", "kind", "start", "end", "idea", "version") else num(v)) for k, v in row.items()})
    return out


# ------------------------------------------------------------------ test A style references
def cmd_longrun(a):
    er.use_round(2)
    idx, yb, funds, fred = er.load_long(a.dir)
    if idx is None or len(funds) < 9:
        raise SystemExit("need ^GSPC and 9 sector funds in %s/cache (run fetch)" % a.dir)
    F = er.FLAGS(idx["d"], idx, yb, funds, fred)
    cal = [d for d in idx["d"] if a.start <= d <= a.end]; pos = {d: i for i, d in enumerate(idx["d"])}
    tilts = sorted({v[0] for v in list(IDEAS.values()) + list(DIAG.values())})
    cv, sig = er.sim_funds(idx, funds, cal, tilts)
    c0 = idx["c"][rs.at(idx, cal[0])]; base = [idx["c"][rs.at(idx, t)] / c0 * 10000.0 for t in cal]
    seg = lambda v: (rs.seg_stats(cal, v), rs.seg_stats(cal, v, None, a.half), rs.seg_stats(cal, v, a.half))
    bf, b1, b2 = seg(base)
    rows, spells = [], []
    L = ["Addendum 39 long-history fund references: %s -> %s, halves split %s; book = 80%% S&P + 20%% funds when ON" % (cal[0], cal[-1], a.half),
         "Baseline S&P: ret %.1f%% half1 %.1f%% half2 %.1f%% sharpe %.3f maxdd %.1f%%" % (100 * bf["ret"], 100 * b1["ret"], 100 * b2["ret"], bf["sharpe"], 100 * bf["dd"]),
         "", "  %-14s %-6s %4s %5s %5s %8s %8s %8s %7s %7s %6s" % ("line", "tilt", "on%", "onH1", "onH2", "ret%", "half1%", "half2%", "sharpe", "maxdd%", "plc")]
    for line, (tilt, names) in list(IDEAS.items()) + list(DIAG.items()):
        on = [flag_on(F, names, pos[cal[k]]) for k in sig]
        c = rs.combine(base, cv[tilt], sig, on, W); f, h1, h2 = seg(c)
        sg = er.segments(base, cv[tilt], sig)
        pp = er.placebo_pct(sg, on, W, er.final_value(sg, on, W), n=N_PLACEBO, seed=SEED) if names else None
        o1, o2 = on_halves(cal, sig, on, a.half)
        rows.append({"line": line, "kind": "diag" if line in DIAG else "line", "tilt": tilt, "on_share": sum(on) / len(sig), "ret": f["ret"],
                     "h1": h1["ret"], "h2": h2["ret"], "sharpe": f["sharpe"], "dd": f["dd"], "base_ret": bf["ret"], "base_h1": b1["ret"],
                     "base_h2": b2["ret"], "base_sharpe": bf["sharpe"], "base_dd": bf["dd"], "on_h1": o1, "on_h2": o2, "placebo_pct": pp})
        L.append("  %-14s %-6s %4.0f %5d %5d %8.1f %8.1f %8.1f %7.3f %7.1f %6s%s" % (
            line, tilt, 100 * rows[-1]["on_share"], o1, o2, 100 * f["ret"], 100 * h1["ret"], 100 * h2["ret"], f["sharpe"], 100 * f["dd"],
            "%.2f" % pp if pp is not None else "-", "   (diagnostic, not judged)" if line in DIAG else ""))
        if line == "infl_fall":
            spells = spell_table(cal, sig, on, cv[tilt], base)
    L += ["", "infl_fall ON spells (CYC funds minus S&P from the switch-in to the switch-out, no costs):",
          "  %-12s %-12s %5s %9s  %s" % ("start", "end", "weeks", "excess%", "positive")]
    for s in spells:
        rows.append({"line": "infl_fall.spell", "kind": "spell", "start": s["start"], "end": s["end"], "on_h1": s["weeks"], "ret": s["excess"]})
        L.append("  %-12s %-12s %5d %+9.2f  %s" % (s["start"], s["end"], s["weeks"], 100 * s["excess"], "y" if s["excess"] > 0 else "N"))
    L.append("  every spell positive: " + ("yes" if spells and all(s["excess"] > 0 for s in spells) else "NO" if spells else "no spells"))
    os.makedirs(a.out, exist_ok=True)
    write_rows(os.path.join(a.out, "summary.csv"), rows)
    open(os.path.join(a.out, "report.txt"), "w").write("\n".join(L) + "\n")
    print("\n".join(L))


# ------------------------------------------------------------------ test B
def cmd_corerun(a):
    er.use_round(2)
    import dips
    data, idx = dips.load(a.out_dir)
    lidx, yb, lfunds, fred = er.load_long(a.long_dir)
    if lidx is None:
        raise SystemExit("need the long-history cache in %s (run fetch)" % a.long_dir)
    F = er.FLAGS(lidx["d"], lidx, yb, lfunds, fred)
    funds = {s: json.load(open(os.path.join(a.out_dir, "cache", s + ".json"))) for s in er.FUNDS
             if os.path.exists(os.path.join(a.out_dir, "cache", s + ".json"))}
    for s in er.FUNDS:
        if s not in funds and s in lfunds:
            funds[s] = lfunds[s]
    sect = json.load(open(a.sectors)).get("sector", {})
    cal = [d for d in idx["d"] if a.start <= d <= a.end]
    core = rs.load_core(a.core, cal)
    tilts = sorted({v[0] for v in IDEAS.values()})
    cv, sig = sim_core_sleeves39(dict(data), idx, funds, cal, sect, tilts)
    flag_at = lambda names, t: flag_on(F, names, bisect.bisect_right(lidx["d"], t) - 1)
    cs = {"full": rs.seg_stats(cal, core), "h1": rs.seg_stats(cal, core, None, a.half), "h2": rs.seg_stats(cal, core, a.half)}
    L = ["Addendum 39 test B: %s -> %s, halves split %s; core %.1f%% (h1 %.1f, h2 %.1f) Sharpe %.3f maxDD %.1f%%; funds %d" % (
        cal[0], cal[-1], a.half, 100 * cs["full"]["ret"], 100 * cs["h1"]["ret"], 100 * cs["h2"]["ret"], cs["full"]["sharpe"], 100 * cs["full"]["dd"], len(funds)),
        "", "Sleeves alone:"]
    for x in cv:
        f = rs.seg_stats(cal, cv[x]); L.append("  %-12s %8.1f%% Sharpe %.3f maxDD %.1f%%" % (x, 100 * f["ret"], f["sharpe"], 100 * f["dd"]))
    rows, books = [], {}
    for idea, (tilt, names) in IDEAS.items():
        on = [flag_at(names, cal[k]) for k in sig]
        for v, pre in (("etf", "etf"), ("stk_big", "big"), ("stk_mom", "mom")):
            s = "%s:%s" % (pre, tilt); cb = rs.combine(core, cv[s], sig, on, W); books[(idea, v)] = cb
            f, h1, h2 = rs.seg_stats(cal, cb), rs.seg_stats(cal, cb, None, a.half), rs.seg_stats(cal, cb, a.half)
            n, m, lo, hi = rs.weekly_diag(core, cv[s], sig, on, seed=SEED)
            o1, o2 = on_halves(cal, sig, on, a.half)
            sg = er.segments(core, cv[s], sig)
            pp = er.placebo_pct(sg, on, W, er.final_value(sg, on, W), n=N_PLACEBO, seed=SEED) if names else None
            rows.append({"line": "%s.%s" % (idea, v), "w": W, "on_share": sum(on) / len(sig), "ret": f["ret"], "h1": h1["ret"], "h2": h2["ret"],
                         "sharpe": f["sharpe"], "dd": f["dd"], "core_ret": cs["full"]["ret"], "core_h1": cs["h1"]["ret"], "core_h2": cs["h2"]["ret"],
                         "core_sharpe": cs["full"]["sharpe"], "core_dd": cs["full"]["dd"], "on_weeks": n, "diag_mean": m, "diag_lo": lo,
                         "diag_hi": hi, "on_h1": o1, "on_h2": o2, "placebo_pct": pp, "dsr": None})
    ex = {k: rs.daily_excess(b, core) for k, b in books.items()}
    sd = lambda x: (sum(x) / len(x)) / rs.statistics.pstdev(x) if len(x) > 1 and rs.statistics.pstdev(x) > 0 else 0.0
    trial = [sd(x) for x in ex.values()]
    for r in rows:
        idea, v = r["line"].split(".")
        if v != "etf" and any(ex[(idea, v)]):
            r["dsr"] = rs.deflated_sharpe(ex[(idea, v)], trial, N_TRIALS)
    L += ["", "  %-26s %4s %5s %5s %8s %8s %8s %7s %7s %6s %6s  %s" % ("line", "on%", "onH1", "onH2", "ret%", "half1%", "half2%", "sharpe", "maxdd%", "plc", "DSR", "weekly sleeve-core when on")]
    for r in rows:
        L.append("  %-26s %4.0f %5d %5d %8.1f %8.1f %8.1f %7.3f %7.1f %6s %6s  %s" % (
            r["line"], 100 * r["on_share"], r["on_h1"], r["on_h2"], 100 * r["ret"], 100 * r["h1"], 100 * r["h2"], r["sharpe"], 100 * r["dd"],
            "%.2f" % r["placebo_pct"] if r["placebo_pct"] is not None else "-", "%.2f" % r["dsr"] if r["dsr"] is not None else "-",
            "%d %+.2f [%+.2f, %+.2f]" % (r["on_weeks"], 100 * r["diag_mean"], 100 * r["diag_lo"], 100 * r["diag_hi"]) if r["diag_mean"] is not None else "%d" % r["on_weeks"]))
    od = os.path.join(a.out_dir, "ideas39"); os.makedirs(od, exist_ok=True)
    write_rows(os.path.join(od, "summary.csv"), rows)
    open(os.path.join(od, "report.txt"), "w").write("\n".join(L) + "\n")
    print("\n".join(L))


# ------------------------------------------------------------------ judge
def cushion_ok(r):
    """Addendum 39 cushion rule for one window: Sharpe >= core, maxDD at least 2 points shallower than the core, return >= 90% of the core's."""
    return r["sharpe"] >= r["core_sharpe"] and r["dd"] >= r["core_dd"] + 0.02 and r["ret"] >= 0.9 * r["core_ret"]


def v_ok(j):
    return all(j[k] for k in ("h1", "h2", "sharpe", "dd")) and not j.get("insufficient", False)


def fmt1(j):
    return " ".join("y" if j[k] else "N" for k in ("h1", "h2", "sharpe", "dd"))


def fmt2(j):
    return fmt1(j) + (" insuf" if j["insufficient"] else "")


def spell_condition(longrows):
    sp = [r for r in longrows if r.get("kind") == "spell"]
    if not sp:
        return None, []
    return all(r["ret"] > 0 for r in sp), sp


def cmd_judge(a):
    A, B_ = {r["line"]: r for r in read_rows(a.ten)}, {r["line"]: r for r in read_rows(a.five)}
    E10, E5 = ({r["line"]: r for r in read_rows(p)} for p in a.env37)
    longrows = read_rows(a.long) if a.long and os.path.exists(a.long) else []
    L = ["Addendum 39 verdict at w = 20%. v1 = both halves beat the core; v2 = a half with < 8 ON weeks only needs return >= core - 1.0 point,",
         "no active half = insufficient. Both: Sharpe >= core, maxDD within 3 points. Columns: h1 h2 Sharpe DD (y/N) and ON weeks per half.", "",
         "(a) The 28 Addendum 37 round-2 lines, v1 vs v2", "",
         "  %-20s %-9s %-9s %-14s %-9s %-9s %-14s %s" % ("line", "10y v1", "5y v1", "10y v2", "5y v2", "", "ON wks 10y/5y", "v1 / v2")]
    changed = []
    for line in E10:
        if line not in E5:
            continue
        j1a, j1b, j2a, j2b = rs.judge_row(E10[line]), rs.judge_row(E5[line]), rs.judge_row_v2(E10[line]), rs.judge_row_v2(E5[line])
        o1, o2 = v_ok(j1a) and v_ok(j1b), v_ok(j2a) and v_ok(j2b)
        on = lambda r: "%s/%s" % tuple("-" if r.get(k) is None else "%d" % r[k] for k in ("on_h1", "on_h2"))
        L.append("  %-20s %-9s %-9s %-14s %-9s %-9s %-14s %s / %s" % (line, fmt1(j1a).replace(" ", ""), fmt1(j1b).replace(" ", ""), fmt2(j2a).replace(" ", ""),
                 fmt2(j2b).replace(" ", ""), "", on(E10[line]) + " " + on(E5[line]), "SURV" if o1 else "-", "SURV" if o2 else "-"))
        if o1 != o2:
            changed.append(line)
    L += ["", "Lines whose verdict differs between v1 and v2: " + (", ".join(changed) if changed else "none"), "",
          "(b) The 12 Addendum 39 lines (ETF lines are reference-only: the live pack bans ETFs)", "",
          "  %-24s %-8s %-8s %-15s %-15s %-9s %-6s %s" % ("line", "10y v1", "5y v1", "10y v2", "5y v2", "cushion", "DSR", "verdict")]
    ok_spell, spells = spell_condition(longrows)
    surv, ref = [], []
    for line in A:
        if line not in B_:
            continue
        idea, ver = line.split(".")
        ra, rb = A[line], B_[line]
        j1a, j1b, j2a, j2b = rs.judge_row(ra), rs.judge_row(rb), rs.judge_row_v2(ra), rs.judge_row_v2(rb)
        cu = cushion_ok(ra) and cushion_ok(rb)
        if idea == "cushion":
            ok = cu; cs = "PASS" if cu else "no"
        else:
            ok = v_ok(j2a) and v_ok(j2b); cs = "-"
            if idea == "infl_fall":
                ok = ok and bool(ok_spell)
        d = [x for x in (ra.get("dsr"), rb.get("dsr")) if x is not None]
        L.append("  %-24s %-8s %-8s %-15s %-15s %-9s %-6s %s" % (line, fmt1(j1a).replace(" ", ""), fmt1(j1b).replace(" ", ""), fmt2(j2a).replace(" ", ""),
                 fmt2(j2b).replace(" ", ""), cs, "-" if ver == "etf" else ("%.2f/%.2f" % (ra["dsr"], rb["dsr"]) if len(d) == 2 else "-"),
                 ("PASSES" if idea == "cushion" else "SURVIVES") + (" (reference only)" if ver == "etf" else "") if ok else ""))
        if ok:
            (ref if ver == "etf" else surv).append((line, ra, rb))
    L += ["", "Idea 4 (infl_fall) spell condition (long history, CYC funds minus S&P per ON spell): " + (
        "no spell table found" if ok_spell is None else ("every spell positive" if ok_spell else "NOT every spell positive"))]
    for r in spells:
        L.append("  %s .. %s  %+.2f%%  %s" % (r["start"], r["end"], 100 * r["ret"], "y" if r["ret"] > 0 else "N"))
    L += ["", "Reference-only (ETF) lines that pass: " + (", ".join(x[0] for x in ref) if ref else "NONE"),
          "Survivors (stock lines): " + (", ".join(x[0] for x in surv) if surv else "NONE")]
    for line, ra, rb in surv:
        d = [x for x in (ra.get("dsr"), rb.get("dsr")) if x is not None]
        luck = len(d) < 2 or min(d) < 0.95
        pl = ra.get("placebo_pct")
        L.append("  %s DSR N=%d 10y %s, 5y %s%s -> %s" % (line, N_TRIALS, "%.2f" % ra["dsr"] if ra.get("dsr") is not None else "-",
                 "%.2f" % rb["dsr"] if rb.get("dsr") is not None else "-", ", placebo %.2f" % pl if pl is not None else "",
                 "could be luck" if luck else "survives deflation"))
    L += ["", "Candidates (stock survivors; a candidate earns only a forward paper test in a later addendum): " +
          (", ".join(x[0] for x in surv) if surv else "NONE")]
    os.makedirs(a.out, exist_ok=True)
    open(os.path.join(a.out, "verdict.txt"), "w").write("\n".join(L) + "\n")
    print("\n".join(L))


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    l = sub.add_parser("longrun"); l.add_argument("--dir", default="trader_long"); l.add_argument("--start", default="1999-12-01")
    l.add_argument("--end", default="2026-11-20"); l.add_argument("--half", default="2013-01-01"); l.add_argument("--out", default="trader/research/ideas39_long")
    c = sub.add_parser("corerun"); c.add_argument("--out-dir", default="trader10"); c.add_argument("--long-dir", default="trader_long")
    c.add_argument("--core", required=True); c.add_argument("--start", default="2017-11-30"); c.add_argument("--end", default="2026-11-20")
    c.add_argument("--half", default="2022-11-30"); c.add_argument("--sectors", default="trader/sectors.json")
    j = sub.add_parser("judge"); j.add_argument("ten"); j.add_argument("five"); j.add_argument("--long", default="")
    j.add_argument("--env37", nargs=2, required=True, metavar=("ENV10", "ENV5")); j.add_argument("--out", default="trader/research/ideas39")
    a = ap.parse_args(argv)
    {"longrun": cmd_longrun, "corerun": cmd_corerun, "judge": cmd_judge}[a.cmd](a)


if __name__ == "__main__":
    main()
