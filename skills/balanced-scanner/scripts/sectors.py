#!/usr/bin/env python3
"""Sector for every stock in trader/universe.txt, from the SIC code in SEC EDGAR. Python 3.8+, standard library only.

  py sectors.py --user-agent "Your Name you@example.com"
  (or set SEC_USER_AGENT, or "sec_user_agent" in trader/config.json)

Writes trader/sectors.json: {"sic": {symbol: code}, "sector": {symbol: sector}}. Resumable: rerun to continue.
SIC codes are mapped to 11 broad, GICS-like sectors (approximate). Codes are TODAY's, not point-in-time.
Uses the same polite SEC client as earnings.py (about 8 requests per second).
"""
import argparse, json, os, sys
from concurrent.futures import ThreadPoolExecutor

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import earnings as er


RULES = [  # (sector, [(lo, hi), ...]) checked in order; first match wins; anything else -> Industrials
    ("Energy", [(1300, 1399), (2900, 2999), (4610, 4619)]),
    ("Health Care", [(2830, 2836), (3841, 3851), (5120, 5122), (8000, 8099), (8731, 8731)]),
    ("Technology", [(3570, 3579), (3600, 3629), (3640, 3699), (3800, 3840), (3852, 3899), (7370, 7379)]),
    ("Communication", [(2700, 2799), (4800, 4899), (7310, 7319), (7800, 7999)]),
    ("Utilities", [(4900, 4999)]),
    ("Real Estate", [(6500, 6599), (6798, 6798)]),
    ("Financials", [(6000, 6799)]),
    ("Consumer Staples", [(100, 999), (2000, 2199), (2840, 2844), (5140, 5149), (5400, 5499), (5912, 5912)]),
    ("Consumer Discretionary", [(2200, 2399), (2500, 2599), (3630, 3639), (3710, 3716), (3750, 3799), (3900, 3999),
                                (5200, 5999), (7000, 7299), (8200, 8299)]),
    ("Materials", [(1000, 1499), (2400, 2499), (2600, 2699), (2800, 2899), (3000, 3399)]),
]


def sector_of(sic):
    """Map a 4-digit SIC code to a broad sector (approximate GICS-style grouping)."""
    try:
        c = int(sic)
    except (TypeError, ValueError):
        return None
    for name, ranges in RULES:
        if any(lo <= c <= hi for lo, hi in ranges):
            return name
    return "Industrials"


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out-dir", default="trader")
    ap.add_argument("--user-agent")
    ap.add_argument("--workers", type=int, default=4)
    a = ap.parse_args()
    ua = er.resolve_user_agent(a.user_agent, os.path.join(a.out_dir, "config.json"))
    symbols = [s.strip() for s in open(os.path.join(a.out_dir, "universe.txt")) if s.strip()]
    out = os.path.join(a.out_dir, "sectors.json")
    state = json.load(open(out)) if os.path.exists(out) else {"sic": {}, "sector": {}, "no_cik": []}
    get = er.make_getter(ua, er.RateLimiter(8))
    tick = get(er.TICKERS_URL)
    if not tick:
        raise SystemExit("Could not download the SEC ticker list (check your connection and user-agent).")
    cik_of = {v["ticker"].upper(): int(v["cik_str"]) for v in tick.values()}
    todo = [s for s in symbols if s not in state["sic"] and s not in state["no_cik"]]
    print("fetching %d symbols (%d already done)..." % (len(todo), len(symbols) - len(todo)), flush=True)

    def work(s):
        cik = cik_of.get(s.upper()) or cik_of.get(s.upper().replace(".", "-"))
        if cik is None:
            return s, "NOCIK"
        d = get(er.SUBS_URL.format(cik=cik))
        return s, (d or {}).get("sic") or None

    n = 0
    with ThreadPoolExecutor(max_workers=a.workers) as ex:
        for s, sic in ex.map(work, todo):
            n += 1
            if sic == "NOCIK":
                state["no_cik"].append(s)
            elif sic:
                state["sic"][s] = sic
                state["sector"][s] = sector_of(sic)
            if n % 250 == 0:
                er.save(out, state)
                print("  %d / %d" % (n, len(todo)), flush=True)
    er.save(out, state)
    counts = {}
    for sec in state["sector"].values():
        counts[sec] = counts.get(sec, 0) + 1
    print("sectors for %d of %d symbols -> %s" % (len(state["sector"]), len(symbols), out))
    print(", ".join("%s %d" % kv for kv in sorted(counts.items(), key=lambda kv: -kv[1])))


if __name__ == "__main__":
    main()
