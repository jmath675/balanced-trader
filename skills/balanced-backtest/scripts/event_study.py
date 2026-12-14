#!/usr/bin/env python3
"""Company moves + earnings surprise event study, RESEARCH ONLY, pre-registered in PREREGISTERED.md (Addendum 26).
Python 3.8+, standard library only.

  py event_study.py                       # needs trader/cache, trader/universe.txt and corp_events.py output
  py event_study.py --split-date 2026-06-04

Question: after a company files news with the SEC (an 8-K item: deals, exec changes, write-downs, restatements, ...),
reports an earnings surprise (diluted EPS vs the same quarter a year earlier, scaled by its own history = SUE), or
shrinks / grows its share count (buybacks vs dilution), does the stock beat the market over the following weeks?

Every event: enter at the open AFTER the session the market could first react, exit at the close `hold` sessions after
that session, 0.05% cost per side. Abnormal = stock minus the equal-weight average of all eligible stocks over the
same window. Eligible: 253+ bars, price >= $5, 50-day volume >= 500,000 shares and >= $15M a day.
The 95% intervals resample whole entry months. Nothing here changes the paper tracker or the live account.
Writes trader/events/ (report.txt, summary.csv, events.csv). Not financial advice.
"""
import argparse, bisect, csv, datetime as dt, json, math, os, sys, time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import backtest as bt
import metrics_extra as mx

LIQ = {"min_price": 5.0, "min_avg_vol": 500_000, "min_dollar_vol": 15e6}
SLIP = 0.0005

# ---- Addendum 26, fixed before any run on real data
MOVES = {                                   # family: 8-K items that trigger it (non-earnings filings only)
    "m_agreement": {"1.01"},                # material definitive agreement (deals, big contracts, credit lines)
    "m_acq_done": {"2.01"},                 # completed acquisition or disposal of assets
    "m_writedown": {"2.05", "2.06"},        # restructuring / exit costs, material impairment
    "m_equity_sale": {"3.02"},              # unregistered sale of shares (dilution)
    "m_restatement": {"4.02"},              # prior financials can no longer be relied on
    "m_exec_change": {"5.02"},              # director / officer departure, appointment or pay
    "m_regfd": {"7.01"},                    # Reg FD disclosure (investor days, guidance updates, presentations)
    "m_other": {"8.01"},                    # other events (buyback and dividend announcements, litigation, ...)
    "placebo_vote": {"5.07"},               # annual-meeting vote results: should carry no news (the control)
}
MOVES_HOLD, MOVES_ALT = 20, 60
PURE_GAP = 2                                # an item filed within 2 sessions of an earnings 8-K (2.02) is not "pure"
SUE_UP, SUE_DOWN, CONFIRM = 2.0, -2.0, 0.02
SUE_HOLD, SUE_ALT = 60, 20
SUE_MIN_HIST, SUE_HIST = 4, 8
SHR_SHRINK, SHR_DILUTE, SHR_BOUNDS = -0.02, 0.05, (-0.30, 0.40)
SHR_LAG_DAYS, SHR_FRESH_DAYS, SHR_HOLD, LARGE_N = 15, 120, 21, 500
MIN_BEFORE, MIN_AFTER = 100, 30
FAMILIES = list(MOVES) + ["sue_pos", "sue_neg", "sue_confirm", "shr_shrink", "shr_dilute"]


# ------------------------------------------------------------ prices
def prep(data):
    """Per symbol: eligibility flags and 50-day average dollar volume, computed with rolling sums (data through bar i only)."""
    out = {}
    for s, b in data.items():
        n, v, c = len(b["d"]), b["v"], b["c"]
        el, dv, run = [False] * n, [0.0] * n, 0.0
        for i in range(n):
            run += v[i] - (v[i - 50] if i >= 50 else 0.0)
            if i >= 49:
                av = run / 50
                dv[i] = av * c[i]
                el[i] = i >= 252 and c[i] >= LIQ["min_price"] and av >= LIQ["min_avg_vol"] and dv[i] >= LIQ["min_dollar_vol"]
        out[s] = (el, dv)
    return out


def market_returns(data, info, holds):
    """{hold: {date: equal-weight mean of close[i+hold]/open[i+1]-1}} and {date: mean close/prev close-1}, eligible stocks only."""
    sums = {h: {} for h in holds}
    cnts = {h: {} for h in holds}
    s1, c1 = {}, {}
    for s, b in data.items():
        el = info[s][0]
        d, o, c, n = b["d"], b["o"], b["c"], len(b["d"])
        for i in range(252, n):
            if not el[i]:
                continue
            s1[d[i]] = s1.get(d[i], 0.0) + c[i] / c[i - 1] - 1
            c1[d[i]] = c1.get(d[i], 0) + 1
            for h in holds:
                if i + h < n:
                    sums[h][d[i]] = sums[h].get(d[i], 0.0) + c[i + h] / o[i + 1] - 1
                    cnts[h][d[i]] = cnts[h].get(d[i], 0) + 1
    win = {h: {k: sums[h][k] / cnts[h][k] for k in sums[h] if cnts[h][k] >= 50} for h in holds}
    day = {k: s1[k] / c1[k] for k in s1 if c1[k] >= 50}
    return win, day


def measure(b, i, hold, mkt):
    """Abnormal % for an event whose reaction session is bar i, or None if the window or market value is missing."""
    if i + hold >= len(b["d"]) or b["d"][i] not in mkt:
        return None
    gross = b["c"][i + hold] / b["o"][i + 1] - 1
    net = (1 - SLIP) * (1 + gross) / (1 + SLIP) - 1
    return 100.0 * (net - mkt[b["d"][i]])


def bar_at(b, date):
    i = bisect.bisect_left(b["d"], date)
    return i if i < len(b["d"]) and b["d"][i] == date else None


# ------------------------------------------------------------ event builders
def move_events(data, info, items8k, mkt, hold, alt):
    """Non-earnings 8-K events per family. One event per stock per family per `hold` sessions."""
    ev = []
    for s, rows in items8k.items():
        b = data.get(s)
        if not b:
            continue
        earn_bars = sorted(i for i in (bar_at(b, d) for d, its in rows if "2.02" in its.split(",")) if i is not None)
        last = {}
        for d, its in sorted(rows):
            got = set(its.split(","))
            if "2.02" in got:
                continue
            i = bar_at(b, d)
            if i is None or not info[s][0][i]:
                continue
            k = bisect.bisect_left(earn_bars, i - PURE_GAP)
            if k < len(earn_bars) and earn_bars[k] <= i + PURE_GAP:
                continue
            ab = measure(b, i, hold, mkt[hold])
            if ab is None:
                continue
            ab_alt = measure(b, i, alt, mkt[alt])
            for fam, want in MOVES.items():
                if got & want and i - last.get(fam, -10 ** 9) > hold:
                    last[fam] = i
                    ev.append(row(fam, s, b, i, ab, ab_alt, items=its))
    return ev


def row(fam, s, b, i, ab, ab_alt, **extra):
    r = {"family": fam, "symbol": s, "reaction_date": b["d"][i], "entry_date": b["d"][i + 1],
         "abnormal_pct": round(ab, 3), "abnormal_alt_pct": "" if ab_alt is None else round(ab_alt, 3)}
    r.update(extra)
    return r


def _d(x):
    return dt.date.fromisoformat(x)


def sue_at(series, r):
    """SUE known at reaction date r from a CIK's quarterly diluted EPS [[start, end, val], ...] sorted by end.
    Quarter = latest end in [r-100d, r-1d]; same quarter a year earlier = end 345..385 days before.
    SUE = (eps - eps a year ago) / stdev of up to 8 earlier seasonal differences (4+ needed). None if not computable."""
    if not series:
        return None
    rd = _d(r)
    ends = [_d(x[1]) for x in series]

    def year_ago(j):
        for k in range(j - 1, -1, -1):
            gap = (ends[j] - ends[k]).days
            if gap > 385:
                return None
            if gap >= 345:
                return k
        return None

    j = bisect.bisect_left(ends, rd) - 1
    if j < 0 or (rd - ends[j]).days > 100:
        return None
    k = year_ago(j)
    if k is None:
        return None
    hist = []
    for jj in range(j - 1, -1, -1):
        kk = year_ago(jj)
        if kk is not None:
            hist.append(series[jj][2] - series[kk][2])
        if len(hist) >= SUE_HIST:
            break
    if len(hist) < SUE_MIN_HIST:
        return None
    sd = mx.stdev(hist)
    if not sd or sd <= 0:
        return None
    return (series[j][2] - series[k][2]) / sd


def sue_events(data, info, items8k, eps, cik_of, mkt, day_mkt, hold, alt):
    ev = []
    for s, rows in items8k.items():
        b = data.get(s)
        cik = cik_of.get(s)
        series = eps.get(str(cik)) if cik is not None else None
        if not b or not series:
            continue
        last = -10 ** 9
        for d, its in sorted(rows):
            if "2.02" not in its.split(","):
                continue
            i = bar_at(b, d)
            if i is None or i < 1 or not info[s][0][i] or i - last <= hold or d not in day_mkt:
                continue
            sue = sue_at(series, d)
            if sue is None:
                continue
            ab = measure(b, i, hold, mkt[hold])
            if ab is None:
                continue
            last = i
            ab_alt = measure(b, i, alt, mkt[alt])
            react = b["c"][i] / b["c"][i - 1] - 1 - day_mkt[d]
            extra = {"sue": round(sue, 2), "reaction_abnormal_pct": round(100 * react, 2)}
            if sue >= SUE_UP:
                ev.append(row("sue_pos", s, b, i, ab, ab_alt, **extra))
                if react >= CONFIRM:
                    ev.append(row("sue_confirm", s, b, i, ab, ab_alt, **extra))
            elif sue <= SUE_DOWN:
                ev.append(row("sue_neg", s, b, i, ab, ab_alt, **extra))
    return ev


def month_ends(dates):
    return [d for k, d in enumerate(dates) if k + 1 == len(dates) or dates[k + 1][:7] != d[:7]]


def share_change(series, t):
    """12-month change in cover-page shares known at month-end t, or None. series = [[end, val], ...] sorted by end."""
    td = _d(t)
    known = [x for x in series if (td - _d(x[0])).days >= SHR_LAG_DAYS]
    if not known or (td - _d(known[-1][0])).days > SHR_FRESH_DAYS:
        return None
    e1, v1 = _d(known[-1][0]), known[-1][1]
    best = None
    for e, v in known[:-1]:
        gap = (e1 - _d(e)).days
        if 330 <= gap <= 400 and (best is None or abs(gap - 365) < abs(best[0] - 365)):
            best = (gap, v)
    if best is None or best[1] <= 0:
        return None
    chg = v1 / best[1] - 1
    return chg if SHR_BOUNDS[0] <= chg <= SHR_BOUNDS[1] else None


def share_events(data, info, shares, cik_of, mkt, hold, cal):
    ev = []
    for t in month_ends(cal):
        cands = []
        for s, b in data.items():
            if s.startswith("^"):
                continue
            i = bar_at(b, t)
            if i is not None and info[s][0][i]:
                cands.append((info[s][1][i], s, i))
        cands.sort(reverse=True)
        for _, s, i in cands[:LARGE_N]:
            cik = cik_of.get(s)
            series = shares.get(str(cik)) if cik is not None else None
            if not series:
                continue
            chg = share_change(series, t)
            if chg is None:
                continue
            fam = "shr_shrink" if chg <= SHR_SHRINK else "shr_dilute" if chg >= SHR_DILUTE else None
            if not fam:
                continue
            ab = measure(data[s], i, hold, mkt[hold])
            if ab is not None:
                ev.append(row(fam, s, data[s], i, ab, None, share_change_pct=round(100 * chg, 2)))
    return ev


# ------------------------------------------------------------ judging
def summarize(rows, key="abnormal_pct"):
    vals = [(r["entry_date"][:7], r[key]) for r in rows if r.get(key) not in ("", None)]
    if not vals:
        return None
    by_m = {}
    for m, x in vals:
        by_m.setdefault(m, []).append(x)
    ab = [x for _, x in vals]
    ci = mx.boot_mean(ab, 2000, 1, groups=list(by_m.values()))
    return {"n": len(ab), "mean": ci["mean"], "lo": ci["lo"], "hi": ci["hi"], "p_pos": ci["p_pos"],
            "win": 100.0 * sum(1 for x in ab if x > 0) / len(ab), "months": len(by_m)}


def verdict(before, after, placebo_before=None):
    """Addendum 26: 'buy-side' or 'avoid-side' candidate, or None.
    Before the split: 100+ events, interval excludes zero. After: 30+ events, mean has the same sign.
    And the before-split mean must be larger in size than the placebo's (5.07 vote results)."""
    if not before or before["n"] < MIN_BEFORE or not (before["lo"] > 0 or before["hi"] < 0):
        return None
    if not after or after["n"] < MIN_AFTER or after["mean"] * before["mean"] <= 0:
        return None
    if placebo_before and abs(before["mean"]) <= abs(placebo_before["mean"]):
        return None
    return "buy-side" if before["mean"] > 0 else "avoid-side"


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--split-date", default="2026-06-04")
    ap.add_argument("--out-dir", default="trader")
    a = ap.parse_args(argv)
    uni, cache = os.path.join(a.out_dir, "universe.txt"), os.path.join(a.out_dir, "cache")
    if not os.path.exists(uni) or not os.path.isdir(cache):
        raise SystemExit("Run scan.py universe and a full scan first.")

    def load(name, key):
        p = os.path.join(a.out_dir, name)
        if not os.path.exists(p):
            return {}, {}
        js = json.load(open(p))
        return js.get(key, {}), js.get("cik_of", {})
    items8k, _ = load("events8k.json", "events")
    if not items8k:
        raise SystemExit("No trader/events8k.json: run skills/balanced-scanner/scripts/corp_events.py first.")
    eps, cik1 = load("xbrl_eps.json", "eps")
    shares, cik2 = load("xbrl_shares.json", "shares")
    cik_of = dict(cik2, **cik1)
    t0 = time.time()
    data = bt.load_data(uni, cache)
    info = prep(data)
    mkt, day_mkt = market_returns(data, info, sorted({MOVES_HOLD, MOVES_ALT, SUE_HOLD, SUE_ALT, SHR_HOLD}))
    cal = sorted(day_mkt)
    ev = move_events(data, info, items8k, mkt, MOVES_HOLD, MOVES_ALT)
    ev += sue_events(data, info, items8k, eps, cik_of, mkt, day_mkt, SUE_HOLD, SUE_ALT)
    ev += share_events(data, info, shares, cik_of, mkt, SHR_HOLD, cal)
    od = os.path.join(a.out_dir, "events")
    os.makedirs(od, exist_ok=True)
    if ev:
        keys = []
        for r in ev:
            keys += [k for k in r if k not in keys]
        with open(os.path.join(od, "events.csv"), "w", newline="") as f:
            w = csv.DictWriter(f, fieldnames=keys, restval=""); w.writeheader(); w.writerows(ev)

    sp = a.split_date
    periods = (("before split", lambda r: r["entry_date"] <= sp), ("after split", lambda r: r["entry_date"] > sp), ("full", lambda r: True))
    stats = {}
    for fam in FAMILIES:
        rows = [r for r in ev if r["family"] == fam]
        for nm, sel in periods:
            stats[(fam, nm)] = summarize([r for r in rows if sel(r)])
            stats[(fam, nm, "alt")] = summarize([r for r in rows if sel(r)], "abnormal_alt_pct")
    plac = stats[("placebo_vote", "before split")]
    holds = {f: MOVES_HOLD for f in MOVES}
    holds.update({"sue_pos": SUE_HOLD, "sue_neg": SUE_HOLD, "sue_confirm": SUE_HOLD, "shr_shrink": SHR_HOLD, "shr_dilute": SHR_HOLD})
    alts = {f: MOVES_ALT for f in MOVES}
    alts.update({"sue_pos": SUE_ALT, "sue_neg": SUE_ALT, "sue_confirm": SUE_ALT})

    cov8 = sum(1 for s in data if items8k.get(s))
    cov_eps = sum(1 for s in data if str(cik_of.get(s)) in eps)
    cov_sh = sum(1 for s in data if str(cik_of.get(s)) in shares)
    L = ["COMPANY MOVES + EARNINGS SURPRISE EVENT STUDY (RESEARCH ONLY; pre-registered: PREREGISTERED.md, Addendum 26)",
         "loaded %d symbols (%.0fs) | 8-K history %d | EPS series %d | share counts %d | %d events" % (
             len(data), time.time() - t0, cov8, cov_eps, cov_sh, len(ev)),
         "abnormal = stock minus equal-weight eligible market over the same window; entry next open; 0.05%%/side; split %s" % sp,
         "", "family          hold period        events   mean abn.  95% interval (months)   P(>0)  win%   alt hold: mean abn."]
    csv_rows, verdicts = [], {}
    for fam in FAMILIES:
        for nm, _ in periods:
            sm, sa = stats[(fam, nm)], stats[(fam, nm, "alt")]
            if not sm:
                L.append("%-15s %4d %-12s %7d" % (fam, holds[fam], nm, 0)); continue
            alt = ("%3dd %+7.2f%%" % (alts[fam], sa["mean"])) if sa and fam in alts else ""
            L.append("%-15s %4d %-12s %7d %+9.2f%%  [%+6.2f%%, %+6.2f%%]  %5.0f%% %5.0f%%   %s" % (
                fam, holds[fam], nm, sm["n"], sm["mean"], sm["lo"], sm["hi"], 100 * sm["p_pos"], sm["win"], alt))
            csv_rows.append({"family": fam, "hold": holds[fam], "period": nm, "events": sm["n"], "mean_abnormal_pct": round(sm["mean"], 3),
                             "ci_lo_pct": round(sm["lo"], 3), "ci_hi_pct": round(sm["hi"], 3), "p_positive": round(sm["p_pos"], 3),
                             "win_pct": round(sm["win"], 1), "alt_hold": alts.get(fam, ""),
                             "alt_mean_abnormal_pct": round(sa["mean"], 3) if sa and fam in alts else ""})
        if fam != "placebo_vote":
            verdicts[fam] = verdict(stats[(fam, "before split")], stats[(fam, "after split")], plac)
        L.append("")
    L.append("PRE-REGISTERED RESULT (before split: 100+ events, interval excludes zero; after split: 30+ events, same sign;")
    L.append("bigger than the 5.07 placebo). A candidate is a research lead for a NEW pre-registration, not a trading rule:")
    for fam, v in verdicts.items():
        L.append("  %-15s %s" % (fam, ("CANDIDATE (%s)" % v) if v else "no"))
    n_tests = len(verdicts)
    L += ["", "%d families tested: about %.1f false candidates are expected by luck alone at 95%%." % (n_tests, 0.05 * n_tests),
          "NOTES: today's stock list (survivorship bias, mostly cancelled by the market comparison); 8-K acceptance time sets the",
          "reaction session; XBRL frames hold the latest filed value (restatements can leak in); EPS is matched to the 2.02 filing",
          "by period end (assumes the release carried the same number); share counts are lagged %d days; daily bars only." % SHR_LAG_DAYS]
    txt = "\n".join(L).replace("%%", "%")
    with open(os.path.join(od, "report.txt"), "w", encoding="utf-8") as f:
        f.write(txt + "\n")
    if csv_rows:
        with open(os.path.join(od, "summary.csv"), "w", newline="") as f:
            w = csv.DictWriter(f, fieldnames=list(csv_rows[0].keys())); w.writeheader(); w.writerows(csv_rows)
    print("\n".join(L[:2] + [l for l in L if l.startswith("  ") and ("CANDIDATE" in l or l.rstrip().endswith(" no"))]))
    print("\nFull report: %s   <- send me this, not screen text" % os.path.join(od, "report.txt"))


if __name__ == "__main__":
    main()
