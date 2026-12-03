#!/usr/bin/env python3
"""Multi-day portfolio backtest of the balanced-trader pack. Python 3.8+, standard library only.

Replays the whole pipeline day by day on the price data your scans already cached in trader/cache:
signals as of each close -> plan (growth/balanced risk limits, regime dial, no ETFs) -> buy-stops fill next day
-> trades are managed with the exit rules (stops, partial targets, trailing, 7-day time stop, 50-day exit)
-> equity is marked every day. Prints win rate, expectancy in R, drawdown, and compares to buy-and-hold S&P 500.

  py backtest.py                       # last 120 trading days, 4 configurations compared
  py backtest.py --days 200 --end 2026-11-11
  py backtest.py --configs growth,balanced

READ THE LIMITS: (1) the stock list is TODAY's list, so companies that failed or were delisted are missing
(survivorship bias inflates results); (2) ~2 years of cached history limits the test to about 240 days;
(3) earnings gaps, borrowing, taxes and partial fills are not modeled; (4) daily bars cannot show intraday order of events.
Use it to compare settings against each other, not to forecast returns. Not financial advice.
"""
import argparse, bisect, csv, json, math, os, sys, time
from array import array

HERE = os.path.dirname(os.path.abspath(__file__))
for _sub in ("balanced-scanner", "balanced-risk"):
    sys.path.insert(0, os.path.join(HERE, "..", "..", _sub, "scripts"))
try:
    import scan, size
    import plan as planner
    import metrics_extra as mx
except ImportError as e:  # pragma: no cover
    raise SystemExit("Run from the unzipped balanced-trader pack (balanced-scanner and balanced-risk must sit next to "
                     "balanced-backtest under skills/). %s" % e)

BASE = {"profile": "growth", "regime": True, "gap": None, "gapfilter": None, "entry": "stop", "exits": "standard", "earn": None}
CONFIGS = {
    "growth":          dict(BASE),                                              # baseline (as first tested)
    "gapfilter":       dict(BASE, gapfilter=10.0),                              # H1: skip stocks with a >=10% overnight gap in 60 sessions
    "confirm":         dict(BASE, entry="confirm"),                             # H2: breakouts enter at the open AFTER a confirming higher close
    "runner":          dict(BASE, exits="runner"),                              # H3: no partial exits, trail under the 20-day low once +1R
    "combo":           dict(BASE, gapfilter=10.0, entry="confirm", exits="runner"),
    "earnings":        dict(BASE, earn=10),                                     # H5: no entries within 10 sessions of earnings; exit the close before a report
    "growth_gap3":     dict(BASE, gap=3.0),
    "growth_noregime": dict(BASE, regime=False),
    "balanced":        dict(BASE, profile="balanced"),
}
DEFAULT_CONFIGS = "growth,gapfilter,confirm,runner,combo,earnings"
SIGNALS_VERSION = 2
TARGET_R = {"satellite": 2.0, "core": 3.0}
TIME_STOP_DAYS = 7
KEEP_ROWS_PER_DAY = 80
INDEX_SYMBOL = "%5EGSPC"


# ------------------------------------------------------------------ data
def load_data(universe_file, cache_dir):
    data, intern = {}, {}
    for s in (l.strip() for l in open(universe_file)):
        p = os.path.join(cache_dir, s + ".json")
        if s and os.path.exists(p):
            try:
                b = json.load(open(p))
                if len(b.get("d", [])) >= 100:
                    d = [intern.setdefault(x, x) for x in b["d"]]          # share date strings across symbols
                    data[s] = {"d": d, **{k: array("d", b[k]) for k in ("o", "h", "l", "c", "v")}}
            except Exception:
                pass
    return data


def window(b, end, n=260):
    lo = max(0, end - n)
    return {k: b[k][lo:end] for k in ("d", "o", "h", "l", "c", "v")}


def signals_for_day(data, t, cfg):
    feats = {}
    for s, b in data.items():
        end = bisect.bisect_right(b["d"], t)
        if end < 253 or b["d"][end - 1] != t:
            continue
        c = b["c"][end - 1]
        if c < cfg["min_price"]:
            continue
        avgvol = sum(b["v"][end - 50:end]) / 50
        if avgvol < cfg["min_avg_vol"] or avgvol * c < cfg["min_dollar_vol"]:
            continue
        f = scan.features(window(b, end))
        if f is None or not (cfg["min_atr_pct"] <= f["atr_pct"] <= cfg["max_atr_pct"]):
            continue
        feats[s] = f
    syms = list(feats)
    for s, p in zip(syms, scan.percentile_ranks([feats[s]["ret126"] for s in syms])):
        feats[s]["rs_pct"] = p
    rows = []
    for s in syms:
        for setup, sleeve, tier in scan.setups_for(feats[s], cfg):
            rows.append(scan.make_row(s, feats[s], setup, sleeve, tier))
    rows.sort(key=lambda r: -r["score"])
    return rows[:KEEP_ROWS_PER_DAY]


def compute_signals(data, days, cfg, cache_path=None, quiet=False):
    key = dict(cfg, _version=SIGNALS_VERSION)
    store = {"cfg": key, "days": {}}
    if cache_path and os.path.exists(cache_path):
        try:
            old = json.load(open(cache_path))
            if old.get("cfg") == key:
                store = old
        except Exception:
            pass
    todo = [t for t in days if t not in store["days"]]
    t0 = time.time()
    for i, t in enumerate(todo, 1):
        store["days"][t] = signals_for_day(data, t, cfg)
        if not quiet and (i % 10 == 0 or i == len(todo)):
            print("  signals %d/%d days (%.0fs)" % (i, len(todo), time.time() - t0), file=sys.stderr)
    if todo and cache_path:
        os.makedirs(os.path.dirname(cache_path) or ".", exist_ok=True)
        json.dump(store, open(cache_path, "w"))
    return {t: store["days"][t] for t in days}


# ------------------------------------------------------------------ earnings (from earnings.py)
def load_earnings(path):
    try:
        return json.load(open(path)).get("events", {})
    except Exception:
        return {}


def earnings_between(dates, lo, hi):
    """True if any earnings reaction session falls in [lo, hi]. dates is a sorted list of YYYY-MM-DD."""
    if not dates:
        return False
    i = bisect.bisect_left(dates, lo)
    return i < len(dates) and dates[i] <= hi


# ------------------------------------------------------------------ regime (monthly, per balanced-trend)
def regime_dial_at(c, k):
    if k < 219:
        return 1.0
    s, sp = sum(c[k - 199:k + 1]) / 200, sum(c[k - 219:k - 19]) / 200
    gap = c[k] / s - 1
    if abs(gap) <= 0.02:
        return 0.5
    if gap > 0:
        return 1.0 if s >= sp else 0.5
    return 0.25 if s < sp else 0.5


def dial_series(idx, days):
    if not idx:
        return {t: 1.0 for t in days}
    d, c = idx["d"], idx["c"]
    me = [i for i in range(len(d) - 1) if d[i][:7] != d[i + 1][:7]]   # completed month-ends only
    out = {}
    for t in days:
        j = bisect.bisect_right(d, t) - 1
        m = bisect.bisect_right(me, j) - 1
        out[t] = regime_dial_at(c, me[m]) if m >= 0 else 1.0
    return out


# ------------------------------------------------------------------ portfolio book
class Book:
    def __init__(self, data, equity, slip=0.0, exits="standard"):
        self.data, self.cash, self.slip, self.exits = data, float(equity), slip, exits
        self.positions, self.trades = [], []

    @staticmethod
    def idx(b, t):
        i = bisect.bisect_left(b["d"], t)
        return i if i < len(b["d"]) and b["d"][i] == t else None

    def close_at(self, sym, t):
        b = self.data[sym]
        return b["c"][max(0, bisect.bisect_right(b["d"], t) - 1)]

    def sell(self, pos, qty, px, reason, t):
        qty = min(qty, pos["remaining"])
        self.cash += qty * px
        pos["realized"] += qty * (px - pos["entry"])
        pos["remaining"] -= qty
        pos["parts"].append("%s:%d@%.2f" % (reason, qty, px))
        if pos["remaining"] == 0:
            self.positions.remove(pos)
            risk = pos["shares"] * pos["R"]
            self.trades.append({
                "symbol": pos["symbol"], "setup": pos["setup"], "sleeve": pos["sleeve"], "tier": pos["tier"],
                "entry_date": pos["entry_date"], "exit_date": t, "shares": pos["shares"],
                "entry": round(pos["entry"], 4), "pnl": round(pos["realized"], 2),
                "r_multiple": round(pos["realized"] / risk, 3) if risk > 0 else 0.0,
                "days_held": pos["days_held"], "exit_reason": reason, "parts": " | ".join(pos["parts"])})

    def fill(self, o, t):
        b = self.data[o["symbol"]]
        self.cash += o["reserved"]                       # release the reservation, then pay the real cost
        i = self.idx(b, t)
        if i is None:
            return
        if o.get("at_open"):                                # confirmed entries: buy at the open
            px = b["o"][i] * (1 + self.slip)
        else:
            if b["h"][i] < o["trigger"]:
                return
            px = max(b["o"][i], o["trigger"]) * (1 + self.slip)
        if px <= o["stop"]:
            return
        shares = min(o["shares"], int(self.cash // px))
        if shares < 1:
            return
        self.cash -= shares * px
        R = px - o["stop"]
        pos = {"symbol": o["symbol"], "setup": o["setup"], "sleeve": o["sleeve"], "tier": o["tier"],
               "entry_date": t, "entry": px, "shares": shares, "remaining": shares, "stop": o["stop"], "R": R,
               "target1": px + TARGET_R[o["sleeve"]] * R, "taken": False, "days_held": 0, "max_high": px,
               "exit_next_open": False, "realized": 0.0, "parts": []}
        self.positions.append(pos)
        self.manage(pos, t, entry_day=True)

    def manage(self, pos, t, entry_day=False):
        b = self.data[pos["symbol"]]
        i = self.idx(b, t)
        if i is None:
            return
        op, h, l, c = b["o"][i], b["h"][i], b["l"][i], b["c"][i]
        s = self.slip
        if pos["exit_next_open"] and not entry_day:
            return self.sell(pos, pos["remaining"], op * (1 - s), "50-day close exit", t)
        if not entry_day and op <= pos["stop"]:
            return self.sell(pos, pos["remaining"], op * (1 - s), "stop (gap)", t)
        if l <= pos["stop"]:                              # stop assumed to hit first if target also touched
            return self.sell(pos, pos["remaining"], pos["stop"] * (1 - s), "stop", t)
        pos["max_high"] = max(pos["max_high"], h)
        if self.exits != "runner" and not pos["taken"] and h >= pos["target1"]:
            qty = -(-pos["remaining"] // 2) if pos["sleeve"] == "satellite" else pos["remaining"] // 4
            pos["taken"] = True
            if qty >= 1:
                self.sell(pos, qty, pos["target1"] * (1 - s), "target (partial)", t)
            if pos["remaining"] == 0:
                return
        pos["days_held"] += 1
        if pos["sleeve"] == "satellite":
            if self.exits == "runner":                    # let winners run: trail under the 20-day low once +1R was reached
                if pos["max_high"] >= pos["entry"] + pos["R"]:
                    pos["stop"] = max(pos["stop"], min(b["l"][max(0, i - 19):i + 1]))
            elif pos["taken"]:                            # trail the rest under the 10-day low
                pos["stop"] = max(pos["stop"], min(b["l"][max(0, i - 9):i + 1]))
            if pos["days_held"] >= TIME_STOP_DAYS and pos["max_high"] < pos["entry"] + pos["R"]:
                self.sell(pos, pos["remaining"], c * (1 - s), "time stop", t)
        elif i >= 49 and c < sum(b["c"][i - 49:i + 1]) / 50:   # core: close under the 50-day -> out at next open
            pos["exit_next_open"] = True

    def day(self, t, orders):
        for pos in list(self.positions):
            self.manage(pos, t)
        for o in orders:
            self.fill(o, t)

    def exit_before_earnings(self, t, next_day, earnings):
        """Sell at today's close any position whose stock reports in the next session (known ahead of time)."""
        for pos in list(self.positions):
            if earnings_between(earnings.get(pos["symbol"]), next_day, next_day):
                self.sell(pos, pos["remaining"], self.close_at(pos["symbol"], t) * (1 - self.slip), "pre-earnings exit", t)

    def mark(self, t):
        return self.cash + sum(p["remaining"] * self.close_at(p["symbol"], t) for p in self.positions)

    def state(self, t):
        used, counts, risk = {"core": 0.0, "satellite": 0.0}, {"core": 0, "satellite": 0}, 0.0
        for p in self.positions:
            c = self.close_at(p["symbol"], t)
            used[p["sleeve"]] += p["remaining"] * c
            counts[p["sleeve"]] += 1
            risk += p["remaining"] * max(0.0, c - p["stop"])
        return {"cash": self.cash, "open_risk": risk, "used": used, "counts": counts,
                "held": [p["symbol"] for p in self.positions]}


# ------------------------------------------------------------------ run + metrics
def run_backtest(data, signals, sim_days, equity0, params, slip_pct=0.05, dials=None, earnings=None, cal=None, limits=None):
    book = Book(data, equity0, slip_pct / 100.0, params.get("exits", "standard"))
    pending, curve, watch = [], [], []
    confirm = params.get("entry", "stop") == "confirm"
    earn_n = params.get("earn")
    max_new = (limits or {}).get("trades", 3)
    loss_pct = (limits or {}).get("loss", 0.0)
    prev_eq, pauses = equity0, 0
    use_earn = bool(earn_n) and bool(earnings)
    for k, t in enumerate(sim_days):
        book.day(t, pending)
        pending = []
        if use_earn and k < len(sim_days) - 1:
            book.exit_before_earnings(t, sim_days[k + 1], earnings)
        eq = book.mark(t)
        if k > 0:
            curve.append((t, eq, (eq - book.cash) / eq if eq else 0.0))
        paused = k > 0 and loss_pct > 0 and eq / prev_eq - 1 <= -loss_pct / 100.0   # daily loss limit: no new entries tomorrow
        pauses += paused
        prev_eq = eq
        if k < len(sim_days) - 1 and t in signals and not paused:
            dial = (dials or {}).get(t, 1.0) if params["regime"] else 1.0
            rows = list(signals[t])
            if confirm:        # breakouts wait one day: only a confirming higher close earns an order at the next open
                confirmed = []
                for r in watch:
                    b = data[r["symbol"]]
                    i = book.idx(b, t)
                    if i is not None and b["c"][i] > r["close"]:
                        confirmed.append(dict(r, close=round(b["c"][i], 2), trigger_above=round(b["c"][i], 2)))
                watch = [r for r in rows if r["setup"] == "momentum_breakout"]
                rows = [r for r in rows if r["setup"] != "momentum_breakout"] + confirmed
            if use_earn:       # no new entries if the company reports within the next `earn_n` sessions
                nd, cc = sim_days[k + 1], (cal or sim_days)
                end = cc[min(len(cc) - 1, bisect.bisect_left(cc, nd) + earn_n)]
                rows = [r for r in rows if not earnings_between(earnings.get(r["symbol"]), nd, end)]
            p = planner.build_plan(rows, eq, sim_days[k + 1], regime_mult=dial, profile=params["profile"], max_new=max_new,
                                   min_atr_pct=1.5, max_trigger_gap_pct=params.get("gap"), state=book.state(t),
                                   max_gap60_pct=params.get("gapfilter"))
            for tr in p["trades"]:
                reserved = tr["shares"] * tr["trigger"]
                book.cash -= reserved
                pending.append({"symbol": tr["symbol"], "setup": tr["setup"], "sleeve": tr["sleeve"],
                                "tier": tr["tier"], "shares": tr["shares"], "trigger": tr["trigger"],
                                "stop": tr["stop"], "reserved": reserved,
                                "at_open": confirm and tr["setup"] == "momentum_breakout"})
    last = sim_days[-1]
    open_pnl = sum(p["realized"] + p["remaining"] * (book.close_at(p["symbol"], last) - p["entry"]) for p in book.positions)
    return {"curve": curve, "trades": book.trades, "open": list(book.positions), "open_pnl": open_pnl, "loss_pauses": pauses, "book": book}


def max_drawdown(vals):
    peak, mdd = vals[0], 0.0
    for v in vals:
        peak = max(peak, v)
        mdd = min(mdd, v / peak - 1)
    return mdd


def metrics(equity0, res):
    vals = [equity0] + [e for _, e, _ in res["curve"]]
    rets = [vals[i] / vals[i - 1] - 1 for i in range(1, len(vals))]
    mean = sum(rets) / len(rets) if rets else 0.0
    var = sum((r - mean) ** 2 for r in rets) / (len(rets) - 1) if len(rets) > 1 else 0.0
    tr = res["trades"]
    wins, losses = [t for t in tr if t["pnl"] > 0], [t for t in tr if t["pnl"] <= 0]
    gp, gl = sum(t["pnl"] for t in wins), -sum(t["pnl"] for t in losses)
    by = {}
    for t in tr:
        d = by.setdefault(t["setup"], {"n": 0, "wins": 0, "r": 0.0, "pnl": 0.0})
        d["n"] += 1; d["wins"] += t["pnl"] > 0; d["r"] += t["r_multiple"]; d["pnl"] += t["pnl"]
    return {
        "end_equity": round(vals[-1], 2), "return_pct": round(100 * (vals[-1] / equity0 - 1), 2),
        "max_drawdown_pct": round(100 * max_drawdown(vals), 2),
        "sharpe_daily_annualized": round(mean / math.sqrt(var) * math.sqrt(252), 2) if var > 0 else 0.0,
        "avg_exposure_pct": round(100 * sum(x for _, _, x in res["curve"]) / max(1, len(res["curve"])), 1),
        "closed_trades": len(tr), "open_positions_at_end": len(res["open"]), "open_positions_pnl": round(res["open_pnl"], 2),
        "closed_trades_pnl": round(sum(t["pnl"] for t in tr), 2),
        "win_rate_pct": round(100 * len(wins) / len(tr), 1) if tr else 0.0,
        "avg_win_R": round(sum(t["r_multiple"] for t in wins) / len(wins), 2) if wins else 0.0,
        "avg_loss_R": round(sum(t["r_multiple"] for t in losses) / len(losses), 2) if losses else 0.0,
        "expectancy_R": round(sum(t["r_multiple"] for t in tr) / len(tr), 3) if tr else 0.0,
        "profit_factor": round(gp / gl, 2) if gl > 0 else None,
        "avg_days_held": round(sum(t["days_held"] for t in tr) / len(tr), 1) if tr else 0.0,
        "by_setup": {k: {"n": v["n"], "win_rate_pct": round(100 * v["wins"] / v["n"], 1),
                         "expectancy_R": round(v["r"] / v["n"], 3), "pnl": round(v["pnl"], 2)} for k, v in by.items()},
    }


def segment_stats(res, equity0, lo_date, hi_date):
    """Stats for sessions after lo_date up to and including hi_date (None = open ended)."""
    prev, vals = equity0, []
    for d, e, _ in res["curve"]:
        if lo_date is not None and d <= lo_date:
            prev = e
            continue
        if hi_date is not None and d > hi_date:
            break
        vals.append(e)
    if not vals:
        return None
    tr = [t for t in res["trades"] if (lo_date is None or t["exit_date"] > lo_date) and (hi_date is None or t["exit_date"] <= hi_date)]
    wins = [t for t in tr if t["pnl"] > 0]
    return {"return_pct": round(100 * (vals[-1] / prev - 1), 2), "max_drawdown_pct": round(100 * max_drawdown([prev] + vals), 2),
            "trades": len(tr), "win_rate_pct": round(100 * len(wins) / len(tr), 1) if tr else 0.0,
            "expectancy_R": round(sum(t["r_multiple"] for t in tr) / len(tr), 3) if tr else 0.0,
            "pnl": round(sum(t["pnl"] for t in tr), 2)}


def verdict(base, var, min_trades=30):
    """Pre-registered rule: better than the baseline on BOTH return and expectancy, in a period with enough trades."""
    if base is None or var is None:
        return "n/a"
    if var["trades"] < min_trades:
        return "too few trades"
    return "better" if (var["return_pct"] > base["return_pct"] and var["expectancy_R"] > base["expectancy_R"]) else "not better"


def benchmark(idx, sim_days):
    if not idx:
        return None
    d, c = idx["d"], idx["c"]
    vals = [c[max(0, bisect.bisect_right(d, t) - 1)] for t in sim_days]
    return {"return_pct": round(100 * (vals[-1] / vals[0] - 1), 2), "max_drawdown_pct": round(100 * max_drawdown(vals), 2)}


# ------------------------------------------------------------------ CLI
def write_outputs(out_dir, name, res, m):
    os.makedirs(out_dir, exist_ok=True)
    if res["trades"]:
        with open(os.path.join(out_dir, name + "_trades.csv"), "w", newline="") as f:
            w = csv.DictWriter(f, fieldnames=list(res["trades"][0].keys()))
            w.writeheader(); w.writerows(res["trades"])
    with open(os.path.join(out_dir, name + "_equity.csv"), "w", newline="") as f:
        w = csv.writer(f); w.writerow(["date", "equity", "invested_fraction"])
        for t, e, x in res["curve"]:
            w.writerow([t, round(e, 2), round(x, 3)])
    json.dump(m, open(os.path.join(out_dir, name + "_summary.json"), "w"), indent=2)


class Tee:
    def __init__(self, *streams):
        self.streams = streams

    def write(self, x):
        for f in self.streams:
            f.write(x)

    def flush(self):
        for f in self.streams:
            f.flush()


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--days", type=int, default=120, help="trading days to test; 0 = as many as the cached history allows")
    ap.add_argument("--end", help="last day to include, YYYY-MM-DD (default: latest cached day)")
    ap.add_argument("--equity", type=float, default=10000.0)
    ap.add_argument("--configs", default=DEFAULT_CONFIGS, help="comma list; available: " + ", ".join(CONFIGS))
    ap.add_argument("--slippage-pct", type=float, default=0.05, help="cost applied to every fill (each side)")
    ap.add_argument("--split-date", default="2026-06-04",
                    help="results are reported before/after this date. The variants were designed from trades AFTER "
                         "2026-06-04, so the period BEFORE it is the honest out-of-sample test (needs a 5-year download)")
    ap.add_argument("--daily-loss-limit-pct", type=float, default=None, help="override the default (growth 3%%, balanced 2%%); 0 turns it off, which reproduces older runs")
    ap.add_argument("--max-trades-per-day", type=int, default=None, help="override the default (growth 3, balanced 2)")
    ap.add_argument("--out-dir", default="trader")
    a = ap.parse_args(argv)

    os.makedirs(os.path.join(a.out_dir, "backtest"), exist_ok=True)
    report_path = os.path.join(a.out_dir, "backtest", "report.txt")
    report_file = open(report_path, "w", encoding="utf-8")
    sys.stdout = report_file                               # print() goes to report.txt; say() goes to screen AND file

    def say(*args):
        print(*args)
        print(*args, file=sys.__stdout__)
        sys.__stdout__.flush()

    uni, cache = os.path.join(a.out_dir, "universe.txt"), os.path.join(a.out_dir, "cache")
    if not os.path.exists(uni) or not os.path.isdir(cache):
        raise SystemExit("Run scan.py universe and a full scan first (needs trader/universe.txt and trader/cache).")
    t0 = time.time()
    data = load_data(uni, cache)
    say("loaded %d symbols (%.0fs)" % (len(data), time.time() - t0))
    ref = max(data, key=lambda s: len(data[s]["d"]))
    cal = data[ref]["d"]
    if a.end and a.end not in cal:
        raise SystemExit("--end %s is not a trading day in the cached data" % a.end)
    e = cal.index(a.end) if a.end else len(cal) - 1
    maxn = e - 252 - 1
    n = maxn if a.days <= 0 else min(a.days, maxn)
    if a.days > 0 and n < a.days:
        say("note: only %d days possible with the cached history (need 253 bars of warm-up)" % n)
    if n < 10:
        raise SystemExit("Not enough cached history. Run scan.py with a fresh, full scan first.")
    sim_days = cal[e - n:e + 1]                      # first day is warm-up (signals only)
    idx = None
    try:
        idx = scan.fetch_bars(INDEX_SYMBOL, cache, cache_hours=24 * 365)
        if idx["d"][0] > sim_days[0]:                # cached index is too short for this window: fetch 5 years
            idx = scan.fetch_bars(INDEX_SYMBOL, cache, refresh=True, rng="5y")
    except Exception as ex:
        say("note: could not load the S&P 500 (%s): regime dial = 1.0 and no benchmark" % ex)
    dials = dial_series(idx, sim_days)
    cfg = dict(scan.DEFAULT_CFG)
    say("computing signals for %d days (cached for reruns)..." % (len(sim_days) - 1))
    signals = compute_signals(data, sim_days[:-1], cfg, os.path.join(a.out_dir, "signals_cache.json"))
    bench = benchmark(idx, sim_days)

    names = [c.strip() for c in a.configs.split(",") if c.strip()]
    earn = load_earnings(os.path.join(a.out_dir, "earnings.json"))
    needs = [n_ for n_ in names if CONFIGS[n_].get("earn")]
    if needs and not earn:
        say("note: no trader/earnings.json (run earnings.py first): skipping " + ", ".join(needs))
        names = [n_ for n_ in names if n_ not in needs]
    elif needs:
        say("earnings dates available for %d of %d symbols (others cannot be filtered)" % (sum(1 for s_ in data if earn.get(s_)), len(data)))
    results, runs = {}, {}
    for name in names:
        lim = size.resolve_limits(CONFIGS[name]["profile"], a.daily_loss_limit_pct, a.max_trades_per_day, os.path.join(a.out_dir, "config.json"))
        if not results:
            say("limits: daily loss %s%% | %d new entries/day (%s / %s); --daily-loss-limit-pct 0 turns the loss limit off" % (
                lim["daily_loss_limit_pct"], lim["max_trades_per_day"], *lim["sources"]))
        res = run_backtest(data, signals, sim_days, a.equity, CONFIGS[name], a.slippage_pct, dials, earn, cal,
                           {"loss": lim["daily_loss_limit_pct"], "trades": lim["max_trades_per_day"]})
        m = metrics(a.equity, res)
        results[name], runs[name] = m, res
        write_outputs(os.path.join(a.out_dir, "backtest"), name, res, m)

    say("\nBACKTEST %s -> %s | %d trading days | start $%.0f | cost %.2f%%/side" % (
        sim_days[1], sim_days[-1], len(sim_days) - 1, a.equity, a.slippage_pct))
    hdr = "%-16s %10s %8s %7s %7s %6s %7s %8s %6s %7s" % ("config", "end equity", "return", "maxDD", "trades", "win%", "avg R", "profitF", "expos", "Sharpe")
    say(hdr); say("-" * len(hdr))
    for name, m in results.items():
        say("%-16s %10.2f %7.2f%% %6.2f%% %7d %5.1f%% %7.3f %8s %5.1f%% %7.2f" % (
            name, m["end_equity"], m["return_pct"], m["max_drawdown_pct"], m["closed_trades"], m["win_rate_pct"],
            m["expectancy_R"], m["profit_factor"], m["avg_exposure_pct"], m["sharpe_daily_annualized"]))
    if bench:
        say("%-16s %10s %7.2f%% %6.2f%%   (buy-and-hold S&P 500 over the same dates)" % ("benchmark", "", bench["return_pct"], bench["max_drawdown_pct"]))
    print("\nclosed vs still-open (winners are often still open, so closed-trade stats alone look worse than the account):")
    for name, m in results.items():
        print("  %-16s closed trades P&L $%9.2f | %d open positions P&L so far $%9.2f" % (
            name, m["closed_trades_pnl"], m["open_positions_at_end"], m["open_positions_pnl"]))

    split = a.split_date
    if not (sim_days[1] < split < sim_days[-1]):
        split = sim_days[len(sim_days) // 2]
        say("\nnote: --split-date is outside this window; splitting at the midpoint %s instead" % split)
    say("\nBY PERIOD  (before = through %s, after = later). The variants were designed from trades in the AFTER period," % split)
    say("so only a clear improvement BEFORE the split counts as evidence. Rule: better = higher return AND higher expectancy, 30+ trades.")
    hdr2 = "%-16s | %8s %7s %6s %6s | %8s %7s %6s %6s | %s" % ("config", "bef ret", "bef R", "bef n", "bef w%", "aft ret", "aft R", "aft n", "aft w%", "vs baseline (before / after)")
    say(hdr2); say("-" * len(hdr2))
    segs = {n_: (segment_stats(runs[n_], a.equity, None, split), segment_stats(runs[n_], a.equity, split, None)) for n_ in names}
    base_name = "growth" if "growth" in names else names[0]
    for n_ in names:
        b4, af = segs[n_]
        f = lambda x, k, fmt: (fmt % x[k]) if x else "   n/a"
        vb = "baseline" if n_ == base_name else "%s / %s" % (verdict(segs[base_name][0], b4), verdict(segs[base_name][1], af))
        say("%-16s | %7s%% %7s %6s %5s%% | %7s%% %7s %6s %5s%% | %s" % (
            n_, f(b4, "return_pct", "%.2f"), f(b4, "expectancy_R", "%+.3f"), f(b4, "trades", "%d"), f(b4, "win_rate_pct", "%.0f"),
            f(af, "return_pct", "%.2f"), f(af, "expectancy_R", "%+.3f"), f(af, "trades", "%d"), f(af, "win_rate_pct", "%.0f"), vb))
    json.dump({"split": split, "periods": {n_: {"before": segs[n_][0], "after": segs[n_][1]} for n_ in names}},
              open(os.path.join(a.out_dir, "backtest", "periods.json"), "w"), indent=2)

    first = results.get(base_name)
    if first and first["by_setup"]:
        print("\nby setup (%s):" % base_name)
        for k, v in first["by_setup"].items():
            print("  %-18s n=%-3d win %5.1f%%  expectancy %+.3fR  P&L $%.2f" % (k, v["n"], v["win_rate_pct"], v["expectancy_R"], v["pnl"]))
    bench_vals = None
    if idx:
        bd_, bc_ = idx["d"], idx["c"]
        bench_vals = [bc_[max(0, bisect.bisect_right(bd_, t) - 1)] for t in sim_days]
    ordered = [base_name] + [n_ for n_ in names if n_ != base_name]
    detail = mx.detail_report(ordered, runs, a.equity, bench_vals, split, a.slippage_pct)
    json.dump(detail, open(os.path.join(a.out_dir, "backtest", "detail.json"), "w"), indent=2, default=str)
    rows = []
    for n_ in ordered:
        m, d, (b4, af) = results[n_], detail[n_], segs[n_]
        q, ba, boot = d["quality"], d["beta_alpha_corr"], d.get("bootstrap", {})
        ci = boot.get("all") or {}
        rows.append({"config": n_, "end_equity": round(d["end_equity"], 2), "net_pnl": round(d["net_pnl"], 2),
                     "return_pct": m["return_pct"], "cagr_pct": round(100 * d["cagr"], 2), "vol_pct": round(100 * d["ann_vol"], 2),
                     "sharpe": round(d["sharpe"], 3), "sortino": round(d["sortino"], 3),
                     "calmar": round(d["calmar"], 3) if d["calmar"] is not None else "", "max_drawdown_pct": round(100 * d["max_dd"], 2),
                     "longest_underwater_days": d["longest_underwater_days"], "trades": q["trades"], "win_rate_pct": round(q["win_rate_pct"], 1),
                     "expectancy_R": round(q["expectancy_R"], 3), "expectancy_ci_lo": round(ci.get("lo", 0), 3) if ci else "",
                     "expectancy_ci_hi": round(ci.get("hi", 0), 3) if ci else "", "p_expectancy_positive": round(ci.get("p_pos", 0), 3) if ci else "",
                     "before_return_pct": b4["return_pct"] if b4 else "", "before_expectancy_R": b4["expectancy_R"] if b4 else "",
                     "after_return_pct": af["return_pct"] if af else "", "after_expectancy_R": af["expectancy_R"] if af else "",
                     "verdict_before": "baseline" if n_ == base_name else verdict(segs[base_name][0], b4),
                     "verdict_after": "baseline" if n_ == base_name else verdict(segs[base_name][1], af),
                     "loss_limit_pauses": runs[n_].get("loss_pauses", ""), "gap_stop_exits": q["gap_stop_exits"], "est_costs_usd": round(q["est_costs_usd"], 2), "avg_exposure_pct": m["avg_exposure_pct"],
                     "alpha_pct": round(100 * ba[1], 2) if ba else "", "beta": round(ba[0], 3) if ba else ""})
    with open(os.path.join(a.out_dir, "backtest", "summary.csv"), "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        w.writeheader(); w.writerows(rows)
    say("\nFull report (every metric table): %s" % report_path)
    say("One row per config: %s   <- send me these two files, not the screen text" % os.path.join(a.out_dir, "backtest", "summary.csv"))
    say("CAUTION: today's stock list (survivorship bias), earnings only if earnings.json exists, daily bars only. Compare configs; do not forecast.")
    sys.stdout.flush()
    report_file.close()
    sys.stdout = sys.__stdout__


if __name__ == "__main__":
    main()
