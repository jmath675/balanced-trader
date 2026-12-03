#!/usr/bin/env python3
"""Quick-win test (exploratory, PREREGISTERED.md Addendum 16): after a signal, buy at the next open and sell the moment the stock is
up TP% (take-profit), down SL% (stop-loss), or after HOLD sessions. Is a quick +2-5% after a signal more likely than after a random buy?

  py quickwins.py [--out-dir trader]

Signals in the top-500 stocks: CEO / officer / director buys ($25k+), House buys, 5-day dips of 10%+ (all, and momentum leaders).
Baseline: a buy of every top-500 stock on the first session of each month (no signal). Best settings are chosen before 2025-06-04
and checked after. Stops are checked on daily highs/lows (a stop is assumed hit first when both are touched the same day).
"""
import argparse, bisect, csv, os, random, statistics as S, sys
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import momentum as mo, dips, investors as iv, congress as cg

TPS, SLS, HOLDS, SPLIT, SLIP = [0.02, 0.03, 0.05], [0.01, 0.02, 0.03, 0.05, None], [5, 10, 20], "2025-06-04", 0.0005


def trade(b, idx, d0, tp, sl, hold):
    i = bisect.bisect_left(b["d"], d0)
    if i >= len(b["d"]) or b["d"][i] != d0 or i + hold > len(b["d"]):
        return None
    e = b["o"][i]; px = None
    for j in range(i, i + hold):
        o, h, l = b["o"][j], b["h"][j], b["l"][j]
        if sl is not None and l <= e * (1 - sl):
            px = min(o, e * (1 - sl)) if j > i else e * (1 - sl); break
        if h >= e * (1 + tp):
            px = max(o, e * (1 + tp)) if j > i else e * (1 + tp); break
    hit = px is not None and px >= e * (1 + tp)
    if px is None:
        px = b["c"][j]
    io, ic = mo.px_open(idx, d0), mo.px_close(idx, b["d"][j])
    r = px * (1 - SLIP) / (e * (1 + SLIP)) - 1
    return r, r - (ic / io - 1 if io and ic else 0), j - i + 1, hit


def main(argv=None):
    ap = argparse.ArgumentParser(); ap.add_argument("--out-dir", default="trader"); a = ap.parse_args(argv)
    data, idx = dips.load(a.out_dir); cal = idx["d"]
    me = [cal[k] for k in range(len(cal) - 1) if cal[k][:7] != cal[k + 1][:7]]
    uni, lead = {}, {}
    for m in me:
        if m >= cal[260]:
            uni[m] = dips.universe(data, m)
            rs = mo.residual_scores(data, idx, m, uni[m]); lead[m] = set(sorted(rs, key=lambda s: -rs[s])[:100])
    mkeys = sorted(uni)
    def month(d):
        i = bisect.bisect_left(mkeys, d) - 1
        return mkeys[i] if i >= 0 else None
    ev = set()
    for r in csv.DictReader(open(os.path.join(a.out_dir, "insiders", "purchases.csv"))):
        k = iv.kind(r["relationship"], r["title"])
        if k in ("ceo", "officer", "director") and r["ticker"] in data and r["filed"] and float(r["value"] or 0) >= 25000:
            e = bisect.bisect_right(cal, r["filed"])
            if e < len(cal): ev.add((k, r["ticker"], e))
    for t in cg.load_trades(os.path.join(a.out_dir, "congress", "trades.csv"), data, cal):
        ev.add(("house", t["ticker"], t["entry"]))
    for k in range(260, len(cal) - 1):
        m = month(cal[k])
        if not m: continue
        if cal[k][:7] != cal[k - 1][:7]:
            for s in uni[m]: ev.add(("random", s, k))
        for s in uni[m]:
            r5 = dips.ret5(data[s], cal[k])
            if r5 is not None and r5 <= -0.10:
                ev.add(("dip_all", s, k + 1))
                if s in lead[m]: ev.add(("dip_leader", s, k + 1))
    ev = [(ty, s, e) for ty, s, e in ev if e < len(cal) and month(cal[e]) and s in set(uni[month(cal[e])])]
    cells = [(tp, sl, h) for tp in TPS for sl in SLS for h in HOLDS]
    res = {}
    for ty, s, e in ev:
        out = [trade(data[s], idx, cal[e], *c) for c in cells]
        if all(out): res.setdefault(ty, []).append((cal[e], out))
    def st(rows, ci):
        x = [o[ci] for _, o in rows]
        return len(x), sum(t[3] for t in x) / len(x), S.mean(t[0] for t in x), S.mean(t[1] for t in x), S.mean(t[2] for t in x)
    lab = lambda c: "TP+%d%% SL%s %2dd" % (100 * c[0], "-%d%%" % (100 * c[1]) if c[1] else " none", c[2])
    L = ["QUICK WINS, Addendum 16 | best setting per signal chosen BEFORE %s, then the same setting AFTER, next to random buys" % SPLIT,
         "signal      setting               | BEFORE n  hit-TP  avg/trade  vs S&P | AFTER n  hit-TP  avg/trade  vs S&P  days | random AFTER same setting: hit  avg/trade"]
    for ty in ["ceo", "officer", "director", "house", "dip_leader", "dip_all", "random"]:
        rows = res.get(ty, []); b = [r for r in rows if r[0] < SPLIT]; f = [r for r in rows if r[0] >= SPLIT]
        if len(b) < 20: L.append("%-11s too few (%d)" % (ty, len(b))); continue
        ci = max(range(len(cells)), key=lambda i: st(b, i)[2])
        sb, sa = st(b, ci), (st(f, ci) if f else None)
        ra = st([r for r in res["random"] if r[0] >= SPLIT], ci)
        L.append("%-11s %-21s | %5d  %4.0f%%  %+6.2f%%  %+6.2f%% | %5d  %4.0f%%  %+6.2f%%  %+6.2f%%  %4.1f | %4.0f%%  %+6.2f%%" % (
            (ty, lab(cells[ci]), sb[0], 100 * sb[1], 100 * sb[2], 100 * sb[3]) + ((sa[0], 100 * sa[1], 100 * sa[2], 100 * sa[3], sa[4]) if sa else (0, 0, 0, 0, 0)) + (100 * ra[1], 100 * ra[2])))
    c2 = cells.index((0.02, None, 10))
    L.append("")
    L.append("'Take +2%, no stop, 10 days' for every signal, ALL years: n, how often +2% was reached, avg/trade (the misses are what cost you)")
    for ty in ["ceo", "officer", "director", "house", "dip_leader", "dip_all", "random"]:
        if res.get(ty):
            s_ = st(res[ty], c2); miss = [o[c2][0] for _, o in res[ty] if not o[c2][3]]
            L.append("  %-11s %5d  reached +2%%: %3.0f%%  avg/trade %+5.2f%%  avg of the misses %+6.2f%%" % (ty, s_[0], 100 * s_[1], 100 * s_[2], 100 * S.mean(miss) if miss else 0))
    od = os.path.join(a.out_dir, "quickwins"); os.makedirs(od, exist_ok=True)
    open(os.path.join(od, "report.txt"), "w").write("\n".join(L) + "\n"); print("\n".join(L))


if __name__ == "__main__":
    main()
