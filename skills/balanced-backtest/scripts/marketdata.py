#!/usr/bin/env python3
"""Shared market-data cache in data/ (committed to git, refreshed every night by .github/workflows/data.yml).
Python 3.8+, standard library only. Research and reporting only: never touches paper, auto, orders or the live account.

  py marketdata.py update                    # refresh every series below into data/ (keeps the old file if a download fails)
  py marketdata.py update --only fred        # just FRED (or: yahoo, macro); --names ICSA,UNRATE for a few
  py marketdata.py summary                   # rewrite data/SUMMARY.md (market snapshot + S&P 500 returns) from the cache only
  py marketdata.py seed trader10/cache       # write the cached Yahoo series as <cache>/<sym>.json (the scan.fetch_bars format)
  py marketdata.py show ICSA                 # first/last rows of one series

In code:  import marketdata as md;  md.bars("^GSPC") -> {"d","o","h","l","c","v"} or None;  md.fred("ICSA") -> [(date, value)]

Files: data/yahoo/<sym>.csv (date,open,high,low,close,volume; Yahoo chart prices, split-adjusted, NOT dividend-adjusted; "^" in a symbol
becomes "_", so ^GSPC -> _GSPC.csv), data/fred/<id>.csv and data/macro/<name>.csv (date,<id>; today's revised values, not first prints),
data/MANIFEST.csv (one line per series: source, rows, first and last date, when it was last fetched, ok/stale).
FRED: the public CSV download (works from GitHub's runners as of 2026-12-18; it timed out there on 2026-12-16). If it is blocked
again, set FRED_API_KEY (free key) and the official API is used instead. A series that cannot be fetched keeps its previous file and is marked stale.
"""
import argparse, csv, datetime as dt, io, json, os, sys, time, urllib.parse, urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
DATA = os.environ.get("BT_DATA_DIR") or os.path.join(ROOT, "data")

# Yahoo: indexes, rates, commodities, plus every ETF the paper strategies and research use (paper.ETFS)
YAHOO_INDEX = ["^GSPC", "^SP500TR", "^DJI", "^IXIC", "^RUT", "^VIX", "^VIX3M", "^OVX", "^TNX", "^IRX", "^FVX", "^TYX", "DX-Y.NYB", "CL=F",
               "GC=F", "SPY"]
YAHOO_ETF = ("XLK XLF XLE XLV XLI XLY XLP XLU XLB XLRE XLC SMH IGV XBI KRE ITB XOP GDX QQQ IWM MDY EFA EEM VGK EWJ EWZ EWG EWU EWT EWY "
             "INDA FXI GLD SLV USO DBC TLT IEF HYG TIP LQD SHY").split()
YAHOO = YAHOO_INDEX + YAHOO_ETF
# FRED: id -> plain-words label (README table is generated from the same list)
FRED = {
    "USREC": "NBER recession flag, monthly (1 = in recession)", "USRECD": "NBER recession flag, daily",
    "UNRATE": "unemployment rate", "SAHMREALTIME": "Sahm rule recession indicator (real time)", "PAYEMS": "nonfarm payrolls",
    "ICSA": "initial jobless claims, weekly SA", "CCSA": "continuing claims, weekly SA", "IC4WSA": "initial claims 4-week average",
    "INDPRO": "industrial production", "PERMIT": "building permits", "UMCSENT": "UMich consumer sentiment",
    "CPIAUCNS": "CPI, not seasonally adjusted", "CPIAUCSL": "CPI, seasonally adjusted",
    "FEDFUNDS": "fed funds rate, monthly", "DFF": "fed funds rate, daily", "DFEDTAR": "Fed target (to 2008-12-15)",
    "DFEDTARU": "Fed target upper bound (from 2008-12-16)", "TB3MS": "3-month T-bill, monthly", "DGS3MO": "3-month Treasury, daily",
    "DGS2": "2-year Treasury, daily", "DGS10": "10-year Treasury, daily", "GS10": "10-year Treasury, monthly",
    "T10Y3M": "10y minus 3m spread", "T10Y2Y": "10y minus 2y spread",
    "BAA": "Moody's Baa yield, monthly", "AAA": "Moody's Aaa yield, monthly", "BAA10Y": "Baa minus 10y spread, daily",
    "BAMLH0A0HYM2": "high-yield OAS (ICE BofA; FRED serves only recent years)", "DCOILWTICO": "WTI crude oil",
    "VIXCLS": "VIX close (CBOE)", "DTWEXBGS": "broad trade-weighted dollar",
}
# Non-FRED copies that GitHub's runners can reach (used by envregime.py round 2): name -> label
MACRO = {"CLAIMS_DOL": "initial claims, NSA, US Labor Dept ETA 539 (sum of states)", "UNRATE_BLS": "unemployment rate, BLS via DBnomics",
         "CPI_BLS": "CPI-U NSA, BLS via DBnomics", "EFFR": "effective fed funds rate, NY Fed (2000 on)"}

UA_BROWSER = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36"


# ------------------------------------------------------------------ paths and reading
def fname(sym):
    return sym.replace("^", "_").replace("/", "_") + ".csv"


def path(kind, name):
    return os.path.join(DATA, kind, fname(name) if kind == "yahoo" else name + ".csv")


def read_bars_csv(text):
    b = {k: [] for k in ("d", "o", "h", "l", "c", "v")}
    rows = csv.reader(io.StringIO(text)); next(rows, None)
    for r in rows:
        if len(r) >= 6:
            b["d"].append(r[0])
            for k, v in zip(("o", "h", "l", "c", "v"), r[1:6]):
                b[k].append(float(v))
    return b


def bars(sym, since=None):
    """Cached daily bars for a Yahoo symbol ('^GSPC' or '%5EGSPC'), or None if not in the cache."""
    p = path("yahoo", urllib.parse.unquote(sym))
    if not os.path.exists(p):
        return None
    with open(p) as f:
        b = read_bars_csv(f.read())
    if since:
        i = next((i for i, d in enumerate(b["d"]) if d >= since), len(b["d"]))
        b = {k: v[i:] for k, v in b.items()}
    return b


def parse_series(text):
    out = []
    for line in text.splitlines()[1:]:
        p = line.strip().split(",")
        if len(p) >= 2 and p[1] not in ("", "."):
            try:
                out.append((p[0], float(p[1])))
            except ValueError:
                pass
    return out


def series_text(name):
    """Raw CSV text (date,<name>) of a cached FRED or macro series, or None."""
    for kind in ("fred", "macro"):
        p = path(kind, name)
        if os.path.exists(p):
            with open(p) as f:
                return f.read()
    return None


def fred(name):
    t = series_text(name)
    return parse_series(t) if t else []


# ------------------------------------------------------------------ downloading
def http_get(url, ua=None, timeout=30, tries=3):
    last = None
    for i in range(tries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": ua} if ua else {})
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return r.read().decode("utf-8", "replace")
        except urllib.error.HTTPError as e:
            last = e
            if e.code not in (429, 500, 502, 503, 504):
                raise
        except Exception as e:
            last = e
            if "timed out" in str(e):
                raise                       # a timeout is not worth repeating (FRED from GitHub's runners)
        time.sleep(1.5 * (i + 1))
    raise last


def yahoo_rows(sym, now=None):
    """Full daily history (Yahoo returns monthly bars for range=max, so ask with period1/period2)."""
    end = int((now or time.time())) + 86400
    url = ("https://query1.finance.yahoo.com/v8/finance/chart/%s?period1=-1325635200&period2=%d&interval=1d&includePrePost=false"
           % (urllib.parse.quote(sym), end))
    return yahoo_parse(http_get(url, ua=UA_BROWSER))


def yahoo_parse(text):
    res = json.loads(text)["chart"]["result"][0]
    q = res["indicators"]["quote"][0]; rows = {}
    for i, t in enumerate(res.get("timestamp") or []):
        vals = [q[k][i] for k in ("open", "high", "low", "close", "volume")]
        if vals[3] is None:
            continue
        vals = [vals[3] if v is None else v for v in vals[:4]] + [vals[4] or 0]
        # the session's US date: timestamps are the open (9:30 New York), so the UTC date is the trading date
        d = dt.datetime.fromtimestamp(t, dt.timezone.utc).strftime("%Y-%m-%d")
        rows[d] = [d] + ["%.6g" % v if abs(v) < 1 else "%.4f" % v for v in vals[:4]] + ["%d" % vals[4]]
    rows = [rows[d] for d in sorted(rows)]
    if len(rows) > 5:
        gaps = sorted((dt.date.fromisoformat(rows[i + 1][0]) - dt.date.fromisoformat(rows[i][0])).days for i in range(len(rows) - 1))
        if gaps[len(gaps) // 2] > 5:
            raise RuntimeError("not daily bars")
    return rows


def bars_text(rows):
    return "date,open,high,low,close,volume\n" + "".join(",".join(r) + "\n" for r in rows)


def fred_text(sid, key=None):
    if key:
        u = ("https://api.stlouisfed.org/fred/series/observations?series_id=%s&api_key=%s&file_type=json" % (sid, key))
        obs = json.loads(http_get(u, timeout=60))["observations"]
        return "date,%s\n" % sid + "".join("%s,%s\n" % (o["date"], o["value"]) for o in obs)
    txt = http_get("https://fred.stlouisfed.org/graph/fredgraph.csv?id=" + sid, timeout=25, tries=2)
    lines = txt.strip().splitlines()
    if not lines or "," not in lines[0]:
        raise RuntimeError("not a FRED CSV")
    return "date,%s\n" % sid + "\n".join(lines[1:]) + "\n"


def macro_text(name):
    sys.path.insert(0, os.path.join(ROOT, "skills", "balanced-scanner", "scripts"))
    import scan, envregime as er
    fn = {"CPI_BLS": lambda: er.dbnomics(scan, "BLS/cu/CUUR0000SA0"), "UNRATE_BLS": lambda: er.dbnomics(scan, "BLS/ln/LNS14000000"),
          "CLAIMS_DOL": lambda: dol_claims(), "EFFR": lambda: er.nyfed_effr(scan)}[name]
    return "date,%s\n" % name + "".join("%s,%s\n" % (d, ("%.6g" % v) if isinstance(v, float) else v) for d, v in fn())


def dol_claims():
    """envregime.dol_claims with Python's default User-Agent: the Labor Dept answers 403 to scan.py's agent but serves this one."""
    class S:
        http_get = staticmethod(lambda url, timeout=120: http_get(url, timeout=timeout))
    sys.path.insert(0, HERE)
    import envregime as er
    return er.dol_claims(S)


def safe_write(p, text, min_ratio=0.9):
    """Write unless the new text has clearly fewer data rows than the file it replaces (a truncated download). Returns a status."""
    new_n = max(0, text.count("\n") - 1)
    if new_n == 0:
        return "empty"
    if os.path.exists(p):
        with open(p) as f:
            old = f.read()
        if old == text:
            return "same"
        if new_n < min_ratio * max(0, old.count("\n") - 1):
            return "shorter"
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, "w", newline="\n") as f:
        f.write(text)
    return "ok"


MANIFEST_COLS = ["kind", "name", "label", "rows", "first", "last", "fetched", "status"]


def read_manifest():
    p = os.path.join(DATA, "MANIFEST.csv")
    if not os.path.exists(p):
        return {}
    with open(p) as f:
        return {(r["kind"], r["name"]): r for r in csv.DictReader(f)}


def write_manifest(m):
    p = os.path.join(DATA, "MANIFEST.csv"); os.makedirs(DATA, exist_ok=True)
    with open(p, "w", newline="") as f:
        w = csv.DictWriter(f, MANIFEST_COLS, lineterminator="\n"); w.writeheader()
        order = {"yahoo": 0, "fred": 1, "macro": 2}
        for k in sorted(m, key=lambda k: (order.get(k[0], 9), k[1])):
            w.writerow({c: m[k].get(c, "") for c in MANIFEST_COLS})


def describe(kind, name):
    p = path(kind, name)
    if not os.path.exists(p):
        return 0, "", ""
    with open(p) as f:
        lines = [l for l in f.read().splitlines()[1:] if l.strip()]
    return len(lines), (lines[0].split(",")[0] if lines else ""), (lines[-1].split(",")[0] if lines else "")


def update(only=None, names=None, log=print):
    jobs = [("yahoo", s, s) for s in YAHOO] + [("fred", s, FRED[s]) for s in FRED] + [("macro", s, MACRO[s]) for s in MACRO]
    jobs = [j for j in jobs if (not only or j[0] in only) and (not names or j[1] in names)]
    m = read_manifest(); key = os.environ.get("FRED_API_KEY", "").strip() or None
    today = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%MZ"); fred_down = False; bad = 0
    for kind, name, label in jobs:
        e = m.get((kind, name), {}); e.update(kind=kind, name=name, label=label)
        try:
            if kind == "fred" and fred_down:
                raise RuntimeError("skipped: FRED timed out earlier in this run")
            text = (bars_text(yahoo_rows(name)) if kind == "yahoo" else fred_text(name, key) if kind == "fred" else macro_text(name))
            st = safe_write(path(kind, name), text)
            if st in ("ok", "same"):
                e["fetched"] = today; e["status"] = "ok"
            else:
                e["status"] = "stale (download %s, kept old file)" % st; bad += 1
        except Exception as ex:
            if kind == "fred" and not key and "timed out" in str(ex):
                fred_down = True
            e["status"] = "stale (%s)" % str(ex).replace(",", ";")[:80]; bad += 1
        e["rows"], e["first"], e["last"] = describe(kind, name)
        m[(kind, name)] = e
        log("%-6s %-14s %-6s %6s rows %s -> %s" % (kind, name, e["status"][:40], e["rows"], e["first"], e["last"]))
    write_manifest(m)
    return bad


# ------------------------------------------------------------------ summary
def _ret(b, days_back=None, since=None):
    d, c = b["d"], b["c"]
    if since:
        i = max(0, next((i for i, x in enumerate(d) if x >= since), len(d)) - 1)
    else:
        target = (dt.date.fromisoformat(d[-1]) - dt.timedelta(days=days_back)).isoformat()
        i = max(0, next((i for i, x in enumerate(d) if x > target), len(d)) - 1)
    return c[-1] / c[i] - 1 if c[i] else None


def _last(series):
    return series[-1] if series else (None, None)


def _pct(x):
    return "n/a" if x is None else "%+.1f%%" % (100 * x)


def summary():
    """A short markdown snapshot built from the cache only, so a thread can read one file instead of the series."""
    L = []; m = read_manifest()
    spx, tr = bars("^GSPC"), bars("^SP500TR")
    L.append("# Market data snapshot")
    L.append("")
    L.append("Built from data/ by `marketdata.py summary`. Not advice. FRED values are today's revised numbers.")
    if spx:
        last = spx["d"][-1]; c = spx["c"]; peak = max(c); i_peak = c.index(peak)
        sma200 = sum(c[-200:]) / 200 if len(c) >= 200 else None
        L += ["", "## S&P 500 as of %s" % last, "",
              "- Close %.2f, %s from the all-time closing high (%.2f on %s)." % (c[-1], _pct(c[-1] / peak - 1), peak, spx["d"][i_peak]),
              "- 200-day average %.2f: index is %s it (%s)." % (sma200, "above" if c[-1] > sma200 else "below", _pct(c[-1] / sma200 - 1))
              if sma200 else "- Not enough history for a 200-day average."]
        L += ["", "| Period | Price return (^GSPC) | Total return (^SP500TR) |", "|---|---|---|"]
        ytd = "%s-01-01" % last[:4]
        for name, kw in (("1 month", {"days_back": 30}), ("3 months", {"days_back": 91}), ("Year to date", {"since": ytd}),
                         ("1 year", {"days_back": 365}), ("3 years", {"days_back": 3 * 365}), ("5 years", {"days_back": 5 * 365}),
                         ("10 years", {"days_back": 3652})):
            L.append("| %s | %s | %s |" % (name, _pct(_ret(spx, **kw)), _pct(_ret(tr, **kw)) if tr else "n/a"))
    rows = []
    def add(label, val, date, fmt="%.2f"):
        rows.append("| %s | %s | %s |" % (label, "n/a" if val is None else fmt % val, date or "n/a"))
    vix = bars("^VIX")
    if vix:
        add("VIX", vix["c"][-1], vix["d"][-1])
    for sid, label, fmt in (("USREC", "NBER recession flag (latest month)", "%.0f"), ("UNRATE", "Unemployment rate %", "%.1f"),
                            ("SAHMREALTIME", "Sahm rule (0.5 = recession signal)", "%.2f"), ("ICSA", "Initial claims", "{:,.0f}"),
                            ("IC4WSA", "Initial claims, 4-week avg", "{:,.0f}"), ("CCSA", "Continuing claims", "{:,.0f}"),
                            ("DFF", "Fed funds (daily)", "%.2f"), ("DGS2", "2-year Treasury %", "%.2f"), ("DGS10", "10-year Treasury %", "%.2f"),
                            ("T10Y3M", "10y - 3m spread", "%.2f"), ("T10Y2Y", "10y - 2y spread", "%.2f"), ("BAA10Y", "Baa - 10y spread", "%.2f"),
                            ("BAMLH0A0HYM2", "High-yield OAS", "%.2f"), ("DCOILWTICO", "WTI oil $", "%.2f")):
        d, v = _last(fred(sid))
        if v is not None and "{" in fmt:
            rows.append("| %s | %s | %s |" % (label, fmt.format(v), d))
        else:
            add(label, v, d, fmt)
    L += ["", "## Indicators (latest value)", "", "| Series | Value | Date |", "|---|---|---|"] + rows
    stale = [k[1] for k, e in sorted(m.items()) if not e.get("status", "").startswith("ok")]
    L += ["", "## Cache health", "",
          "%d series in data/MANIFEST.csv; %s." % (len(m), "all fetched on the last run" if not stale else
                                                     "stale (kept from an earlier run): " + ", ".join(stale))]
    text = "\n".join(L) + "\n"
    os.makedirs(DATA, exist_ok=True)
    with open(os.path.join(DATA, "SUMMARY.md"), "w", newline="\n") as f:
        f.write(text)
    return text


# ------------------------------------------------------------------ export to the per-script JSON caches
def seed(cache_dir, syms=None, overwrite=False):
    """Copy cached Yahoo series into <cache_dir>/<sym>.json (URL-encoded name, the scan.fetch_bars format). Returns names written."""
    os.makedirs(cache_dir, exist_ok=True); out = []
    for s in syms or YAHOO:
        b = bars(s)
        if not b:
            continue
        p = os.path.join(cache_dir, urllib.parse.quote(s, safe="=.-") + ".json")
        if os.path.exists(p) and not overwrite:
            continue
        with open(p, "w") as f:
            json.dump(b, f)
        out.append(s)
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    u = sub.add_parser("update"); u.add_argument("--only", help="comma list of yahoo,fred,macro"); u.add_argument("--names")
    sub.add_parser("summary")
    s = sub.add_parser("seed"); s.add_argument("cache_dir"); s.add_argument("--symbols"); s.add_argument("--overwrite", action="store_true")
    sh = sub.add_parser("show"); sh.add_argument("name")
    a = ap.parse_args(argv)
    if a.cmd == "update":
        bad = update(a.only and a.only.split(","), a.names and a.names.split(","))
        print("%d series stale" % bad)
    elif a.cmd == "summary":
        print(summary())
    elif a.cmd == "seed":
        w = seed(a.cache_dir, a.symbols and a.symbols.split(","), a.overwrite)
        print("wrote %d files to %s" % (len(w), a.cache_dir))
    elif a.cmd == "show":
        b = bars(a.name)
        if b:
            n = len(b["d"]); print("%s: %d bars %s -> %s, last close %s" % (a.name, n, b["d"][0], b["d"][-1], b["c"][-1]))
        else:
            s = fred(a.name)
            print("%s: %d obs %s -> %s, last %s" % (a.name, len(s), s[0][0], s[-1][0], s[-1][1]) if s else "%s: not cached" % a.name)


if __name__ == "__main__":
    main()
