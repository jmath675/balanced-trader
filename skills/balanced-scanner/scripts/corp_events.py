#!/usr/bin/env python3
"""Company moves and earnings facts from SEC EDGAR, for RESEARCH ONLY (PREREGISTERED.md, Addendum 26). Python 3.8+, stdlib only.

  py corp_events.py --user-agent "Your Name you@example.com"      # all three parts
  py corp_events.py --part 8k --limit 50                          # try a few symbols first
  (or set SEC_USER_AGENT, or "sec_user_agent" in trader/config.json)

Parts:
  8k      every 8-K item for each symbol in trader/universe.txt, dated by the session the market could first react
          (accepted after 4:00 PM ET = next business day), from the EDGAR submissions files -> trader/events8k.json
          {"events": {SYM: [[reaction_date, "2.02,9.01"], ...]}, "no_cik": [...], "since": ...}. Resumable.
  eps     quarterly diluted EPS for every SEC filer, from the XBRL "frames" API (one request per calendar quarter)
          -> trader/xbrl_eps.json {"cik_of": {SYM: cik}, "eps": {cik: [[start, end, val], ...]}}
  shares  cover-page shares outstanding (dei:EntityCommonStockSharesOutstanding), one request per quarter
          -> trader/xbrl_shares.json {"cik_of": {...}, "shares": {cik: [[end, val], ...]}}

Nothing here feeds the paper tracker or the live account. Frames hold the LATEST filed value for each period, so a later
restatement can leak in (see the Addendum 26 caveats). Multi-class companies often have no single share count.
"""
import argparse, datetime as dt, json, os, sys, time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import earnings as er

FRAME_URL = "https://data.sec.gov/api/xbrl/frames/{tax}/{tag}/{unit}/CY{y}Q{q}{inst}.json"


# ------------------------------------------------------------ 8-K items
def extract_items(block, since):
    """[[reaction_date, items]] for every 8-K (and 8-K/A is skipped: amendments repeat old news)."""
    forms, items = block.get("form", []), block.get("items", [])
    fdates, acc = block.get("filingDate", []), block.get("acceptanceDateTime", [])
    out = []
    for i in range(min(len(forms), len(items), len(fdates))):
        if forms[i] == "8-K" and (items[i] or "").strip() and fdates[i] >= since:
            its = ",".join(sorted({x.strip() for x in items[i].split(",") if x.strip()}))
            out.append([er.reaction_date(fdates[i], acc[i] if i < len(acc) else None), its])
    return out


def fetch_items(cik, since, get):
    main = get(er.SUBS_URL.format(cik=cik))
    if not main:
        return None
    ev = extract_items(main.get("filings", {}).get("recent", {}), since)
    for f in main.get("filings", {}).get("files", []):
        if f.get("filingTo", "9999") >= since:
            older = get(er.SUBS_FILE_URL.format(name=f["name"]))
            if older:
                ev += extract_items(older, since)
    return merge_same_day(ev)


def merge_same_day(ev):
    """One row per reaction date, items united (two 8-Ks on one day are one piece of news for prices)."""
    by = {}
    for d, its in ev:
        by.setdefault(d, set()).update(its.split(","))
    return [[d, ",".join(sorted(by[d]))] for d in sorted(by)]


def run_8k(symbols, cik_of, since, get, out_path, refresh, workers):
    existing = None
    if os.path.exists(out_path) and not refresh:
        try:
            existing = json.load(open(out_path))
        except Exception:
            existing = None
    # earnings.run is generic over the fetch function's output; swap in the item fetcher
    orig = er.fetch_events
    er.fetch_events = fetch_items
    try:
        t0 = time.time()
        state, n = er.run(symbols, cik_of, since, get, out_path, existing, workers,
                          lambda i, n: print("  ...%d/%d (%.0fs)" % (i, n, time.time() - t0), file=sys.stderr))
    finally:
        er.fetch_events = orig
    have = sum(1 for s in symbols if state["events"].get(s))
    print("8-K: fetched %d symbols | with 8-K history: %d of %d | no SEC CIK: %d | since %s -> %s" % (
        n, have, len(symbols), len(state["no_cik"]), since, out_path))


# ------------------------------------------------------------ XBRL frames
def quarters(first_year, last):
    """(year, q) from first_year Q1 through the calendar quarter before `last` (a date)."""
    out, y, q = [], first_year, 1
    while (y, q) < (last.year, (last.month - 1) // 3 + 1):
        out.append((y, q))
        y, q = (y, q + 1) if q < 4 else (y + 1, 1)
    return out


def parse_eps_frame(js):
    """{cik: (start, end, val)} from a duration frame; only spans of 80-100 days (true quarters)."""
    out = {}
    for r in (js or {}).get("data", []):
        try:
            s, e = r["start"], r["end"]
            span = (dt.date.fromisoformat(e) - dt.date.fromisoformat(s)).days
        except (KeyError, ValueError):
            continue
        if 80 <= span <= 100 and isinstance(r.get("val"), (int, float)):
            out[str(r["cik"])] = (s, e, float(r["val"]))
    return out


def parse_shares_frame(js):
    out = {}
    for r in (js or {}).get("data", []):
        if isinstance(r.get("val"), (int, float)) and r["val"] > 0 and r.get("end"):
            out[str(r["cik"])] = (r["end"], float(r["val"]))
    return out


def run_frames(kind, get, cik_of, out_path, first_year):
    tax, tag, unit, inst = {"eps": ("us-gaap", "EarningsPerShareDiluted", "USD-per-shares", ""),
                            "shares": ("dei", "EntityCommonStockSharesOutstanding", "shares", "I")}[kind]
    series, got = {}, 0
    for y, q in quarters(first_year, dt.date.today()):
        js = get(FRAME_URL.format(tax=tax, tag=tag, unit=unit, y=y, q=q, inst=inst))
        rows = parse_eps_frame(js) if kind == "eps" else parse_shares_frame(js)
        got += 1 if rows else 0
        for cik, row in rows.items():
            series.setdefault(cik, []).append(list(row))
    for v in series.values():
        v.sort(key=lambda r: r[-2])                       # by period end
    er.save(out_path, {"cik_of": cik_of, kind: series, "first_year": first_year})
    print("%s: %d quarters with data | %d companies -> %s" % (kind, got, len(series), out_path))


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out-dir", default="trader")
    ap.add_argument("--user-agent")
    ap.add_argument("--part", choices=["8k", "eps", "shares", "all"], default="all")
    ap.add_argument("--since", help="earliest 8-K filing date (default: about 6 years ago)")
    ap.add_argument("--first-year", type=int, default=2018, help="first calendar year of XBRL frames")
    ap.add_argument("--limit", type=int)
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--refresh", action="store_true")
    a = ap.parse_args(argv)
    ua = er.resolve_user_agent(a.user_agent, os.path.join(a.out_dir, "config.json"))
    uni = os.path.join(a.out_dir, "universe.txt")
    if not os.path.exists(uni):
        raise SystemExit("Run scan.py universe first (needs trader/universe.txt).")
    symbols = [s.strip() for s in open(uni) if s.strip()]
    if a.limit:
        symbols = symbols[:a.limit]
    get = er.make_getter(ua, er.RateLimiter(8))
    tick = get(er.TICKERS_URL)
    if not tick:
        raise SystemExit("Could not download the SEC ticker list (check your connection and user-agent).")
    cik_of = {v["ticker"].upper(): int(v["cik_str"]) for v in tick.values()}
    if a.part in ("8k", "all"):
        since = a.since or (dt.date.today() - dt.timedelta(days=6 * 365)).isoformat()
        run_8k(symbols, cik_of, since, get, os.path.join(a.out_dir, "events8k.json"), a.refresh, a.workers)
    mine = {s: cik_of[s] for s in symbols if s in cik_of}
    for kind in ("eps", "shares"):
        if a.part in (kind, "all"):
            run_frames(kind, get, mine, os.path.join(a.out_dir, "xbrl_%s.json" % kind), a.first_year)


if __name__ == "__main__":
    main()
