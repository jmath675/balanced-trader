#!/usr/bin/env python3
"""Real-money order list for the live account (you place every order yourself; nothing here touches your broker). Python 3.8+.

  py orders.py plan      # after a signal: write trader/live/orders_<fill date>.md (+ ISSUE.md for the GitHub job) and
                         #   update trader/live/state.json as if you placed the orders at the next open
  py orders.py mark      # value the live book at the latest close -> trader/live/ledger.csv
  py orders.py show      # print the live book

Settings: trader/live/config.json ("strategy": which paper strategy to follow, "fund": the ticker that stands in for the paper
book's S&P 500 index (^GSPC), "start_cash", "min_order": skip trades smaller than this many dollars).
The live book: trader/live/state.json {"cash": dollars, "sh": {ticker: shares}}. If you trade differently from the list (a fill
price, a skipped order, a deposit), edit that file on GitHub so the next list starts from what you really hold.
Sells are given in shares (exact); buys in dollars (Robinhood dollar orders, fractional shares). Not financial advice.
"""
import argparse, bisect, csv, datetime as dt, json, os, sys
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import momentum as mo, paper

SPX = mo.SPX


def paths(out):
    d = os.path.join(out, "live"); os.makedirs(d, exist_ok=True)
    return d, os.path.join(d, "config.json"), os.path.join(d, "state.json"), os.path.join(d, "ledger.csv")


def load_cfg(cp):
    c = {"strategy": "res_spx_h", "fund": "VOO", "start_cash": 2000.0, "min_order": 5.0}
    if os.path.exists(cp): c.update(json.load(open(cp)))
    return c


def load_live(sp, cfg):
    return json.load(open(sp)) if os.path.exists(sp) else {"cash": float(cfg["start_cash"]), "sh": {}, "last_signal": None}


MAX_STALE_DAYS = 5                                          # a close older than this many calendar days before t is not used


def price(data, cache, s, t, problems=None):
    """Close on or before t. A missing or stale price is a REVIEW problem, never a silent stand-in (no later close, no guess)."""
    if s not in data:
        p = os.path.join(cache, s + ".json")
        if os.path.exists(p):
            data[s] = json.load(open(p))
    b = data.get(s)
    i = bisect.bisect_right(b["d"], t) - 1 if b else -1
    why = None
    if i < 0:
        why = "no price on or before %s" % t
    elif (dt.date.fromisoformat(t) - dt.date.fromisoformat(b["d"][i])).days > MAX_STALE_DAYS:
        why = "last close %s is more than %d days before %s" % (b["d"][i], MAX_STALE_DAYS, t)
    if why:
        if problems is None:
            raise SystemExit("REVIEW %s: %s" % (s, why))
        problems.append("%s: %s" % (s, why))
        return None
    return b["c"][i]


def value(live, data, cache, t, problems=None):
    px = {s: price(data, cache, s, t, problems) for s in live["sh"]}
    if any(v is None for v in px.values()):
        return None
    return live["cash"] + sum(q * px[s] for s, q in live["sh"].items())


def review(d, cfg, sig, problems):
    """Write a REVIEW notice instead of orders: the book is left untouched so the next run can retry."""
    body = ("Orders for the %s signal (%s) were NOT written: %d price problem(s). Nothing changed in state.json.\n\n" % (sig, cfg["strategy"], len(problems))
            + "\n".join("- " + p for p in problems)
            + "\n\nFix the price data (the daily job re-downloads it) and rerun `orders.py plan`. Do not trade on this signal until then.\n")
    open(os.path.join(d, "ISSUE.md"), "w").write("REVIEW: %s orders for the %s signal need a look\n" % (cfg["strategy"], sig) + body)
    print("REVIEW\n" + body)


def cmd_plan(a):
    d, cp, sp, _ = paths(a.out_dir); cfg = load_cfg(cp); live = load_live(sp, cfg)
    st = json.load(open(os.path.join(a.out_dir, "paper", "state.json")))
    pend = st.get("pending") or {}
    tg = (pend.get("targets") or {}).get(cfg["strategy"])
    if not tg:
        print("no new %s signal pending: nothing to plan" % cfg["strategy"]); return
    sig = pend["signal_date"]
    if live.get("last_signal") == sig:
        print("orders for the %s signal were already planned" % sig); return
    data, cal, idx = paper.load(a.out_dir); cache = os.path.join(a.out_dir, "cache")
    t = sig
    nxt = [x for x in cal if x > t]
    fill = nxt[0] if nxt else "the next market open"
    want = {(cfg["fund"] if s == SPX else s): w for s, w in tg.items()}
    problems = []
    for s in sorted(set(live["sh"]) | set(want)):
        price(data, cache, s, t, problems)
    if problems:
        review(d, cfg, sig, problems); return "REVIEW"
    total = value(live, data, cache, t)
    invest = total * 0.995                                  # leave ~0.5% as cash for price moves between close and open
    sells, buys = [], []
    for s in sorted(set(live["sh"]) | set(want)):
        px = price(data, cache, s, t); have = live["sh"].get(s, 0.0) * px; tgt = want.get(s, 0.0) * invest; diff = tgt - have
        if s not in want and live["sh"].get(s, 0):
            sells.append((s, live["sh"][s], have, True))
        elif diff <= -cfg["min_order"]:
            sells.append((s, -diff / px, -diff, False))
        elif diff >= cfg["min_order"]:
            buys.append((s, diff))
    for s, q, dollars, full in sells:                       # assume fills at the signal-day close (the list's estimate)
        live["sh"][s] = 0.0 if full else live["sh"][s] - q
        if live["sh"][s] <= 1e-9: live["sh"].pop(s)
        live["cash"] += dollars
    spend = sum(x for _, x in buys)
    scale = min(1.0, live["cash"] / spend) if spend > 0 else 1.0
    buys = [(s, x * scale) for s, x in buys]
    for s, x in buys:
        live["sh"][s] = live["sh"].get(s, 0.0) + x / price(data, cache, s, t); live["cash"] -= x
    live["last_signal"] = sig
    lines = ["Orders for %s (%s signal from the %s close), account about $%.0f" % (fill, cfg["strategy"], sig, total), "",
             "Place these shortly after the open (6:30 AM Pacific). SELLS FIRST, then buys.", "",
             "**Sell** (shares)" if sells else "**Sell:** nothing"]
    lines += ["- %s: %s (about $%.0f)" % (s, "SELL ALL" if full else "%.4f shares" % q, dollars) for s, q, dollars, full in sells]
    lines += ["", "**Buy** (dollar amount)" if buys else "**Buy:** nothing"]
    lines += ["- %s: $%.2f" % (s, x) for s, x in sorted(buys, key=lambda b: -b[1])]
    lines += ["", "If any order fills differently or you skip one, edit `trader/live/state.json` so the next list starts from what you hold.",
              "%s stands in for the paper book's S&P 500 index. Not financial advice; you place every order." % cfg["fund"]]
    body = "\n".join(lines) + "\n"
    open(os.path.join(d, "orders_%s.md" % fill), "w").write(body)
    open(os.path.join(d, "ISSUE.md"), "w").write("Orders for %s: %d sells, %d buys\n" % (fill, len(sells), len(buys)) + body)
    json.dump(live, open(sp, "w"), indent=1)
    print(body)


def cmd_mark(a):
    d, cp, sp, lp = paths(a.out_dir); cfg = load_cfg(cp); live = load_live(sp, cfg)
    data, cal, idx = paper.load(a.out_dir); t = cal[-1]
    problems = []
    v = value(live, data, os.path.join(a.out_dir, "cache"), t, problems)
    if v is None:
        print("REVIEW: live book not marked for %s (%s)" % (t, "; ".join(problems))); return "REVIEW"
    rows = list(csv.reader(open(lp))) if os.path.exists(lp) else [["date", "live_value", "cash"]]
    rows = [r for r in rows if r[0] != t] + [[t, round(v, 2), round(live["cash"], 2)]]
    with open(lp, "w", newline="") as f: csv.writer(f).writerows(rows)
    if not os.path.exists(sp): json.dump(live, open(sp, "w"), indent=1)
    print("live book %s: $%.2f (cash $%.2f, %d positions)" % (t, v, live["cash"], len(live["sh"])))


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("command", choices=["plan", "mark", "show"]); ap.add_argument("--out-dir", default="trader")
    a = ap.parse_args(argv)
    if a.command == "plan": cmd_plan(a)
    elif a.command == "mark": cmd_mark(a)
    else:
        d, cp, sp, _ = paths(a.out_dir); print(json.dumps(load_live(sp, load_cfg(cp)), indent=1))


if __name__ == "__main__":
    main()
