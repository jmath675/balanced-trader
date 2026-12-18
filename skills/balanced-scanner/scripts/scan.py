#!/usr/bin/env python3
"""Balanced Trader universe scanner. Python 3.8+, standard library only.

Mirrors the design of a "scan thousands of charts" pack, but on DAILY bars and for
single stocks only (no ETFs, index funds, leveraged/inverse funds, warrants, units, etc.).

  python3 scan.py universe                      # build trader/universe.txt (~stocks only)
  python3 scan.py scan                          # scan the whole universe, write trader/scan_<date>.json/.csv
  python3 scan.py scan --asof 2026-11-04        # replay mode: only bars up to that close
  python3 scan.py scan --symbols NVDA,AMD,PLTR # quick test on a short list

Data: Nasdaq Trader symbol lists + Yahoo Finance chart endpoint (free, unofficial; can lag or rate-limit).
Not financial advice. Verify anything that matters with your broker.
"""
import argparse, csv, datetime as dt, json, os, sys, time, urllib.request, urllib.error
from concurrent.futures import ThreadPoolExecutor, as_completed

UA = {"User-Agent": "Mozilla/5.0 (balanced-trader-scanner; personal use)"}
NASDAQ_URL = "https://www.nasdaqtrader.com/dynamic/symdir/nasdaqlisted.txt"
OTHER_URL = "https://www.nasdaqtrader.com/dynamic/symdir/otherlisted.txt"
YAHOO = "https://query1.finance.yahoo.com/v8/finance/chart/{sym}?range={rng}&interval=1d&includePrePost=false"

# Never buy these (index funds / broad ETFs / leveraged and inverse / volatility / crypto trusts).
# The ETF flag in the symbol lists is the main filter; this list is a second safety net.
BLOCKLIST = set("""
SPY VOO IVV VTI SPLG ITOT QQQ QQQM ONEQ DIA IWM IWB IWF IWD IWN IWO MDY IJH IJR VB VO VV VUG VTV VGT VHT
VFH VIS VNQ VOX VPU VAW VDE VCR VDC XLK XLF XLE XLV XLY XLP XLI XLU XLB XLRE XLC XBI XOP XME XRT XHB KRE
SMH SOXX IGV IBB ARKK ARKG ARKW ARKF TQQQ SQQQ QLD QID SPXL SPXS UPRO SPXU SSO SDS UDOW SDOW TNA TZA
SOXL SOXS FNGU FNGD LABU LABD TECL TECS FAS FAZ NUGT DUST JNUG JDST UVXY VXX SVXY VIXY SH PSQ DOG
EFA EEM VEA VWO IEFA IEMG ACWI VT VXUS AGG BND TLT IEF SHY LQD HYG JNK TIP GLD IAU SLV USO UNG DBC GDX
SCHD VYM VIG DGRO SCHB SCHX SCHG SCHV RSP MTUM QUAL USMV IBIT FBTC GBTC ETHE BITO BITX
""".split())

NAME_BLOCK = (" etf", " etn", " fund", " index", "ishares", "spdr", "vanguard", "proshares", "direxion",
              "invesco", "wisdomtree", "global x", "bitcoin trust", "ether trust", "gold trust",
              "silver trust", " warrant", " warrants", " rights", " right ", " units", " unit ",
              "preferred", "notes due", "subordinated", "debenture", "depositary share",
              "acquisition corp", "acquisition co", "blank check")


# ---------------------------------------------------------------- universe
def parse_symdir(text):
    lines = [l for l in text.splitlines() if l.strip()]
    if not lines:
        return []
    header = lines[0].split("|")
    rows = []
    for l in lines[1:]:
        if l.startswith("File Creation Time"):
            break
        parts = l.split("|")
        if len(parts) == len(header):
            rows.append(dict(zip(header, parts)))
    return rows


def classify(row):
    """Return (symbol, None) if it is a tradable single stock, else (symbol, reason)."""
    sym = (row.get("Symbol") or row.get("ACT Symbol") or row.get("NASDAQ Symbol") or "").strip()
    name = (row.get("Security Name") or "").lower()
    if not sym:
        return sym, "no symbol"
    if row.get("Test Issue", "N") == "Y":
        return sym, "test issue"
    if row.get("ETF", "N") == "Y":
        return sym, "ETF/ETP flag"
    if row.get("NextShares", "N") == "Y":
        return sym, "NextShares"
    if row.get("Financial Status", "N") not in ("N", ""):
        return sym, "deficient/delinquent"
    if "$" in sym or len(sym) > 5:
        return sym, "preferred/odd symbol"
    base = sym.replace(".", "-").upper()
    if base in BLOCKLIST or sym.upper() in BLOCKLIST:
        return sym, "blocklisted fund"
    padded = " " + name + " "
    for kw in NAME_BLOCK:
        if kw in padded:
            return sym, "name: " + kw.strip()
    return base, None


def build_universe(texts):
    keep, dropped = [], {}
    for text in texts:
        for row in parse_symdir(text):
            sym, why = classify(row)
            if why is None:
                keep.append(sym)
            else:
                dropped[why] = dropped.get(why, 0) + 1
    return sorted(set(keep)), dropped


def http_get(url, tries=3, timeout=25):
    last = None
    for i in range(tries):
        try:
            req = urllib.request.Request(url, headers=UA)
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return r.read().decode("utf-8", "replace")
        except urllib.error.HTTPError as e:
            last = e
            if e.code in (429, 500, 502, 503, 504):
                time.sleep(1.5 * (i + 1))
                continue
            raise
        except Exception as e:  # network hiccup
            last = e
            time.sleep(1.0 * (i + 1))
    raise last


def cmd_universe(a):
    texts = [http_get(NASDAQ_URL), http_get(OTHER_URL)]
    syms, dropped = build_universe(texts)
    os.makedirs(a.out_dir, exist_ok=True)
    path = os.path.join(a.out_dir, "universe.txt")
    with open(path, "w") as f:
        f.write("\n".join(syms) + "\n")
    print("kept %d single-stock symbols -> %s" % (len(syms), path))
    for why, n in sorted(dropped.items(), key=lambda x: -x[1]):
        print("  excluded %-28s %d" % (why, n))
    return syms


# ---------------------------------------------------------------- data
def fetch_bars(sym, cache_dir=None, cache_hours=12, refresh=False, rng="2y"):
    cp = os.path.join(cache_dir, sym + ".json") if cache_dir else None
    if cp and not refresh and os.path.exists(cp) and time.time() - os.path.getmtime(cp) < cache_hours * 3600:
        with open(cp) as f:
            return json.load(f)
    try:
        data = json.loads(http_get(YAHOO.format(sym=sym, rng=rng)))
    except Exception:
        b = cached_bars(sym, rng)       # index and ETF series are also in the committed data/ cache (refreshed nightly)
        if b:
            return b
        raise
    res = data["chart"]["result"][0]
    q = res["indicators"]["quote"][0]
    ts = res.get("timestamp") or []
    bars = {"d": [], "o": [], "h": [], "l": [], "c": [], "v": []}
    for i, t in enumerate(ts):
        vals = [q[k][i] for k in ("open", "high", "low", "close", "volume")]
        if any(v is None for v in vals):
            continue
        bars["d"].append(dt.datetime.fromtimestamp(t, dt.timezone.utc).strftime("%Y-%m-%d"))
        for k, v in zip(("o", "h", "l", "c", "v"), vals):
            bars[k].append(float(v))
    if cp:
        os.makedirs(cache_dir, exist_ok=True)
        with open(cp, "w") as f:
            json.dump(bars, f)
    return bars


def cached_bars(sym, rng="2y"):
    """Fallback when Yahoo cannot be reached: the committed data/ cache (skills/balanced-backtest/scripts/marketdata.py), cut to rng."""
    p = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "balanced-backtest", "scripts")
    if p not in sys.path:
        sys.path.append(p)
    try:
        import marketdata
    except ImportError:
        return None
    b = marketdata.bars(sym)
    if not b or not b["d"]:
        return None
    if rng.endswith("y") and rng[:-1].isdigit():
        start = (dt.date.fromisoformat(b["d"][-1]) - dt.timedelta(days=int(rng[:-1]) * 365)).isoformat()
        b = marketdata.bars(sym, since=start)
    return b


def truncate(bars, asof):
    """Point-in-time: keep only bars dated on or before asof (YYYY-MM-DD)."""
    if not asof:
        return bars
    n = sum(1 for d in bars["d"] if d <= asof)
    return {k: v[:n] for k, v in bars.items()}


# ---------------------------------------------------------------- indicators
def sma(x, n, end=None):
    end = len(x) if end is None else end
    return None if end < n else sum(x[end - n:end]) / n


def rsi(closes, n):
    closes = closes[-150:]
    if len(closes) < n + 1:
        return None
    g = l = 0.0
    for i in range(1, n + 1):
        d = closes[i] - closes[i - 1]
        g += max(d, 0); l += max(-d, 0)
    ag, al = g / n, l / n
    for i in range(n + 1, len(closes)):
        d = closes[i] - closes[i - 1]
        ag = (ag * (n - 1) + max(d, 0)) / n
        al = (al * (n - 1) + max(-d, 0)) / n
    return 100.0 if al == 0 else 100 - 100 / (1 + ag / al)


def atr(h, l, c, n=14):
    h, l, c = h[-150:], l[-150:], c[-150:]
    trs = [max(h[i] - l[i], abs(h[i] - c[i - 1]), abs(l[i] - c[i - 1])) for i in range(1, len(c))]
    if len(trs) < n:
        return None
    a = sum(trs[:n]) / n
    for t in trs[n:]:
        a = (a * (n - 1) + t) / n
    return a


def features(b):
    """Indicators from the LAST bar. Returns None if there is not enough history (needs ~1 year+)."""
    c, h, l, v = b["c"], b["h"], b["l"], b["v"]
    if len(c) < 253:
        return None
    s50, s200 = sma(c, 50), sma(c, 200)
    s200_prev = sma(c, 200, end=len(c) - 20)
    a = atr(h, l, c)
    if None in (s50, s200, s200_prev, a) or c[-1] <= 0:
        return None
    avgvol = sum(v[-50:]) / 50
    rng = h[-1] - l[-1]
    o = b["o"]
    max_gap60 = max(abs(o[i] / c[i - 1] - 1) for i in range(len(c) - 60, len(c)) if c[i - 1] > 0)  # biggest overnight gap
    return {
        "date": b["d"][-1], "close": c[-1], "high": h[-1], "low": l[-1], "prev_high": h[-2],
        "sma50": s50, "sma200": s200, "sma200_rising": s200 > s200_prev,
        "dist50": c[-1] / s50 - 1,
        "rsi14": rsi(c, 14), "rsi2": rsi(c, 2),
        "atr": a, "atr_pct": a / c[-1],
        "hi20": max(h[-21:-1]), "hi252": max(h[-252:]),
        "pct_from_hi": c[-1] / max(h[-252:]) - 1,
        "swing_low10": min(l[-10:]),
        "vol_ratio": v[-1] / avgvol if avgvol else 0.0,
        "avg_dollar_vol": avgvol * c[-1], "avg_vol": avgvol,
        "clv": (c[-1] - l[-1]) / rng if rng > 0 else 0.5,
        "ret126": c[-1] / c[-127] - 1,
        "mom_12_1": c[-22] / c[-253] - 1,
        "max_gap60": max_gap60,
    }


def percentile_ranks(values):
    order = sorted(range(len(values)), key=lambda i: values[i])
    n = len(values)
    out = [0.0] * n
    for rank, i in enumerate(order):
        out[i] = 100.0 * rank / (n - 1) if n > 1 else 50.0
    return out


# ---------------------------------------------------------------- setups
def setups_for(f, cfg):
    """Return list of (setup_id, sleeve, evidence_tier) that fire for features f (with f['rs_pct'])."""
    out = []
    up = f["close"] > f["sma50"] > f["sma200"] and f["sma200_rising"]
    if (f["close"] > f["sma200"] and f["sma200_rising"] and f["sma50"] > f["sma200"]
            and abs(f["dist50"]) <= 0.03 and 35 <= f["rsi14"] <= 60 and f["rs_pct"] >= 60):
        out.append(("trend_pullback", "core", "A"))
    if (up and f["rs_pct"] >= cfg["leader_rs"] and f["mom_12_1"] > 0 and f["pct_from_hi"] >= -0.10
            and f["dist50"] <= 0.15):
        out.append(("momentum_leader", "core", "A"))
    if (up and f["close"] > f["hi20"] and f["vol_ratio"] >= cfg["breakout_vol"] and f["clv"] >= 0.7
            and f["pct_from_hi"] >= -0.15 and f["rs_pct"] >= 60):
        out.append(("momentum_breakout", "satellite", "B"))
    if (f["close"] > f["sma200"] and f["sma200_rising"] and f["rsi2"] < 10 and f["rs_pct"] >= 40
            and f["dist50"] > -0.15):
        out.append(("oversold_bounce", "satellite", "C"))
    return out


def score(f):
    near_high = 1 - min(abs(f["pct_from_hi"]), 0.30) / 0.30
    return round(0.5 * f["rs_pct"] + 0.2 * min(f["vol_ratio"], 3) / 3 * 100 + 0.3 * near_high * 100, 1)


def make_row(sym, f, setup, sleeve, tier):
    close, a = f["close"], f["atr"]
    mult = 2.5 if sleeve == "core" else 1.5
    trigger = f["high"] if setup != "momentum_breakout" else f["close"]
    return {
        "symbol": sym, "setup": setup, "sleeve": sleeve, "tier": tier, "asof": f["date"],
        "close": round(close, 2), "trigger_above": round(trigger, 2),
        "stop_atr": round(close - mult * a, 2), "swing_low10": round(f["swing_low10"], 2),
        "atr14": round(a, 2), "atr_pct": round(100 * f["atr_pct"], 2),
        "rs_pct": round(f["rs_pct"], 1), "vol_ratio": round(f["vol_ratio"], 2),
        "pct_from_52w_high": round(100 * f["pct_from_hi"], 1),
        "avg_dollar_vol_m": round(f["avg_dollar_vol"] / 1e6, 1), "max_gap60_pct": round(100 * f["max_gap60"], 1),
        "score": score(f), "earnings": "UNKNOWN - check before entry",
    }


# ---------------------------------------------------------------- scan
def scan_symbols(symbols, fetch, asof=None, cfg=None, workers=8, progress=None):
    cfg = cfg or DEFAULT_CFG
    feats, failed = {}, 0

    def work(sym):
        try:
            return sym, features(truncate(fetch(sym), asof))
        except Exception:
            return sym, "ERR"

    with ThreadPoolExecutor(max_workers=workers) as ex:
        futs = [ex.submit(work, s) for s in symbols]
        for i, fu in enumerate(as_completed(futs), 1):
            sym, f = fu.result()
            if f == "ERR":
                failed += 1
            elif f is not None:
                feats[sym] = f
            if progress and i % 1000 == 0:
                progress(i, len(symbols))

    liquid = {s: f for s, f in feats.items()
              if f["close"] >= cfg["min_price"] and f["avg_dollar_vol"] >= cfg["min_dollar_vol"]
              and f["avg_vol"] >= cfg["min_avg_vol"]
              and cfg["min_atr_pct"] <= f["atr_pct"] <= cfg["max_atr_pct"]}
    syms = list(liquid)
    for s, p in zip(syms, percentile_ranks([liquid[s]["ret126"] for s in syms])):
        liquid[s]["rs_pct"] = p
    rows = []
    for s in syms:
        for setup, sleeve, tier in setups_for(liquid[s], cfg):
            rows.append(make_row(s, liquid[s], setup, sleeve, tier))
    rows.sort(key=lambda r: -r["score"])
    meta = {"symbols_requested": len(symbols), "fetch_failed": failed, "enough_history": len(feats),
            "passed_liquidity": len(liquid), "asof": asof or "latest", "setups_found": len(rows)}
    return rows, meta


DEFAULT_CFG = {"min_price": 5.0, "min_dollar_vol": 15e6, "min_avg_vol": 500_000, "max_atr_pct": 0.10, "min_atr_pct": 0.015,
               "leader_rs": 90.0, "breakout_vol": 1.5}


def cmd_scan(a):
    if a.symbols:
        symbols = [s.strip().upper() for s in a.symbols.split(",") if s.strip()]
        blocked = [s for s in symbols if s in BLOCKLIST]
        if blocked:
            print("Skipping blocked funds/ETFs:", ", ".join(blocked))
        symbols = [s for s in symbols if s not in BLOCKLIST]
    else:
        up = os.path.join(a.out_dir, "universe.txt")
        if not os.path.exists(up):
            cmd_universe(a)
        symbols = [s.strip() for s in open(up) if s.strip()]
    if a.limit:
        symbols = symbols[:a.limit]
    cache = os.path.join(a.out_dir, "cache")
    fetch = lambda s: fetch_bars(s, cache, a.cache_hours, a.refresh, a.range)
    t0 = time.time()
    rows, meta = scan_symbols(symbols, fetch, a.asof, dict(DEFAULT_CFG), a.workers,
                              lambda i, n: print("  ...%d/%d (%.0fs)" % (i, n, time.time() - t0), file=sys.stderr))
    # keep top N per setup
    per, keep = {}, []
    for r in rows:
        per[r["setup"]] = per.get(r["setup"], 0) + 1
        if per[r["setup"]] <= a.top:
            keep.append(r)
    stamp = a.asof or dt.date.today().isoformat()
    os.makedirs(a.out_dir, exist_ok=True)
    jp, cp = (os.path.join(a.out_dir, "scan_%s.%s" % (stamp, e)) for e in ("json", "csv"))
    with open(jp, "w") as f:
        json.dump({"meta": meta, "results": keep}, f, indent=2)
    if keep:
        with open(cp, "w", newline="") as f:
            w = csv.DictWriter(f, fieldnames=list(keep[0].keys()))
            w.writeheader(); w.writerows(keep)
    print("\nScan %s | requested %d, usable %d, liquid %d, failed %d | setups found %d" % (
        meta["asof"], meta["symbols_requested"], meta["enough_history"], meta["passed_liquidity"],
        meta["fetch_failed"], meta["setups_found"]))
    for r in keep[:8]:
        print("%-6s %-18s %-9s T%s score %-5s close %-8s trig>%-8s stop %-8s RS %-5s vol x%-4s from52wH %s%%" % (
            r["symbol"], r["setup"], r["sleeve"], r["tier"], r["score"], r["close"], r["trigger_above"],
            r["stop_atr"], r["rs_pct"], r["vol_ratio"], r["pct_from_52w_high"]))
    if len(keep) > 8:
        print("... %d more setups in the files" % (len(keep) - 8))
    print("\nwrote", jp, "and", cp)
    print("Earnings dates are NOT checked here: look up each name before entry.")
    return rows


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("cmd", choices=["universe", "scan"])
    p.add_argument("--out-dir", default="trader")
    p.add_argument("--asof", help="replay: use only bars up to this date (YYYY-MM-DD)")
    p.add_argument("--symbols", help="comma-separated list instead of the full universe")
    p.add_argument("--limit", type=int, help="only the first N symbols (testing)")
    p.add_argument("--workers", type=int, default=8)
    p.add_argument("--top", type=int, default=10, help="results kept per setup")
    p.add_argument("--cache-hours", type=float, default=12)
    p.add_argument("--refresh", action="store_true", help="ignore cached files and download again")
    p.add_argument("--range", default="2y", help="history to download: 2y (default), 5y, ... (use with --refresh)")
    a = p.parse_args()
    (cmd_universe if a.cmd == "universe" else cmd_scan)(a)


if __name__ == "__main__":
    main()
