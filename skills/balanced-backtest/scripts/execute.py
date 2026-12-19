#!/usr/bin/env python3
"""Paper-only execution of the res_etf_w picks at Alpaca. Python 3.8+.

  python execute.py check --broker alpaca|public     # show account, cash, equity, positions
  python execute.py run --broker alpaca|public [--picks PATH] [--submit] [--max-order 1000] [--min-order 5]
Dry run (default) prints the plan and writes trader/live/<broker>/plan_<signal>.md. --submit works only on Alpaca PAPER;
Public is dry run only (no orders are ever sent to Public in this version).
"""
import argparse, csv, datetime as dt, glob, json, os, re, sys
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import broker as bk, orders

ROOT = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
STRATEGY = "res_etf_w"
HAIRCUT = 0.995
POLL_SECONDS = 60


def find_picks(trader):
    fs = sorted(glob.glob(os.path.join(trader, "paper", "picks_week_*.csv")))
    return fs[-1] if fs else None


def signal_date(path):
    m = re.search(r"picks_week_(\d{4}-\d{2}-\d{2})", os.path.basename(path))
    return m.group(1) if m else os.path.basename(path)


def load_targets(path, fund="VOO"):
    w, px = {}, {}
    for r in csv.DictReader(open(path)):
        if r["strategy"] != STRATEGY: continue
        s = fund if r["symbol"] == "^GSPC" else r["symbol"]
        w[s] = w.get(s, 0.0) + float(r["weight"]); px[s] = float(r["last_close"])
    return w, px


def plan_orders(positions, last_prices, cash, equity, targets, min_order, max_order):
    """-> {"sells": [(sym, qty, dollars, full)], "buys": [(sym, dollars)], "review": [str]}. Any review entry = send nothing."""
    sells, buys, review = [], [], []
    invest = equity * HAIRCUT
    for s in sorted(set(positions) | set(targets)):
        have_q = positions.get(s, 0.0)
        px = last_prices.get(s)
        if not px or px <= 0:
            review.append("%s: no usable price" % s); continue
        diff = targets.get(s, 0.0) * invest - have_q * px
        if s not in targets:
            if have_q > 0 and have_q * px >= min_order: sells.append((s, have_q, have_q * px, True))
        elif diff <= -min_order:
            sells.append((s, min(have_q, -diff / px), -diff, False))
        elif diff >= min_order:
            buys.append((s, diff))
    avail = cash + sum(d for _, _, d, _ in sells)
    spend = sum(d for _, d in buys)
    if spend > avail > 0 or (spend > 0 and avail <= 0):
        k = max(avail, 0.0) / spend
        buys = [(s, d * k) for s, d in buys if d * k >= min_order]
    for s, _, d, _ in sells:
        if d > max_order: review.append("%s sell $%.2f is above max-order $%.0f" % (s, d, max_order))
    for s, d in buys:
        if d > max_order: review.append("%s buy $%.2f is above max-order $%.0f" % (s, d, max_order))
    return {"sells": sells, "buys": buys, "review": review}


def render(plan, sig, acct, submit, label="Alpaca paper"):
    L = ["%s plan for the %s signal (%s), equity $%.2f, cash $%.2f" % (label, sig, "SUBMIT" if submit else "dry run", acct["equity"], acct["cash"]), ""]
    if plan["review"]:
        L += ["REVIEW: nothing will be sent."] + ["- " + r for r in plan["review"]] + [""]
    L.append("Sells:" if plan["sells"] else "Sells: none")
    L += ["- %s: %s (about $%.2f)" % (s, "ALL %.6f sh" % q if f else "%.6f sh" % q, d) for s, q, d, f in plan["sells"]]
    L.append("Buys:" if plan["buys"] else "Buys: none")
    L += ["- %s: $%.2f" % (s, d) for s, d in plan["buys"]]
    return "\n".join(L) + "\n"


def wait_fill(b, oid, sleep):
    waited = 0
    while True:
        o = b.get_order(oid)
        if o.get("status") == "filled": return True
        if o.get("status") in ("canceled", "expired", "rejected") or waited >= POLL_SECONDS: return False
        sleep(2); waited += 2


def snapshot(b, adir, sig, n_orders, today):
    acct = b.account(); pos = b.positions()
    st = {"last_signal": sig, "positions": pos, "cash": acct["cash"], "equity": acct["equity"], "updated": today}
    json.dump(st, open(os.path.join(adir, "state.json"), "w"), indent=1)
    lp = os.path.join(adir, "ledger.csv"); new = not os.path.exists(lp)
    with open(lp, "a", newline="") as f:
        w = csv.writer(f)
        if new: w.writerow(["date", "equity", "cash", "n_orders", "signal"])
        w.writerow([today, "%.2f" % acct["equity"], "%.2f" % acct["cash"], n_orders, sig])


def public_ledger(adir, today, acct, n_planned, sig):
    """Append one row per date (a rerun on the same date replaces that row)."""
    lp = os.path.join(adir, "ledger.csv")
    head = ["date", "equity", "cash", "n_planned_orders", "signal"]
    rows = []
    if os.path.exists(lp):
        rows = [r for r in csv.reader(open(lp, newline="")) if r and r[0] != "date" and r[0] != today]
    rows.append([today, "%.2f" % acct["equity"], "%.2f" % acct["cash"], n_planned, sig])
    with open(lp, "w", newline="") as f:
        w = csv.writer(f); w.writerow(head); w.writerows(rows)


def cmd_check(a, env):
    try: b = bk.from_env(a.broker, env)
    except bk.BrokerError as e:
        print("SKIP: %s secrets not set" % a.broker if "not set" in str(e) else "ERROR: %s" % e)
        return 0 if "not set" in str(e) else 1
    try:
        if a.broker == "alpaca":
            ac = b.account(); pos = b.positions()
            print("alpaca %s: status %s, cash $%.2f, equity $%.2f" % ("paper" if b.paper else "LIVE", ac["status"], ac["cash"], ac["equity"]))
        else:
            accs = b.accounts()
            print("public accounts: %s" % ", ".join("%s (%s)" % ("..." + str(x.get("accountId"))[-4:], x.get("accountType")) for x in accs))
            aid = b.resolve_account()
            p = b.portfolio(aid); pos = p["positions"]
            print("public account ...%s: cash $%.2f, equity $%.2f" % (str(aid)[-4:], p["cash"], p["equity"]))
        for s, q in sorted(pos.items()): print("  %s %.6f" % (s, q))
    except (bk.BrokerError, KeyError) as e:
        print("ERROR: %s" % e); return 1
    return 0


def cmd_run(a, env, sleep=None, today=None):
    sleep = sleep or bk.SLEEP
    today = today or dt.datetime.utcnow().strftime("%Y-%m-%d")
    trader = a.out_dir
    if a.broker == "public" and a.submit:
        print("ERROR: Public live orders are not enabled in this version (dry run only)"); return 2
    adir = os.path.join(trader, "live", a.broker); os.makedirs(adir, exist_ok=True)
    try: b = bk.from_env(a.broker, env)
    except bk.BrokerError as e:
        if "not set" in str(e): print("SKIP: %s secrets not set" % a.broker); return 0
        print("ERROR: %s" % e); return 1
    if a.submit:
        if a.broker != "alpaca" or getattr(b, "paper", False) is not True:
            print("ERROR: --submit is allowed only on Alpaca paper trading; live trading is not allowed in this version"); return 2
        if os.path.exists(os.path.join(trader, "live", "KILL")):
            print("KILL file present: refusing to trade"); return 2
    picks = a.picks or find_picks(trader)
    if not picks or not os.path.exists(picks):
        print("ERROR: no picks file found"); return 1
    sig = signal_date(picks)
    sp = os.path.join(adir, "state.json")
    if a.submit and os.path.exists(sp) and json.load(open(sp)).get("last_signal") == sig:
        print("already traded this signal (%s)" % sig); return 0
    try:
        if a.submit and not b.clock_open():
            print("market is closed: not trading"); return 0
        cfg = orders.load_cfg(os.path.join(trader, "live", "config.json"))
        targets, prices = load_targets(picks, cfg.get("fund", "VOO"))
        acct = b.account(); pos, cur = b.positions(with_prices=True)
        for s, p in cur.items(): prices.setdefault(s, p)
        plan = plan_orders(pos, prices, acct["cash"], acct["equity"], targets, a.min_order, a.max_order)
        text = render(plan, sig, acct, a.submit, "Public dry-run" if a.broker == "public" else "Alpaca paper"); print(text)
        open(os.path.join(adir, "plan_%s.md" % sig), "w").write(text)
        if a.broker == "public":
            public_ledger(adir, today, acct, len(plan["sells"]) + len(plan["buys"]), sig)
        if plan["review"]:
            print("REVIEW"); return 1
        if not a.submit: return 0
        n = 0
        for s, q, d, full in plan["sells"]:
            o = b.place(s, "sell", qty=q, client_order_id="bt-%s-%s-sell" % (sig, s)); n += 1
            if not wait_fill(b, o["id"], sleep):
                print("ERROR: sell %s not filled within %ds; buys not sent" % (s, POLL_SECONDS)); snapshot(b, adir, None, n, today); return 1
        for s, d in plan["buys"]:
            b.place(s, "buy", notional=d, client_order_id="bt-%s-%s-buy" % (sig, s)); n += 1
        snapshot(b, adir, sig, n, today)
        print("submitted %d orders" % n)
    except bk.BrokerError as e:
        print("ERROR: %s" % e); return 1
    return 0


def main(argv=None, env=None, sleep=None):
    env = os.environ if env is None else env
    p = argparse.ArgumentParser(description=__doc__)
    sub = p.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("check"); c.add_argument("--broker", choices=["alpaca", "public"], required=True)
    r = sub.add_parser("run"); r.add_argument("--broker", choices=["alpaca", "public"], required=True)
    r.add_argument("--picks"); r.add_argument("--submit", action="store_true")
    r.add_argument("--max-order", type=float, default=1000.0); r.add_argument("--min-order", type=float, default=5.0)
    for x in (c, r): x.add_argument("--out-dir", default=os.path.join(ROOT, "trader"))
    a = p.parse_args(argv)
    return cmd_check(a, env) if a.cmd == "check" else cmd_run(a, env, sleep)


if __name__ == "__main__":
    sys.exit(main())
