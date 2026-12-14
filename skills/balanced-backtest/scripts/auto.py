#!/usr/bin/env python3
"""Daily paper-trading run for the GitHub job (or by hand after the close). No real orders, ever. Python 3.8+.

  py skills\\balanced-backtest\\scripts\\auto.py            # after scan.py has refreshed the price cache

1. paper.py update   (fills pending orders at today's open, marks to today's close)
2. dips.py scan      (shadow dip log with headlines)
   ratings.py track   (research only: analyst actions on held stocks -> trader/ratings/digest.md; Fridays also the top 500 + study)
3. on the last trading day on or before the 15th: paper.py rebalance --mid   (res_spx_h only)
   on the last trading day of each week:         paper.py rebalance --weekly (res_etf_w only; both flags can combine)
   on the last trading day of the month:          paper.py rebalance         (all strategies)
4. orders.py mark every day, and orders.py plan after a signal for the live strategy (trader/live/config.json): the GitHub job
   turns trader/live/ISSUE.md into a GitHub issue so you get notified.
Does nothing in step 3 if the cache does not end today (a holiday, or Yahoo not updated yet).
"""
import datetime as dt, json, os, subprocess, sys

HERE = os.path.dirname(os.path.abspath(__file__))
# NYSE full-day closures (update yearly)
HOLIDAYS = {"2026-01-01", "2026-01-19", "2026-02-16", "2026-04-03", "2026-05-25", "2026-06-19", "2026-07-03", "2026-09-07",
            "2026-11-26", "2026-12-25", "2027-01-01", "2027-01-18", "2027-02-15", "2027-03-26", "2027-05-31", "2027-06-18",
            "2027-07-05", "2027-09-06", "2027-11-25", "2027-12-24"}


def trading(d):
    return d.weekday() < 5 and d.isoformat() not in HOLIDAYS


def next_trading(d):
    d += dt.timedelta(days=1)
    while not trading(d):
        d += dt.timedelta(days=1)
    return d


def run(*args):
    print("$ " + " ".join(args), flush=True)
    return subprocess.call([sys.executable, os.path.join(HERE, args[0])] + list(args[1:]))


def main():
    out = "trader"
    ny = dt.datetime.utcnow() - dt.timedelta(hours=5)
    if trading(ny.date()) and (ny.hour, ny.minute) < (16, 15) and "--force" not in sys.argv:
        print("market still open (New York %s): run after 4:15 pm ET, or pass --force" % ny.strftime("%H:%M")); return 0
    sys.path.insert(0, HERE)
    import momentum as mo, paper
    import backtest as bt
    try:                                                    # fresh S&P bars (paper.py itself only refetches after 12 hours)
        mo.scan.fetch_bars(bt.INDEX_SYMBOL, os.path.join(out, "cache"), cache_hours=2, rng="5y")
    except Exception as ex:
        print("S&P 500 not refreshed: %s" % ex)
    fund = json.load(open(os.path.join(out, "live", "config.json"))).get("fund", "VOO") if os.path.exists(os.path.join(out, "live", "config.json")) else "VOO"
    for t in list(paper.ETFS) + [fund]:                                    # res_etf_w ranks these too; scan.py only downloads single stocks
        try:
            mo.scan.fetch_bars(t, os.path.join(out, "cache"), cache_hours=2, rng="5y")
        except Exception as ex:
            print("ETF %s not refreshed: %s" % (t, ex))
    rc = run("paper.py", "update")
    run("dips.py", "scan")
    ny_day = (dt.datetime.utcnow() - dt.timedelta(hours=5)).date()
    run("ratings.py", "track", "--scope", "all" if ny_day.weekday() == 4 else "held")   # research only: analyst actions on held stocks
    idx = json.load(open(os.path.join(out, "cache", "%5EGSPC.json")))
    last = dt.date.fromisoformat(idx["d"][-1])
    today = (dt.datetime.utcnow() - dt.timedelta(hours=5)).date()       # New York date (close enough after 4 pm ET)
    run("orders.py", "mark")                                 # the real-money book, valued at today's close
    if last != today or not trading(today):
        print("cache ends %s, today %s: no rebalance check" % (last, today)); return rc
    nxt = next_trading(today)
    if nxt.month != today.month:
        rc = run("paper.py", "rebalance")                   # month-end: every strategy
    else:
        flags = (["--mid"] if today.day <= 15 < nxt.day else []) + (["--weekly"] if nxt.isocalendar()[1] != today.isocalendar()[1] else [])
        if not flags:
            return rc
        rc = run("paper.py", "rebalance", *flags)
    run("orders.py", "plan")                                 # real-money orders when the live strategy has a new signal
    return rc


if __name__ == "__main__":
    sys.exit(main())
