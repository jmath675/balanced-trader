#!/usr/bin/env python3
"""Buy-the-dip analyzer (pre-registered: PREREGISTERED.md, Addendum 11). SHADOW ONLY: it never feeds the paper tracker. Python 3.8+.

  py dips.py backtest              # history: trader/dips/report.txt, equity.csv, events.csv
  py dips.py scan                  # today: log new dips + their latest headlines -> trader/dips/log.csv (run after scan.py)
  py dips.py review                # forward score of everything logged so far (20-session return vs the S&P)

Crash-dip paper log (Addendum 26, forward test of the dipsweep.py winner): `scan` also logs any top-500 stock whose close fell 25%+
over the last 3 sessions to trader/dips/crash_log.csv (one per stock per 40 sessions); `review` scores each after 40 sessions vs
the S&P (time exit, and the sell-on-recovery-to-the-pre-dip-close variant).

Event at a close t (top 500 stocks by 50-day dollar volume, price >= $5): the stock fell 10%+ over the last 5 sessions.
  dip_leader: ... and it ranks in the top 100 of those 500 on residual momentum at the last month-end (a leader that dipped);
  dip_any:    ... any of the 500 (control: does the momentum filter matter?).
Trade: buy at the next open, sell at the close 20 sessions later; 10 slots of 10% each; idle money in the S&P; one event per stock per
20 sessions; 0.05% per side. Headlines (Yahoo Finance RSS) are logged going forward only: no free news history exists to backtest them.
Not financial advice.
"""
import argparse, bisect, csv, datetime as dt, json, os, statistics as S, sys, xml.etree.ElementTree as ET

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import backtest as bt
import momentum as mo

DROP, LOOK, HOLD, SLOTS, LEADERS = -0.10, 5, 20, 10, 100
RSS = "https://feeds.finance.yahoo.com/rss/2.0/headline?s={t}&region=US&lang=en-US"


CRASH_DROP, CRASH_LOOK, CRASH_HOLD = -0.25, 3, 40


def ret_n(b, t, n):
    """Close-to-close return over the last n sessions ending at t (None if t is not a bar or history is short)."""
    end = bisect.bisect_right(b["d"], t)
    if end < n + 1 or b["d"][end - 1] != t:
        return None
    return b["c"][end - 1] / b["c"][end - 1 - n] - 1


def crash_events(data, t, names, cal, recent):
    """[(symbol, 3-session return, pre-dip close)] for closes 25%+ below 3 sessions earlier; skips stocks logged in the last 40 sessions.
    recent = {symbol: last logged date}."""
    out, k = [], bisect.bisect_right(cal, t)
    for s in names:
        r = ret_n(data[s], t, CRASH_LOOK)
        if r is None or r > CRASH_DROP:
            continue
        last = recent.get(s)
        if last and k - bisect.bisect_right(cal, last) < CRASH_HOLD:
            continue
        b = data[s]
        out.append((s, r, b["c"][bisect.bisect_right(b["d"], t) - 1 - CRASH_LOOK]))
    return out


def crash_score(b, idx, cal, date, pre):
    """(time-exit excess, recover-exit excess) vs the S&P for a crash dip logged at `date`; None until 40 sessions have passed."""
    k = bisect.bisect_right(cal, date)
    if k + CRASH_HOLD - 1 >= len(cal):
        return None
    o, io = mo.px_open(b, cal[k]), mo.px_open(idx, cal[k])
    if not o or not io:
        return None
    days = cal[k:k + CRASH_HOLD]
    ex = days[-1]
    for d in days:
        c = mo.px_close(b, d)
        if c is not None and c >= pre:
            ex = d
            break
    xs = []
    for e in (days[-1], ex):
        c, ic = mo.px_close(b, e), mo.px_close(idx, e)
        xs.append((c / o - 1) - (ic / io - 1))
    return tuple(xs)


def ret5(b, t):
    end = bisect.bisect_right(b["d"], t)
    if end < LOOK + 1 or b["d"][end - 1] != t:
        return None
    return b["c"][end - 1] / b["c"][end - 1 - LOOK] - 1


def universe(data, t):
    snap, dv = mo.snapshot(data, t), mo.dollar_volumes(data, t)
    return [x[0] for x in sorted(snap, key=lambda x: -dv.get(x[0], 0.0))[:mo.LARGE_N]]


def leaders(data, idx, t, names):
    rs = mo.residual_scores(data, idx, t, names)
    return set(sorted(rs, key=lambda s: -rs[s])[:LEADERS])


def load(out_dir):
    data = bt.load_data(os.path.join(out_dir, "universe.txt"), os.path.join(out_dir, "cache"))
    idx = mo.scan.fetch_bars(bt.INDEX_SYMBOL, os.path.join(out_dir, "cache"), cache_hours=24 * 3650)
    return data, idx


def events_on(data, t, names, lead, last_evt, k):
    out = []
    for s in names:
        r = ret5(data[s], t)
        if r is not None and r <= DROP and k - last_evt.get(s, -10**9) >= HOLD:
            out.append((s, r, s in lead))
    return out


def cmd_backtest(a):
    data, idx = load(a.out_dir)
    cal = [d for d in idx["d"] if a.start <= d <= a.end]
    slip = a.slippage_pct / 100.0
    sims = {n: {"spx": a.equity / idx["c"][bisect.bisect_left(idx["d"], cal[0])], "pos": [], "curve": []} for n in ("dip_leader", "dip_any")}
    last_evt = {"dip_leader": {}, "dip_any": {}}
    evlog, names, lead = [], [], set()
    pc = lambda b, d: mo.px_close(b, d)
    for k, t in enumerate(cal):
        if k == 0 or cal[k - 1][:7] != t[:7] or not names:
            m_end = cal[k - 1] if k else t
            names = universe(data, m_end)
            lead = leaders(data, idx, m_end, names)
        ix_o, ix_c = mo.px_open(idx, t), pc(idx, t)
        for n, sm in sims.items():
            keep = []
            for p in sm["pos"]:                                   # exits at the close
                if p["exit"] == k:
                    px = pc(data[p["s"]], t)
                    sm["spx"] += p["q"] * px * (1 - slip) / ix_c * (1 - slip)
                else:
                    keep.append(p)
            sm["pos"] = keep
            for p in sm.get("todo", []):                          # entries at the open
                po = mo.px_open(data[p[0]], t)
                if po is None or len(sm["pos"]) >= SLOTS:
                    continue
                eq = sm["spx"] * ix_o + sum(q["q"] * (mo.px_open(data[q["s"]], t) or pc(data[q["s"]], t)) for q in sm["pos"])
                amt = min(eq / SLOTS, sm["spx"] * ix_o)
                sm["spx"] -= amt / ix_o
                sm["pos"].append({"s": p[0], "q": amt * (1 - slip) * (1 - slip) / po, "exit": min(k + HOLD - 1, len(cal) - 1)})
            sm["todo"] = []
            sm["curve"].append(sm["spx"] * ix_c + sum(p["q"] * pc(data[p["s"]], t) for p in sm["pos"]))
        if k < len(cal) - 1:
            for s, r, is_lead in events_on(data, t, names, lead, {}, k):
                for n in ("dip_any",) + (("dip_leader",) if is_lead else ()):
                    if k - last_evt[n].get(s, -10**9) >= HOLD:
                        last_evt[n][s] = k
                        sims[n]["todo"].append((s, r))
                        e = k + 1
                        x = None
                        if e + HOLD - 1 < len(cal):
                            o, c1 = mo.px_open(data[s], cal[e]), pc(data[s], cal[e + HOLD - 1])
                            io, ic = mo.px_open(idx, cal[e]), pc(idx, cal[e + HOLD - 1])
                            if o and c1 and io and ic:
                                x = (c1 / o - 1) - (ic / io - 1)
                        evlog.append([n, t, s, round(r, 4), x])
    od = os.path.join(a.out_dir, "dips")
    os.makedirs(od, exist_ok=True)
    dates = cal
    bench = [a.equity * pc(idx, d) / pc(idx, cal[0]) for d in dates]
    lines = ["BUY-THE-DIP BACKTEST, Addendum 11 (shadow) | %s -> %s | 5-day drop <= %d%%, hold %d sessions, %d slots" % (
        cal[0], cal[-1], int(100 * DROP), HOLD, SLOTS),
        "%-11s %8s %7s %8s | events | avg 20-session excess vs S&P [95%% interval by month] hit rate" % ("strategy", "return", "Sharpe", "maxDD")]
    verdict = {}
    for n, sm in list(sims.items()) + [("S&P 500", {"curve": bench})]:
        sg = mo.seg(dates[1:], sm["curve"][1:], sm["curve"][0], None, None)
        tail = ""
        if n in sims:
            xs = [(e[1][:7], e[4]) for e in evlog if e[0] == n and e[4] is not None]
            months = {}
            for m, x in xs:
                months.setdefault(m, []).append(x)
            ci = mo.mx.boot_mean([S.mean(v) for v in months.values()], 2000, 1) if months else None
            mean = S.mean(x for _, x in xs) if xs else 0
            tail = "%5d | %+.2f%% [%+.2f%%, %+.2f%%] %d%%" % (len(xs), 100 * mean, 100 * ci["lo"], 100 * ci["hi"], 100 * sum(x > 0 for _, x in xs) / len(xs)) if ci else ""
            verdict[n] = (ci, sg)
        lines.append("%-11s %7.1f%% %7.2f %7.1f%% | %s" % (n, 100 * sg["ret"], sg["sharpe"], 100 * sg["dd"], tail))
    bsg = mo.seg(dates[1:], bench[1:], bench[0], None, None)
    ci, sg = verdict["dip_leader"]
    ok = ci and ci["lo"] > 0 and sg["sharpe"] > bsg["sharpe"]
    lines.append("dip_leader pass (event interval above zero AND Sharpe above the S&P): %s" % ("PASS" if ok else "NOT PASSED"))
    open(os.path.join(od, "report.txt"), "w").write("\n".join(lines) + "\n")
    with open(os.path.join(od, "events.csv"), "w", newline="") as f:
        w = csv.writer(f); w.writerow(["rule", "date", "ticker", "drop_5d", "excess_20d"]); w.writerows(evlog)
    with open(os.path.join(od, "equity.csv"), "w", newline="") as f:
        w = csv.writer(f); w.writerow(["date", "dip_leader", "dip_any", "spx_scaled"])
        for i, d in enumerate(dates):
            w.writerow([d, round(sims["dip_leader"]["curve"][i], 2), round(sims["dip_any"]["curve"][i], 2), round(bench[i], 2)])
    print("\n".join(lines))


def headlines(t, n=3):
    try:
        root = ET.fromstring(mo.scan.http_get(RSS.format(t=t)))
        return " | ".join((i.findtext("pubDate") or "")[5:16] + " " + (i.findtext("title") or "") for i in root.iter("item"))[:400] if root is not None else ""
    except Exception as ex:
        return "(headlines unavailable: %s)" % type(ex).__name__


def cmd_scan(a):
    data, idx = load(a.out_dir)
    t = max(b["d"][-1] for b in data.values())
    cal = idx["d"]
    m_end = [d for d in cal if d < t[:7] + "-01"][-1]
    names = universe(data, m_end)
    lead = leaders(data, idx, m_end, names)
    od = os.path.join(a.out_dir, "dips"); os.makedirs(od, exist_ok=True)
    lp = os.path.join(od, "log.csv")
    seen = set()
    if os.path.exists(lp):
        seen = {(r["date"], r["ticker"]) for r in csv.DictReader(open(lp))}
    new = [(s, r, l) for s, r, l in events_on(data, t, names, lead, {}, 0) if (t, s) not in seen]
    with open(lp, "a", newline="") as f:
        w = csv.writer(f)
        if not seen:
            w.writerow(["date", "ticker", "drop_5d", "leader", "sector", "headlines"])
        for s, r, l in sorted(new, key=lambda x: x[1]):
            w.writerow([t, s, round(r, 4), "yes" if l else "no", mo.SECTORS.get(s, ""), headlines(s)])
    print("%s: %d new dips logged (%d leaders) -> %s" % (t, len(new), sum(1 for x in new if x[2]), lp))
    cp = os.path.join(od, "crash_log.csv")
    recent, have = {}, os.path.exists(cp)
    if have:
        for r in csv.DictReader(open(cp)):
            recent[r["ticker"]] = max(recent.get(r["ticker"], ""), r["date"])
    crash = [x for x in crash_events(data, t, names, cal, recent) if recent.get(x[0]) != t]
    with open(cp, "a", newline="") as f:
        w = csv.writer(f)
        if not have:
            w.writerow(["date", "ticker", "drop_3d", "pre_dip_close", "leader", "sector", "headlines"])
        for s, r, pre in sorted(crash, key=lambda x: x[1]):
            w.writerow([t, s, round(r, 4), round(pre, 4), "yes" if s in lead else "no", mo.SECTORS.get(s, ""), headlines(s)])
    print("%s: %d crash dips (25%%+ in 3 sessions) logged -> %s" % (t, len(crash), cp))
    for s, r, l in sorted(new, key=lambda x: x[1])[:10]:
        print("  %-6s %+.1f%% %s" % (s, 100 * r, "LEADER" if l else ""))


def cmd_review(a):
    data, idx = load(a.out_dir)
    lp = os.path.join(a.out_dir, "dips", "log.csv")
    if not os.path.exists(lp):
        raise SystemExit("nothing logged yet: run 'dips.py scan' after each price refresh")
    cal, res = idx["d"], {}
    for r in csv.DictReader(open(lp)):
        k = bisect.bisect_right(cal, r["date"])
        if k + HOLD - 1 >= len(cal) or r["ticker"] not in data:
            continue
        b = data[r["ticker"]]
        o, c1, io, ic = mo.px_open(b, cal[k]), mo.px_close(b, cal[k + HOLD - 1]), mo.px_open(idx, cal[k]), mo.px_close(idx, cal[k + HOLD - 1])
        if o and c1 and io and ic:
            res.setdefault("leader" if r["leader"] == "yes" else "other", []).append((c1 / o - 1) - (ic / io - 1))
    for g, xs in res.items():
        print("%-7s %3d dips scored: avg 20-session excess vs S&P %+.2f%%, beat the S&P %d%%" % (g, len(xs), 100 * S.mean(xs), 100 * sum(x > 0 for x in xs) / len(xs)))
    if not res:
        print("no logged dip has 20 sessions of prices yet")
    cp = os.path.join(a.out_dir, "dips", "crash_log.csv")
    rows = list(csv.DictReader(open(cp))) if os.path.exists(cp) else []
    sc = [(r["date"], crash_score(data[r["ticker"]], idx, cal, r["date"], float(r["pre_dip_close"]))) for r in rows if r["ticker"] in data]
    sc = [(d, x) for d, x in sc if x]
    print("crash dips logged: %d, scored after 40 sessions: %d" % (len(rows), len(sc)))
    if sc:
        for i, lab in enumerate(("hold 40", "sell on recovery")):
            xs = [x[i] for _, x in sc]
            months = {}
            for d, x in sc:
                months.setdefault(d[:7], []).append(x[i])
            ci = mo.mx.boot_mean(xs, 2000, 1, list(months.values()))
            print("  %-16s avg excess vs S&P %+.2f%%, 95%% interval [%+.2f%%, %+.2f%%], beat the S&P %d%%" % (
                lab, 100 * S.mean(xs), 100 * ci["lo"], 100 * ci["hi"], 100 * sum(x > 0 for x in xs) / len(xs)))
        print("  Addendum 26 verdict needs 30+ scored dips: %s" % ("ready" if len(sc) >= 30 else "not yet (%d)" % len(sc)))


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("command", choices=["backtest", "scan", "review"])
    ap.add_argument("--out-dir", default="trader")
    ap.add_argument("--start", default="2022-11-30")
    ap.add_argument("--end", default="2026-11-20")
    ap.add_argument("--equity", type=float, default=10000.0)
    ap.add_argument("--slippage-pct", type=float, default=0.05)
    a = ap.parse_args(argv)
    sp = os.path.join(a.out_dir, "sectors.json")
    if os.path.exists(sp):
        mo.SECTORS.update(json.load(open(sp)).get("sector", {}))
    {"backtest": cmd_backtest, "scan": cmd_scan, "review": cmd_review}[a.command](a)


if __name__ == "__main__":
    main()
