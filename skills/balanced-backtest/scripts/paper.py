#!/usr/bin/env python3
"""Paper trading for the monthly momentum strategies (no real orders, ever). Python 3.8+, standard library only.

Each month, after the close on the LAST trading day of the month:
  py skills\\balanced-scanner\\scripts\\scan.py scan --range 5y   # refresh the price cache (keep 5y: the backtest needs it)
  py skills\\balanced-backtest\\scripts\\paper.py rebalance   # new picks -> trader/paper/picks_<date>.csv (filled at the next open)
Any day after that (at least the day after a rebalance, and at each month end before rebalancing):
  py skills\\balanced-scanner\\scripts\\scan.py scan --range 5y
  py skills\\balanced-backtest\\scripts\\paper.py update      # fills pending orders at that open, marks to the latest close
  py skills\\balanced-backtest\\scripts\\paper.py status      # one line per strategy vs the S&P 500 (no data needed)

Strategies (same rules as the backtest, PREREGISTERED.md): l500_vol (baseline), l500_spx (idle cash in the S&P, Addendum 7 pass),
l500_combo (S&P + 35% vol target + top-40 hold buffer; the higher-risk option), l500_combo40 (the same holding 40 names), res_spx (residual momentum + l500_spx rules), res_etf_w (res_spx with 40 sector/country/commodity/bond ETFs in the ranking, rebalanced weekly: 'paper.py rebalance --weekly'; Addendum 21 candidate), res_spx_h (res_spx rebalanced twice a month: also run 'paper.py rebalance --mid' after the close on the last trading day on or before the 15th; Addendum 18 candidate). "^GSPC" rows stand for an S&P 500 index fund. Each starts with $10,000 of paper money;
the S&P 500 benchmark buys the index at the same first open. Fills at the next session's open, 0.05% cost per side, fractional shares.
State: trader/paper/state.json. History: trader/paper/ledger.csv (one row per update). Not financial advice.
"""
import argparse, bisect, csv, datetime as dt, json, math, os, sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import backtest as bt
import momentum as mo

ALL = ["l500_vol", "l500_spx", "l500_combo", "l500_combo40", "res_spx", "res_spx_h", "res_etf_w"]
# Addendum 21 candidate: these ETFs compete with the 500 stocks in res_etf_w's ranking (cache files <TICKER>.json; auto.py downloads them)
ETFS = ("XLK XLF XLE XLV XLI XLY XLP XLU XLB XLRE XLC SMH IGV XBI KRE ITB XOP GDX QQQ IWM MDY EFA EEM VGK EWJ EWZ EWG EWU EWT EWY "
        "INDA FXI GLD SLV USO DBC TLT IEF HYG TIP").split()      # res_spx: residual momentum (Addendum 8 pass)
STRATS = list(ALL)       # active ones; set "paper_strategies": [...] in trader/config.json to turn strategies on or off


def active_strategies(out_dir):
    cp = os.path.join(out_dir, "config.json")
    if os.path.exists(cp):
        try:
            want = json.load(open(cp)).get("paper_strategies")
        except Exception:
            want = None
        if want:
            bad = [n for n in want if n not in ALL]
            if bad:
                raise SystemExit("unknown paper_strategies in trader/config.json: %s (choose from %s)" % (", ".join(bad), ", ".join(ALL)))
            return [n for n in ALL if n in want]
    return list(ALL)   # l500_combo40: the same with 40 names (exploratory, Addendum 8)


def paths(out_dir):
    pd = os.path.join(out_dir, "paper")
    os.makedirs(pd, exist_ok=True)
    return pd, os.path.join(pd, "state.json"), os.path.join(pd, "ledger.csv")


def load_state(sp, equity):
    if os.path.exists(sp):
        st = json.load(open(sp))
        for n in STRATS:                                   # a strategy switched on later starts with fresh paper money
            if n not in st["ports"]:
                st["ports"][n] = {"cash": st["equity0"], "sh": {}, "traded": 0.0, "costs": 0.0}
                print("note: %s switched on; it starts with $%.0f at the next rebalance" % (n, st["equity0"]))
        return st
    return {"created": dt.date.today().isoformat(), "equity0": equity, "spx_units": None, "pending": None, "last_mark": None,
            "ports": {n: {"cash": equity, "sh": {}, "traded": 0.0, "costs": 0.0} for n in STRATS}}


def save_state(sp, st):
    tmp = sp + ".tmp"
    with open(tmp, "w") as f:
        json.dump(st, f, indent=1)
    os.replace(tmp, sp)


def to_port(d, slip):
    p = mo.Port(d["cash"], slip)
    p.sh, p.traded, p.costs = dict(d["sh"]), d["traded"], d["costs"]
    p.basis, p.realized = {k: list(v) for k, v in d.get("basis", {}).items()}, {k: list(v) for k, v in d.get("realized", {}).items()}
    return p


def from_port(p):
    return {"cash": p.cash, "sh": p.sh, "traded": p.traded, "costs": p.costs, "basis": p.basis, "realized": p.realized}


def load_index(cache):
    try:
        return mo.scan.fetch_bars(bt.INDEX_SYMBOL, cache, cache_hours=12, rng="5y")   # keep 5 years: the backtests share this file
    except Exception:
        try:
            return mo.scan.fetch_bars(bt.INDEX_SYMBOL, cache, cache_hours=24 * 3650)
        except Exception:
            return None


def load(out_dir):
    uni, cache = os.path.join(out_dir, "universe.txt"), os.path.join(out_dir, "cache")
    if not os.path.exists(uni) or not os.path.isdir(cache):
        raise SystemExit("Run scan.py universe and scan.py scan first (needs trader/universe.txt and trader/cache).")
    data = bt.load_data(uni, cache)
    sp = os.path.join(out_dir, "sectors.json")
    if os.path.exists(sp):
        mo.SECTORS.update(json.load(open(sp)).get("sector", {}))
    ref = max(data, key=lambda s: (data[s]["d"][-1], len(data[s]["d"])))   # most recent bar first: a stale file must not cut the calendar
    for t in ETFS:                                         # held and priced like stocks, but kept out of the stock-only rankings
        p = os.path.join(cache, t + ".json")
        if os.path.exists(p):
            try:
                b = json.load(open(p))
                if len(b.get("d", [])) >= 100: data[t] = b
            except ValueError:
                pass
    idx = load_index(cache)
    if idx:
        data[mo.SPX] = idx
    return data, data[ref]["d"], idx


def picks(data, cal, asof, slip, top=20, idx=None):
    """Target weights per strategy at the close of `asof`, exactly as the backtest computes them."""
    e = cal.index(asof)
    full, data = data, {k: v for k, v in data.items() if k not in ETFS}
    sim = cal[max(0, e - 160):e + 1]                       # a short run of the backtest gives mom20_l500's recent daily curve
    _, curves, _, _, _ = mo.run(data, idx, sim, 10000.0, slip, top)
    curve = [10000.0] + curves["mom20_l500"]
    scale, scale35 = mo.vol_scale(curve), mo.vol_scale(curve, mo.A7["l500_combo"][0])
    snap, dv = mo.snapshot(data, asof), mo.dollar_volumes(data, asof)
    base = mo.targets_for("mom_l500", snap, top, True, dv)
    big = sorted(snap, key=lambda x: -dv.get(x[0], 0.0))[:mo.LARGE_N]
    ranked = [x[0] for x in sorted(big, key=lambda x: -x[1])]
    has_spx = mo.SPX in data
    out = {"l500_vol": {s: w * scale for s, w in base.items()},
           "l500_spx": dict({s: w * scale for s, w in base.items()}, **({mo.SPX: 1 - scale} if has_spx and scale < 1 else {})),
           "l500_combo": {"buffer": ranked[:mo.BUFFER_N + top], "scale": scale35, "spx": has_spx, "top": top},
           "res_spx": res_targets(data, idx, asof, [x[0] for x in big], top, mo.vol_scale([10000.0] + curves["res_l500"]), has_spx),
           "res_spx_h": None,
           "l500_combo40": {"buffer": ranked[:mo.BUFFER_N + 2 * top], "scale": scale35, "spx": has_spx, "top": 2 * top}}
    out["res_spx_h"] = dict(out["res_spx"])
    etfs = [t for t in ETFS if t in full and len(full[t]["d"]) > 300 and full[t]["d"][-1] >= asof]
    out["res_etf_w"] = res_targets(full, idx, asof, [x[0] for x in big] + etfs, top, mo.vol_scale([10000.0] + curves["res_l500"]), has_spx)
    return out, (scale, scale35), dict(snap)


def res_targets(data, idx, asof, names, top, scale, has_spx):
    if not idx:
        raise SystemExit("res_spx needs the S&P 500 in the cache (trader/cache/%5EGSPC.json)")
    rs = mo.residual_scores(data, idx, asof, names)
    pick = sorted(rs, key=lambda s: -rs[s])[:top]
    tg = {s: scale / len(pick) for s in pick}
    if has_spx and scale < 1:
        tg[mo.SPX] = 1 - scale
    return tg


def cmd_rebalance(a):
    pd, sp, _ = paths(a.out_dir)
    data, cal, idx = load(a.out_dir)
    asof = a.asof or cal[-1]
    if asof not in cal:
        raise SystemExit("--asof %s is not a trading day in the cache" % asof)
    st = load_state(sp, a.equity)
    if st["pending"]:
        if asof <= st["pending"]["signal_date"]:
            raise SystemExit("Orders from %s are still pending: run 'paper.py update' after the next session first." % st["pending"]["signal_date"])
        print("note: replacing the unfilled %s signal with %s" % (st["pending"]["signal_date"], asof))
    if st["last_mark"] and st["last_mark"] < asof:
        print("note: last update was %s; run 'paper.py update' first so the ledger is current" % st["last_mark"])
    tg, scale, mom = picks(data, cal, asof, a.slippage_pct / 100.0, idx=idx)
    if a.mid or a.weekly:                                  # mid-month / week-end: only those strategies trade
        keep = ({"res_spx_h"} if a.mid else set()) | ({"res_etf_w"} if a.weekly else set())
        tg = {n: (tg[n] if n in keep else None) for n in tg}
    st["pending"] = {"signal_date": asof, "targets": tg, "scale": list(scale)}
    save_state(sp, st)
    fp = os.path.join(pd, "picks_%s%s%s.csv" % ("mid_" if a.mid else "", "week_" if a.weekly else "", asof))
    with open(fp, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["strategy", "symbol", "sector", "weight", "dollars_per_10k", "momentum_12_1", "last_close"])
        for n in [x for x in ("l500_vol", "l500_spx", "res_spx", "res_spx_h", "res_etf_w") if x in STRATS and tg.get(x)]:
            for s, wt in sorted(tg[n].items(), key=lambda x: -x[1]):
                w.writerow([n, s, mo.SECTORS.get(s, ""), round(wt, 4), round(10000 * wt, 2), round(mom.get(s, 0.0), 4), mo.px_close(data[s], asof)])
        held = set(st["ports"].get("l500_combo", {}).get("sh", {}))
        for i, s in enumerate(tg["l500_combo"]["buffer"][:mo.BUFFER_N] if tg.get("l500_combo") and ("l500_combo" in STRATS or "l500_combo40" in STRATS) else []):
            w.writerow(["l500_combo rank %d%s" % (i + 1, " (held: kept)" if s in held else ""), s, mo.SECTORS.get(s, ""), "", "",
                        round(mom.get(s, 0.0), 4), mo.px_close(data[s], asof)])
    sc, sc35 = scale
    if a.mid or a.weekly:
        print("signal %s for %s only -> %s (filled at the next open by 'paper.py update')" % (asof, ", ".join(sorted(keep)), fp)); return
    print("signal %s | stocks %.0f%% (l500_vol, l500_spx; the rest is cash / the S&P) | l500_combo stocks %.0f%%, rest S&P" % (asof, 100 * sc, 100 * sc35))
    print("picks -> %s  (filled at the next session's open by 'paper.py update'; holdings_<date>.csv shows the result)" % fp)


def mark(data, idx, st, t):
    vals = {n: to_port(st["ports"][n], 0.0).value(data, t) for n in st["ports"]}
    spx = None
    if idx and st["spx_units"]:
        spx = st["spx_units"] * mo.px_close(idx, t)
    return vals, spx


def cmd_update(a):
    pd, sp, lp = paths(a.out_dir)
    data, cal, idx = load(a.out_dir)
    st = load_state(sp, a.equity)
    slip = a.slippage_pct / 100.0
    t = cal[-1]
    pend = st["pending"]
    if pend:
        k = bisect.bisect_right(cal, pend["signal_date"])
        if k >= len(cal):
            print("orders from %s wait for the next session (cache ends %s)" % (pend["signal_date"], t))
        else:
            u = cal[k]
            for n in STRATS:
                p = to_port(st["ports"][n], slip)
                tg = pend["targets"].get(n)
                if tg is None:
                    continue
                if "buffer" in tg:
                    p.buffer_rebalance(data, u, pend["signal_date"], tg["buffer"], tg.get("top", 20), tg["scale"], tg["spx"] and mo.SPX in data)
                else:
                    p.rebalance(data, u, pend["signal_date"], tg)
                st["ports"][n] = from_port(p)
            with open(os.path.join(pd, "holdings_%s.csv" % u), "w", newline="") as f:
                w = csv.writer(f)
                w.writerow(["strategy", "symbol", "sector", "shares", "fill_price", "dollars"])
                for n in STRATS:
                    for s, q in sorted(st["ports"][n]["sh"].items()):
                        px = mo.px_open(data[s], u)
                        w.writerow([n, s, mo.SECTORS.get(s, ""), round(q, 4), px, round(q * px, 2) if px else ""])
                    w.writerow([n, "CASH", "", "", "", round(st["ports"][n]["cash"], 2)])
            if st["spx_units"] is None and idx:
                i = bisect.bisect_left(idx["d"], u)
                if i < len(idx["d"]) and idx["d"][i] == u:
                    st["spx_units"] = st["equity0"] / idx["o"][i]
                    st["start"] = u
            st["pending"] = None
            print("filled the %s orders at the %s open" % (pend["signal_date"], u))
    if st.get("start") is None:
        save_state(sp, st)
        print("nothing held yet: run 'paper.py rebalance' after a month-end close")
        return
    redo = st.get("last_mark") == t and not pend         # same day again (e.g. an earlier intraday run): replace that ledger row
    vals, spx = mark(data, idx, st, t)
    st["last_mark"] = t
    st["last_values"] = vals
    st["last_spx"] = spx
    save_state(sp, st)
    new = not os.path.exists(lp)
    if not new:                                            # a strategy added later: widen the ledger, old rows get blanks
        rows = list(csv.reader(open(lp)))
        if rows and rows[0] != ["date"] + ALL + ["spx"]:
            old = rows[0]
            with open(lp, "w", newline="") as f:
                w = csv.writer(f); w.writerow(["date"] + ALL + ["spx"])
                for r in rows[1:]:
                    d = dict(zip(old, r)); w.writerow([d.get(c, "") for c in ["date"] + ALL + ["spx"]])
    if redo and os.path.exists(lp):
        rows = list(csv.reader(open(lp)))
        if len(rows) > 1 and rows[-1][0] == t:
            with open(lp, "w", newline="") as f:
                csv.writer(f).writerows(rows[:-1])
    with open(lp, "a", newline="") as f:
        w = csv.writer(f)
        if new:
            w.writerow(["date"] + ALL + ["spx"])
        w.writerow([t] + [round(vals[n], 2) if n in vals else "" for n in ALL] + [round(spx, 2) if spx else ""])
    print_status(st)


def print_status(st):
    e0 = st["equity0"]
    print("paper since %s, marked %s (start $%.0f each)" % (st.get("start"), st.get("last_mark"), e0))
    for n in ALL:
        v = st.get("last_values", {}).get(n)
        if v is not None:
            print("  %-13s $%10.2f  %+6.1f%%  holdings %d%s" % (n, v, 100 * (v / e0 - 1), len(st["ports"][n]["sh"]),
                                                             "" if n in STRATS else "  (off: held, not rebalanced)"))
    if st.get("last_spx"):
        print("  %-13s $%10.2f  %+6.1f%%" % ("S&P 500", st["last_spx"], 100 * (st["last_spx"] / e0 - 1)))
    if st.get("pending"):
        print("  pending orders from %s (run update after the next session)" % st["pending"]["signal_date"])


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("command", choices=["rebalance", "update", "status"])
    ap.add_argument("--asof", help="rebalance: signal date (default: last date in the cache)")
    ap.add_argument("--mid", action="store_true", help="rebalance: mid-month signal for res_spx_h only (first trading day after the 15th, after the close)")
    ap.add_argument("--weekly", action="store_true", help="rebalance: week-end signal for res_etf_w only (last trading day of the week, after the close)")
    ap.add_argument("--equity", type=float, default=10000.0)
    ap.add_argument("--slippage-pct", type=float, default=0.05)
    ap.add_argument("--out-dir", default="trader")
    a = ap.parse_args(argv)
    STRATS[:] = active_strategies(a.out_dir)
    if a.command == "rebalance":
        cmd_rebalance(a)
    elif a.command == "update":
        cmd_update(a)
    else:
        st = load_state(paths(a.out_dir)[1], a.equity)
        print_status(st)


if __name__ == "__main__":
    main()
