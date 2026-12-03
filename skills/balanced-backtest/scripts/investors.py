#!/usr/bin/env python3
"""Which investors' buys predict short-term gains? (pre-registered: PREREGISTERED.md, Addendum 13). SHADOW ONLY. Python 3.8+.

  py investors.py      # needs trader/insiders/purchases.csv, trader/congress/trades.csv and the 5-year price cache

Every reported open-market buy in the top 500 stocks (by 50-day dollar volume at the prior month-end) is a trade: buy at the open
after the filing date, sell at the take-profit, the stop-loss (checked on each day's high/low; a gap fills at the open; if both are
touched the same day we assume the stop hit first) or the close 63 sessions later. Score = trade return minus the S&P over the same days.
Investor types: CEO, CFO, other officer, director, 10% owner (mostly funds), House member, House member with a winning record.
Grid: take-profit +5/10/15/20%/none x stop-loss -1/-2/-5%/none. Best cell per type is chosen on trades filed before 2026-06-04,
then checked on trades filed after. Writes trader/investors/report.txt and trades.csv. Not financial advice.
"""
import argparse, bisect, csv, os, statistics as S, sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import momentum as mo
import dips
import congress as cg

TPS, SLS, MAXHOLD, MIN_VAL, SPLIT = [0.05, 0.10, 0.15, 0.20, None], [0.01, 0.02, 0.05, None], 63, 25000.0, "2026-06-04"
TYPES = ["ceo", "cfo", "officer", "director", "owner10", "house", "house_winner"]


def kind(rel, title):
    t = (title or "").lower()
    if "Officer" in rel:
        if "chief executive" in t or "ceo" in t.replace(",", " ").split() or "ceo" in t:
            return "ceo"
        if "chief financial" in t or "cfo" in t:
            return "cfo"
        return "officer"
    if "Director" in rel:
        return "director"
    if "TenPercentOwner" in rel:
        return "owner10"
    return None


def trade(b, idx, cal, e, tp, sl, slip):
    d0 = cal[e]
    i = bisect.bisect_left(b["d"], d0)
    if i >= len(b["d"]) or b["d"][i] != d0:
        return None
    entry = b["o"][i]
    io = mo.px_open(idx, d0)
    if not entry or not io:
        return None
    px, j = None, i
    for j in range(i, min(i + MAXHOLD, len(b["d"]))):
        o, h, l = b["o"][j], b["h"][j], b["l"][j]
        if sl is not None and l <= entry * (1 - sl):
            px = min(o, entry * (1 - sl)) if j > i else entry * (1 - sl); break
        if tp is not None and h >= entry * (1 + tp):
            px = max(o, entry * (1 + tp)) if j > i else entry * (1 + tp); break
    if px is None:
        if i + MAXHOLD > len(b["d"]):
            return None
        px = b["c"][j]
    ic = mo.px_close(idx, b["d"][j])
    if not ic:
        return None
    return (px * (1 - slip) / (entry * (1 + slip)) - 1) - (ic / io - 1), j - i + 1


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out-dir", default="trader")
    ap.add_argument("--slippage-pct", type=float, default=0.05)
    a = ap.parse_args(argv)
    slip = a.slippage_pct / 100
    data, idx = dips.load(a.out_dir)
    cal = idx["d"]
    uni, lead = {}, {}
    def month_sets(e):
        m = [d for d in cal[:e] if d[:7] < cal[e][:7]]
        if not m:
            return None, None
        key = m[-1]
        if key not in uni:
            uni[key] = set(dips.universe(data, key))
            rs = mo.residual_scores(data, idx, key, sorted(uni[key]))
            lead[key] = set(sorted(rs, key=lambda s: -rs[s])[:20])
        return uni[key], lead[key]
    ev = set()
    for r in csv.DictReader(open(os.path.join(a.out_dir, "insiders", "purchases.csv"))):
        k = kind(r["relationship"], r["title"])
        if k and r["ticker"] in data and r["filed"] and float(r["value"] or 0) >= MIN_VAL:
            e = bisect.bisect_right(cal, r["filed"])
            if e < len(cal):
                ev.add((k, r["ticker"], e))
    tr = cg.load_trades(os.path.join(a.out_dir, "congress", "trades.csv"), data, cal)
    xs = [cg.excess(t, data, idx, cal) for t in tr]
    cache = {}
    for t in tr:
        ev.add(("house", t["ticker"], t["entry"]))
        k = t["entry"] - 1
        if k not in cache:
            cache[k] = cg.scores_at(tr, k, cal, xs)
        sc = cache[k].get(t["member"])
        if sc and sc[0] > 0:
            ev.add(("house_winner", t["ticker"], t["entry"]))
    rows = []
    for k, s, e in sorted(ev, key=lambda x: x[2]):
        u, l = month_sets(e)
        if not u or s not in u:
            continue
        res = {(tp, sl): trade(data[s], idx, cal, e, tp, sl, slip) for tp in TPS for sl in SLS}
        if all(v is not None for v in res.values()):
            rows.append((k, s, cal[e], s in l, res))
    pct = lambda v: "none" if v is None else "%d%%" % round(100 * v)
    def stats(sel, cell):
        xs_ = [r[4][cell][0] for r in sel]
        if not xs_:
            return None
        by = {}
        for r in sel:
            by.setdefault(r[2][:7], []).append(r[4][cell][0])
        ci = mo.mx.boot_mean([S.mean(v) for v in by.values()], 2000, 1) if len(by) > 2 else {"lo": float("nan"), "hi": float("nan")}
        return len(xs_), S.mean(xs_), ci, sum(x > 0 for x in xs_) / len(xs_), S.mean(r[4][cell][1] for r in sel)
    L = ["INVESTOR BUYS, Addendum 13 (shadow) | trades in the top-500 stocks, buys of $%dk+ (insiders) | before = filed < %s"
         % (MIN_VAL / 1000, SPLIT),
         "type          scope     | best cell (chosen BEFORE) | BEFORE: n  avg-excess [95%%]  hit | AFTER (same cell): n  avg-excess [95%%]  hit  days | hold-63 no exits: before / after"]
    base = (None, None)
    for scope in ("all", "held"):
        for ty in TYPES + ["any_insider"]:
            sel = [r for r in rows if (r[0] == ty or (ty == "any_insider" and r[0] in TYPES[:5])) and (scope == "all" or r[3])]
            bef, aft = [r for r in sel if r[2] < SPLIT], [r for r in sel if r[2] >= SPLIT]
            if len(bef) < 10:
                L.append("%-13s %-9s | too few trades (%d)" % (ty, scope, len(bef))); continue
            best = max(((tp, sl) for tp in TPS for sl in SLS), key=lambda c: stats(bef, c)[1])
            sb, sa, b0, a0 = stats(bef, best), stats(aft, best), stats(bef, base), stats(aft, base)
            f = lambda s_: "%4d %+6.2f%% [%+.2f, %+.2f] %3d%%" % (s_[0], 100 * s_[1], 100 * s_[2]["lo"], 100 * s_[2]["hi"], 100 * s_[3]) if s_ else "   0"
            L.append("%-13s %-9s | TP %-4s SL %-4s | %s | %s %4.0f | %+.2f%% / %s" % (
                ty, scope, pct(best[0]), pct(best[1]), f(sb), f(sa), sa[4] if sa else 0, 100 * b0[1], ("%+.2f%%" % (100 * a0[1])) if a0 else "-"))
    L.append("held = stock was in res_spx's top 20 at the prior month-end. Excess = trade return minus the S&P over the same days, after 0.05%/side.")
    L.append("Grid of all cells for any_insider/all (before): " + "  ".join("TP%s/SL%s %+.2f%%" % (pct(c[0]), pct(c[1]), 100 * stats([r for r in rows if r[0] in TYPES[:5] and r[2] < SPLIT], c)[1]) for c in [(tp, sl) for tp in TPS for sl in SLS]))
    od = os.path.join(a.out_dir, "investors"); os.makedirs(od, exist_ok=True)
    open(os.path.join(od, "report.txt"), "w").write("\n".join(L) + "\n")
    with open(os.path.join(od, "trades.csv"), "w", newline="") as fh:
        w = csv.writer(fh); w.writerow(["type", "ticker", "entry", "held", "excess_hold63", "excess_tp10_sl2"])
        for r in rows:
            w.writerow([r[0], r[1], r[2], int(r[3]), round(r[4][base][0], 4), round(r[4][(0.10, 0.02)][0], 4)])
    print("\n".join(L))


if __name__ == "__main__":
    main()
