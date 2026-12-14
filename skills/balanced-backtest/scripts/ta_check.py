#!/usr/bin/env python3
"""LLM-free check of the TradingAgents paper's backtest claims (Addendum 27). Python 3.8+.

  py ta_check.py                      # uses trader/cache; writes trader/ta_check/report.txt
  py ta_check.py --skip-base-rate     # T1-T3 only (three tickers, seconds)

T1 rebuild the paper's buy-and-hold baselines, T2 check its annualized returns against its cumulative returns,
T3 compare its returns with 10,000 random long/flat/short strategies and the perfect-foresight bound,
T4 base rate of "looks this good" 61-session windows across the top 500 stocks. Pass rules are in PREREGISTERED.md.
"""
import argparse, bisect, math, os, random, sys
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)

START, END, SESSIONS = "2024-01-02", "2024-03-28", 61
# Paper, Table 1: (CR %, ARR %, SR) for TradingAgents and the buy-and-hold CR %
PAPER = {"AAPL": {"cr": 26.62, "arr": 30.5, "sr": 8.21, "bh": -5.23},
         "GOOGL": {"cr": 24.36, "arr": 27.58, "sr": 6.39, "bh": 7.78},
         "AMZN": {"cr": 23.21, "arr": 24.90, "sr": 5.60, "bh": 17.1}}
N_RANDOM, SEED = 10000, 22
BASE_FROM, BASE_TO, BASE_STEP = "2022-11-30", "2026-11-20", 5


def sharpe(rets):
    if len(rets) < 2:
        return 0.0
    m = sum(rets) / len(rets)
    sd = math.sqrt(sum((r - m) ** 2 for r in rets) / (len(rets) - 1))
    return 0.0 if sd == 0 else m / sd * math.sqrt(252)


def cum(rets):
    v = 1.0
    for r in rets:
        v *= 1 + r
    return v - 1


def window_returns(b, start, end):
    """Daily close-to-close returns for sessions start..end (the first is the return INTO start+1)."""
    i, j = b["d"].index(start), b["d"].index(end)
    c = b["c"]
    return [c[k] / c[k - 1] - 1 for k in range(i + 1, j + 1)]


def percentile_rank(xs, x):
    xs = sorted(xs)
    return bisect.bisect_left(xs, x) / len(xs)


def random_strats(rets, n, rng):
    crs, srs = [], []
    for _ in range(n):
        pr = [rng.choice((-1, 0, 1)) * r for r in rets]
        crs.append(cum(pr)); srs.append(sharpe(pr))
    return crs, srs


def load_bars(cache, sym):
    import json
    p = os.path.join(cache, sym + ".json")
    if os.path.exists(p):
        b = json.load(open(p))
        if b.get("d") and b["d"][0] <= START:
            return b
    import momentum as mo                                     # not cached, or too short: download 5 years
    return mo.scan.fetch_bars(sym, cache, refresh=True, rng="5y")


def check_three(cache, lines):
    rng = random.Random(SEED)
    t1, t2, t3 = [], [], []
    lines += ["T1 buy-and-hold rebuild, T2 ARR consistency, T3 luck  (window %s .. %s, %s sessions)" % (START, END, SESSIONS), ""]
    for sym, p in PAPER.items():
        b = load_bars(cache, sym)
        if START not in b["d"] or END not in b["d"]:
            lines.append("%s: window not in cached bars (first %s, last %s)" % (sym, b["d"][0], b["d"][-1])); t1.append(False); continue
        n = b["d"].index(END) - b["d"].index(START) + 1
        i = b["d"].index(START)
        cc = (b["c"][b["d"].index(END)] / b["c"][i] - 1) * 100
        oc = (b["c"][b["d"].index(END)] / b["o"][i] - 1) * 100
        ok1 = min(abs(cc - p["bh"]), abs(oc - p["bh"])) <= 1.0
        t1.append(ok1)
        cr = p["cr"] / 100
        comp, simple = ((1 + cr) ** (252 / SESSIONS) - 1) * 100, cr * 252 / SESSIONS * 100
        ok2 = min(abs(p["arr"] - comp), abs(p["arr"] - simple)) <= 2.0
        t2.append(ok2)
        rets = window_returns(b, START, END)
        crs, srs = random_strats(rets, N_RANDOM, rng)
        pf = [abs(r) for r in rets]
        q999 = sorted(crs)[int(0.999 * len(crs))]
        ok3 = cr > q999
        t3.append(ok3)
        lines += ["%s (%d sessions in our data)" % (sym, n),
                  "  T1 buy-and-hold: paper %+.2f%% | ours close->close %+.2f%%, open->close %+.2f%% -> %s"
                  % (p["bh"], cc, oc, "REPRODUCES" if ok1 else "DOES NOT REPRODUCE"),
                  "     our buy-and-hold Sharpe %.2f" % sharpe(rets),
                  "  T2 ARR: paper %.2f%% | from its CR %.2f%%: compounded %.1f%%, simple x252/61 %.1f%% -> %s"
                  % (p["arr"], p["cr"], comp, simple, "CONSISTENT" if ok2 else "INCONSISTENT"),
                  "  T3 random long/flat/short (n=%d): median CR %+.2f%%, 99th %+.2f%%, 99.9th %+.2f%%, max %+.2f%%"
                  % (N_RANDOM, sorted(crs)[len(crs) // 2] * 100, sorted(crs)[int(0.99 * len(crs))] * 100, q999 * 100, max(crs) * 100),
                  "     paper CR %+.2f%% beats %.2f%% of random strategies; paper SR %.2f beats %.2f%% (random max SR %.2f)"
                  % (p["cr"], percentile_rank(crs, cr) * 100, p["sr"], percentile_rank(srs, p["sr"]) * 100, max(srs)),
                  "     perfect foresight long/short: CR %+.1f%%, SR %.1f; paper captures %.1f%% of that CR"
                  % (cum(pf) * 100, sharpe(pf), cr / cum(pf) * 100 if cum(pf) else 0),
                  "     -> %s" % ("NOT LUCK (skill or leakage)" if ok3 else "WITHIN LUCK"), ""]
    lines += ["T1 %s | T2 %s | T3 %s" % ("REPRODUCES" if all(t1) else "DOES NOT REPRODUCE",
                                         "CONSISTENT" if all(t2) else "INCONSISTENT",
                                         "NOT LUCK" if all(t3) and t3 else "NOT SHOWN"), ""]
    return all(t1), all(t2), all(t3)


def base_rate(out_dir, lines):
    import backtest as bt, momentum as mo
    data = bt.load_data(os.path.join(out_dir, "universe.txt"), os.path.join(out_dir, "cache"))
    ref = max(data, key=lambda s: (data[s]["d"][-1], len(data[s]["d"])))
    cal = [d for d in data[ref]["d"] if BASE_FROM <= d <= BASE_TO]
    cr_min, sr_min = PAPER["AMZN"]["cr"] / 100, PAPER["AMZN"]["sr"]
    cells = hit_cr = hit_sr = hit_both = 0
    starts = list(range(0, len(cal) - SESSIONS + 1, BASE_STEP))
    for k in starts:
        t0, t1 = cal[k], cal[k + SESSIONS - 1]
        dv = mo.dollar_volumes(data, t0)
        for s in sorted(dv, key=lambda x: -dv[x])[:mo.LARGE_N]:
            b = data[s]
            i = bisect.bisect_left(b["d"], t0); j = bisect.bisect_left(b["d"], t1)
            if j >= len(b["d"]) or b["d"][j] != t1 or b["d"][i] != t0 or j - i != SESSIONS - 1:
                continue
            c = b["c"]
            rets = [c[x] / c[x - 1] - 1 for x in range(i + 1, j + 1)]
            cr, sr = c[j] / c[i] - 1, sharpe(rets)
            cells += 1; hit_cr += cr >= cr_min; hit_sr += sr >= sr_min; hit_both += cr >= cr_min and sr >= sr_min
    lines += ["T4 base rate (buy-and-hold, top 500 by dollar volume, %d windows of %d sessions, %s .. %s)" % (len(starts), SESSIONS, BASE_FROM, BASE_TO),
              "  cells %d | CR >= %.2f%%: %.1f%% | Sharpe >= %.2f: %.1f%% | both: %.1f%%"
              % (cells, cr_min * 100, 100 * hit_cr / max(cells, 1), sr_min, 100 * hit_sr / max(cells, 1), 100 * hit_both / max(cells, 1)),
              "  (today's stock list: survivorship bias makes these shares somewhat high)", ""]


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out-dir", default="trader"); ap.add_argument("--skip-base-rate", action="store_true")
    a = ap.parse_args(argv)
    lines = ["TradingAgents paper claims, LLM-free check (PREREGISTERED.md Addendum 27)", ""]
    check_three(os.path.join(a.out_dir, "cache"), lines)
    if not a.skip_base_rate:
        base_rate(a.out_dir, lines)
    lines += ["Overall: UNVERIFIED by rule. Only a preregistered forward paper test after the model's training cutoff could verify it."]
    d = os.path.join(a.out_dir, "ta_check"); os.makedirs(d, exist_ok=True)
    open(os.path.join(d, "report.txt"), "w").write("\n".join(lines) + "\n")
    print("\n".join(lines))


if __name__ == "__main__":
    main()
