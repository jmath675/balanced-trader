#!/usr/bin/env python3
"""Market-environment indicators (EXPLORATORY, PREREGISTERED.md Addendum 37). Python 3.8+, standard library only.
Research only: never touches paper.py, auto.py, orders.py or the live account.

  py envregime.py fetch --dir trader_long                      # Yahoo bars (S&P, VIX, VIX3M, dollar index, 9 sector SPDRs) + FRED CSVs
  py envregime.py longrun --dir trader_long --out trader/research/env37_long             # test A: S&P + sector funds, 1999-2026
  py envregime.py corerun --out-dir trader10 --long-dir trader_long --core trader10/grid2/equity.csv \\
      --start 2017-11-30 --end 2026-11-20 --half 2022-11-30                                # test B: next to the stock core
  py envregime.py judge trader10/env37/summary.csv trader/env37/summary.csv --long trader/research/env37_long/summary.csv --out <dir>

Every regime flag is computed at each session close from data available at that close (publication lags in PIT below), then read at the
weekly signal close (regime_sleeves.week_signal); the book changes one session later (regime_sleeves.combine).
"""
import argparse, bisect, csv, datetime as dt, json, os, random, statistics, sys
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import momentum as mo
import regime_sleeves as rs

FUNDS = ["XLK", "XLF", "XLE", "XLV", "XLI", "XLY", "XLP", "XLU", "XLB"]
FUND_SECTOR = {"XLK": "Technology", "XLF": "Financials", "XLE": "Energy", "XLV": "Health Care", "XLI": "Industrials",
               "XLY": "Consumer Discretionary", "XLP": "Consumer Staples", "XLU": "Utilities", "XLB": "Materials"}
YAHOO = ["%5EGSPC", "%5EVIX", "%5EVIX3M", "DX-Y.NYB", "%5ETNX", "%5EIRX", "CL=F", "HYG", "IEF"] + FUNDS
MACRO2 = ["CPI_BLS", "UNRATE_BLS", "CLAIMS_DOL", "EFFR"]                       # round-2 sources (FRED unreachable from the runner)
BROWSER = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36"
FALLBACK = {"T10Y3M": "^TNX - ^IRX", "DGS10": "^TNX", "DCOILWTICO": "CL=F"}   # Yahoo stand-ins if FRED cannot be reached (deviation note)
FRED = ["T10Y3M", "BAA10Y", "DGS10", "DCOILWTICO", "DFEDTAR", "DFEDTARU", "ICSA", "SAHMREALTIME", "CPIAUCNS"]
BASKETS = {"DEF": ["XLP", "XLV", "XLU"], "CYC": ["XLY", "XLF", "XLI", "XLK"], "CYC3": ["XLF", "XLY", "XLI"], "REAL": ["XLE", "XLB"],
           "RATE": ["XLF", "XLE"], "DEFE": ["XLP", "XLV", "XLE"], "DOLLAR": ["XLU", "XLP"]}
DYNAMIC = ["LOSER3", "RIDE", "LEAD2"]
TILT = {"curve_inv": "DEF", "curve_steep": "CYC", "sahm": "DEF", "sahm_recover": "CYC", "claims": "DEF",
        "credit_onset": "DEF", "credit_ease": "CYC3", "infl_high": "REAL", "rate_shock": "RATE", "fed_ease": "CYC", "fed_ease_up": "CYC",
        "fed_tight": "DEFE", "oil_shock": "REAL", "dollar_surge": "DOLLAR", "vix_clear": "LOSER3", "extended": "DEF",
        "bubble_ride": "RIDE", "lead_disp": "LEAD2"}
REGIMES = list(TILT)
TILT1 = TILT
CATEGORY = {"curve_inv": "recession", "curve_steep": "recession", "sahm": "recession", "sahm_recover": "recession", "claims": "recession",
            "credit_onset": "credit", "credit_ease": "credit", "infl_high": "inflation", "rate_shock": "inflation", "fed_ease": "inflation",
            "fed_ease_up": "inflation", "fed_tight": "inflation", "oil_shock": "commodity", "dollar_surge": "commodity",
            "vix_clear": "volatility", "extended": "volatility", "bubble_ride": "volatility", "lead_disp": "volatility"}
CATEGORY1 = CATEGORY
W, N_PLACEBO, SEED = 0.2, 500, 37


# ------------------------------------------------------------------ data
def fetch(a):
    sys.path.insert(0, os.path.join(HERE, "..", "..", "balanced-scanner", "scripts"))
    import scan, longhist
    cd = os.path.join(a.dir, "cache"); md = os.path.join(a.dir, "macro"); os.makedirs(md, exist_ok=True)
    for s in YAHOO:
        try:
            b = longhist.fetch_daily(scan, s, cd); print("%-10s %6d bars %s -> %s" % (s, len(b["d"]), b["d"][0], b["d"][-1]))
        except Exception as e:
            print("%-10s FAILED: %s" % (s, e))
    import marketdata
    for s in FRED:
        try:
            txt = marketdata.series_text(s)        # committed data/ cache first (from 1960, like the first download URL)
            if txt:
                txt = "\n".join(l for l in txt.splitlines() if not l[:1].isdigit() or l[:10] >= "1960-01-01") + "\n"
            else:
                txt = fred_get(s)
            open(os.path.join(md, s + ".csv"), "w").write(txt)
            obs = parse_fred(txt); print("%-12s %6d obs %s -> %s" % (s, len(obs), obs[0][0], obs[-1][0]))
        except Exception as e:
            print("%-12s FAILED: %s" % (s, e))
    for name, fn in (("CPI_BLS", lambda: dbnomics(scan, "BLS/cu/CUUR0000SA0")), ("UNRATE_BLS", lambda: dbnomics(scan, "BLS/ln/LNS14000000")),
                     ("CLAIMS_DOL", lambda: dol_claims(scan)), ("EFFR", lambda: nyfed_effr(scan))):
        try:
            cached = marketdata.series_text(name)    # committed data/ cache first
            obs = marketdata.parse_series(cached) if cached else fn()
            open(os.path.join(md, name + ".csv"), "w").write("date," + name + "\n" + "".join("%s,%s\n" % o for o in obs))
            print("%-12s %6d obs %s -> %s" % (name, len(obs), obs[0][0], obs[-1][0]))
        except Exception as e:
            print("%-12s FAILED: %s" % (name, e))


def dbnomics(scan, code):
    doc = json.loads(scan.http_get("https://api.db.nomics.world/v22/series/%s?observations=1" % code, timeout=60))["series"]["docs"][0]
    out = []
    for per, v in zip(doc["period"], doc["value"]):
        if isinstance(v, (int, float)) and len(per) == 7:
            out.append((per + "-01", float(v)))
    return out


def us_date(x):
    x = x.strip().strip('"')
    if "/" in x:
        m, d, y = x.split("/"); return "%04d-%02d-%02d" % (int(y), int(m), int(d))
    return x[:10]


def dol_claims(scan):
    """National NSA initial claims per week: sum of ETA 539 column c3 over states, keyed by rptdate."""
    rows = csv.reader(scan.http_get("https://oui.doleta.gov/unemploy/csv/ar539.csv", timeout=120).splitlines())
    head = [h.strip().strip('"') for h in next(rows)]; di, ci = head.index("rptdate"), head.index("c3")
    tot = {}
    for r in rows:
        try:
            tot[us_date(r[di])] = tot.get(us_date(r[di]), 0.0) + float(r[ci])
        except (ValueError, IndexError):
            pass
    return sorted(tot.items())


def nyfed_effr(scan):
    out = {}
    for y in range(2000, dt.date.today().year + 1):
        u = "https://markets.newyorkfed.org/api/rates/unsecured/effr/search.json?startDate=%d-01-01&endDate=%d-12-31" % (y, y)
        for r in json.loads(scan.http_get(u, timeout=60)).get("refRates", []):
            if r.get("percentRate") is not None:
                out[r["effectiveDate"]] = float(r["percentRate"])
    return sorted(out.items())


def fred_get(s):
    """FRED CSV via curl with browser headers. FRED is unreachable from the GitHub runner (probe 2026-12-16), so one quick try per URL;
    the earlier three-round retry made the job spend hours waiting."""
    import subprocess, time, urllib.request
    urls = ["https://fred.stlouisfed.org/graph/fredgraph.csv?id=%s&cosd=1960-01-01" % s, "https://fred.stlouisfed.org/graph/fredgraph.csv?id=" + s]
    last = None
    for rnd in range(1):
        for u in urls:
            try:
                r = subprocess.run(["curl", "-sS", "-L", "--max-time", "20", "-A", BROWSER, "-H", "Accept: text/csv,text/plain,*/*", u],
                                   capture_output=True, text=True, timeout=120)
                if r.returncode == 0 and parse_fred(r.stdout):
                    return r.stdout
                last = "curl rc %d %s" % (r.returncode, r.stderr.strip()[:120])
            except Exception as e:
                last = "curl " + str(e)
            try:
                req = urllib.request.Request(u, headers={"User-Agent": BROWSER, "Accept": "text/csv,*/*"})
                txt = urllib.request.urlopen(req, timeout=20).read().decode("utf-8", "replace")
                if parse_fred(txt):
                    return txt
                last = "urllib: no rows"
            except Exception as e:
                last = "urllib " + str(e)
    raise RuntimeError(last)


def yahoo_obs(b):
    return list(zip(b["d"], b["c"])) if b else []


def parse_fred(txt):
    out = []
    for line in txt.splitlines()[1:]:
        p = line.strip().split(",")
        if len(p) >= 2 and p[1] not in ("", "."):
            try:
                out.append((p[0], float(p[1])))
            except ValueError:
                pass
    return out


def add_days(d, n):
    return (dt.date.fromisoformat(d) + dt.timedelta(days=n)).isoformat()


def next_month_day(d, day):
    y, m = int(d[:4]), int(d[5:7]) + 1
    if m == 13:
        y, m = y + 1, 1
    return "%04d-%02d-%02d" % (y, m, day)


class PIT:
    """A series as known in real time: (available-from date, value) pairs; val(t) = latest value available on or before t."""
    def __init__(self, pairs):
        pairs = sorted(pairs); self.a = [p[0] for p in pairs]; self.v = [p[1] for p in pairs]

    def val(self, t):
        i = bisect.bisect_right(self.a, t) - 1
        return self.v[i] if i >= 0 else None


def pit_daily(obs):                       # FRED daily: a value dated d is used from the next session after d
    return PIT([(add_days(d, 1), v) for d, v in obs])


def pit_monthly(obs, day):                # month M (dated M-01) is used from day `day` of M+1
    return PIT([(next_month_day(d, day), v) for d, v in obs])


def bars_pit(b):                          # Yahoo bars: the close of d is known at the close of d
    return PIT(list(zip(b["d"], b["c"]))) if b else PIT([])


def load_long(d):
    cd, md = os.path.join(d, "cache"), os.path.join(d, "macro")
    g = lambda s: json.load(open(os.path.join(cd, s + ".json"))) if os.path.exists(os.path.join(cd, s + ".json")) else None
    f = lambda s: parse_fred(open(os.path.join(md, s + ".csv")).read()) if os.path.exists(os.path.join(md, s + ".csv")) else []
    funds = {s: g(s) for s in FUNDS}
    fred = {s: f(s) for s in FRED + MACRO2}
    tnx, irx, cl = g("%5ETNX"), g("%5EIRX"), g("CL=F")
    if not fred["T10Y3M"] and tnx and irx:
        im = dict(yahoo_obs(irx)); fred["T10Y3M"] = [(d, v - im[d]) for d, v in yahoo_obs(tnx) if d in im]; fred["_fallback_T10Y3M"] = True
    if not fred["DGS10"] and tnx:
        fred["DGS10"] = yahoo_obs(tnx); fred["_fallback_DGS10"] = True
    if not fred["DCOILWTICO"] and cl:
        fred["DCOILWTICO"] = yahoo_obs(cl); fred["_fallback_DCOILWTICO"] = True
    return g("%5EGSPC"), {"vix": g("%5EVIX"), "vix3m": g("%5EVIX3M"), "dxy": g("DX-Y.NYB"),
                                    "hyg": g("HYG"), "ief": g("IEF"), "cl": g("CL=F")}, {s: b for s, b in funds.items() if b}, fred


# ------------------------------------------------------------------ regime flags (one boolean per session of dates)
def sma(x, i, n):
    w = [v for v in x[max(0, i - n + 1):i + 1] if v is not None]
    return sum(w) / n if len(w) == n else None


def flags_daily(dates, idx, yb, funds, fred):
    """{regime: [bool per date]}; each value uses only data available at that date's close."""
    n = len(dates); F = {r: [False] * n for r in TILT1}
    col = lambda p: [p.val(t) for t in dates]
    spx = col(bars_pit(idx))
    # --- recession / cycle
    cur = col(pit_daily(fred.get("T10Y3M", [])))
    run, steep_until = 0, -1
    for i in range(n):
        m = sma(cur, i, 10)
        if m is None:
            continue
        if m < 0:
            run += 1; F["curve_inv"][i] = True
        else:
            if run >= 63:
                steep_until = i + 251
            run = 0
        F["curve_steep"][i] = i <= steep_until
    sahm = col(pit_monthly(fred.get("SAHMREALTIME", []), 12))
    on, rec_until, fired = False, -1, False
    for i, x in enumerate(sahm):
        if x is not None:
            if not on and x >= 0.5:
                on, fired = True, False
            elif on and x < 0.30:
                on = False
            if on and x < 0.5 and not fired:
                rec_until, fired = i + 251, True
        F["sahm"][i] = on; F["sahm_recover"][i] = i <= rec_until
    ic = fred.get("ICSA", [])
    m4 = [sum(v for _, v in ic[j - 3:j + 1]) / 4 for j in range(3, len(ic))]
    cl = [(add_days(ic[j + 3][0], 6), m4[j] >= 1.2 * min(m4[max(0, j - 51):j + 1])) for j in range(len(m4)) if j >= 51]
    F["claims"] = [bool(v) for v in col(PIT(cl))]
    # --- credit
    baa = col(pit_daily(fred.get("BAA10Y", [])))
    m5 = [sma(baa, i, 5) for i in range(n)]
    for i in range(n):
        if m5[i] is None:
            continue
        if i >= 249 and m5[i - 60] is not None:
            w = [v for v in m5[i - 249:i + 1] if v is not None]
            F["credit_onset"][i] = m5[i] - m5[i - 60] >= 0.5 and len(w) == 250 and m5[i] > statistics.median(w)
        w = [v for v in m5[max(0, i - 119):i + 1] if v is not None]
        F["credit_ease"][i] = len(w) == 120 and max(w) >= 2.5 and m5[i] <= 0.75 * max(w)
    # --- inflation / rates / Fed
    cpi = fred.get("CPIAUCNS", []); yoy = {}
    for j in range(12, len(cpi)):
        yoy[cpi[j][0]] = cpi[j][1] / cpi[j - 12][1] - 1
    ks = sorted(yoy); st, inf = False, []
    for j, k in enumerate(ks):
        y = yoy[k]
        if y >= 0.04 or (y >= 0.03 and j >= 12 and y - yoy[ks[j - 12]] >= 0.02):
            st = True
        elif y < 0.03 and j >= 3 and y < yoy[ks[j - 3]]:
            st = False
        inf.append((next_month_day(k, 20), st))
    F["infl_high"] = [bool(v) for v in col(PIT(inf))]
    y10 = col(pit_daily(fred.get("DGS10", [])))
    st = False
    for i in range(n):
        if i >= 252 and y10[i] is not None and y10[i - 252] is not None:
            ch = y10[i] - y10[i - 252]
            st = True if ch >= 1.0 else (False if ch < 0.5 else st)
        F["rate_shock"][i] = st
    ff = [(d, v) for d, v in fred.get("DFEDTAR", []) if d <= "2008-12-15"] + [(d, v) for d, v in fred.get("DFEDTARU", []) if d > "2008-12-15"]
    tgt = col(pit_daily(ff)); dirn = 0
    for i in range(1, n):
        if tgt[i] is not None and tgt[i - 1] is not None and tgt[i] != tgt[i - 1]:
            dirn = 1 if tgt[i] > tgt[i - 1] else -1
        F["fed_ease"][i] = dirn == -1; F["fed_tight"][i] = dirn == 1
        ma = sma(spx, i, 200)
        F["fed_ease_up"][i] = dirn == -1 and ma is not None and spx[i] > ma
    # --- commodity / dollar
    oil = col(pit_daily([(d, v) for d, v in fred.get("DCOILWTICO", []) if v > 0]))
    me, st = [], False
    for i in range(n):
        if (i == n - 1 or dates[i + 1][:7] != dates[i][:7]) and oil[i] is not None:
            p = oil[i]
            if len(me) >= 36 and p > 1.2 * max(me[-36:]):
                st = True
            elif st and p < 0.9 * max(me[-11:] + [p]):
                st = False
            me.append(p)
        F["oil_shock"][i] = st
    dxy = col(bars_pit(yb.get("dxy"))); st = False
    for i in range(n):
        if i >= 126 and dxy[i] and dxy[i - 126]:
            ch = dxy[i] / dxy[i - 126] - 1
            st = True if ch >= 0.08 else (False if ch < 0.03 else st)
        F["dollar_surge"][i] = st
    # --- volatility / euphoria / leadership
    vx, v3 = yb.get("vix"), yb.get("vix3m")
    if vx and v3:
        a, b = {d: c for d, c in zip(vx["d"], vx["c"])}, {d: c for d, c in zip(v3["d"], v3["c"])}
        panic, cnt, until = False, 0, -1
        for i, t in enumerate(dates):
            if t in a and t in b and b[t] > 0:
                r = a[t] / b[t]
                if r > 1:
                    panic, cnt, until = True, 0, -1
                elif panic:
                    cnt += 1
                    if cnt >= 3:
                        panic, until = False, i + 62
            F["vix_clear"][i] = i <= until
    fc = {s: col(bars_pit(b)) for s, b in funds.items()}
    disp_hist = []
    for i in range(n):
        ma = sma(spx, i, 200)
        F["extended"][i] = ma is not None and spx[i] >= 1.2 * ma
        F["bubble_ride"][i] = bool(ride_names(fc, i))
        r = [fc[s][i] / fc[s][i - 252] - 1 for s in fc if i >= 252 and fc[s][i] and fc[s][i - 252]]
        if len(r) >= 5:
            dsp = statistics.pstdev(r); disp_hist.append(dsp)
            if len(disp_hist) >= 260:
                F["lead_disp"][i] = dsp > statistics.median(disp_hist[-1260:])
    return F


def ride_names(fc, i):
    out = []
    for s, c in fc.items():
        if i >= 504 and c[i] and c[i - 504] and c[i] / c[i - 504] - 1 >= 1.0:
            ma = sma(c, i, 200)
            if ma is not None and c[i] > ma:
                out.append(s)
    return sorted(out)


# ------------------------------------------------------------------ round 2 (Addendum 37 round 2)
TILT2 = {"sahm": "DEF", "sahm_recover": "CYC", "claims_yoy": "DEF", "hyg_stress": "DEF", "credit_calm": "CYC3", "infl_high": "REAL",
         "infl_fall": "CYC", "fed_pivot_cut": "CYC", "fed_first_hike": "DEFE", "oil_nopi": "DEFE", "dollar_surge": "DOLLAR",
         "dollar_fall": "REAL", "vix_stress_turn": "LOSER3", "cyc_leadership": "CYC"}
CATEGORY2 = {"sahm": "recession", "sahm_recover": "recession", "claims_yoy": "recession", "hyg_stress": "credit", "credit_calm": "credit",
             "infl_high": "inflation", "infl_fall": "inflation", "fed_pivot_cut": "inflation", "fed_first_hike": "inflation",
             "oil_nopi": "commodity", "dollar_surge": "commodity", "dollar_fall": "commodity", "vix_stress_turn": "volatility",
             "cyc_leadership": "volatility"}
N_TRIALS2 = 31


def effr_events(dates, effr):
    """[(session index, +1 hike / -1 cut)] from the effective rate known at each session (5-session median, 0.20 move over 10 sessions)."""
    x = [effr.val(t) for t in dates]; m5 = [None] * len(dates)
    for i in range(4, len(dates)):
        w = x[i - 4:i + 1]
        if None not in w:
            m5[i] = sorted(w)[2]
    ev, last = [], -10 ** 9
    for i in range(10, len(dates)):
        a, b = m5[i], m5[i - 10]
        if a is None or b is None or i - last < 30 or max(a, b) < 0.30:
            continue
        if abs(a - b) >= 0.20:
            ev.append((i, 1 if a > b else -1)); last = i
    return ev


def flags_daily2(dates, idx, yb, funds, fred):
    R = list(TILT2); n = len(dates); F = {r: [False] * n for r in R}
    col = lambda p: [p.val(t) for t in dates]
    spx = col(bars_pit(idx))
    # --- Sahm from the BLS unemployment rate
    u = fred.get("UNRATE_BLS", []); sm = []
    for j in range(14, len(u)):
        m3 = lambda k: sum(v for _, v in u[k - 2:k + 1]) / 3
        sm.append((u[j][0], m3(j) - min(m3(k) for k in range(j - 12, j))))
    sahm = col(pit_monthly(sm, 12)); on, rec_until, fired = False, -1, False
    for i, x in enumerate(sahm):
        if x is not None:
            if not on and x >= 0.5:
                on, fired = True, False
            elif on and x < 0.30:
                on = False
            if on and x < 0.5 and not fired:
                rec_until, fired = i + 251, True
        F["sahm"][i] = on; F["sahm_recover"][i] = i <= rec_until
    # --- claims, NSA, year over year
    c = fred.get("CLAIMS_DOL", []); m4 = [None] * len(c); st = False; cl = []
    for j in range(3, len(c)):
        m4[j] = sum(v for _, v in c[j - 3:j + 1]) / 4
    for j in range(len(c)):
        if j >= 104 and m4[j] and m4[j - 52] and m4[j - 104]:
            r = m4[j] / m4[j - 52]
            if not st and r >= 1.20 and m4[j] >= m4[j - 104]:
                st = True
            elif st and r < 1.10:
                st = False
        cl.append((add_days(c[j][0], 12), st))
    F["claims_yoy"] = [bool(v) for v in col(PIT(cl))]
    # --- credit from HYG / IEF
    h, e = yb.get("hyg"), yb.get("ief")
    if h and e:
        em = dict(zip(e["d"], e["c"])); rat = col(PIT([(d, v / em[d]) for d, v in zip(h["d"], h["c"]) if d in em and em[d] > 0]))
        st, armed, cnt, until = False, False, 0, -1
        for i in range(n):
            if rat[i] is None:
                continue
            if i >= 20 and rat[i - 20]:
                ch = rat[i] / rat[i - 20] - 1
                st = True if ch <= -0.02 else (False if ch > -0.01 else st)
            F["hyg_stress"][i] = st
            w = [v for v in rat[max(0, i - 59):i + 1] if v is not None]
            if len(w) == 60 and rat[i] <= 0.95 * max(w):
                armed, cnt, until = True, 0, -1
            elif armed:
                ma = sma(rat, i, 50)
                cnt = cnt + 1 if ma is not None and rat[i] > ma else 0
                if cnt >= 5:
                    armed, until = False, i + 125
            F["credit_calm"][i] = i <= until
    # --- inflation from BLS CPI
    cpi = fred.get("CPI_BLS", []); yoy = {}
    for j in range(12, len(cpi)):
        yoy[cpi[j][0]] = cpi[j][1] / cpi[j - 12][1] - 1
    ks = sorted(yoy); st, inf, fall, prev = False, [], [], False
    for j, k in enumerate(ks):
        y = yoy[k]
        if y >= 0.04 or (y >= 0.03 and j >= 12 and y - yoy[ks[j - 12]] >= 0.02):
            st = True
        elif y < 0.03 and j >= 3 and y < yoy[ks[j - 3]]:
            st = False
        inf.append((next_month_day(k, 20), st))
        pk = max(yoy[x] for x in ks[max(0, j - 11):j + 1]); cond = pk >= 0.04 and y <= pk - 0.015
        if cond and not prev:
            fall.append(next_month_day(k, 20))
        prev = cond
    F["infl_high"] = [bool(v) for v in col(PIT(inf))]
    until, fi = -1, 0
    for i, t in enumerate(dates):
        while fi < len(fall) and fall[fi] <= t:
            until = i + 125; fi += 1
        F["infl_fall"][i] = i <= until
    # --- Fed cycle from the effective rate
    ev = effr_events(dates, pit_daily(fred.get("EFFR", [])))
    cut_until = hike_until = -1; last_dir, last_i, last_hike = 0, -10 ** 9, -10 ** 9; evd = dict(ev)
    for i in range(n):
        if i in evd:
            d = evd[i]
            if d < 0 and (last_dir > 0 or i - last_i >= 504):
                cut_until = i + 251
            if d > 0 and (last_dir < 0 or i - last_hike >= 504):
                hike_until = i + 251
            last_dir, last_i = d, i
            if d > 0:
                last_hike = i
        F["fed_pivot_cut"][i] = i <= cut_until; F["fed_first_hike"][i] = i <= hike_until
    # --- oil (Hamilton NOPI on CL=F month-ends) and the dollar
    oil = col(bars_pit(yb.get("cl"))); me, st = [], False
    for i in range(n):
        if (i == n - 1 or dates[i + 1][:7] != dates[i][:7]) and oil[i] is not None and oil[i] > 0:
            p = oil[i]
            if len(me) >= 36 and p >= max(me[-36:]):
                st = True
            elif st and p < 0.9 * max(me[-11:] + [p]):
                st = False
            me.append(p)
        F["oil_nopi"][i] = st
    dxy = col(bars_pit(yb.get("dxy"))); up = dn = False
    for i in range(n):
        if i >= 126 and dxy[i] and dxy[i - 126]:
            ch = dxy[i] / dxy[i - 126] - 1
            up = True if ch >= 0.08 else (False if ch < 0.03 else up)
            dn = True if ch <= -0.08 else (False if ch > -0.03 else dn)
        F["dollar_surge"][i] = up; F["dollar_fall"][i] = dn
    # --- volatility: VIX turn after a drawdown; cyclical leadership
    vx, v3 = yb.get("vix"), yb.get("vix3m")
    if vx and v3:
        a, b = dict(zip(vx["d"], vx["c"])), dict(zip(v3["d"], v3["c"]))
        last_panic, cnt, armed, until = -10 ** 9, 0, False, -1
        for i, t in enumerate(dates):
            if spx[i] is None:
                continue
            w = [x for x in spx[max(0, i - 251):i + 1] if x is not None]
            dd10 = spx[i] <= 0.9 * max(w); newlow = len(w) >= 252 and spx[i] <= min(w)
            r = a[t] / b[t] if t in a and t in b and b[t] > 0 else None
            if r is not None and r > 1:
                last_panic, cnt = i, 0
                if dd10:
                    armed, until = True, -1
            elif r is not None:
                cnt += 1
            if newlow:
                until = -1
            if not armed and dd10 and i - last_panic < 20:
                armed = True
            if armed and cnt >= 3 and r is not None and r < 1:
                armed, until = False, i + 62
            F["vix_stress_turn"][i] = i <= until
    cyc, dfn = ["XLY", "XLF", "XLI", "XLK"], ["XLP", "XLV", "XLU"]
    fc = {s: col(bars_pit(funds[s])) for s in cyc + dfn if s in funds}
    if len(fc) == 7:
        import math
        lr = []
        for i in range(n):
            if all(fc[s][i] for s in fc):
                lr.append(sum(math.log(fc[s][i]) for s in cyc) / 4 - sum(math.log(fc[s][i]) for s in dfn) / 3)
            else:
                lr.append(None)
        st, below = False, 0
        for i in range(n):
            ma = sma(lr, i, 200)
            if ma is None or i < 126 or lr[i - 126] is None:
                continue
            below = below + 1 if lr[i] < ma else 0
            if not st and lr[i] > ma and lr[i] > lr[i - 126]:
                st = True
            elif st and below >= 10:
                st = False
            F["cyc_leadership"][i] = st
    return F


def use_round(k):
    """Switch the module's regime set (round 1 = Addendum 37, round 2 = Addendum 37 round 2)."""
    global TILT, REGIMES, CATEGORY, FLAGS, NTRIALS
    if k == 2:
        TILT, CATEGORY, FLAGS, NTRIALS = TILT2, CATEGORY2, flags_daily2, N_TRIALS2
    else:
        TILT, CATEGORY, FLAGS, NTRIALS = TILT1, CATEGORY1, flags_daily, len(TILT1)
    REGIMES = list(TILT)


# ------------------------------------------------------------------ sleeve picks
def fund_picks(funds, t, tilt):
    """Sector funds a tilt holds at the close of t (eligible = has a bar on t)."""
    live = {s: b for s, b in funds.items() if rs.at(b, t) is not None}
    if tilt in BASKETS:
        return [s for s in BASKETS[tilt] if s in live]
    if tilt == "ALL":
        return sorted(live)
    sc = {}
    for s, b in live.items():
        i = rs.at(b, t)
        if tilt == "LOSER3" and i >= 60:
            sc[s] = b["c"][i] / b["c"][i - 60] - 1
        elif tilt == "LEAD2" and i >= 252:
            sc[s] = -(b["c"][i - 21] / b["c"][i - 252] - 1)
        elif tilt == "RIDE" and i >= 504 and b["c"][i] / b["c"][i - 504] - 1 >= 1.0 and b["c"][i] > sum(b["c"][i - 199:i + 1]) / 200:
            sc[s] = 0.0
    k = {"LOSER3": 3, "LEAD2": 2, "RIDE": 9}[tilt]
    return sorted(sc, key=lambda s: (sc[s], s))[:k]


def ew(names):
    return {s: 1.0 / len(names) for s in names} if names else {mo.SPX: 1.0}


def sim_funds(idx, funds, cal, tilts):
    data = dict(funds); data[mo.SPX] = idx
    P = {x: mo.Port(rs.E, rs.SLIP) for x in tilts}; cv = {x: [] for x in tilts}; pend, sig = {}, []
    for k, t in enumerate(cal):
        prev = cal[k - 1] if k else t
        for x in tilts:
            if x in pend and pend[x][0] == t:
                P[x].rebalance(data, t, prev, pend.pop(x)[1])
            cv[x].append(P[x].value(data, t))
        if rs.week_signal(cal, k):
            sig.append(k)
            for x in tilts:
                pend[x] = (cal[k + 1], ew(fund_picks(funds, t, x)))
    return cv, sig


# ------------------------------------------------------------------ fast final value of a combined book (same arithmetic as rs.combine)
def segments(core, sleeve, sig):
    acts = [k + 1 for k in sig if k + 1 < len(core)]
    gc, gs, prev = [], [], 0
    for a in acts + [len(core) - 1]:
        gc.append(core[a] / core[prev]); gs.append(sleeve[a] / sleeve[prev] if sleeve[prev] > 0 else 1.0); prev = a
    return gc, gs, len(acts)


def final_value(seg, on, w):
    gc, gs, na = seg; vc, vs = 1.0, 0.0
    for j in range(len(gc)):
        vc *= gc[j]; vs *= gs[j]
        if j < na:
            tw = w if on[j] else 0.0; v = vc + vs; m = abs(vs - tw * v); v -= rs.MOVE_COST * m
            vs, vc = tw * v, (1 - tw) * v
    return vc + vs


def placebo_pct(seg, on, w, real, n=N_PLACEBO, seed=SEED):
    """Share of circular shifts (by 52+ weeks) of the ON/OFF series whose final value is below the real one."""
    L = len(on)
    if L < 110 or not any(on):
        return None
    rnd = random.Random(seed); below = 0
    for _ in range(n):
        s = rnd.randrange(52, L - 52); sh = on[s:] + on[:s]
        below += final_value(seg, sh, w) < real
    return below / n


# ------------------------------------------------------------------ test A
def cmd_longrun(a):
    use_round(a.round)
    idx, yb, funds, fred = load_long(a.dir)
    if idx is None or len(funds) < 9:
        raise SystemExit("need ^GSPC and 9 sector funds in %s/cache (run fetch)" % a.dir)
    F = FLAGS(idx["d"], idx, yb, funds, fred)
    cal = [d for d in idx["d"] if a.start <= d <= a.end]
    pos = {d: i for i, d in enumerate(idx["d"])}
    tilts = sorted(set(TILT.values())) + ["ALL"]
    cv, sig = sim_funds(idx, funds, cal, tilts)
    c0 = idx["c"][rs.at(idx, cal[0])]; base = [idx["c"][rs.at(idx, t)] / c0 * 10000.0 for t in cal]
    seg = lambda v: (rs.seg_stats(cal, v), rs.seg_stats(cal, v, None, a.half), rs.seg_stats(cal, v, a.half))
    bf, b1, b2 = seg(base)
    on = {r: [F[r][pos[cal[k]]] for k in sig] for r in REGIMES}
    os.makedirs(a.out, exist_ok=True)
    with open(os.path.join(a.out, "regimes.csv"), "w", newline="") as fh:
        w = csv.writer(fh); w.writerow(["date"] + REGIMES)
        for j, k in enumerate(sig):
            w.writerow([cal[k]] + [int(on[r][j]) for r in REGIMES])
    L = ["Addendum 37 test A: %s -> %s, halves split %s, %d funds, FRED series loaded: %s" % (
        cal[0], cal[-1], a.half, len(funds), " ".join(s for s in FRED if fred.get(s)) or "NONE"),
        "Yahoo extras: VIX %s, VIX3M %s, dollar index %s; Yahoo stand-ins used for: %s" % (
            tuple(bool(yb.get(x)) for x in ("vix", "vix3m", "dxy")) + (" ".join(k[10:] for k in fred if k.startswith("_fallback_")) or "none",)), "",
        "Baseline S&P: ret %.1f%% half1 %.1f%% half2 %.1f%% sharpe %.3f maxdd %.1f%%" % (100 * bf["ret"], 100 * b1["ret"], 100 * b2["ret"], bf["sharpe"], 100 * bf["dd"]),
        "", "Tilt sleeves alone     ret%   half1%   half2%  sharpe  maxdd%"]
    for x in tilts:
        f, h1, h2 = seg(cv[x])
        L.append("  %-14s %8.1f %8.1f %8.1f %7.3f %7.1f" % (x, 100 * f["ret"], 100 * h1["ret"], 100 * h2["ret"], f["sharpe"], 100 * f["dd"]))
    rows, ex = [], {}
    for r in REGIMES:
        x = TILT[r]; c = rs.combine(base, cv[x], sig, on[r], W)
        f, h1, h2 = seg(c)
        all_ret = rs.seg_stats(cal, rs.combine(base, cv["ALL"], sig, on[r], W))["ret"]
        alw_ret = rs.seg_stats(cal, rs.combine(base, cv[x], sig, [True] * len(sig), W))["ret"]
        sg = segments(base, cv[x], sig)
        pp = placebo_pct(sg, on[r], W, final_value(sg, on[r], W))
        nn, m, lo, hi = rs.weekly_diag(base, cv[x], sig, on[r], seed=SEED)
        ex[r] = rs.daily_excess(c, base)
        row = {"line": r, "category": CATEGORY[r], "tilt": x, "on_share": sum(on[r]) / len(sig), "ret": f["ret"], "h1": h1["ret"],
               "h2": h2["ret"], "sharpe": f["sharpe"], "dd": f["dd"], "base_ret": bf["ret"], "base_h1": b1["ret"], "base_h2": b2["ret"],
               "base_sharpe": bf["sharpe"], "base_dd": bf["dd"], "all_ret": all_ret, "always_ret": alw_ret, "placebo_pct": pp,
               "on_weeks": nn, "diag_mean": m, "diag_lo": lo, "diag_hi": hi}
        j = {"h1": row["h1"] > row["base_h1"], "h2": row["h2"] > row["base_h2"], "sharpe": row["sharpe"] >= row["base_sharpe"],
             "dd": row["dd"] >= row["base_dd"] - 0.03, "vs_all": row["ret"] > all_ret, "vs_always": row["ret"] > alw_ret}
        row.update({"pass_" + k: v for k, v in j.items()}); row["pass"] = all(j.values()) and any(on[r])
        rows.append(row)
    sd = lambda x: (sum(x) / len(x)) / statistics.pstdev(x) if len(x) > 1 and statistics.pstdev(x) > 0 else 0.0
    trial = [sd(x) for x in ex.values()]
    for row in rows:
        e = ex[row["line"]]; row["dsr"] = rs.deflated_sharpe(e, trial, NTRIALS) if any(e) else None
    write_rows(os.path.join(a.out, "summary.csv"), rows)
    L += ["", "Books: 80%% S&P + 20%% tilt when the regime is on.  Pass = h1 h2 Sharpe maxDD, beats the 9-fund mix with the same timing (all)",
          "and the same tilt held always (alw). plc = placebo percentile (500 circular shifts); DSR with N=%d." % NTRIALS,
          "  %-13s %-6s %4s %8s %8s %8s %7s %7s  %-4s %-17s %8s %8s %5s %5s  %s" % (
              "regime", "tilt", "on%", "ret%", "half1%", "half2%", "sharpe", "maxdd%", "pass", "h1 h2 S D all alw", "all%", "alw%",
              "plc", "DSR", "weekly tilt-S&P when on: n mean% [95%]")]
    for row in rows:
        yn = lambda k: "y" if row["pass_" + k] else "N"
        L.append("  %-13s %-6s %4.0f %8.1f %8.1f %8.1f %7.3f %7.1f  %-4s %-17s %8.1f %8.1f %5s %5s  %s" % (
            row["line"], row["tilt"], 100 * row["on_share"], 100 * row["ret"], 100 * row["h1"], 100 * row["h2"], row["sharpe"], 100 * row["dd"],
            "PASS" if row["pass"] else "", " ".join(yn(k) for k in ("h1", "h2", "sharpe", "dd", "vs_all", "vs_always")),
            100 * row["all_ret"], 100 * row["always_ret"], "%.2f" % row["placebo_pct"] if row["placebo_pct"] is not None else "-",
            "%.2f" % row["dsr"] if row["dsr"] is not None else "-",
            "%d %+.2f [%+.2f, %+.2f]" % (row["on_weeks"], 100 * row["diag_mean"], 100 * row["diag_lo"], 100 * row["diag_hi"]) if row["diag_mean"] is not None else ""))
    P_ = [r["line"] for r in rows if r["pass"]]
    L += ["", "PASSES (test A): " + (", ".join(P_) if P_ else "NONE")]
    L += family_placebo(base, cv, sig, on)
    L += data_checks(idx["d"], fred)
    L += ["", "ON spells (first signal -> last signal, weeks):"]
    for r in REGIMES:
        L.append("  %-13s %s" % (r, spells([cal[k] for k in sig], on[r])))
    open(os.path.join(a.out, "report.txt"), "w").write("\n".join(L) + "\n")
    print("\n".join(L))


def family_placebo(base, cv, sig, on, n=N_PLACEBO, seed=SEED):
    """Mean over all regimes of (book final / S&P final - 1) vs joint circular shifts of every ON/OFF series by one offset."""
    segs = {r: segments(base, cv[TILT[r]], sig) for r in REGIMES if any(on[r])}
    if not segs:
        return []
    stat = lambda sh: sum(final_value(segs[r], on[r][sh:] + on[r][:sh], W) - 1 for r in segs) / len(segs)
    real = stat(0); rnd = random.Random(seed); L = len(sig)
    sims = [stat(rnd.randrange(52, L - 52)) for _ in range(n)]
    pct = sum(x < real for x in sims) / n
    b = base[-1] / base[0] - 1
    return ["", "FAMILY placebo (%d regimes that were ever ON): mean book-minus-S&P %.1f points; joint-shift percentile %.3f (500 shifts)" % (
        len(segs), 100 * (real - b), pct)]


def data_checks(dates, fred):
    L = []
    c = fred.get("CLAIMS_DOL", [])
    if c:
        L += ["", "Claims sanity (national NSA initial claims, 2020-02-29 .. 2020-04-30): " +
              ", ".join("%s %.0fk" % (d, v / 1e3) for d, v in c if "2020-02-29" <= d <= "2020-04-30")]
    if fred.get("EFFR"):
        ev = effr_events(dates, pit_daily(fred["EFFR"]))
        L += ["", "Fed-rate changes detected from the effective rate: " + ", ".join("%s%s" % (dates[i], "+" if d > 0 else "-") for i, d in ev)]
    return L


def spells(days, on, cap=14):
    out, j = [], 0
    while j < len(on):
        if on[j]:
            j0 = j
            while j + 1 < len(on) and on[j + 1]:
                j += 1
            out.append("%s..%s(%d)" % (days[j0][:7], days[j][:7], j - j0 + 1))
        j += 1
    return ", ".join(out[:cap]) + (" +%d more" % (len(out) - cap) if len(out) > cap else "") if out else "never"


def write_rows(p, rows):
    with open(p, "w", newline="") as fh:
        w = csv.DictWriter(fh, list(rows[0].keys())); w.writeheader()
        for row in rows:
            w.writerow({k: (round(v, 6) if isinstance(v, float) else v) for k, v in row.items()})


# ------------------------------------------------------------------ test B
def stock_picks(data, idx, t, uni, sect, funds, tilt, n=20):
    if tilt == "LOSER3":
        import regime35 as r35
        lows = [s for s in uni if r35.near_low(data[s], rs.at(data[s], t))]
        bl = rs.betas(data, idx, t, lows)
        return sorted(bl, key=lambda s: (-bl[s], s))[:n]
    want = {FUND_SECTOR[f] for f in (BASKETS[tilt] if tilt in BASKETS else fund_picks(funds, t, tilt))}
    sc = {}
    for s in uni:
        if sect.get(s) in want:
            b = data[s]; i = rs.at(b, t)
            if i is not None and i >= 126:
                sc[s] = b["c"][i] / b["c"][i - 126] - 1
    return sorted(sc, key=lambda s: (-sc[s], s))[:n]


def sim_core_sleeves(data, idx, funds, cal, sect, tilts):
    allb = dict(data); allb.update(funds); allb[mo.SPX] = idx
    names = ["etf:" + x for x in tilts] + ["stk:" + x for x in tilts]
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
            pend["etf:" + x] = (nx, ew(fund_picks(funds, t, x)))
            pend["stk:" + x] = (nx, ew(stock_picks(data, idx, t, uni, sect, funds, x)))
    return cv, sig


def cmd_corerun(a):
    use_round(a.round)
    import dips
    data, idx = dips.load(a.out_dir)
    lidx, yb, lfunds, fred = load_long(a.long_dir)
    if lidx is None:
        raise SystemExit("need the long-history cache in %s (run fetch)" % a.long_dir)
    F = FLAGS(lidx["d"], lidx, yb, lfunds, fred)
    funds = {s: json.load(open(os.path.join(a.out_dir, "cache", s + ".json"))) for s in FUNDS
             if os.path.exists(os.path.join(a.out_dir, "cache", s + ".json"))}
    for s in FUNDS:
        if s not in funds and s in lfunds:
            funds[s] = lfunds[s]
    sect = json.load(open(a.sectors)).get("sector", {})
    cal = [d for d in idx["d"] if a.start <= d <= a.end]
    core = rs.load_core(a.core, cal)
    tilts = sorted(set(TILT.values()))
    cv, sig = sim_core_sleeves(dict(data), idx, funds, cal, sect, tilts)
    flag_at = lambda r, t: F[r][bisect.bisect_right(lidx["d"], t) - 1]
    on = {r: [flag_at(r, cal[k]) for k in sig] for r in REGIMES}
    cs = {"full": rs.seg_stats(cal, core), "h1": rs.seg_stats(cal, core, None, a.half), "h2": rs.seg_stats(cal, core, a.half)}
    od = os.path.join(a.out_dir, "env37" if a.round == 1 else "env37r2"); os.makedirs(od, exist_ok=True)
    L = ["Addendum 37 test B: %s -> %s, halves split %s; core %.1f%% (h1 %.1f, h2 %.1f) Sharpe %.3f maxDD %.1f%%; funds %d" % (
        cal[0], cal[-1], a.half, 100 * cs["full"]["ret"], 100 * cs["h1"]["ret"], 100 * cs["h2"]["ret"], cs["full"]["sharpe"],
        100 * cs["full"]["dd"], len(funds)), "", "Sleeves alone:"]
    for x in cv:
        f = rs.seg_stats(cal, cv[x]); L.append("  %-12s %8.1f%% Sharpe %.3f maxDD %.1f%%" % (x, 100 * f["ret"], f["sharpe"], 100 * f["dd"]))
    L += ["", "  %-22s %4s %8s %8s %8s %7s %7s  %s" % ("regime.sleeve", "on%", "ret%", "half1%", "half2%", "sharpe", "maxdd%", "weekly sleeve-core when on")]
    rows = []
    on_half = lambda r, h: sum(1 for j, k in enumerate(sig) if on[r][j] and (cal[k] >= a.half) == bool(h))   # Addendum 39: ON weeks per half
    for r in REGIMES:
        for v in ("etf", "stk"):
            s = "%s:%s" % (v, TILT[r]); cb = rs.combine(core, cv[s], sig, on[r], W)
            f, h1, h2 = rs.seg_stats(cal, cb), rs.seg_stats(cal, cb, None, a.half), rs.seg_stats(cal, cb, a.half)
            n, m, lo, hi = rs.weekly_diag(core, cv[s], sig, on[r], seed=SEED)
            rows.append({"line": "%s.%s" % (r, v), "w": W, "on_share": sum(on[r]) / len(sig), "ret": f["ret"], "h1": h1["ret"], "h2": h2["ret"],
                         "sharpe": f["sharpe"], "dd": f["dd"], "core_ret": cs["full"]["ret"], "core_h1": cs["h1"]["ret"], "core_h2": cs["h2"]["ret"],
                         "core_sharpe": cs["full"]["sharpe"], "core_dd": cs["full"]["dd"], "on_weeks": n, "diag_mean": m, "diag_lo": lo, "diag_hi": hi,
                         "on_h1": on_half(r, 0), "on_h2": on_half(r, 1)})
            L.append("  %-22s %4.0f %8.1f %8.1f %8.1f %7.3f %7.1f  %s" % (rows[-1]["line"], 100 * rows[-1]["on_share"], 100 * f["ret"], 100 * h1["ret"],
                     100 * h2["ret"], f["sharpe"], 100 * f["dd"], "%d %+.2f [%+.2f, %+.2f]" % (n, 100 * m, 100 * lo, 100 * hi) if m is not None else "%d" % n))
    write_rows(os.path.join(od, "summary.csv"), rows)
    open(os.path.join(od, "report.txt"), "w").write("\n".join(L) + "\n")
    print("\n".join(L))


def cmd_judge(a):
    use_round(a.round)
    rs.cmd_judge(argparse.Namespace(ten=a.ten, five=a.five, out=a.out))
    surv = set()
    for line in open(os.path.join(a.out, "verdict.txt")).read().split("Survivors: ")[-1].split("\n")[0].split(", "):
        if line and line != "NONE":
            surv.add(line.rsplit(".", 1)[0])
    A = {r["line"]: r for r in csv.DictReader(open(a.long))} if a.long and os.path.exists(a.long) else {}
    L = ["", "HEADLINE (Addendum 37): candidate = passes test A AND one sleeve survives test B",
         "  %-13s %-10s %-6s %-7s %-7s %s" % ("regime", "category", "A", "B", "plc", "")]
    cand = []
    for r in REGIMES:
        pa = A.get(r, {}).get("pass") == "True"; pb = r in surv
        L.append("  %-13s %-10s %-6s %-7s %-7s %s" % (r, CATEGORY[r], "PASS" if pa else "-", "SURV" if pb else "-",
                                                    A.get(r, {}).get("placebo_pct", "") or "-", "CANDIDATE" if pa and pb else ""))
        if pa and pb:
            cand.append(r)
    L += ["", "Candidates: " + (", ".join(cand) if cand else "NONE")]
    open(os.path.join(a.out, "verdict.txt"), "a").write("\n".join(L) + "\n")
    print("\n".join(L))


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    f = sub.add_parser("fetch"); f.add_argument("--dir", default="trader_long")
    l = sub.add_parser("longrun"); l.add_argument("--round", type=int, default=1); l.add_argument("--dir", default="trader_long"); l.add_argument("--start", default="1999-12-01")
    l.add_argument("--end", default="2026-11-20"); l.add_argument("--half", default="2013-01-01"); l.add_argument("--out", default="trader/research/env37_long")
    c = sub.add_parser("corerun"); c.add_argument("--round", type=int, default=1); c.add_argument("--out-dir", default="trader10"); c.add_argument("--long-dir", default="trader_long")
    c.add_argument("--core", required=True); c.add_argument("--start", default="2017-11-30"); c.add_argument("--end", default="2026-11-20")
    c.add_argument("--half", default="2022-11-30"); c.add_argument("--sectors", default="trader/sectors.json")
    j = sub.add_parser("judge"); j.add_argument("--round", type=int, default=1); j.add_argument("ten"); j.add_argument("five"); j.add_argument("--long", default="")
    j.add_argument("--out", default="trader/research/env37")
    a = ap.parse_args(argv)
    {"fetch": fetch, "longrun": cmd_longrun, "corerun": cmd_corerun, "judge": cmd_judge}[a.cmd](a)


if __name__ == "__main__":
    main()
