#!/usr/bin/env python3
"""Fidelity Equity Summary Score (LSEG StarMine), forward test. SHADOW ONLY (PREREGISTERED.md, Addendum ESS). Python 3.8+, stdlib only.

There is no free history of the score, so we record it ourselves and check it against later returns.
  1. In Fidelity's stock screener (or a watch list view) show the Equity Summary Score column and download the results as CSV.
     Name the file ess_YYYY-MM-DD.csv (the day you downloaded it) and put it in trader/ess/inbox/ (commit it, or upload it on GitHub).
  2. py ess.py update      # ingest the inbox -> trader/ess/scores.csv, then score -> trader/ess/report.txt
The daily GitHub job runs `update` too. Files are moved to trader/ess/raw/ after ingest. Nothing here logs in to Fidelity.

Ingest accepts any CSV with a symbol column (Symbol/Ticker) and a column whose header mentions "Equity Summary" (or "ESS");
values like "8.7", "8.7 Bullish" or "8.7 (Bullish)" all work. Rows without a number are skipped. Fidelity's 0.1-10 bands:
very bearish <=1.0, bearish 1.1-3.0, neutral 3.1-7.0, bullish 7.1-9.0, very bullish >=9.1.

Scoring: a score dated D is acted on at the open of the first session after D. Excess = stock minus S&P after 0.05%/side over 21 and
63 sessions. One snapshot per month counts (the first in that month) so windows don't pile up. Rules: PREREGISTERED.md, Addendum ESS.
Not financial advice.
"""
import argparse, bisect, csv, datetime as dt, glob, os, re, shutil, statistics as S, sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

BANDS = [("very_bearish", 0.0, 1.0), ("bearish", 1.1, 3.0), ("neutral", 3.1, 7.0), ("bullish", 7.1, 9.0), ("very_bullish", 9.1, 10.0)]
HORIZONS, MIN_NAMES, LEADERS, NEED_MONTHS = (21, 63), 30, 20, 12
NUM = re.compile(r"-?\d+(?:\.\d+)?")
DATE = re.compile(r"(\d{4}-\d{2}-\d{2})")


def band(x):
    for name, lo, hi in BANDS:
        if x <= hi + 0.049:
            return name
    return "very_bullish"


def parse_export(path):
    """-> {symbol: score}. Skips Fidelity's preamble/footer lines and finds the header row itself."""
    lines = open(path, newline="", encoding="utf-8-sig", errors="replace").read().splitlines()
    rows = list(csv.reader(lines))
    for h, row in enumerate(rows):
        low = [c.strip().lower() for c in row]
        si = next((i for i, c in enumerate(low) if c in ("symbol", "ticker", "symbol/cusip")), None)
        ei = next((i for i, c in enumerate(low) if "equity summary" in c or c == "ess"), None)
        if si is not None and ei is not None:
            break
    else:
        raise ValueError("%s: no Symbol + Equity Summary Score columns found" % path)
    out = {}
    for row in rows[h + 1:]:
        if len(row) <= max(si, ei):
            continue
        sym = row[si].strip().upper().replace(".", "-")
        m = NUM.search(row[ei] or "")
        if not sym or not re.fullmatch(r"[A-Z][A-Z0-9-]{0,9}", sym) or not m:
            continue
        x = float(m.group())
        if 0.0 < x <= 10.0:
            out[sym] = x
    return out


def ingest(out_dir, today=None):
    base = os.path.join(out_dir, "ess")
    inbox, raw, store = os.path.join(base, "inbox"), os.path.join(base, "raw"), os.path.join(base, "scores.csv")
    os.makedirs(inbox, exist_ok=True); os.makedirs(raw, exist_ok=True)
    have = set()
    if os.path.exists(store):
        have = {(r["asof"], r["symbol"]) for r in csv.DictReader(open(store, newline=""))}
    added, msgs = 0, []
    for p in sorted(glob.glob(os.path.join(inbox, "*.csv"))):
        m = DATE.search(os.path.basename(p))
        asof = m.group(1) if m else (today or dt.date.today().isoformat())
        try:
            sc = parse_export(p)
        except ValueError as e:
            msgs.append("SKIPPED " + str(e)); continue
        new = [(asof, s, x) for s, x in sorted(sc.items()) if (asof, s) not in have]
        first = not os.path.exists(store)
        with open(store, "a", newline="") as fh:
            w = csv.writer(fh)
            if first:
                w.writerow(["asof", "symbol", "score", "band"])
            for a_, s, x in new:
                w.writerow([a_, s, x, band(x)]); have.add((a_, s))
        added += len(new)
        msgs.append("%s: %d scores dated %s (%d new)" % (os.path.basename(p), len(sc), asof, len(new)))
        shutil.move(p, os.path.join(raw, os.path.basename(p) if m else "ess_%s_%s" % (asof, os.path.basename(p))))
    return added, msgs


def load_scores(out_dir):
    p = os.path.join(out_dir, "ess", "scores.csv")
    snaps = {}
    if os.path.exists(p):
        for r in csv.DictReader(open(p, newline="")):
            snaps.setdefault(r["asof"], {})[r["symbol"]] = float(r["score"])
    return snaps


def excess(b, idx, cal, e, h, slip, mo):
    if e >= len(cal):
        return None
    d0 = cal[e]
    i = bisect.bisect_left(b["d"], d0)
    if i >= len(b["d"]) or b["d"][i] != d0 or i + h > len(b["d"]):
        return None
    o, c = b["o"][i], b["c"][i + h - 1]
    io, ic = mo.px_open(idx, d0), mo.px_close(idx, b["d"][i + h - 1])
    if not o or not io or not ic:
        return None
    return (c * (1 - slip) / (o * (1 + slip)) - 1) - (ic / io - 1)


def spearman(xs, ys):
    def ranks(v):
        o = sorted(range(len(v)), key=lambda i: v[i]); r = [0.0] * len(v); i = 0
        while i < len(o):
            j = i
            while j + 1 < len(o) and v[o[j + 1]] == v[o[i]]:
                j += 1
            for k in range(i, j + 1):
                r[o[k]] = (i + j) / 2.0
            i = j + 1
        return r
    rx, ry = ranks(xs), ranks(ys)
    n = len(xs)
    if n < 3:
        return None
    mx_, my_ = sum(rx) / n, sum(ry) / n
    sx = sum((a - mx_) ** 2 for a in rx) ** 0.5; sy = sum((b - my_) ** 2 for b in ry) ** 0.5
    return sum((a - mx_) * (b - my_) for a, b in zip(rx, ry)) / (sx * sy) if sx and sy else None


def evaluate(snaps, data, idx, slip, leaders_at=None):
    """One snapshot per month. Returns per-month rows: IC, band means, top-minus-bottom, res_spx pick split."""
    import momentum as mo
    cal = idx["d"]
    firsts = {}
    for d in sorted(snaps):
        firsts.setdefault(d[:7], d)
    out = []
    for month, d in sorted(firsts.items()):
        e = bisect.bisect_right(cal, d)
        row = {"asof": d, "names": 0}
        lead = leaders_at(d) if leaders_at else set()
        for h in HORIZONS:
            pairs = [(x, excess(data[s], idx, cal, e, h, slip, mo), s) for s, x in snaps[d].items() if s in data]
            pairs = [p for p in pairs if p[1] is not None]
            if len(pairs) < MIN_NAMES:
                continue
            row["names"] = len(pairs)
            row["ic%d" % h] = spearman([p[0] for p in pairs], [p[1] for p in pairs])
            by = {}
            for x, r, s in pairs:
                by.setdefault(band(x), []).append(r)
            row["bands%d" % h] = {k: (len(v), S.mean(v)) for k, v in by.items()}
            top = [r for x, r, s in pairs if x >= 7.05]; bot = [r for x, r, s in pairs if x <= 3.05]
            row["tmb%d" % h] = S.mean(top) - S.mean(bot) if top and bot else None
            lp = [(x, r) for x, r, s in pairs if s in lead]
            low = [r for x, r in lp if x <= 3.05]; rest = [r for x, r in lp if x > 3.05]
            row["lead_low%d" % h] = (S.mean(low) - S.mean(rest)) if low and rest else None
            row["lead_n%d" % h] = (len(low), len(rest))
        out.append(row)
    return out


def report(rows, msgs, n_snap):
    import metrics_extra as mx
    L = ["EQUITY SUMMARY SCORE forward test, Addendum ESS (shadow) | %d snapshots recorded, %d months usable" % (n_snap, len(rows))]
    L += ["ingest: " + m for m in msgs] if msgs else []
    L.append("month asof    names | IC21   IC63  | top-minus-bottom 21 / 63 | res_spx picks <=3.0 minus rest (21) [n low/rest]")
    for r in rows:
        f = lambda k: ("%+.3f" % r[k]) if r.get(k) is not None else "  -   "
        g = lambda k: ("%+.2f%%" % (100 * r[k])) if r.get(k) is not None else "  -  "
        L.append("%s %5d | %s %s | %s / %s | %s %s" % (r["asof"], r["names"], f("ic21"), f("ic63"), g("tmb21"), g("tmb63"),
                                                       g("lead_low21"), r.get("lead_n21", "")))
    L.append("")
    for h in HORIZONS:
        ics = [r["ic%d" % h] for r in rows if r.get("ic%d" % h) is not None]
        tmb = [r["tmb%d" % h] for r in rows if r.get("tmb%d" % h) is not None]
        if len(ics) >= 3:
            ci = mx.boot_mean(ics, 2000, 1)
            L.append("%d sessions: mean IC %+.3f [%+.3f, %+.3f] over %d months; top-minus-bottom %s" % (
                h, ci["mean"], ci["lo"], ci["hi"], len(ics), ("%+.2f%%" % (100 * S.mean(tmb))) if tmb else "-"))
        else:
            L.append("%d sessions: %d months with full returns so far (need 3 to show, %d to judge)" % (h, len(ics), NEED_MONTHS))
        agg = {}
        for r in rows:
            for k, (n, m) in (r.get("bands%d" % h) or {}).items():
                agg.setdefault(k, []).append((n, m))
        if agg:
            L.append("   by band (avg of monthly means): " + "  ".join(
                "%s %+.2f%% (n %d)" % (k, 100 * S.mean(m for _, m in agg[k]), sum(n for n, _ in agg[k])) for k, _, _ in BANDS if k in agg))
    done = sum(1 for r in rows if r.get("ic63") is not None)
    L.append("")
    L.append("VERDICT: %s" % ("judge now by Addendum ESS" if done >= NEED_MONTHS else
                              "too early: %d of %d months have 63-session returns. No conclusions yet." % (done, NEED_MONTHS)))
    return L


def cmd_update(a):
    added, msgs = ingest(a.out_dir)
    snaps = load_scores(a.out_dir)
    od = os.path.join(a.out_dir, "ess"); os.makedirs(od, exist_ok=True)
    rows = []
    if snaps:
        import momentum as mo, dips
        data, idx = dips.load(a.out_dir)
        cal = idx["d"]
        ends = [cal[i] for i in range(len(cal) - 1) if cal[i][:7] != cal[i + 1][:7]]
        cache = {}
        def leaders_at(d):
            j = bisect.bisect_right(ends, d) - 1
            if j < 0:
                return set()
            t = ends[j]
            if t not in cache:
                u = dips.universe(data, t); rs = mo.residual_scores(data, idx, t, u)
                cache[t] = set(sorted(rs, key=lambda s: -rs[s])[:LEADERS])
            return cache[t]
        rows = evaluate(snaps, data, idx, a.slippage_pct / 100, leaders_at)
    L = report(rows, msgs, len(snaps))
    open(os.path.join(od, "report.txt"), "w").write("\n".join(L) + "\n")
    print("\n".join(L))


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("cmd", choices=["update"])
    ap.add_argument("--out-dir", default="trader")
    ap.add_argument("--slippage-pct", type=float, default=0.05)
    cmd_update(ap.parse_args(argv))


if __name__ == "__main__":
    main()
