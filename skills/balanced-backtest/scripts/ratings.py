#!/usr/bin/env python3
"""Do analyst rating changes predict returns, and do they add anything to res_spx? (PREREGISTERED.md, Addendum AR). SHADOW ONLY.

  py -m pip install yfinance          # only the fetch step needs it
  py ratings.py fetch                 # Yahoo's upgrade/downgrade history for every stock that was ever in the monthly top 500
  py ratings.py study                 # event study + res_spx overlay test -> trader/ratings/report.txt, events.csv

Events (from Yahoo's upgradeDowngradeHistory, one per stock, type and day even when several firms act the same day):
  up / down            a firm raised or lowered its rating
  init_bull/init_bear  a firm started coverage at a buy-type / sell-type rating
  pt_raise / pt_cut    a firm kept its rating but raised / lowered its price target
Entry = the open of the first session AFTER the rating date (what you could do after reading it that evening). Score = stock return
minus the S&P over the same days, after 0.05%/side, held 5, 21 or 63 sessions. "day0" = the same-day move you could NOT capture
(close before -> close on the rating date, minus the S&P), shown so the drift can be compared with the jump.
Overlay test: at each month-end, res_spx's top 20 split by rating flow over the prior 21 sessions (net down / none / net up);
next-21-session excess of each group. If net-down leaders do no worse than the rest, a ratings filter has nothing to add.

Limits: today's stock list (survivorship), Yahoo's history is incomplete and some firms are missing, dates can be off by a day,
no point-in-time consensus. Not financial advice.
"""
import argparse, bisect, csv, os, statistics as S, sys, time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import momentum as mo
import metrics_extra as mx

HORIZONS, SPLIT, LEADERS, FLOW = (5, 21, 63), "2026-06-04", 20, 21
BULL = {"buy", "strong buy", "outperform", "overweight", "positive", "accumulate", "add", "sector outperform", "market outperform",
        "conviction buy", "top pick", "long-term buy", "speculative buy", "outperformer", "moderate buy", "sector overweight"}
BEAR = {"sell", "strong sell", "underperform", "underweight", "negative", "reduce", "sector underperform", "market underperform",
        "underperformer", "moderate sell", "sector underweight"}
KINDS = ["up", "down", "init_bull", "init_bear", "pt_raise", "pt_cut"]
GOOD, BAD = {"up", "init_bull", "pt_raise"}, {"down", "init_bear", "pt_cut"}


def classify(action, to_grade, pt_action):
    a, g, p = (action or "").strip().lower(), (to_grade or "").strip().lower(), (pt_action or "").strip().lower()
    if a == "up":
        return "up"
    if a == "down":
        return "down"
    if a == "init":
        return "init_bull" if g in BULL else "init_bear" if g in BEAR else None
    if a in ("main", "reit"):
        return "pt_raise" if p == "raises" else "pt_cut" if p == "lowers" else None
    return None


def month_ends(cal):
    return [cal[i] for i in range(len(cal) - 1) if cal[i][:7] != cal[i + 1][:7]]


def load_prices(out_dir):
    import dips
    return dips.load(out_dir)


def universe(data, t):
    snap, dv = mo.snapshot(data, t), mo.dollar_volumes(data, t)
    return [x[0] for x in sorted(snap, key=lambda x: -dv.get(x[0], 0.0))[:mo.LARGE_N]]


# ------------------------------------------------------------------ fetch
def cmd_fetch(a):
    import yfinance as yf
    data, idx = load_prices(a.out_dir)
    syms = set()
    for t in month_ends(idx["d"]):
        syms.update(universe(data, t))
    hd = os.path.join(a.out_dir, "ratings", "history"); os.makedirs(hd, exist_ok=True)
    cols = ["date", "firm", "action", "from_grade", "to_grade", "pt_action", "pt", "pt_prior"]
    ok = empty = fail = 0
    for n, s in enumerate(sorted(syms), 1):
        p = os.path.join(hd, s + ".csv")
        if os.path.exists(p) and time.time() - os.path.getmtime(p) < a.max_age_days * 86400:
            ok += 1; continue
        df = None
        for k in range(4):
            try:
                df = yf.Ticker(s).upgrades_downgrades
                break
            except Exception as e:              # rate limit or no data
                if "No upgrade" in str(e) or "404" in str(e):
                    df = False; break
                time.sleep(2 * 2 ** k)
        if df is None:                            # failed after retries: leave no file, so the next run tries again
            fail += 1
        else:
            with open(p, "w", newline="") as fh:
                w = csv.writer(fh); w.writerow(cols)
                if df is not False and len(df):
                    for ts, r in df.iterrows():
                        w.writerow([ts.strftime("%Y-%m-%d"), r.get("Firm", ""), r.get("Action", ""), r.get("FromGrade", ""),
                                    r.get("ToGrade", ""), r.get("priceTargetAction", ""), r.get("currentPriceTarget", ""),
                                    r.get("priorPriceTarget", "")])
                    ok += 1
                else:
                    empty += 1
        if n % 50 == 0:
            print("%d/%d fetched (ok %d, empty %d, failed %d)" % (n, len(syms), ok, empty, fail), flush=True)
        time.sleep(a.pause)
    print("done: %d symbols, ok %d, empty %d, failed %d -> %s" % (len(syms), ok, empty, fail, hd))


# ------------------------------------------------------------------ study
def load_events(hist_dir, data, cal):
    """(kind, sym, event_date, entry_index_in_cal) deduplicated per stock/kind/day; also firm counts."""
    ev, firms = set(), {}
    lo = cal[0]
    for f in sorted(os.listdir(hist_dir)):
        s = f[:-4]
        if not f.endswith(".csv") or s not in data:
            continue
        for r in csv.DictReader(open(os.path.join(hist_dir, f), newline="")):
            k = classify(r["action"], r["to_grade"], r.get("pt_action"))
            d = r["date"]
            if not k or d < lo:
                continue
            e = bisect.bisect_right(cal, d)          # first session strictly after the rating date
            if e < len(cal):
                ev.add((k, s, d, e))
                firms[r["firm"]] = firms.get(r["firm"], 0) + 1
    return sorted(ev, key=lambda x: (x[3], x[1], x[0])), firms


def excess(b, idx, cal, e, h, slip):
    d0 = cal[e]
    i = bisect.bisect_left(b["d"], d0)
    if i >= len(b["d"]) or b["d"][i] != d0 or i + h > len(b["d"]):
        return None
    o, c = b["o"][i], b["c"][i + h - 1]
    io, ic = mo.px_open(idx, d0), mo.px_close(idx, b["d"][i + h - 1])
    if not o or not io or not ic:
        return None
    return (c * (1 - slip) / (o * (1 + slip)) - 1) - (ic / io - 1)


def day0(b, idx, d):
    i = bisect.bisect_left(b["d"], d)
    if i < 1 or i >= len(b["d"]):
        return None
    t, p = b["d"][i], b["d"][i - 1]
    ic, ip = mo.px_close(idx, t), mo.px_close(idx, p)
    if not ic or not ip or not b["c"][i - 1]:
        return None
    return (b["c"][i] / b["c"][i - 1] - 1) - (ic / ip - 1)


def stat(rows, key):
    xs = [(r["month"], r[key]) for r in rows if r.get(key) is not None]
    if len(xs) < 5:
        return None
    by = {}
    for m, x in xs:
        by.setdefault(m, []).append(x)
    ci = mx.boot_mean([x for _, x in xs], 2000, 1, groups=list(by.values())) if len(by) > 2 else None
    return len(xs), S.mean(x for _, x in xs), ci, sum(x > 0 for _, x in xs) / len(xs)


def fmt(s):
    if not s:
        return "%-34s" % "  too few"
    n, m, ci, hit = s
    band = "[%+5.2f, %+5.2f]" % (100 * ci["lo"], 100 * ci["hi"]) if ci else "[  n/a ]"
    return "%5d %+6.2f%% %s %3d%%" % (n, 100 * m, band, round(100 * hit))


def cmd_study(a):
    data, idx = load_prices(a.out_dir)
    cal, slip = idx["d"], a.slippage_pct / 100
    hd = os.path.join(a.out_dir, "ratings", "history")
    if not os.path.isdir(hd):
        sys.exit("no %s: run `ratings.py fetch` first" % hd)
    ends = month_ends(cal)
    uni, lead = {}, {}
    def sets_for(e):                                 # universe and res_spx top 20 at the last month-end before session e
        j = bisect.bisect_left(ends, cal[e]) - 1
        if j < 0:
            return None, None
        key = ends[j]
        if key not in uni:
            uni[key] = set(universe(data, key))
            rs = mo.residual_scores(data, idx, key, sorted(uni[key]))
            lead[key] = set(sorted(rs, key=lambda s: -rs[s])[:LEADERS]) if len(rs) >= 100 else set()
        return uni[key], lead[key]
    events, firms = load_events(hd, data, cal)
    rows = []
    for k, s, d, e in events:
        u, l = sets_for(e)
        if not u or s not in u:
            continue
        r = {"kind": k, "sym": s, "date": d, "entry": cal[e], "month": cal[e][:7], "held": bool(l) and s in l, "has_leaders": bool(l),
             "day0": day0(data[s], idx, d)}
        for h in HORIZONS:
            r["x%d" % h] = excess(data[s], idx, cal, e, h, slip)
        rows.append(r)
    L = ["ANALYST RATINGS, Addendum AR (shadow) | top-500 stocks, %s -> %s | %d events, %d firms | before = entry < %s"
         % (rows[0]["entry"] if rows else "-", rows[-1]["entry"] if rows else "-", len(rows), len(firms), SPLIT),
         "Excess = stock minus S&P from the open after the rating, after 0.05%/side. [95%] = bootstrap by entry month. hit = share > 0.", ""]
    L.append("1) EVENT STUDY, all top-500 stocks")
    L.append("%-10s | %-34s | %-34s | %-34s | %-34s" % ("kind", "day0 jump (not capturable)", "5 sessions", "21 sessions", "63 sessions"))
    for k in KINDS:
        sel = [r for r in rows if r["kind"] == k]
        L.append("%-10s | %s | %s | %s | %s" % (k, fmt(stat(sel, "day0")), fmt(stat(sel, "x5")), fmt(stat(sel, "x21")), fmt(stat(sel, "x63"))))
    L += ["", "2) DECAY: 21-session excess by entry year (n, mean)"]
    years = sorted({r["entry"][:4] for r in rows})
    L.append("%-10s | " % "kind" + " | ".join("%-15s" % y for y in years))
    for k in KINDS:
        cells = []
        for y in years:
            st = stat([r for r in rows if r["kind"] == k and r["entry"][:4] == y], "x21")
            cells.append("%-15s" % ("%4d %+6.2f%%" % (st[0], 100 * st[1]) if st else "  -"))
        L.append("%-10s | " % k + " | ".join(cells))
    L += ["", "3) BEFORE / AFTER %s, 21 sessions" % SPLIT]
    for k in KINDS:
        sel = [r for r in rows if r["kind"] == k]
        L.append("%-10s | before %s | after %s" % (k, fmt(stat([r for r in sel if r["entry"] < SPLIT], "x21")),
                                                    fmt(stat([r for r in sel if r["entry"] >= SPLIT], "x21"))))
    L += ["", "4) EVENTS ON res_spx HOLDINGS (stock was in the top 20 at the prior month-end), vs non-held top-500 stocks, 21 sessions"]
    for k in KINDS:
        sel = [r for r in rows if r["kind"] == k and r["has_leaders"]]
        L.append("%-10s | held %s | not held %s" % (k, fmt(stat([r for r in sel if r["held"]], "x21")),
                                                     fmt(stat([r for r in sel if not r["held"]], "x21"))))
    # overlay: res_spx leaders split by prior-21-session rating flow, next-21-session excess
    L += ["", "5) OVERLAY TEST: res_spx top 20 at each month-end, split by rating flow over the prior %d sessions" % FLOW]
    by_stock = {}
    for k, s, d, e in events:
        by_stock.setdefault(s, []).append((e, k))
    grp = {"net_down": [], "none": [], "net_up": []}
    ov = []
    for t in ends:
        j = bisect.bisect_left(cal, t)
        if j + 1 + 21 > len(cal):
            continue
        u = set(universe(data, t)); rs = mo.residual_scores(data, idx, t, sorted(u))
        if len(rs) < 100:
            continue
        for s in sorted(rs, key=lambda s: -rs[s])[:LEADERS]:
            ups = sum(1 for e, k in by_stock.get(s, []) if j - FLOW < e - 1 <= j and k in GOOD)
            dns = sum(1 for e, k in by_stock.get(s, []) if j - FLOW < e - 1 <= j and k in BAD)
            g = "net_down" if dns > ups else "net_up" if ups > dns else "none"
            x = excess(data[s], idx, cal, j + 1, 21, slip)
            if x is not None:
                grp[g].append({"month": t[:7], "x21": x}); ov.append((t, s, g, ups, dns, x))
    for g in ("net_down", "none", "net_up"):
        L.append("%-10s | %s" % (g, fmt(stat(grp[g], "x21"))))
    rest = [r["x21"] for r in grp["none"] + grp["net_up"]]
    if grp["net_down"] and rest:
        dfx = mx.boot_diff(rest, [r["x21"] for r in grp["net_down"]])
        L.append("net_down minus the rest: %+.2f%% [%+.2f, %+.2f] per 21 sessions (negative = a 'drop net-downgraded leaders' filter would have helped)"
                 % (100 * dfx["diff"], 100 * dfx["lo"], 100 * dfx["hi"]) if dfx and "diff" in dfx else "net_down minus the rest: n/a")
    # latest picks with their recent actions
    if ends:
        t = ends[-1]; j = bisect.bisect_left(cal, t)
        u = set(universe(data, t)); rs = mo.residual_scores(data, idx, t, sorted(u))
        L += ["", "6) CURRENT res_spx TOP 20 (%s) and their rating actions in the last 63 sessions (up+ / down-)" % t]
        for s in sorted(rs, key=lambda s: -rs[s])[:LEADERS]:
            acts = [k for e, k in by_stock.get(s, []) if j - 63 < e - 1 <= j]
            L.append("  %-6s +%d -%d  %s" % (s, sum(k in GOOD for k in acts), sum(k in BAD for k in acts), ",".join(acts[-8:])))
    L += ["", "Top firms by number of actions: " + ", ".join("%s %d" % kv for kv in sorted(firms.items(), key=lambda kv: -kv[1])[:12]),
          "Limits: today's stock list, Yahoo's history is incomplete, no consensus history, no Fidelity/StarMine data. Not financial advice."]
    od = os.path.join(a.out_dir, "ratings"); os.makedirs(od, exist_ok=True)
    open(os.path.join(od, "report.txt"), "w").write("\n".join(L) + "\n")
    with open(os.path.join(od, "events.csv"), "w", newline="") as fh:
        w = csv.writer(fh); w.writerow(["kind", "symbol", "rating_date", "entry", "held", "day0", "x5", "x21", "x63"])
        for r in rows:
            w.writerow([r["kind"], r["sym"], r["date"], r["entry"], int(r["held"])] +
                       ["" if r[k] is None else round(r[k], 5) for k in ("day0", "x5", "x21", "x63")])
    with open(os.path.join(od, "overlay.csv"), "w", newline="") as fh:
        w = csv.writer(fh); w.writerow(["month_end", "symbol", "group", "ups", "downs", "x21"])
        for t, s, g, u_, d_, x in ov:
            w.writerow([t, s, g, u_, d_, round(x, 5)])
    print("\n".join(L))


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("cmd", choices=["fetch", "study"])
    ap.add_argument("--out-dir", default="trader")
    ap.add_argument("--slippage-pct", type=float, default=0.05)
    ap.add_argument("--pause", type=float, default=0.3, help="seconds between Yahoo requests (fetch)")
    ap.add_argument("--max-age-days", type=float, default=7, help="re-download histories older than this (fetch)")
    a = ap.parse_args(argv)
    (cmd_fetch if a.cmd == "fetch" else cmd_study)(a)


if __name__ == "__main__":
    main()
