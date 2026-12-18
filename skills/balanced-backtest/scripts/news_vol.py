#!/usr/bin/env python3
"""Iran-conflict news share vs energy volatility, RESEARCH ONLY, pre-registered in PREREGISTERED.md (Addendum 35C).
Python 3.8+, standard library only.

  py news_vol.py fetch --out trader/research/news35        # GDELT DOC 2.0 daily counts -> news.csv (needs internet)
  py news_vol.py fetch-prices --cache trader/cache          # XLE XOP ^OVX ^GSPC bars
  py news_vol.py run --cache trader/cache --out trader/research/news35   # writes report.txt

GDELT: mode=timelinevolraw returns, per time step, the matching article count ("value") and the total ("norm");
share = count / total. Windows are 3 months so the API returns fine steps; we sum them to calendar days (UTC).
Nothing here changes the paper tracker or the live account. Not financial advice.
"""
import argparse, bisect, csv, datetime as dt, json, math, os, random, sys, time, urllib.parse, urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "..", "balanced-scanner", "scripts"))

API = "https://api.gdeltproject.org/api/v2/doc/doc"
QUERY = 'Iran (war OR strike OR attack OR missile OR Israel OR "Strait of Hormuz") sourcelang:english'   # GDELT allows () only around ORs
START, END, HALF = "2017-01-01", "2026-11-20", "2022-01-01"
PAUSE, TRIES, NBOOT, SEED = 8, 3, 2000, 35
PRICES = ["XLE", "XOP", "%5EOVX", "%5EGSPC"]


def D(s):
    return dt.date.fromisoformat(s)


# ---------------------------------------------------------------- fetch
def parse_timeline(txt):
    """GDELT JSON -> {date: [count, total]}; adds up sub-daily steps."""
    j = json.loads(txt)
    out = {}
    for s in j.get("timeline", []):
        for p in s.get("data", []):
            d = str(p["date"])[:8]
            d = "%s-%s-%s" % (d[:4], d[4:6], d[6:8])
            o = out.setdefault(d, [0.0, 0.0])
            o[0] += float(p.get("value") or 0)
            o[1] += float(p.get("norm") or 0)
    return out


def get(url, log):
    for k in range(TRIES):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "balanced-trader-research"})
            txt = urllib.request.urlopen(req, timeout=40).read().decode("utf-8", "replace")
            try:
                return parse_timeline(txt)
            except Exception:
                log.append("non-JSON reply: " + txt[:300].replace("\n", " "))
                print(log[-1])
        except Exception as ex:
            log.append("try %d failed: %s" % (k + 1, ex))
            print(log[-1])
        time.sleep(20 * (k + 1))                           # GDELT answers 429 when called faster than ~1 per 5 s
    return None


def windows(a, b, months=3):
    d = D(a)
    end = D(b)
    while d <= end:
        m = d.month - 1 + months
        n = dt.date(d.year + m // 12, m % 12 + 1, 1)
        yield d, min(n - dt.timedelta(days=1), end)
        d = n


def cmd_fetch(a):
    os.makedirs(a.out, exist_ok=True)
    rows, log, bad = {}, [], 0
    t_end = time.time() + 40 * 60                          # hard 25-minute budget so the research job can't stall on GDELT
    np_ = os.path.join(a.out, "news.csv")                  # keep days already saved by an earlier (rate-limited) run
    if os.path.exists(np_):
        for r in csv.DictReader(open(np_)):
            rows[r["date"]] = [float(r["count"]), float(r["total"])]
    for s, e in sorted(windows(START, END), reverse=True):   # newest first: the recent conflict period matters most
        if any(d >= s.isoformat() and d <= e.isoformat() for d in rows):
            continue
        if time.time() > t_end:
            bad += 1; log.append("time budget used up before %s" % s); continue
        q = {"query": QUERY, "mode": "timelinevolraw", "format": "json",
             "startdatetime": s.strftime("%Y%m%d") + "000000", "enddatetime": e.strftime("%Y%m%d") + "235959"}
        r = get(API + "?" + urllib.parse.urlencode(q), log)
        if r is None:
            bad += 1
            log.append("window %s..%s failed" % (s, e))
        else:
            rows.update(r)
        time.sleep(PAUSE)
    ok = [d for d in sorted(rows) if rows[d][1] > 0]
    if ok:
        with open(os.path.join(a.out, "news.csv"), "w", newline="") as f:
            w = csv.writer(f)
            w.writerow(["date", "count", "total", "share"])
            for d in ok:
                c, t = rows[d]
                w.writerow([d, "%g" % c, "%g" % t, "%.8g" % (c / t)])
    if not ok or bad:
        with open(os.path.join(a.out, "report.txt"), "w") as f:
            f.write("GDELT fetch %s: %d days saved, %d windows failed.\n%s\n" % ("FAILED" if not ok else "PARTIAL", len(ok), bad, "\n".join(log[-30:])))
    print("days saved", len(ok), "failed windows", bad)


def cmd_prices(a):
    import scan
    for s in PRICES:
        try:
            b = scan.fetch_bars(s, a.cache, refresh=True, rng="10y")
            print(s, len(b["d"]), b["d"][-1])
        except Exception as ex:
            print("fetch", s, "failed:", ex)


# ---------------------------------------------------------------- stats
def ranks(v):
    o = sorted(range(len(v)), key=lambda i: v[i])
    r = [0.0] * len(v)
    i = 0
    while i < len(o):
        j = i
        while j + 1 < len(o) and v[o[j + 1]] == v[o[i]]:
            j += 1
        for k in range(i, j + 1):
            r[o[k]] = (i + j) / 2 + 1
        i = j + 1
    return r


def pearson(x, y):
    n = len(x)
    if n < 3:
        return float("nan")
    mx, my = sum(x) / n, sum(y) / n
    sx = sum((a - mx) ** 2 for a in x)
    sy = sum((b - my) ** 2 for b in y)
    if sx == 0 or sy == 0:
        return float("nan")
    return sum((a - mx) * (b - my) for a, b in zip(x, y)) / math.sqrt(sx * sy)


def spearman(x, y):
    return pearson(ranks(x), ranks(y))


def std(v):
    n = len(v)
    if n < 2:
        return float("nan")
    m = sum(v) / n
    return math.sqrt(sum((a - m) ** 2 for a in v) / (n - 1))


def median(v):
    s = sorted(v)
    n = len(s)
    return s[n // 2] if n % 2 else (s[n // 2 - 1] + s[n // 2]) / 2


def spike_flags(shares, top=0.05, mult=3.0, win=60, minpast=30):
    """shares: list ordered by day. Spike = in the top 5% of all days, OR >= 3x the median of the previous `win` days (past only)."""
    n = len(shares)
    cut = sorted(shares)[min(n - 1, int(math.ceil(n * (1 - top))))] if n else 0
    flags = []
    for i, s in enumerate(shares):
        past = shares[max(0, i - win):i]
        by_med = len(past) >= minpast and median(past) > 0 and s >= mult * median(past)
        flags.append(bool(s >= cut and s > min(shares)) or by_med)
    return flags


def boot_diff(items, nboot=NBOOT, seed=SEED):
    """items: (month, is_spike, value). Mean(spike) - mean(other); 95% CI resampling whole months."""
    by = {}
    for m, sp, v in items:
        o = by.setdefault(m, [0, 0.0, 0, 0.0])
        if sp:
            o[0] += 1
            o[1] += v
        else:
            o[2] += 1
            o[3] += v

    def diff(ms):
        a = sum(x[0] for x in ms); b = sum(x[1] for x in ms); c = sum(x[2] for x in ms); d = sum(x[3] for x in ms)
        return (b / a - d / c) if a and c else None
    ms = list(by.values())
    if not ms:
        return None, None, None, 0
    pt = diff(ms)
    rnd = random.Random(seed)
    ds = []
    for _ in range(nboot):
        x = diff([ms[rnd.randrange(len(ms))] for _ in ms])
        if x is not None:
            ds.append(x)
    ds.sort()
    if not ds or pt is None:
        return pt, None, None, sum(x[0] for x in ms)
    return pt, ds[int(0.025 * len(ds))], ds[min(len(ds) - 1, int(0.975 * len(ds)))], sum(x[0] for x in ms)


def boot_spearman(x, y, months, nboot=NBOOT, seed=SEED):
    g = {}
    for i, m in enumerate(months):
        g.setdefault(m, []).append(i)
    ks = list(g)
    rnd = random.Random(seed)
    rs = []
    for _ in range(nboot):
        idx = [i for _k in ks for i in g[ks[rnd.randrange(len(ks))]]]
        r = spearman([x[i] for i in idx], [y[i] for i in idx])
        if r == r:
            rs.append(r)
    rs.sort()
    return (rs[int(0.025 * len(rs))], rs[min(len(rs) - 1, int(0.975 * len(rs)))]) if rs else (None, None)


def verdict(rho, rho_lo, vol, ret, ret_h1, ret_h2):
    """vol, ret: (diff, lo, hi). Returns the Addendum 35C wording."""
    if vol[1] is not None and vol[1] > 0:
        if ret[1] is not None and (ret[1] > 0 or ret[2] < 0) and ret_h1 is not None and ret_h2 is not None \
                and ret_h1 * ret[0] > 0 and ret_h2 * ret[0] > 0:
            return "TRADEABLE LEAD"
        return "LEAD (volatility only, not tradeable)"
    if rho is not None and rho == rho and rho_lo is not None and rho_lo > 0:
        return "news coincides with energy volatility"
    return "no link"


def analyze(news, bars, spx, half=HALF, nboot=NBOOT):
    """news: {date: share}; bars/spx: {d, c} lists. Returns a dict of results for one fund."""
    dd, cc = bars["d"], bars["c"]
    sp = dict(zip(spx["d"], spx["c"]))
    r, ex, days = [], [], []
    for i in range(1, len(dd)):
        if dd[i - 1] in sp and dd[i] in sp and cc[i - 1] > 0 and sp[dd[i - 1]] > 0:
            a = cc[i] / cc[i - 1] - 1
            b = sp[dd[i]] / sp[dd[i - 1]] - 1
            r.append(a); ex.append(a - b); days.append(dd[i])
    pos = {d: i for i, d in enumerate(days)}
    res = {"n_sessions": len(days)}
    # T1 weekly
    wk = {}
    for d, s in news.items():
        c = D(d).isocalendar()
        wk.setdefault((c[0], c[1]), [[], []])[0].append(s)
    for d, x in zip(days, r):
        c = D(d).isocalendar()
        if (c[0], c[1]) in wk:
            wk[(c[0], c[1])][1].append(x)
    ws = sorted(k for k, v in wk.items() if len(v[0]) >= 3 and len(v[1]) >= 3)
    xs = [sum(wk[k][0]) / len(wk[k][0]) for k in ws]
    ys = [std(wk[k][1]) * math.sqrt(252) for k in ws]
    mon = [dt.date.fromisocalendar(k[0], k[1], 1).strftime("%Y-%m") for k in ws]
    res["weeks"] = len(ws)
    res["rho"] = spearman(xs, ys) if ws else float("nan")
    res["rho_ci"] = boot_spearman(xs, ys, mon, nboot) if len(ws) > 10 else (None, None)
    # T2 spikes: news days that are sessions
    nd = sorted(d for d in news if d in pos)
    fl = spike_flags([news[d] for d in nd])
    vol, rt = [], []
    for d, f in zip(nd, fl):
        i = pos[d]
        if i + 5 < len(days):
            vol.append((d[:7], f, std(r[i + 1:i + 6]) * math.sqrt(252)))
            rt.append((d[:7], f, sum(ex[i + 1:i + 6])))
    res["n_spike"] = sum(1 for _m, f, _v in vol if f)
    res["n_other"] = len(vol) - res["n_spike"]
    res["vol"] = boot_diff(vol, nboot)[:3]
    res["ret"] = boot_diff(rt, nboot)[:3]
    res["ret_h"] = []
    for part in ([x for x in rt if x[0] + "-01" < half], [x for x in rt if x[0] + "-01" >= half]):
        res["ret_h"].append(boot_diff(part, nboot)[:3] if part else (None, None, None))
    res["verdict"] = verdict(res["rho"], res["rho_ci"][0], res["vol"], res["ret"], res["ret_h"][0][0], res["ret_h"][1][0])
    res["_days"], res["_r"], res["_flags"] = days, r, dict(zip(nd, fl))
    return res


# ---------------------------------------------------------------- run
def f(x, p=4):
    return "n/a" if x is None or x != x else ("%." + str(p) + "f") % x


def ci(t):
    return "%s [%s, %s]" % (f(t[0]), f(t[1]), f(t[2]))


def cmd_run(a):
    import scan
    news = {}
    with open(os.path.join(a.out, "news.csv")) as fh:
        for row in csv.DictReader(fh):
            news[row["date"]] = float(row["share"])
    L = ["Addendum 35C: Iran-conflict news share vs energy volatility (GDELT, English, %s -> %s)" % (min(news), max(news)),
         "News days: %d. Caveats: GDELT coverage changes, keyword matches include unrelated articles, same-day news cannot be traded at that day's open." % len(news), ""]
    b = {s: scan.fetch_bars(s, a.cache, cache_hours=1e6) for s in PRICES if os.path.exists(os.path.join(a.cache, s + ".json"))}
    spx = b["%5EGSPC"]
    for fund in ("XLE", "XOP"):
        R = analyze(news, b[fund], spx)
        L += ["== %s (%d sessions, %d weeks with news)" % (fund, R["n_sessions"], R["weeks"]),
              "T1 Spearman(weekly news share, weekly realized vol): %s, 95%% CI (month bootstrap) [%s, %s]" % (f(R["rho"]), f(R["rho_ci"][0]), f(R["rho_ci"][1])),
              "T2 spike days %d, other days %d (spike = top 5%% share OR >= 3x trailing 60-day median)" % (R["n_spike"], R["n_other"]),
              "   next-5-session realized vol, spike minus other (annualized): %s" % ci(R["vol"]),
              "   next-5-session %s minus S&P return, spike minus other: %s" % (fund, ci(R["ret"])),
              "   by half (split %s): before %s | from %s" % (HALF, ci(R["ret_h"][0]), ci(R["ret_h"][1])),
              "VERDICT %s: %s" % (fund, R["verdict"]), ""]
        if fund == "XLE":
            days, r, fl = R["_days"], R["_r"], R["_flags"]
            pos = {d: i for i, d in enumerate(days)}
            top = sorted((d for d in news if d in pos), key=lambda d: -news[d])[:15]
            L.append("15 biggest news-share days (XLE same-day return, next-5-session return; spike flag)")
            for d in top:
                i = pos[d]
                nx = 1.0
                for x in r[i + 1:i + 6]:
                    nx *= 1 + x
                L.append("  %s share %.5f  same-day %s  next5 %s  %s" % (d, news[d], f(r[i]), f(nx - 1) if i + 5 < len(r) else "n/a", "spike" if fl.get(d) else ""))
            L.append("")
    if "%5EOVX" in b:
        o = dict(zip(b["%5EOVX"]["d"], b["%5EOVX"]["c"]))
        R = analyze(news, b["XLE"], spx, nboot=10)
        sp = [o[d] for d, fl in R["_flags"].items() if fl and d in o]
        ot = [o[d] for d, fl in R["_flags"].items() if not fl and d in o]
        L.append("OVX level on spike days: %s (n=%d) vs other days: %s (n=%d)" % (f(sum(sp) / len(sp) if sp else None, 2), len(sp), f(sum(ot) / len(ot) if ot else None, 2), len(ot)))
    open(os.path.join(a.out, "report.txt"), "w").write("\n".join(L) + "\n")
    print("\n".join(L))


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("fetch"); p.add_argument("--out", required=True)
    p = sub.add_parser("fetch-prices"); p.add_argument("--cache", required=True)
    p = sub.add_parser("run"); p.add_argument("--cache", required=True); p.add_argument("--out", required=True)
    a = ap.parse_args()
    {"fetch": cmd_fetch, "fetch-prices": cmd_prices, "run": cmd_run}[a.cmd](a)


if __name__ == "__main__":
    main()
