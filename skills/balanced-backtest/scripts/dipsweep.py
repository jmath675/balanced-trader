#!/usr/bin/env python3
"""Buy-the-dip parameter sweep over ~20 years of point-in-time S&P 500 members (pre-registered: PREREGISTERED.md Addendum 25).
Python 3.8+, stdlib only.

  py dipsweep.py [--out-dir trader20]       # needs regime.py build first (prices + members.json); writes <out-dir>/dipsweep/

Event: a top-500 member's close fell `drop` or more over the last L sessions (leader = also top 100 by residual momentum at the prior
month-end). Buy the next open, exit by time (H sessions), on recovery to the pre-dip close, or on a 10% stop. Score = trade return minus
the S&P over the same span; config score = mean over entry months of the month's mean excess. Delisted names are missing from the
data, which flatters dip buying (the dips that ended in bankruptcy are absent). Not financial advice.
"""
import argparse, bisect, csv, math, os, sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import metrics_extra as mx
import momentum as mo
import regime as rg

DROPS = [0.05, 0.10, 0.15, 0.20, 0.25]
LOOKS = [3, 5, 10, 20]
HOLDS = [5, 10, 20, 40]
EXITS = ["time", "recover", "stop"]
GROUPS = ["leader", "any"]
STOP, SLIP, LEADERS = 0.10, 0.0005, 100
TRAIN, HOLD = rg.TRAIN, rg.HOLD
SNAPS = [("2008", "2007-01-03", "2013-12-31"), ("2020", "2020-01-02", "2021-12-31"), ("2026", "2026-01-02", "2026-11-20")]
MIN_TRADES, MIN_MONTHS = 100, 24


def month_sets(data, idx, members, cal):
    """{YYYY-MM: (names, leaders)} decided at the prior month-end close (point-in-time members)."""
    out = {}
    for k in range(1, len(cal)):
        if cal[k][:7] != cal[k - 1][:7]:
            t = cal[k - 1]
            names, _ = rg.eligible(data, t, rg.members_at(members, t))
            rs = mo.residual_scores(data, idx, t, names)
            out[cal[k][:7]] = (set(names), set(sorted(rs, key=lambda s: -rs[s])[:LEADERS]))
    return out


def raw_events(data, msets, look, drop):
    """{symbol: [(bar index j, is_leader)]} for closes that fell `drop`+ over `look` sessions while in the month's universe."""
    out = {}
    for s, b in data.items():
        d, c = b["d"], b["c"]
        ev = []
        for j in range(look, len(d) - 1):
            ms = msets.get(d[j][:7])
            if not ms or s not in ms[0]:
                continue
            if c[j] <= (1 - drop) * c[j - look]:
                ev.append((j, s in ms[1]))
        if ev:
            out[s] = ev
    return out


def trades(data, idx_o, idx_c, ev, look, hold, exit_rule, group):
    """[(entry date, excess return)] with one event per stock per `hold` sessions."""
    out = []
    for s, lst in ev.items():
        b = data[s]
        d, o, c = b["d"], b["o"], b["c"]
        last = -10 ** 9
        for j, lead in lst:
            if group == "leader" and not lead:
                continue
            if j - last < hold or j + hold >= len(d):
                continue
            last = j
            e0 = j + 1
            po = o[e0]
            io = idx_o.get(d[e0])
            if not po or io is None:
                continue
            ex = j + hold
            if exit_rule == "recover":
                tgt = c[j - look]
                for k in range(e0, j + hold + 1):
                    if c[k] >= tgt:
                        ex = k; break
            elif exit_rule == "stop":
                lvl = (1 - STOP) * po
                for k in range(e0, j + hold + 1):
                    if c[k] <= lvl:
                        ex = k; break
            ic = idx_c.get(d[ex])
            if ic is None:
                continue
            r = c[ex] * (1 - SLIP) / (po * (1 + SLIP)) - 1
            out.append((d[e0], r - (ic / io - 1)))
    return out


def monthly(tr):
    m = {}
    for dte, x in tr:
        a = m.setdefault(dte[:7], [0.0, 0, 0])
        a[0] += x; a[1] += 1; a[2] += x > 0
    return m


def score(m, lo, hi):
    ks = [k for k in m if lo[:7] <= k <= hi[:7]]
    n = sum(m[k][1] for k in ks)
    if not ks:
        return {"score": None, "n": 0, "months": 0, "hit": None}
    return {"score": sum(m[k][0] / m[k][1] for k in ks) / len(ks), "n": n, "months": len(ks),
            "hit": sum(m[k][2] for k in ks) / n}


def name(cfg):
    g, dr, lk, h, ex = cfg
    return "%s -%d%%/%dd hold %d %s" % (g, round(100 * dr), lk, h, ex)


def sweep(data, idx, members, cal):
    msets = month_sets(data, idx, members, cal)
    io = dict(zip(idx["d"], idx["o"]))
    ic = dict(zip(idx["d"], idx["c"]))
    res = {}
    for lk in LOOKS:
        for dr in DROPS:
            ev = raw_events(data, msets, lk, dr)
            for h in HOLDS:
                for ex in EXITS:
                    for g in GROUPS:
                        res[(g, dr, lk, h, ex)] = monthly(trades(data, io, ic, ev, lk, h, ex, g))
    return res, msets, io, ic


def ci(data, io, ic, msets, cfg, lo, hi):
    g, dr, lk, h, ex = cfg
    tr = [x for x in trades(data, io, ic, raw_events(data, msets, lk, dr), lk, h, ex, g) if lo <= x[0] <= hi]
    groups = {}
    for dte, x in tr:
        groups.setdefault(dte[:7], []).append(x)
    return mx.boot_mean([x for _, x in tr], 2000, 1, list(groups.values())) if tr else None


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out-dir", default="trader20")
    a = ap.parse_args(argv)
    data, side, members = rg.load(a.out_dir)
    idx = side[rg.IDX]
    cal = [d for d in idx["d"] if rg.SIM_START <= d <= rg.SIM_END]
    res, msets, io, ic = sweep(data, idx, members, cal)
    report(a.out_dir, res, lambda cfg, lo, hi: ci(data, io, ic, msets, cfg, lo, hi))


def report(out_dir, res, ci_fn):
    tr = {k: score(m, *TRAIN) for k, m in res.items()}
    ho = {k: score(m, *HOLD) for k, m in res.items()}
    ok = [k for k in res if tr[k]["score"] is not None and tr[k]["n"] >= MIN_TRADES and tr[k]["months"] >= MIN_MONTHS]
    rank = sorted(ok, key=lambda k: -tr[k]["score"])
    chosen = rank[0]
    pct = lambda v: "   n/a" if v is None else "%+.2f%%" % (100 * v)
    c = ci_fn(chosen, *HOLD)
    passed = bool(c and c["lo"] > 0)
    L = ["BUY-THE-DIP SWEEP (Addendum 25) | point-in-time S&P 500 members, entries %s -> %s | %d configs" % (TRAIN[0], HOLD[1], len(res)),
         "Score = average over entry months of the mean trade return minus the S&P over the same days (0.05%/side included).", "",
         "Selected on TRAIN: %s   TRAIN %s (%d trades)   HOLDOUT %s, 95%% interval [%s, %s] (%d trades)" % (
             name(chosen), pct(tr[chosen]["score"]), tr[chosen]["n"], pct(ho[chosen]["score"]),
             pct(c["lo"] if c else None), pct(c["hi"] if c else None), ho[chosen]["n"]),
         "PASS rule (HOLDOUT interval above zero): %s" % ("PASS" if passed else "NOT PASSED"), "",
         "Top 10 on TRAIN and how they held up:",
         "  %-36s %9s %7s %9s %7s %6s" % ("config", "train", "n", "holdout", "n", "hit")]
    for k in rank[:10]:
        L.append("  %-36s %9s %7d %9s %7d %5.0f%%" % (name(k), pct(tr[k]["score"]), tr[k]["n"], pct(ho[k]["score"]), ho[k]["n"],
                                                     100 * (ho[k]["hit"] or 0)))
    for g in GROUPS:
        k = next(x for x in rank if x[0] == g)
        L.append("  best %-6s on TRAIN: %-30s train %s, holdout %s" % (g, name(k), pct(tr[k]["score"]), pct(ho[k]["score"])))
    hs = sorted([k for k in res if ho[k]["n"] >= MIN_TRADES], key=lambda k: -(ho[k]["score"] or -9))
    L.append("  best on HOLDOUT (hindsight): %s holdout %s, its TRAIN %s (rank %s of %d)" % (
        name(hs[0]), pct(ho[hs[0]]["score"]), pct(tr[hs[0]]["score"]), rank.index(hs[0]) + 1 if hs[0] in rank else "-", len(rank)))
    tr_s = [tr[k]["score"] for k in rank]
    ho_s = [ho[k]["score"] for k in rank]
    pairs = [(x, y) for x, y in zip(tr_s, ho_s) if y is not None]
    if len(pairs) > 2:
        L.append("  rank correlation TRAIN vs HOLDOUT scores across configs: %.2f" % spearman(pairs))
    L += ["", "Windows (entries in the window; best with hindsight vs the selected config):",
          "  %-6s %-36s %9s %7s | %9s %7s" % ("window", "best config in the window", "score", "n", "selected", "n")]
    for w, lo, hi in SNAPS:
        sw = {k: score(m, lo, hi) for k, m in res.items()}
        cand = [k for k in res if sw[k]["n"] >= 30]
        if not cand:
            continue
        b = max(cand, key=lambda k: sw[k]["score"])
        L.append("  %-6s %-36s %9s %7d | %9s %7d" % (w, name(b), pct(sw[b]["score"]), sw[b]["n"], pct(sw[chosen]["score"]), sw[chosen]["n"]))
    L += ["", "Average HOLDOUT score by setting (all other settings averaged):"]
    for label, pos, vals in [("group", 0, GROUPS), ("drop", 1, DROPS), ("lookback", 2, LOOKS), ("hold", 3, HOLDS), ("exit", 4, EXITS)]:
        parts = []
        for v in vals:
            xs = [ho[k]["score"] for k in res if k[pos] == v and ho[k]["score"] is not None and ho[k]["n"] >= 30]
            parts.append("%s %s" % (("%d%%" % round(100 * v)) if label == "drop" else v, pct(sum(xs) / len(xs) if xs else None)))
        L.append("  %-9s %s" % (label, "   ".join(parts)))
    text = "\n".join(L)
    print(text)
    od = os.path.join(out_dir, "dipsweep")
    os.makedirs(od, exist_ok=True)
    open(os.path.join(od, "report.txt"), "w", encoding="utf-8").write(text + "\n")
    with open(os.path.join(od, "summary.csv"), "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["group", "drop", "lookback", "hold", "exit", "train_score_pct", "train_n", "holdout_score_pct", "holdout_n"] +
                   ["%s_score_pct" % s[0] for s in SNAPS] + ["selected"])
        for k in sorted(res):
            sw = [score(res[k], lo, hi)["score"] for _, lo, hi in SNAPS]
            f2 = lambda v: "" if v is None else round(100 * v, 3)
            w.writerow(list(k) + [f2(tr[k]["score"]), tr[k]["n"], f2(ho[k]["score"]), ho[k]["n"]] + [f2(v) for v in sw] +
                       ["yes" if k == chosen else ""])
    return chosen, passed


def spearman(pairs):
    def ranks(v):
        o = sorted(range(len(v)), key=lambda i: v[i])
        r = [0] * len(v)
        for p, i in enumerate(o):
            r[i] = p
        return r
    a, b = ranks([x for x, _ in pairs]), ranks([y for _, y in pairs])
    n = len(a)
    ma, mb = sum(a) / n, sum(b) / n
    cov = sum((x - ma) * (y - mb) for x, y in zip(a, b))
    return cov / math.sqrt(sum((x - ma) ** 2 for x in a) * sum((y - mb) ** 2 for y in b))


if __name__ == "__main__":
    main()
