#!/usr/bin/env python3
"""Recessions, crashes and what calls the upturn (RESEARCH ONLY, PREREGISTERED.md Addendum 41). Python 3.8+, stdlib.

  py recovery.py [--out-dir trader] [--refresh]
  -> trader\\recovery\\report.txt, bears.csv, signals.csv, recessions.csv, drawdowns.csv

Data (downloaded once to trader\\recovery\\data, re-used unless --refresh):
  S&P 500 daily closes from Yahoo (^GSPC, 1927 on, price only) and FRED series (USREC, UNRATE, ICSA, INDPRO, PERMIT,
  UMCSENT, BAA, GS10, TB3MS, FEDFUNDS). FRED values are today's revised numbers, not what was known at the time.

Part A: bear markets (20% down from the high since the last bear's trough; trough confirmed by a 20% rally), declines from
record highs bucketed by depth, NBER recessions and when each indicator turned relative to the NBER trough.
Part B: 15 entry signals for cash waiting in a bear market, scored by the price paid over the exact bottom (premium), the
worst further loss in the next 12 months (pain), sessions from the bottom (lag) and the 12-month return (fwd12).
Nothing here changes paper, auto, orders or the live account.
"""
import argparse, bisect, csv, datetime as dt, json, os, statistics as S, sys, time, urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
FRED = ["USREC", "UNRATE", "ICSA", "INDPRO", "PERMIT", "UMCSENT", "BAA", "GS10", "TB3MS", "FEDFUNDS"]
YAHOO = "https://query1.finance.yahoo.com/v8/finance/chart/%5EGSPC?period1=-1325635200&period2={end}&interval=1d"
FRED_URL = "https://fred.stlouisfed.org/graph/fredgraph.csv?id={sid}"
SPLIT = "1980-01-01"

# name: (series, kind, threshold, first usable date). kind says what "worst" is and how "improved" is measured.
MACRO = {
    "m_unrate": ("UNRATE", "max_minus", 0.3, "1948-01-01"),
    "m_claims": ("ICSA4", "max_pct", 0.10, "1967-01-01"),
    "m_indpro": ("INDPRO", "min_pct", 0.01, "1919-01-01"),
    "m_permit": ("PERMIT", "min_pct", 0.10, "1960-01-01"),
    "m_sent": ("UMCSENT", "min_plus", 10.0, "1978-01-01"),
    "m_spread": ("SPREAD", "max_minus", 0.5, "1953-04-01"),
    "m_curve": ("CURVE", "min_plus", 1.0, "1934-01-01"),
    "m_fed": ("FEDFUNDS", "max_minus", 1.0, "1955-01-01"),
}
PRICE = ["b_down20", "b_down30", "b_dca12", "p_up20", "p_200d", "p_cross", "p_10m"]
SIGNALS = PRICE + list(MACRO) + ["c_trend_credit"]
BASELINES = ["b_down20", "b_dca12"]


# ---------------------------------------------------------------- data
def http_get(url, tries=4):
    # Yahoo wants a browser-like agent; FRED stalls those (and unknown ones) but answers Python's default agent
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"} if "yahoo" in url else {})
    for k in range(tries):
        try:
            with urllib.request.urlopen(req, timeout=60) as r:
                return r.read().decode("utf-8")
        except Exception:
            if k == tries - 1: raise
            time.sleep(3 * (k + 1))


def fetch(data_dir, refresh=False):
    os.makedirs(data_dir, exist_ok=True)
    p = os.path.join(data_dir, "GSPC.csv")
    if refresh or not os.path.exists(p):
        js = json.loads(http_get(YAHOO.format(end=int(dt.datetime.now().timestamp()) + 86400)))
        res = js["chart"]["result"][0]
        rows = {}
        for t, c in zip(res["timestamp"], res["indicators"]["quote"][0]["close"]):
            if c is not None:      # US date of the session (timestamps are the open, 9:30 New York, or 14:30 UTC in old data)
                rows[(dt.datetime.fromtimestamp(t, dt.timezone.utc) - dt.timedelta(hours=5)).strftime("%Y-%m-%d")] = c
        with open(p, "w", newline="") as f:
            w = csv.writer(f); w.writerow(["date", "close"])
            for d in sorted(rows): w.writerow([d, "%.4f" % rows[d]])
    for sid in FRED:
        q = os.path.join(data_dir, sid + ".csv")
        if refresh or not os.path.exists(q):
            txt = http_get(FRED_URL.format(sid=sid))
            with open(q, "w", newline="") as f: f.write(txt)


def read_spx(data_dir):
    d, c = [], []
    with open(os.path.join(data_dir, "GSPC.csv")) as f:
        for r in csv.DictReader(f):
            d.append(r["date"]); c.append(float(r["close"]))
    return d, c


def read_fred(data_dir, sid):
    out = []
    with open(os.path.join(data_dir, sid + ".csv")) as f:
        rd = csv.reader(f); next(rd)
        for r in rd:
            if len(r) >= 2 and r[1] not in ("", "."):
                out.append((r[0], float(r[1])))
    return out


def add_months(day, n):
    y, m = int(day[:4]), int(day[5:7]) - 1 + n
    return "%04d-%02d-01" % (y + m // 12, m % 12 + 1)


def add_days(day, n):
    return (dt.date.fromisoformat(day) + dt.timedelta(days=n)).isoformat()


def build_macro(raw):
    """raw: {sid: [(obs_date, value)]} -> {name: (avail_dates, values, obs_dates)} with the publication lags of Addendum 41."""
    out = {}
    def put(name, rows, lag):
        rows = sorted(rows)
        out[name] = ([lag(o) for o, _ in rows], [v for _, v in rows], [o for o, _ in rows])
    for sid in ("UNRATE", "INDPRO", "PERMIT", "UMCSENT"):
        if sid in raw: put(sid, raw[sid], lambda o: add_months(o, 2))
    for sid in ("BAA", "GS10", "TB3MS", "FEDFUNDS"):
        if sid in raw: put(sid, raw[sid], lambda o: add_months(o, 1))
    if "ICSA" in raw:     # FRED dates the week by its last day (Saturday); released the following Thursday
        w = sorted(raw["ICSA"])
        put("ICSA4", [(w[i][0], sum(v for _, v in w[i - 3:i + 1]) / 4) for i in range(3, len(w))], lambda o: add_days(o, 6))
    for name, a, b in (("SPREAD", "BAA", "GS10"), ("CURVE", "GS10", "TB3MS")):
        if a in raw and b in raw:
            bv = dict(raw[b]); put(name, [(o, v - bv[o]) for o, v in raw[a] if o in bv], lambda o: add_months(o, 1))
    return out


def asof(series, day):
    avail, vals, _ = series
    i = bisect.bisect_right(avail, day) - 1
    return vals[i] if i >= 0 else None


# ---------------------------------------------------------------- part A
def find_bears(c, down=0.20, up=0.20):
    """Bear = close 20%+ below the highest close since the last bear's trough; trough = lowest close before a 20% rally.
    Returns dicts with indexes peak, state (first close at -20%), low, end (rally confirmation; None if still open)."""
    out, peak, inb, st, lo = [], 0, False, 0, 0
    for i, x in enumerate(c):
        if not inb:
            if x > c[peak]: peak = i
            if x <= (1 - down) * c[peak]: inb, st, lo = True, i, i
        else:
            if x < c[lo]: lo = i
            if x >= (1 + up) * c[lo]:
                out.append({"peak": peak, "state": st, "low": lo, "end": i}); inb, peak = False, i
    if inb: out.append({"peak": peak, "state": st, "low": lo, "end": None})
    return out


def back_to_peak(c, b):
    for j in range(b["low"], len(c)):
        if c[j] >= c[b["peak"]]: return j
    return None


def record_drawdowns(c, min_dd=0.10):
    """Declines from a record close to the lowest close before the record is regained (rec None = not regained yet)."""
    out, peak, lo = [], 0, 0
    for i in range(1, len(c) + 1):
        if i == len(c) or c[i] >= c[peak]:
            dd = c[lo] / c[peak] - 1
            if dd <= -min_dd: out.append({"peak": peak, "low": lo, "rec": i if i < len(c) else None, "dd": dd})
            peak = lo = i
        elif c[i] < c[lo]:
            lo = i
    return out


def month_ends(d, c):
    m = {}
    for i, day in enumerate(d): m[day[:7]] = i
    return m


def recessions(usrec):
    """FRED USREC is 1 from the month after the NBER peak through the trough month."""
    out, prev, start = [], 0, None
    for o, v in usrec:
        if v == 1 and prev == 0: start = o
        if v == 0 and prev == 1: out.append((add_months(start, -1), add_months(o, -1)))
        prev = v
    if prev == 1: out.append((add_months(start, -1), None))
    return out


def mdiff(a, b):
    return (int(a[:4]) - int(b[:4])) * 12 + int(a[5:7]) - int(b[5:7])


def turn_month(rows, lo, hi, want):
    """Month (obs date) of the max/min observation within [lo, hi] (YYYY-MM-01). rows: [(obs, value)]."""
    pick = [(v, o) for o, v in rows if lo <= o <= hi]
    if not pick: return None
    return sorted(pick, key=lambda t: ((-t[0] if want == "max" else t[0]), t[1]))[0][1]     # ties -> earliest month


# ---------------------------------------------------------------- part B
def sma(c, n):
    out, s = [None] * len(c), 0.0
    for i, x in enumerate(c):
        s += x
        if i >= n: s -= c[i - n]
        if i >= n - 1: out[i] = s / n
    return out


def improved(kind, worst, v, thr):
    if kind == "max_minus": return v <= worst - thr
    if kind == "max_pct": return v <= worst * (1 - thr)
    if kind == "min_pct": return v >= worst * (1 + thr)
    return v >= worst + thr      # min_plus


def is_worse(kind, v, worst):
    return v > worst if kind.startswith("max") else v < worst


def window_end(d, b):
    lim = add_days(d[b["low"]], 730)
    return min(bisect.bisect_right(d, lim) - 1, len(d) - 1)


def fire_signals(d, c, b, macro, ctx):
    """Fill index per signal for one bear (None = no data at the bear-state date), plus miss flags."""
    st, lo, we = b["state"], b["low"], window_end(d, b)
    s50, s200, me = ctx["sma50"], ctx["sma200"], ctx["month_end_idx"]
    nxt = lambda i: min(i + 1, len(c) - 1)
    fills, miss = {}, {}

    def first(cond, delay=True):
        for i in range(st, we + 1):
            if cond(i): return (nxt(i) if delay else i), False
        return we, True

    fills["b_down20"], miss["b_down20"] = nxt(st), False
    pk = c[b["peak"]]
    fills["b_down30"], miss["b_down30"] = first(lambda i: c[i] <= 0.7 * pk)
    fills["b_dca12"], miss["b_dca12"] = nxt(st), False       # price is the average over 252 sessions (see score)
    run_low = {}
    m = c[st]
    for i in range(st, we + 1):
        m = min(m, c[i]); run_low[i] = m
    fills["p_up20"], miss["p_up20"] = first(lambda i: c[i] >= 1.2 * run_low[i])
    fills["p_200d"], miss["p_200d"] = first(lambda i: s200[i] is not None and c[i] > s200[i])
    fills["p_cross"], miss["p_cross"] = first(lambda i: s200[i] is not None and s50[i] > s200[i])
    fills["p_10m"], miss["p_10m"] = first(lambda i: i in me and ctx["m10"].get(i) is not None and c[i] > ctx["m10"][i])
    states = {}
    for name, (sid, kind, thr, start) in MACRO.items():
        ser = macro.get(sid)
        v0 = asof(ser, d[st]) if ser else None
        if ser is None or v0 is None or d[st] < start:
            fills[name] = None; continue
        worst, ok = v0, {}
        for i in range(st, we + 1):
            v = asof(ser, d[i])
            if is_worse(kind, v, worst): worst = v
            ok[i] = improved(kind, worst, v, thr)
        states[name] = ok
        hit = next((i for i in range(st, we + 1) if ok[i]), None)
        fills[name], miss[name] = (hit, False) if hit is not None else (we, True)
    if "m_spread" in states and fills.get("m_spread") is not None:
        ok = states["m_spread"]
        fills["c_trend_credit"], miss["c_trend_credit"] = first(lambda i: ok[i] and s200[i] is not None and c[i] > s200[i])
    else:
        fills["c_trend_credit"] = None
    return fills, miss


def score(c, b, sig, f, is_miss):
    lo = b["low"]
    if sig == "b_dca12":
        seg = c[f:f + 252]
        px = len(seg) / sum(1.0 / x for x in seg)       # equal dollars each session -> harmonic mean price
    else:
        px = c[f]
    after = c[f + 1:f + 253]
    return {"premium": px / c[lo] - 1, "pain": (min(after) / px - 1) if after else None,
            "lag": f - lo, "fwd12": (c[f + 252] / px - 1) if f + 252 < len(c) else None, "miss": is_miss, "fill": f}


def med(xs):
    xs = [x for x in xs if x is not None]
    return S.median(xs) if xs else None


def judge(rows, bears, d):
    """rows: {(bear_no, sig): score}. Returns per-signal verdict dict (Addendum 41 rule)."""
    out = {}
    for sig in SIGNALS:
        cov = [k for k in range(len(bears)) if (k, sig) in rows]
        r = {"n": len(cov), "misses": sum(rows[(k, sig)]["miss"] for k in cov)}
        def stats(ks, s=sig): return med([rows[(k, s)]["premium"] for k in ks])
        r["premium"], r["pain"] = stats(cov), med([rows[(k, sig)]["pain"] for k in cov])
        r["lag"], r["fwd12"] = med([rows[(k, sig)]["lag"] for k in cov]), med([rows[(k, sig)]["fwd12"] for k in cov])
        r["base"] = {bs: stats(cov, bs) for bs in BASELINES}
        halves = {}
        for h, cond in (("pre1980", lambda k: d[bears[k]["state"]] < SPLIT), ("from1980", lambda k: d[bears[k]["state"]] >= SPLIT)):
            ks = [k for k in cov if cond(k)]
            if len(ks) < 3: halves[h] = None; continue
            halves[h] = all(stats(ks) < stats(ks, bs) for bs in BASELINES)
        r["halves"] = halves
        if sig in BASELINES or not cov:
            r["pass"] = None
        else:
            r["pass"] = (len(cov) >= 8 and all(r["premium"] < r["base"][bs] for bs in BASELINES) and r["pain"] is not None
                         and r["pain"] >= -0.10 and all(v is not False for v in halves.values()))
        out[sig] = r
    return out


# ---------------------------------------------------------------- run
def pct(x, nd=1):
    return "n/a" if x is None else ("%+." + str(nd) + "f%%") % (100 * x)


def run(d, c, raw, out):
    os.makedirs(out, exist_ok=True)
    macro = build_macro(raw)
    me = month_ends(d, c)
    me_idx = sorted(me.values())
    m10 = {}
    for k, i in enumerate(me_idx):
        if k >= 9: m10[i] = sum(c[j] for j in me_idx[k - 9:k + 1]) / 10
    ctx = {"sma50": sma(c, 50), "sma200": sma(c, 200), "month_end_idx": set(me_idx[:-1]), "m10": m10}     # the last month is still running
    L = []
    P = L.append
    P("Addendum 41: recessions, crashes and what calls the upturn (RESEARCH ONLY)")
    P("S&P 500 price index (no dividends) %s -> %s, %d sessions. FRED values are revised, not as first published." % (d[0], d[-1], len(d)))
    P("")
    # --- bears
    bears = find_bears(c)
    done = [b for b in bears if b["end"] is not None]
    with open(os.path.join(out, "bears.csv"), "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["peak", "bear_state", "trough", "rally_confirmed", "depth_pct", "peak_to_trough_days", "trough_to_old_peak_days", "peak_to_old_peak_days"])
        P("PART A1. Bear markets (20%+ down from the high since the last bear's trough; trough confirmed by a 20% rally)")
        P("%-11s %-11s %-11s %7s %8s %9s %9s" % ("peak", "bear-state", "trough", "depth", "fall,d", "recover,d", "total,d"))
        fall, rec, depth = [], [], []
        for b in bears:
            r = back_to_peak(c, b)
            dd = c[b["low"]] / c[b["peak"]] - 1
            fd = (dt.date.fromisoformat(d[b["low"]]) - dt.date.fromisoformat(d[b["peak"]])).days
            rd = (dt.date.fromisoformat(d[r]) - dt.date.fromisoformat(d[b["low"]])).days if r is not None else None
            w.writerow([d[b["peak"]], d[b["state"]], d[b["low"]], d[b["end"]] if b["end"] is not None else "", "%.1f" % (100 * dd), fd, rd if rd is not None else "", fd + rd if rd is not None else ""])
            P("%-11s %-11s %-11s %6.1f%% %8d %9s %9s%s" % (d[b["peak"]], d[b["state"]], d[b["low"]], 100 * dd, fd, rd if rd is not None else "not yet",
                                                         fd + rd if rd is not None else "-", "" if b["end"] is not None else "  (still open)"))
            if b["end"] is not None:
                fall.append(fd); depth.append(dd)
                if rd is not None: rec.append(rd)
    P("%d confirmed bears: median depth %s, mean %s; peak->trough median %d days (mean %d); trough->old peak median %d days (mean %d)."
      % (len(done), pct(S.median(depth)), pct(S.mean(depth)), S.median(fall), S.mean(fall), S.median(rec), S.mean(rec)))
    post = [(b, back_to_peak(c, b)) for b in done if d[b["peak"]] >= "1945-01-01"]
    pf = [(dt.date.fromisoformat(d[b["low"]]) - dt.date.fromisoformat(d[b["peak"]])).days for b, _ in post]
    pr = [(dt.date.fromisoformat(d[r]) - dt.date.fromisoformat(d[b["low"]])).days for b, r in post if r is not None]
    pdp = [c[b["low"]] / c[b["peak"]] - 1 for b, _ in post]
    P("Post-war only (peak 1945 on, %d bears): median depth %s; peak->trough median %d days; trough->old peak median %d days."
      % (len(post), pct(S.median(pdp)), S.median(pf), S.median(pr)))
    P("")
    # --- record drawdowns
    dds = record_drawdowns(c)
    with open(os.path.join(out, "drawdowns.csv"), "w", newline="") as f:
        w = csv.writer(f); w.writerow(["record_high", "low", "recovered", "depth_pct", "high_to_low_days", "low_to_record_days"])
        for x in dds:
            w.writerow([d[x["peak"]], d[x["low"]], d[x["rec"]] if x["rec"] is not None else "", "%.1f" % (100 * x["dd"]),
                        (dt.date.fromisoformat(d[x["low"]]) - dt.date.fromisoformat(d[x["peak"]])).days,
                        (dt.date.fromisoformat(d[x["rec"]]) - dt.date.fromisoformat(d[x["low"]])).days if x["rec"] is not None else ""])
    P("PART A2. Declines of 10%+ from a record close, until the record is regained (drawdowns.csv)")
    P("%-8s %4s %12s %16s %16s" % ("depth", "n", "median depth", "high->low, days", "low->record, days"))
    for lo_, hi_, lab in ((0.10, 0.20, "10-20%"), (0.20, 0.30, "20-30%"), (0.30, 0.50, "30-50%"), (0.50, 1.0, "50%+")):
        g = [x for x in dds if lo_ <= -x["dd"] < hi_]
        if not g: continue
        a = [(dt.date.fromisoformat(d[x["low"]]) - dt.date.fromisoformat(d[x["peak"]])).days for x in g]
        r = [(dt.date.fromisoformat(d[x["rec"]]) - dt.date.fromisoformat(d[x["low"]])).days for x in g if x["rec"] is not None]
        P("%-8s %4d %11s %16d %16s" % (lab, len(g), pct(S.median([x["dd"] for x in g])), S.median(a), "%.0f" % S.median(r) if r else "-"))
    P("")
    # --- recessions
    recs = [r for r in recessions(raw["USREC"]) if r[0] >= "1929-01-01"]
    mon = {}
    for k, i in me.items(): mon[k + "-01"] = c[i]
    spx_rows = sorted(mon.items())
    turns = [("S&P monthly low", spx_rows, "min"), ("claims 4wk peak", None, "max"), ("unemployment peak", raw.get("UNRATE"), "max"),
             ("ind. production low", raw.get("INDPRO"), "min"), ("permits low", raw.get("PERMIT"), "min"),
             ("sentiment low", [r for r in raw.get("UMCSENT", []) if r[0] >= "1978-01-01"], "min"),
             ("BAA-10y spread peak", list(zip(macro["SPREAD"][2], macro["SPREAD"][1])), "max"),
             ("10y-3m curve low", list(zip(macro["CURVE"][2], macro["CURVE"][1])), "min"),
             ("fed funds peak", raw.get("FEDFUNDS"), "max")]
    if "ICSA4" in macro:
        cm = {}
        for o, v in zip(macro["ICSA4"][2], macro["ICSA4"][1]): cm.setdefault(o[:7] + "-01", []).append(v)
        turns[1] = ("claims 4wk peak", sorted((k, S.mean(v)) for k, v in cm.items()), "max")
    P("PART A3. NBER recessions since 1929 (months). lead = months the indicator turned BEFORE the NBER trough (negative = after)")
    head = ["peak", "trough", "months", "S&P high, months before NBER peak", "S&P fall"] + [t[0] for t in turns]
    leads = {t[0]: [] for t in turns}
    spx_lead_peak, lens = [], []
    with open(os.path.join(out, "recessions.csv"), "w", newline="") as f:
        w = csv.writer(f); w.writerow(head)
        for pk, tr in recs:
            if tr is None:
                w.writerow([pk, "", "", "", ""] + [""] * len(turns)); continue
            n = mdiff(tr, pk); lens.append(n)
            lowm = turn_month(spx_rows, add_months(tr, -18), add_months(tr, 18), "min")
            sp = turn_month(spx_rows, add_months(pk, -18), lowm, "max") if lowm else None     # the high before that low
            row = [pk[:7], tr[:7], n, mdiff(pk, sp) if sp else ""]
            row.append("%.1f" % (100 * (mon[lowm] / mon[sp] - 1)) if sp and lowm else "")
            if sp: spx_lead_peak.append(mdiff(pk, sp))
            for name, rows, want in turns:
                t = turn_month(rows or [], add_months(tr, -18), add_months(tr, 18), want) if rows else None
                if t and rows and rows[0][0] <= add_months(tr, -18):
                    row.append(mdiff(tr, t)); leads[name].append(mdiff(tr, t))
                else:
                    row.append("")
            w.writerow(row)
    P("%d recessions: median length %d months, mean %.1f; the S&P's high before its recession low came a median %d months before the NBER peak."
      % (len(lens), S.median(lens), S.mean(lens), S.median(spx_lead_peak)))
    P("%-22s %3s %12s %10s %18s" % ("indicator turn", "n", "median lead", "mean lead", "turned before trough"))
    for name, _, _ in turns:
        v = leads[name]
        if v: P("%-22s %3d %12.1f %10.1f %13d of %d" % (name, len(v), S.median(v), S.mean(v), sum(1 for x in v if x > 0), len(v)))
    P("")
    # --- part B
    rows, srows = {}, []
    for k, b in enumerate(done):
        fills, miss = fire_signals(d, c, b, macro, ctx)
        for sig in SIGNALS:
            f = fills.get(sig)
            if f is None: continue
            s = score(c, b, sig, f, miss[sig]); rows[(k, sig)] = s
            srows.append([d[b["state"]], d[b["low"]], sig, d[f], "%.1f" % (100 * s["premium"]), "" if s["pain"] is None else "%.1f" % (100 * s["pain"]),
                          s["lag"], "" if s["fwd12"] is None else "%.1f" % (100 * s["fwd12"]), int(s["miss"])])
    with open(os.path.join(out, "signals.csv"), "w", newline="") as f:
        w = csv.writer(f); w.writerow(["bear_state", "trough", "signal", "fill", "premium_pct", "pain_pct", "lag_sessions", "fwd12_pct", "miss"])
        w.writerows(srows)
    J = judge(rows, done, d)
    P("PART B. Calling the swing: one entry per bear for cash waiting (signals.csv). premium = price paid over the exact bottom")
    P("Rule: >= 8 bears, median premium below BOTH b_down20 and b_dca12 on the same bears, median pain >= -10%%, win in both halves (split %s)." % SPLIT)
    P("%-15s %3s %4s %9s %9s %9s %8s %9s %9s %-11s %s" % ("signal", "n", "miss", "premium", "vs down20", "vs dca12", "pain", "lag,sess", "fwd12", "halves", "verdict"))
    order = sorted(SIGNALS, key=lambda s: (J[s]["premium"] is None, J[s]["premium"] or 0))
    for s in order:
        r = J[s]
        if not r["n"]: P("%-15s   0  (no bear has data)" % s); continue
        hv = "/".join("-" if v is None else ("win" if v else "lose") for v in r["halves"].values())
        verdict = "baseline" if r["pass"] is None else ("PASS" if r["pass"] else "fail")
        P("%-15s %3d %4d %9s %9s %9s %8s %9s %9s %-11s %s" % (s, r["n"], r["misses"], pct(r["premium"]), pct(r["base"]["b_down20"]), pct(r["base"]["b_dca12"]),
                                                     pct(r["pain"]), "%.0f" % r["lag"], pct(r["fwd12"]), hv, verdict))
    P("")
    # --- now
    P("NOW (%s): S&P %.0f, %s from its record close (%s)." % (d[-1], c[-1], pct(c[-1] / max(c) - 1), d[c.index(max(c))]))
    open_b = [b for b in bears if b["end"] is None]
    P("Open bear market: " + ("yes, bear-state %s, low so far %s" % (d[open_b[0]["state"]], d[open_b[0]["low"]]) if open_b else "no"))
    for sid in ("USREC", "UNRATE", "ICSA4", "SPREAD", "CURVE", "FEDFUNDS", "UMCSENT"):
        if sid in macro: P("  %-9s latest %s = %.2f" % (sid, macro[sid][2][-1], macro[sid][1][-1]))
        elif sid in raw: P("  %-9s latest %s = %.2f" % (sid, raw[sid][-1][0], raw[sid][-1][1]))
    txt = "\n".join(L) + "\n"
    with open(os.path.join(out, "report.txt"), "w") as f: f.write(txt)
    return txt, J


def main(argv=None):
    ap = argparse.ArgumentParser(); ap.add_argument("--out-dir", default="trader"); ap.add_argument("--refresh", action="store_true")
    a = ap.parse_args(argv)
    out = os.path.join(a.out_dir, "recovery"); data = os.path.join(out, "data")
    fetch(data, a.refresh)
    d, c = read_spx(data)
    raw = {sid: read_fred(data, sid) for sid in FRED if os.path.exists(os.path.join(data, sid + ".csv"))}
    txt, _ = run(d, c, raw, out)
    print(txt)


if __name__ == "__main__":
    main()
