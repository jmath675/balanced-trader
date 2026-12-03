#!/usr/bin/env python3
"""Historical earnings dates from SEC EDGAR (8-K Item 2.02). Python 3.8+, standard library only.

  py earnings.py --user-agent "Your Name you@example.com"
  py earnings.py --limit 50                 # try a few symbols first
  (or set SEC_USER_AGENT, or "sec_user_agent" in trader/config.json)

For every symbol in trader/universe.txt it records the session in which each earnings release moved the stock:
an 8-K accepted after the 4:00 PM ET close counts for the NEXT business day, otherwise the same day.
Writes trader/earnings.json (resumable: rerun to continue; --refresh to redo everything).

SEC asks every automated client to identify itself (name + email in the User-Agent) and to stay under 10 requests
per second; this script uses about 8. Foreign filers (6-K) and some small companies have no 8-K 2.02 history and
simply get no dates. Filing dates are a good but imperfect proxy for earnings dates (some firms file a day late).
This is HISTORY for backtesting. It is not a forward calendar: for live trades check upcoming dates with your broker.
"""
import argparse, datetime as dt, json, os, sys, threading, time, urllib.error, urllib.request
from concurrent.futures import ThreadPoolExecutor

TICKERS_URL = "https://www.sec.gov/files/company_tickers.json"
SUBS_URL = "https://data.sec.gov/submissions/CIK{cik:010d}.json"
SUBS_FILE_URL = "https://data.sec.gov/submissions/{name}"


# ------------------------------------------------------------ time helpers (no tz database needed)
def _nth_sunday(year, month, n):
    d = dt.date(year, month, 1)
    return d + dt.timedelta(days=(6 - d.weekday()) % 7, weeks=n - 1)


def et_from_utc(u):
    """US Eastern time for a naive UTC datetime (DST: 2nd Sunday of March 02:00 -> 1st Sunday of November 02:00)."""
    start = dt.datetime.combine(_nth_sunday(u.year, 3, 2), dt.time(7, 0))
    end = dt.datetime.combine(_nth_sunday(u.year, 11, 1), dt.time(6, 0))
    return u + dt.timedelta(hours=-4 if start <= u < end else -5)


def next_business_day(d):
    d += dt.timedelta(days=1)
    while d.weekday() >= 5:
        d += dt.timedelta(days=1)
    return d


def reaction_date(filing_date, accepted_utc):
    """Session in which the market reacts to an earnings 8-K."""
    if not accepted_utc:
        return filing_date
    try:
        et = et_from_utc(dt.datetime.strptime(accepted_utc[:19], "%Y-%m-%dT%H:%M:%S"))
    except ValueError:
        return filing_date
    day = et.date()
    if et.time() >= dt.time(16, 0):
        day = next_business_day(day)
    elif day.weekday() >= 5:
        day = next_business_day(day)
    return day.isoformat()


# ------------------------------------------------------------ parsing
def extract_events(block, since):
    """Reaction dates for 8-K filings with Item 2.02 from a submissions 'recent' block or an older-files block."""
    forms, items = block.get("form", []), block.get("items", [])
    fdates, acc = block.get("filingDate", []), block.get("acceptanceDateTime", [])
    out = []
    for i in range(min(len(forms), len(items), len(fdates))):
        if forms[i] == "8-K" and "2.02" in (items[i] or "").split(",") and fdates[i] >= since:
            out.append(reaction_date(fdates[i], acc[i] if i < len(acc) else None))
    return out


def fetch_events(cik, since, get):
    main = get(SUBS_URL.format(cik=cik))
    if not main:
        return None
    events = extract_events(main.get("filings", {}).get("recent", {}), since)
    for f in main.get("filings", {}).get("files", []):
        if f.get("filingTo", "9999") >= since:           # older filings live in extra files
            older = get(SUBS_FILE_URL.format(name=f["name"]))
            if older:
                events += extract_events(older, since)
    return sorted(set(events))


# ------------------------------------------------------------ network
class RateLimiter:
    def __init__(self, per_sec):
        self.gap, self.lock, self.next = 1.0 / per_sec, threading.Lock(), 0.0

    def wait(self):
        with self.lock:
            now = time.monotonic()
            t = max(now, self.next)
            self.next = t + self.gap
        if t > now:
            time.sleep(t - now)


def make_getter(user_agent, limiter, tries=4):
    def get(url):
        for i in range(tries):
            limiter.wait()
            try:
                req = urllib.request.Request(url, headers={"User-Agent": user_agent})
                with urllib.request.urlopen(req, timeout=30) as r:
                    return json.loads(r.read().decode("utf-8", "replace"))
            except urllib.error.HTTPError as e:
                if e.code == 404:
                    return None
                if e.code in (403, 429, 500, 502, 503, 504):
                    time.sleep(2.0 * (i + 1))
                    continue
                raise
            except Exception:
                time.sleep(1.5 * (i + 1))
        return None
    return get


def resolve_user_agent(flag, config_path):
    ua = flag or os.environ.get("SEC_USER_AGENT")
    if not ua and os.path.exists(config_path):
        try:
            ua = json.load(open(config_path)).get("sec_user_agent")
        except Exception:
            pass
    if not ua or "@" not in ua:
        raise SystemExit('SEC requires identification. Use --user-agent "Your Name you@example.com" '
                         '(or set SEC_USER_AGENT, or "sec_user_agent" in trader/config.json).')
    return ua


def save(path, obj):
    tmp = path + ".tmp"
    with open(tmp, "w") as f:
        json.dump(obj, f)
    os.replace(tmp, path)


def run(symbols, cik_of, since, get, out_path, existing=None, workers=4, progress=None, save_every=200):
    state = existing or {"events": {}, "no_cik": [], "since": since}
    state["since"] = since
    todo = [s for s in symbols if s not in state["events"] and s not in state["no_cik"]]
    lock, done = threading.Lock(), [0]

    def work(s):
        cik = cik_of.get(s)
        if cik is None:
            return s, "NOCIK"
        try:
            return s, fetch_events(cik, since, get)
        except Exception:
            return s, "ERR"

    with ThreadPoolExecutor(max_workers=workers) as ex:
        for s, ev in ex.map(work, todo):
            with lock:
                if ev == "NOCIK":
                    state["no_cik"].append(s)
                elif ev not in ("ERR", None):
                    state["events"][s] = ev
                done[0] += 1
                if done[0] % save_every == 0:
                    save(out_path, state)
                    if progress:
                        progress(done[0], len(todo))
    save(out_path, state)
    return state, len(todo)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out-dir", default="trader")
    ap.add_argument("--user-agent")
    ap.add_argument("--since", help="earliest filing date, YYYY-MM-DD (default: about 6 years ago)")
    ap.add_argument("--limit", type=int)
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--refresh", action="store_true")
    a = ap.parse_args()
    ua = resolve_user_agent(a.user_agent, os.path.join(a.out_dir, "config.json"))
    uni = os.path.join(a.out_dir, "universe.txt")
    if not os.path.exists(uni):
        raise SystemExit("Run scan.py universe first (needs trader/universe.txt).")
    symbols = [s.strip() for s in open(uni) if s.strip()]
    if a.limit:
        symbols = symbols[:a.limit]
    since = a.since or (dt.date.today() - dt.timedelta(days=6 * 365)).isoformat()
    out = os.path.join(a.out_dir, "earnings.json")
    existing = None
    if os.path.exists(out) and not a.refresh:
        try:
            existing = json.load(open(out))
        except Exception:
            existing = None
    get = make_getter(ua, RateLimiter(8))
    tick = get(TICKERS_URL)
    if not tick:
        raise SystemExit("Could not download the SEC ticker list (check your connection and user-agent).")
    cik_of = {v["ticker"].upper(): int(v["cik_str"]) for v in tick.values()}
    t0 = time.time()
    state, n = run(symbols, cik_of, since, get, out, existing, a.workers,
                   lambda i, n: print("  ...%d/%d (%.0fs)" % (i, n, time.time() - t0), file=sys.stderr))
    have = sum(1 for s in symbols if state["events"].get(s))
    print("fetched %d symbols this run | with earnings dates: %d of %d | no SEC CIK: %d | since %s" % (
        n, have, len(symbols), len(state["no_cik"]), since))
    print("wrote", out)


if __name__ == "__main__":
    main()
