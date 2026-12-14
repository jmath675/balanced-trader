#!/usr/bin/env python3
"""Score every paper signal against the S&P 500, per strategy and per action (idea borrowed from TradingAgents' memory log). Python 3.8+.

  py signal_score.py                  # reads trader/paper/picks_*.csv -> trader/signal_score/report.txt + signals.csv
  py signal_score.py --horizons 5,21

Each picks file is one signal at the close of the date in its name. For every strategy and stock:
  buy  = picked now, not in that strategy's previous picks;  keep = picked both times;  drop = in the previous picks, not now.
Entry = the next session's open (when paper.py fills), exit = the close H sessions later; alpha = stock return minus the S&P
(^GSPC) over the same open->close. A buy/keep is right when alpha > 0, a drop when alpha < 0. A signal whose H sessions have not
traded yet is PENDING, never scored early. This is an evaluation of decisions, not a portfolio simulation: no sizes, costs or taxes.
"""
import argparse, bisect, csv, glob, json, os, re, sys
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)

INDEX = "^GSPC"
NAME = re.compile(r"^picks_(?:(?:mid|week)_)?(\d{4}-\d{2}-\d{2})\.csv$")
RANK = re.compile(r" rank \d+$")                                # l500_combo writes its ranked buffer as "l500_combo rank N"


def read_signals(paper_dir):
    """[(date, strategy, {symbols})] in date order, one entry per strategy per picks file."""
    out = {}
    for p in glob.glob(os.path.join(paper_dir, "picks_*.csv")):
        m = NAME.match(os.path.basename(p))
        if not m:
            continue
        for r in csv.DictReader(open(p)):
            if r["symbol"].startswith("^"):
                continue
            strat = RANK.sub("_ranked", r["strategy"])
            out.setdefault((m.group(1), strat), set()).add(r["symbol"])
    return sorted((d, s, syms) for (d, s), syms in out.items())


def actions(signals):
    """[(date, strategy, symbol, action)] with buy/keep/drop against the strategy's previous signal."""
    prev, rows = {}, []
    for d, strat, syms in signals:
        before = prev.get(strat)
        for s in sorted(syms):
            rows.append((d, strat, s, "keep" if before and s in before else "buy"))
        for s in sorted((before or set()) - syms):
            rows.append((d, strat, s, "drop"))
        prev[strat] = syms
    return rows


def load(cache, sym, memo):
    if sym not in memo:
        p = os.path.join(cache, sym + ".json")
        if not os.path.exists(p) and sym == INDEX:
            p = os.path.join(cache, "%5EGSPC.json")
        memo[sym] = json.load(open(p)) if os.path.exists(p) else None
    return memo[sym]


def window_return(b, d, h):
    """Open of the session after d -> close h sessions later (the entry session counts as 1). None if not traded yet."""
    if not b:
        return None
    i = bisect.bisect_right(b["d"], d)
    j = i + h - 1
    if i >= len(b["d"]) or j >= len(b["d"]):
        return None
    return b["c"][j] / b["o"][i] - 1, b["d"][i], b["d"][j]


def score(rows, cache, horizons):
    memo, out = {}, []
    idx = load(cache, INDEX, memo)
    for d, strat, s, act in rows:
        rec = {"date": d, "strategy": strat, "symbol": s, "action": act}
        for h in horizons:
            r, ix = window_return(load(cache, s, memo), d, h), window_return(idx, d, h)
            if r is None or ix is None or (r[1], r[2]) != (ix[1], ix[2]):
                rec["alpha_%d" % h] = ""                                     # pending (or dates do not line up)
                continue
            a = r[0] - ix[0]
            rec["alpha_%d" % h] = round(a, 5)
        out.append(rec)
    return out


def summarize(recs, horizons):
    lines = ["Signal scores vs the S&P 500 (entry next open; right = alpha > 0 for buy/keep, < 0 for drop)", ""]
    groups = sorted({(r["strategy"], r["action"]) for r in recs})
    for h in horizons:
        lines.append("%d sessions" % h)
        lines.append("  %-12s %-5s %6s %8s %8s %8s" % ("strategy", "act", "scored", "pending", "right", "mean_a"))
        for strat, act in groups:
            g = [r for r in recs if r["strategy"] == strat and r["action"] == act]
            al = [r["alpha_%d" % h] for r in g if r["alpha_%d" % h] != ""]
            sign = -1 if act == "drop" else 1
            right = "%.0f%%" % (100 * sum(a * sign > 0 for a in al) / len(al)) if al else "-"
            mean = "%+.2f%%" % (100 * sum(al) / len(al)) if al else "-"
            lines.append("  %-12s %-5s %6d %8d %8s %8s" % (strat, act, len(al), len(g) - len(al), right, mean))
        lines.append("")
    lines.append("Small samples: a few signals say little. Compare with a strategy's own past, not with a single month.")
    return lines


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out-dir", default="trader"); ap.add_argument("--horizons", default="5,21")
    a = ap.parse_args(argv)
    horizons = [int(x) for x in a.horizons.split(",")]
    recs = score(actions(read_signals(os.path.join(a.out_dir, "paper"))), os.path.join(a.out_dir, "cache"), horizons)
    d = os.path.join(a.out_dir, "signal_score"); os.makedirs(d, exist_ok=True)
    with open(os.path.join(d, "signals.csv"), "w", newline="") as f:
        w = csv.DictWriter(f, ["date", "strategy", "symbol", "action"] + ["alpha_%d" % h for h in horizons])
        w.writeheader(); w.writerows(recs)
    lines = summarize(recs, horizons)
    open(os.path.join(d, "report.txt"), "w").write("\n".join(lines) + "\n")
    print("\n".join(lines))


if __name__ == "__main__":
    main()
