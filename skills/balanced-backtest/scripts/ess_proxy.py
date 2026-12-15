#!/usr/bin/env python3
"""Backtest an Equity-Summary-Score-style rating rebuilt from Yahoo's analyst history (PREREGISTERED.md, Addendum ESSP). SHADOW ONLY.

  py ratings.py fetch      # Yahoo upgrade/downgrade history (needs yfinance), same files as Addendum AR
  py ess_proxy.py          # -> trader/ess_proxy/report.txt, scores.csv

Fidelity's score has no free history, so we copy its published recipe (methodology PDF) with only data known at each month-end t:
  1. each firm's current rating on each stock = its latest rating dated in (t-365d, t]; buy-type +1, hold 0, sell-type -1; 4+ firms needed
  2. normalize: subtract the firm's own average rating over the prior 730 days (a firm that rates everything "buy" counts less)
  3. weight each firm by its track record: over calls dated (t-730d, t-100d], mean of normalized rating x 63-session excess return
     after the call; firms with 20+ such calls get weight 0.2-1.0 by percentile rank, others 0.4 (stand-in for StarMine Relative Accuracy)
  4. weighted mean of normalized ratings, force-ranked across the top-500 stocks onto 0.1-10 (Fidelity ranks the largest 1,500)
Also "consensus": the plain unweighted average rating, force-ranked the same way. Scored with ess.py's rules (Addendum ESS): monthly
Spearman IC vs 21/63-session excess, score bands, top (>=7.1) minus bottom (<=3.0), res_spx picks scored <=3.0 vs the other picks.

Limits: not Fidelity's actual score (it uses independent research firms; Yahoo carries mostly brokers), today's stock list,
Yahoo's history is incomplete, ~4 years. Not financial advice.
"""
import argparse, bisect, csv, datetime as dt, os, statistics as S, sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import momentum as mo
import ratings as R
import ess as E
import metrics_extra as mx

STALE, NORM_WIN, ACC_WIN, ACC_GAP, MIN_FIRMS, MIN_CALLS, H = 365, 730, 730, 100, 4, 20, 63
SPLIT = "2026-06-04"


def grade(g):
    g = (g or "").strip().lower()
    if g in R.BULL:
        return 1
    if g in R.BEAR:
        return -1
    if g in {"hold", "neutral", "equal-weight", "equal weight", "market perform", "sector perform", "peer perform", "in-line", "in line",
             "sector weight", "market weight", "perform", "mixed", "fair value", "equal-weight", "sector neutral", "inline"}:
        return 0
    return None


def shift(d, days):
    return (dt.date.fromisoformat(d) - dt.timedelta(days=days)).isoformat()


def load_calls(hist_dir, data, idx, cal, slip):
    """Every rating row with a known grade: (date, sym, firm, g, excess63 or None). Sorted by date."""
    out = []
    for f in sorted(os.listdir(hist_dir)):
        s = f[:-4]
        if not f.endswith(".csv") or s not in data:
            continue
        seen = set()
        for r in csv.DictReader(open(os.path.join(hist_dir, f), newline="")):
            g = grade(r["to_grade"])
            key = (r["date"], r["firm"])
            if g is None or not r["firm"] or key in seen:
                continue
            seen.add(key)
            e = bisect.bisect_right(cal, r["date"])
            x = R.excess(data[s], idx, cal, e, H, slip) if e < len(cal) else None
            out.append((r["date"], s, r["firm"], g, x))
    out.sort()
    return out


def scores_at(t, calls, dates, names):
    """-> (proxy, consensus) dicts sym -> 0.1..10 force-ranked score, using only calls dated <= t."""
    hi = bisect.bisect_right(dates, t)
    lo_n, lo_s = bisect.bisect_left(dates, shift(t, NORM_WIN)), bisect.bisect_left(dates, shift(t, STALE))
    acc_hi = bisect.bisect_right(dates, shift(t, ACC_GAP))
    fsum, fcnt = {}, {}
    for c in calls[lo_n:hi]:
        fsum[c[2]] = fsum.get(c[2], 0) + c[3]; fcnt[c[2]] = fcnt.get(c[2], 0) + 1
    fmean = {k: fsum[k] / fcnt[k] for k in fsum}
    acc = {}
    for c in calls[lo_n:acc_hi]:
        if c[4] is not None:
            acc.setdefault(c[2], []).append((c[3] - fmean.get(c[2], 0)) * c[4])
    ok = sorted((S.mean(v), k) for k, v in acc.items() if len(v) >= MIN_CALLS)
    w = {k: 0.2 + 0.8 * (i / (len(ok) - 1) if len(ok) > 1 else 0.5) for i, (_, k) in enumerate(ok)}
    latest = {}
    for c in calls[lo_s:hi]:
        if c[1] in names:
            latest[(c[1], c[2])] = c[3]                  # later rows overwrite: the firm's current rating
    per = {}
    for (s, firm), g in latest.items():
        per.setdefault(s, []).append((firm, g))
    raw_p, raw_c = {}, {}
    for s, lst in per.items():
        if len(lst) < MIN_FIRMS:
            continue
        ws = [(w.get(f, 0.4), g - fmean.get(f, 0)) for f, g in lst]
        raw_p[s] = sum(a * b for a, b in ws) / sum(a for a, _ in ws)
        raw_c[s] = S.mean(g for _, g in lst)
    def force(raw):
        o = sorted(raw, key=lambda s: raw[s]); n = len(o)
        return {s: round(0.1 + 9.9 * i / (n - 1), 2) for i, s in enumerate(o)} if n > 1 else {}
    return force(raw_p), force(raw_c), len(w)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out-dir", default="trader")
    ap.add_argument("--slippage-pct", type=float, default=0.05)
    ap.add_argument("--history-dir", default=None, help="rating histories from ratings.py fetch (default trader/cache/ratings)")
    a = ap.parse_args(argv)
    slip = a.slippage_pct / 100
    data, idx = R.load_prices(a.out_dir)
    cal = idx["d"]
    calls = load_calls(a.history_dir or os.path.join(a.out_dir, "cache", "ratings"), data, idx, cal, slip)
    dates = [c[0] for c in calls]
    ends = [t for t in R.month_ends(cal) if t >= shift(cal[0], -400)]       # a year+ of prices before the first score
    snaps = {"proxy": {}, "consensus": {}}
    leaders, nfirms = {}, []
    for t in ends:
        u = set(R.universe(data, t))
        p, c, nf = scores_at(t, calls, dates, u)
        if len(p) < E.MIN_NAMES:
            continue
        snaps["proxy"][t], snaps["consensus"][t] = p, c
        rs = mo.residual_scores(data, idx, t, sorted(u))
        leaders[t] = set(sorted(rs, key=lambda s: -rs[s])[:E.LEADERS])
        nfirms.append(nf)
    lead_at = lambda d: leaders.get(d, set())
    L = ["ESS PROXY BACKTEST, Addendum ESSP (shadow) | %d rating rows, %d month-ends scored (%s -> %s), firms with a track record: %s"
         % (len(calls), len(snaps["proxy"]), min(snaps["proxy"]) if snaps["proxy"] else "-", max(snaps["proxy"]) if snaps["proxy"] else "-",
            "%d-%d" % (min(nfirms), max(nfirms)) if nfirms else "-")]
    for name in ("proxy", "consensus"):
        rows = E.evaluate(snaps[name], data, idx, slip, lead_at)
        L += ["", "=== %s ===" % name] + E.report(rows, [], len(snaps[name]))[1:-2]
        for half, sel in (("before %s" % SPLIT, [r for r in rows if r["asof"] < SPLIT]), ("after", [r for r in rows if r["asof"] >= SPLIT])):
            ll = [r["lead_low21"] for r in sel if r.get("lead_low21") is not None]
            ic = [r["ic21"] for r in sel if r.get("ic21") is not None]
            L.append("  %-17s months %2d | mean IC21 %s | picks <=3.0 minus rest %s (%d months)" % (
                half, len(ic), ("%+.3f" % S.mean(ic)) if ic else "-", ("%+.2f%%" % (100 * S.mean(ll))) if ll else "-", len(ll)))
        ll = [r["lead_low21"] for r in rows if r.get("lead_low21") is not None]
        if len(ll) >= 3:
            b = mx.boot_mean(ll, 2000, 1)
            L.append("  res_spx picks <=3.0 minus rest, 21 sessions: %+.2f%% [%+.2f, %+.2f] over %d months"
                     % (100 * b["mean"], 100 * b["lo"], 100 * b["hi"], len(ll)))
    L += ["", "Judge by Addendum ESSP (= the Addendum ESS bars). Not Fidelity's actual score. Not financial advice."]
    od = os.path.join(a.out_dir, "ess_proxy"); os.makedirs(od, exist_ok=True)
    open(os.path.join(od, "report.txt"), "w").write("\n".join(L) + "\n")
    with open(os.path.join(od, "scores.csv"), "w", newline="") as fh:
        w = csv.writer(fh); w.writerow(["month_end", "symbol", "proxy", "consensus", "res_spx_pick"])
        for t in sorted(snaps["proxy"]):
            for s, x in sorted(snaps["proxy"][t].items()):
                w.writerow([t, s, x, snaps["consensus"][t].get(s, ""), int(s in leaders.get(t, ()))])
    print("\n".join(L))


if __name__ == "__main__":
    main()
