#!/usr/bin/env python3
"""Earnings + company-moves watch list for what the paper and live books hold. RESEARCH ONLY (Addendum 22). Stdlib only.

  py earnings_watch.py                  # needs corp_events.py output (trader/events8k.json, trader/xbrl_eps.json)
  py earnings_watch.py --asof 2026-12-14 --books res_spx_h,res_etf_w,live

For each held stock: the last earnings report session, an ESTIMATED next one (last report + the median gap between its
last four reports; companies announce the real date 2-4 weeks ahead, so confirm with the broker or the company), the
last earnings surprise (SUE), and any company-move 8-K filed in the last 30 days. Writes trader/events/watch.md.
It never changes an order or a holding: it is a log, so that the forward record can later be checked against Addendum 22.
"""
import argparse, datetime as dt, json, os, statistics, sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import event_study as es

NAMES = {it: fam for fam, its in es.MOVES.items() for it in its}


def holdings(out_dir, books):
    """{symbol: [book, ...]} from trader/paper/state.json ports and trader/live/state.json."""
    held = {}
    p = os.path.join(out_dir, "paper", "state.json")
    if os.path.exists(p):
        ports = json.load(open(p)).get("ports", {})
        for bk in books:
            for s, q in ports.get(bk, {}).get("sh", {}).items():
                if q > 0:
                    held.setdefault(s, []).append(bk)
    p = os.path.join(out_dir, "live", "state.json")
    if "live" in books and os.path.exists(p):
        for s, q in json.load(open(p)).get("sh", {}).items():
            if q > 0:
                held.setdefault(s, []).append("live")
    return held


def next_report(dates, asof):
    """(last report session <= asof, estimated next session) from sorted earnings dates, or (None, None)."""
    past = [d for d in dates if d <= asof]
    if not past:
        return None, None
    last = past[-1]
    days = [(es._d(b) - es._d(a)).days for a, b in zip(past, past[1:])][-4:]
    days = [g for g in days if 60 <= g <= 120]            # quarterly cadence; ignore re-filings and missed quarters
    if not days:
        return last, None
    nxt = es._d(last) + dt.timedelta(days=int(statistics.median(days)))
    while nxt.weekday() >= 5:
        nxt += dt.timedelta(days=1)
    return last, nxt.isoformat()


def watch(held, items8k, eps, cik_of, asof, recent_days=30):
    out = []
    lo = (es._d(asof) - dt.timedelta(days=recent_days)).isoformat()
    for s in sorted(held):
        rows = items8k.get(s, [])
        earn = sorted(d for d, its in rows if "2.02" in its.split(","))
        last, nxt = next_report(earn, asof)
        series = eps.get(str(cik_of.get(s)))
        sue = es.sue_at(series, last) if (series and last) else None
        moves = []
        for d, its in rows:
            if lo <= d <= asof and "2.02" not in its.split(","):
                fams = sorted({NAMES[i] for i in its.split(",") if i in NAMES})
                if fams:
                    moves.append("%s %s" % (d, "+".join(f[2:] if f.startswith("m_") else f for f in fams)))
        days_to = (es._d(nxt) - es._d(asof)).days if nxt else None
        out.append({"symbol": s, "books": ",".join(held[s]), "last_report": last or "", "next_est": nxt or "",
                    "days_to_next": "" if days_to is None else days_to, "last_sue": "" if sue is None else round(sue, 2),
                    "recent_moves": "; ".join(moves)})
    out.sort(key=lambda r: (r["days_to_next"] == "", r["days_to_next"] if r["days_to_next"] != "" else 0, r["symbol"]))
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out-dir", default="trader")
    ap.add_argument("--asof", default=dt.date.today().isoformat())
    ap.add_argument("--books", default="res_spx_h,res_etf_w,live")
    a = ap.parse_args(argv)
    p8 = os.path.join(a.out_dir, "events8k.json")
    if not os.path.exists(p8):
        raise SystemExit("No trader/events8k.json: run skills/balanced-scanner/scripts/corp_events.py first.")
    items8k = json.load(open(p8)).get("events", {})
    eps, cik_of = {}, {}
    pe = os.path.join(a.out_dir, "xbrl_eps.json")
    if os.path.exists(pe):
        js = json.load(open(pe))
        eps, cik_of = js.get("eps", {}), js.get("cik_of", {})
    held = holdings(a.out_dir, a.books.split(","))
    rows = watch(held, items8k, eps, cik_of, a.asof)
    L = ["# Earnings + company-moves watch, %s (RESEARCH ONLY: nothing here changes an order)" % a.asof, "",
         "Next dates are ESTIMATES from each company's past cadence. SUE = last EPS surprise vs a year earlier (+2 or more = big beat).",
         "Funds and foreign filers have no 8-K history and show blanks.", "",
         "| Stock | Held in | Last report | Next (est.) | Days | Last SUE | Company moves, last 30 days |",
         "|---|---|---|---|---|---|---|"]
    for r in rows:
        L.append("| %s | %s | %s | %s | %s | %s | %s |" % (r["symbol"], r["books"], r["last_report"], r["next_est"], r["days_to_next"],
                                                         r["last_sue"], r["recent_moves"]))
    od = os.path.join(a.out_dir, "events")
    os.makedirs(od, exist_ok=True)
    path = os.path.join(od, "watch.md")
    with open(path, "w", encoding="utf-8") as f:
        f.write("\n".join(L) + "\n")
    soon = [r for r in rows if r["days_to_next"] != "" and 0 <= r["days_to_next"] <= 14]
    print("%d held stocks; %d with an estimated report in the next 14 days -> %s" % (len(rows), len(soon), path))


if __name__ == "__main__":
    main()
