#!/usr/bin/env python3
"""One-time, tax-aware review of an existing account before it follows the live strategy (offline; never places orders). Python 3.8+.

  python3 portfolio.py --lots lots.csv --picks ../../../trader/paper/picks_week_2026-12-04.csv [--cash 0] [--other-holdings XYZ,ABC]
                       [--asof YYYY-MM-DD] [--st-rate 0.32] [--lt-rate 0.188] [--lt-wait-days 45] [--strategy res_etf_w] [--fund VOO]
                       [--out trader/live/portfolio_review.md]

lots.csv: symbol, quantity, cost_basis (total $ of the lot), acquired (YYYY-MM-DD), price (per share now) [, account (default main)].
Each lot is labelled STRONG (symbol is a current pick; ^GSPC -> --fund) or WEAK, then HOLD / SELL / WAIT (for the long-term date).
Long-term = held more than a year (asof > acquired + 365 days). Writes a markdown review and prints it: summary, per-symbol table,
WAIT list, sells (shares) then buys (dollars), plan tax vs "sell everything" tax. Estimates only, check wash sales yourself.
Not financial advice.
"""
import argparse, csv, datetime as dt, os, sys

SPX = "^GSPC"
FUND_FRAC = 0.995                                           # keep a sliver of cash, as the live book does
TOL = 5.0                                                   # dollars: trim above target by more, skip orders under this


def load_lots(path):
    lots = []
    with open(path, newline="") as f:
        for i, r in enumerate(csv.DictReader(f), 2):
            try:
                lots.append({"symbol": r["symbol"].strip().upper(), "qty": float(r["quantity"]), "basis": float(r["cost_basis"]),
                             "acquired": dt.date.fromisoformat(r["acquired"].strip()), "price": float(r["price"]),
                             "account": (r.get("account") or "").strip() or "main"})
            except (KeyError, ValueError, AttributeError) as e:
                raise SystemExit("%s line %d: bad lot (%s)" % (path, i, e))
    return lots


def load_picks(path, strategy="res_etf_w", fund="VOO"):
    """{symbol: weight} for one strategy, ^GSPC mapped to the fund."""
    w = {}
    with open(path, newline="") as f:
        for r in csv.DictReader(f):
            if r["strategy"] == strategy:
                s = fund if r["symbol"] == SPX else r["symbol"].strip().upper()
                w[s] = w.get(s, 0.0) + float(r["weight"])
    if not w:
        raise SystemExit("no rows for strategy %s in %s" % (strategy, path))
    return w


def is_lt(acquired, asof):
    return asof > acquired + dt.timedelta(days=365)


def days_to_lt(acquired, asof):
    return max(0, (acquired + dt.timedelta(days=366) - asof).days)


def lot_tax(gain, lt, st_rate, lt_rate):
    return gain * (lt_rate if lt else st_rate)


def classify(lots, picks, asof, st_rate=0.32, lt_rate=0.188, lt_wait_days=45, other=(), fund="VOO"):
    """One dict per lot: the lot plus value, gain, lt, tax, status, action, flags, wait_date, tax_saved."""
    other = {s.strip().upper() for s in other if s.strip()}
    out = []
    for l in lots:
        c = dict(l)
        c["value"] = l["qty"] * l["price"]
        c["gain"] = c["value"] - l["basis"]
        c["lt"] = is_lt(l["acquired"], asof)
        c["tax"] = lot_tax(c["gain"], c["lt"], st_rate, lt_rate)
        c["days_to_lt"] = days_to_lt(l["acquired"], asof)
        c["flags"], c["wait_date"], c["tax_saved"] = [], None, 0.0
        if l["symbol"] in picks:
            c["status"], c["action"] = "STRONG", "HOLD"
        else:
            c["status"] = "WEAK"
            if c["gain"] < 0:
                c["action"] = "SELL"
                if l["symbol"] in other or l["symbol"] == fund:
                    c["flags"].append("wash-sale risk")
            elif not c["lt"] and 0 < c["days_to_lt"] <= lt_wait_days:
                c["action"] = "WAIT"
                c["wait_date"] = asof + dt.timedelta(days=c["days_to_lt"])
                c["tax_saved"] = c["gain"] * (st_rate - lt_rate)
            else:
                c["action"] = "SELL"
        out.append(c)
    return out


def tax_summary(cl):
    st = sum(c["gain"] for c in cl if not c["lt"])
    lt = sum(c["gain"] for c in cl if c["lt"])
    return {"st_gain": st, "lt_gain": lt, "tax": sum(c["tax"] for c in cl), "proceeds": sum(c["value"] for c in cl)}


def plan(lots, picks, asof, cash=0.0, st_rate=0.32, lt_rate=0.188, lt_wait_days=45, other=(), fund="VOO"):
    cl = classify(lots, picks, asof, st_rate, lt_rate, lt_wait_days, other, fund)
    value = sum(c["value"] for c in cl) + cash
    sells = [c for c in cl if c["action"] == "SELL"]
    trims, sold = [], []                                     # trims: partial sells of STRONG lots above target
    for c in sells:
        sold.append({"symbol": c["symbol"], "account": c["account"], "shares": c["qty"], "dollars": c["value"], "gain": c["gain"],
                     "tax": c["tax"], "lt": c["lt"], "kind": "sell", "flags": c["flags"]})
    target = {s: w * value * FUND_FRAC for s, w in picks.items()}
    held = {}
    for c in cl:
        if c["action"] != "SELL":
            held[c["symbol"]] = held.get(c["symbol"], 0.0) + c["value"]
    for s, t in sorted(target.items()):
        cur = held.get(s, 0.0)
        if cur > t + TOL:
            need = cur - t
            for c in sorted((c for c in cl if c["symbol"] == s and c["action"] == "HOLD"), key=lambda c: -c["basis"] / c["qty"]):
                if need <= 1e-9:
                    break
                d = min(need, c["value"])
                f = d / c["value"]
                trims.append({"symbol": s, "account": c["account"], "shares": c["qty"] * f, "dollars": d, "gain": c["gain"] * f,
                              "tax": c["tax"] * f, "lt": c["lt"], "kind": "trim", "flags": []})
                need -= d
            held[s] = t
    avail = cash + sum(x["dollars"] for x in sold + trims)
    want = {s: t - held.get(s, 0.0) for s, t in target.items() if t - held.get(s, 0.0) >= TOL}
    tot = sum(want.values())
    k = min(1.0, avail / tot) if tot > 0 else 1.0
    buys = [{"symbol": s, "dollars": d * k} for s, d in sorted(want.items()) if d * k >= TOL]
    sa = tax_summary(cl)
    pl = {"st_gain": sum(x["gain"] for x in sold + trims if not x["lt"]), "lt_gain": sum(x["gain"] for x in sold + trims if x["lt"]),
          "tax": sum(x["tax"] for x in sold + trims), "proceeds": sum(x["dollars"] for x in sold + trims)}
    return {"lots": cl, "value": value, "cash": cash, "target": target, "sells": sold + trims, "buys": buys, "scale": k,
            "waits": [c for c in cl if c["action"] == "WAIT"], "plan": pl, "sell_all": sa,
            "unrealized": tax_summary(cl), "asof": asof}


def by_symbol(cl):
    g = {}
    for c in cl:
        g.setdefault(c["symbol"], []).append(c)
    rows = []
    for s, ls in sorted(g.items()):
        v, b = sum(c["value"] for c in ls), sum(c["basis"] for c in ls)
        lt = sum(c["value"] for c in ls if c["lt"]) / v if v else 0
        acts = sorted({c["action"] for c in ls})
        flags = sorted({f for c in ls for f in c["flags"]})
        rows.append({"symbol": s, "shares": sum(c["qty"] for c in ls), "value": v, "gain": v - b, "pct": (v - b) / b * 100 if b else 0.0,
                     "mix": "ST %d%% / LT %d%%" % (round(100 - lt * 100), round(lt * 100)), "status": ls[0]["status"],
                     "action": "/".join(acts), "flags": ", ".join(flags)})
    return rows


def report(p, args_note=""):
    u, pl, sa = p["unrealized"], p["plan"], p["sell_all"]
    L = ["# Portfolio review as of %s" % p["asof"], "",
         "Account value $%.2f (cash $%.2f). Estimates only; not financial advice." % (p["value"], p["cash"]), "",
         "## Summary", "",
         "- Unrealized gain: ST $%.2f, LT $%.2f" % (u["st_gain"], u["lt_gain"]),
         "- Proposed plan: realizes ST $%.2f, LT $%.2f; est. tax $%.2f (negative = savings)" % (pl["st_gain"], pl["lt_gain"], pl["tax"]),
         "- SELL EVERYTHING today: proceeds $%.2f; ST $%.2f, LT $%.2f; est. tax $%.2f" % (sa["proceeds"], sa["st_gain"], sa["lt_gain"], sa["tax"]),
         "- Plan saves $%.2f of tax vs selling everything" % (sa["tax"] - pl["tax"])]
    if p["scale"] < 1:
        L.append("- Buys scaled to %.0f%% (not enough cash after sells; WAIT lots stay invested)" % (p["scale"] * 100))
    L += ["", "## Holdings", "", "| symbol | shares | value | gain $ | gain % | ST/LT | strength | action | flags |", "|---|---|---|---|---|---|---|---|---|"]
    for r in by_symbol(p["lots"]):
        L.append("| %s | %.4f | %.2f | %.2f | %.1f%% | %s | %s | %s | %s |" % (r["symbol"], r["shares"], r["value"], r["gain"], r["pct"],
                                                                        r["mix"], r["status"], r["action"], r["flags"]))
    L += ["", "## WAIT (short-term gains close to long-term)", ""]
    L += ["- %s %s (%s): wait until %s, tax saved $%.2f" % (c["symbol"], "%.4f sh" % c["qty"], c["account"], c["wait_date"], c["tax_saved"])
          for c in p["waits"]] or ["- none"]
    L += ["", "## Sells (shares)", ""]
    L += ["- %s %s %.4f sh (~$%.2f, %s gain $%.2f, tax $%.2f)%s" % (x["kind"].upper(), x["symbol"], x["shares"], x["dollars"],
                                                                 "LT" if x["lt"] else "ST", x["gain"], x["tax"],
                                                                 " [%s]" % ", ".join(x["flags"]) if x["flags"] else "") + " acct " + x["account"]
          for x in p["sells"]] or ["- none"]
    L += ["", "## Buys (dollars, after sells)", ""]
    L += ["- BUY %s $%.2f" % (b["symbol"], b["dollars"]) for b in p["buys"]] or ["- none"]
    return "\n".join(L) + "\n"


def main(argv=None):
    a = argparse.ArgumentParser(description="Tax-aware review of an existing account against the live picks (offline).")
    a.add_argument("--lots", required=True)
    a.add_argument("--picks", required=True)
    a.add_argument("--strategy", default="res_etf_w")
    a.add_argument("--fund", default="VOO")
    a.add_argument("--asof", default=dt.date.today().isoformat())
    a.add_argument("--st-rate", type=float, default=0.32)
    a.add_argument("--lt-rate", type=float, default=0.188)
    a.add_argument("--lt-wait-days", type=int, default=45)
    a.add_argument("--cash", type=float, default=0.0)
    a.add_argument("--other-holdings", default="")
    a.add_argument("--out", default="trader/live/portfolio_review.md")
    o = a.parse_args(argv)
    asof = dt.date.fromisoformat(o.asof)
    p = plan(load_lots(o.lots), load_picks(o.picks, o.strategy, o.fund), asof, o.cash, o.st_rate, o.lt_rate, o.lt_wait_days,
             o.other_holdings.split(","), o.fund)
    md = report(p)
    d = os.path.dirname(o.out)
    if d:
        os.makedirs(d, exist_ok=True)
    open(o.out, "w").write(md)
    print(md)


if __name__ == "__main__":
    main()
