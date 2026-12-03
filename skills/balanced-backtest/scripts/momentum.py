#!/usr/bin/env python3
"""Monthly momentum backtest, pre-registered in PREREGISTERED.md (Addenda 3 and 4). Python 3.8+, standard library only.

  py momentum.py --days 0 --end 2026-11-20

At each month-end close: rank eligible single stocks by 12-1 momentum, hold the top 20 equal-weight (trades at the next open).
Two strategies (mom20, mom20_regime) are judged against two controls built from the SAME universe and costs
(ew = equal-weight all eligible stocks, ew_regime = same with the same cash rule), plus buy-and-hold S&P 500.
Uses the price cache from scan.py (run a 5-year download first). The screen shows a short summary; everything
else is written to trader/momentum/ (report.txt, summary.csv, equity.csv, monthly_returns.csv, holdings_mom20.csv).

Limits: today's stock list (survivorship bias, shared by the controls), fractional shares, flat 0.05% cost per side,
daily bars. Compare strategies with their controls; do not forecast. Not financial advice.
"""
import argparse, bisect, csv, datetime as dt, json, math, os, sys, time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import backtest as bt
import metrics_extra as mx

scan = bt.scan
STRATS = {"mom20": {"kind": "momentum", "regime": False}, "mom20_regime": {"kind": "momentum", "regime": True},
          "ew": {"kind": "equal", "regime": False}, "ew_regime": {"kind": "equal", "regime": True},
          # Addendum 4: a dollar-volume-weighted control and a large-cap (top 500 by dollar volume) momentum variant
          "dvw": {"kind": "dvw", "regime": False},
          "mom20_l500": {"kind": "mom_l500", "regime": False}, "ew500": {"kind": "equal500", "regime": False},
          # Addendum 5: two risk-control versions of mom20_l500 (same monthly picks)
          "l500_vol": {"kind": "mom_l500", "regime": False}, "l500_dip": {"kind": "mom_l500", "regime": False},
          # Addendum 6: l500_vol with a 30% sector cap
          "l500_vol_sec": {"kind": "mom_l500_sec", "regime": False},
          # Addendum 7: return boosters on top of l500_vol (idle cash in the S&P, top-40 hold buffer, 35% vol target, all three)
          "l500_spx": {"kind": "mom_l500", "regime": False}, "l500_buf": {"kind": "mom_l500", "regime": False},
          "l500_v35": {"kind": "mom_l500", "regime": False}, "l500_combo": {"kind": "mom_l500", "regime": False},
          # Addendum 8: residual (market-adjusted) momentum, all-in and with the l500_spx rules
          "res_l500": {"kind": "mom_l500", "regime": False}, "res_spx": {"kind": "mom_l500", "regime": False}}
A8_PAIRS = {"res_l500": "mom20_l500", "res_spx": "l500_spx"}
A7 = {"l500_spx": (0.25, True, False), "l500_buf": (0.25, False, True), "l500_v35": (0.35, False, False),
      "l500_combo": (0.35, True, True)}                 # name: (vol target, idle cash in the S&P, top-40 hold buffer)
BUFFER_N = 40
SPX = "^GSPC"                                             # the index as a holding (only for the Addendum 7 S&P variants)
PAIRS = {"mom20": "ew", "mom20_regime": "ew_regime", "mom20_l500": "ew500"}
RISK_PAIRS = {"l500_vol": "mom20_l500", "l500_dip": "mom20_l500", "l500_vol_sec": "l500_vol"}
DD_NEED = {"l500_vol": 0.10, "l500_dip": 0.10, "l500_vol_sec": 0.0}   # drawdown improvement required (Addenda 5 and 6)
SECTOR_CAP = 0.30                                         # Addendum 6: max share of the portfolio in one sector
SECTORS = {}                                              # symbol -> sector, from trader/sectors.json (unknown = not capped)
VOL_TARGET, VOL_LOOKBACK, DIP_SMA = 0.25, 126, 50          # Addendum 5, fixed
LARGE_N = 500
LIQ = {"min_price": 5.0, "min_avg_vol": 500_000, "min_dollar_vol": 15e6}


# ------------------------------------------------------------------ signals
def snapshot(data, t):
    """[(symbol, 12-1 momentum)] for stocks eligible on day t: bar exists, 253+ bars, price and liquidity filters."""
    out = []
    for s, b in data.items():
        if s.startswith("^"):
            continue
        end = bisect.bisect_right(b["d"], t)
        if end < 253 or b["d"][end - 1] != t:
            continue
        c = b["c"]
        px = c[end - 1]
        if px < LIQ["min_price"]:
            continue
        av = sum(b["v"][end - 50:end]) / 50
        if av < LIQ["min_avg_vol"] or av * px < LIQ["min_dollar_vol"]:
            continue
        out.append((s, c[end - 22] / c[end - 253] - 1))
    return out


def dollar_volumes(data, t):
    """{symbol: 50-day average dollar volume} on day t (same eligibility as snapshot, same data)."""
    out = {}
    for s, b in data.items():
        if s.startswith("^"):
            continue
        end = bisect.bisect_right(b["d"], t)
        if end < 253 or b["d"][end - 1] != t:
            continue
        out[s] = sum(b["v"][end - 50:end]) / 50 * b["c"][end - 1]
    return out


def above_sma(b, t, n=DIP_SMA):
    """True when the close on day t is at or above its n-day average (True when there is too little history)."""
    end = bisect.bisect_right(b["d"], t)
    if end < n:
        return True
    return b["c"][end - 1] >= sum(b["c"][end - n:end]) / n


def vol_scale(curve, target=None):
    """Exposure for l500_vol: min(1, target / realized annualized volatility of mom20_l500's last 126 daily returns)."""
    if len(curve) < 61:
        return 1.0
    r = mx.daily_returns(curve[-(VOL_LOOKBACK + 1):])
    v = mx.stdev(r) * math.sqrt(252)
    return min(1.0, (target or VOL_TARGET) / v) if v > 0 else 1.0


_IDX_RET = {}


def residual_scores(data, idx, t, names):
    """Addendum 8 residual momentum: over the daily returns from t-252 to t-21 sessions, beta = OLS slope of the stock on the S&P 500;
    score = sum(stock return - beta x index return) / stdev of those residuals (a market-adjusted, volatility-scaled 12-1 momentum)."""
    key = id(idx)
    if key not in _IDX_RET:
        d, c = idx["d"], idx["c"]
        _IDX_RET.clear()
        _IDX_RET[key] = {d[i]: c[i] / c[i - 1] - 1 for i in range(1, len(d))}
    ir = _IDX_RET[key]
    out = {}
    for s in names:
        b = data[s]
        end = bisect.bisect_right(b["d"], t)
        ys, xs = [], []
        for i in range(end - 252, end - 21):
            x = ir.get(b["d"][i])
            if x is not None and i > 0:
                ys.append(b["c"][i] / b["c"][i - 1] - 1); xs.append(x)
        n = len(ys)
        if n < 150:
            continue
        mx_, my_ = sum(xs) / n, sum(ys) / n
        vx = sum((x - mx_) ** 2 for x in xs)
        beta = sum((x - mx_) * (y - my_) for x, y in zip(xs, ys)) / vx if vx > 0 else 0.0
        e = [y - beta * x for x, y in zip(xs, ys)]
        me = sum(e) / n
        sd = math.sqrt(sum((v - me) ** 2 for v in e) / (n - 1))
        if sd > 0:
            out[s] = sum(e) / sd
    return out


def regime_on(idx, t):
    """True when the S&P 500 close is above its 200-day average (or when there is no index data)."""
    if not idx:
        return True
    d, c = idx["d"], idx["c"]
    j = bisect.bisect_right(d, t) - 1
    return True if j < 199 else c[j] > sum(c[j - 199:j + 1]) / 200


def targets_for(kind, snap, top, on, dv=None):
    if not on or not snap:
        return {}
    if kind in ("dvw", "mom_l500", "equal500", "mom_l500_sec"):
        dv = dv or {}
        if kind == "dvw":                                  # weight proportional to dollar volume (a size proxy)
            tot = sum(dv.get(s, 0.0) for s, _ in snap)
            return {s: dv[s] / tot for s, _ in snap if dv.get(s, 0.0) > 0} if tot > 0 else {}
        big = sorted(snap, key=lambda x: -dv.get(x[0], 0.0))[:LARGE_N]
        if kind == "mom_l500_sec":
            return sector_capped(big, top)
        return targets_for("momentum" if kind == "mom_l500" else "equal", big, top, True)
    if kind == "momentum":
        picks = sorted(snap, key=lambda x: -x[1])[:top]
        return {s: 1.0 / len(picks) for s, _ in picks}
    return {s: 1.0 / len(snap) for s, _ in snap}


def sector_capped(snap, top):
    """Top `top` by momentum, skipping a name once its sector holds SECTOR_CAP of the slots. Unknown sectors are not capped."""
    room, picks, count = max(1, int(SECTOR_CAP * top + 1e-9)), [], {}
    for s, _ in sorted(snap, key=lambda x: -x[1]):
        sec = SECTORS.get(s)
        if sec and count.get(sec, 0) >= room:
            continue
        picks.append(s)
        if sec:
            count[sec] = count.get(sec, 0) + 1
        if len(picks) == top:
            break
    return {s: 1.0 / len(picks) for s in picks} if picks else {}


# ------------------------------------------------------------------ portfolio
def px_open(b, u):
    i = bisect.bisect_left(b["d"], u)
    return b["o"][i] if i < len(b["d"]) and b["d"][i] == u else None


def px_close(b, t):
    i = bisect.bisect_right(b["d"], t) - 1
    return b["c"][i] if i >= 0 else None


def _days(a, b):
    return (dt.date.fromisoformat(b) - dt.date.fromisoformat(a)).days


class Port:
    def __init__(self, equity, slip):
        self.cash, self.sh, self.slip, self.traded, self.costs = float(equity), {}, slip, 0.0, 0.0
        self.basis = {}                                      # symbol -> [cost basis $, first-buy date] (average cost)
        self.realized = {}                                   # year -> [short-term gain $, long-term gain $]

    def _book(self, s, d, p, cost, u):
        """Record a trade of d shares (+buy / -sell) at price p for tax: average cost, held > 365 days = long-term."""
        if d > 0:
            b = self.basis.setdefault(s, [0.0, u])
            b[0] += d * p + cost
        elif d < 0:
            cur = self.sh.get(s, 0.0)
            b = self.basis.get(s)
            if not b or cur <= 0:
                return
            q = min(-d, cur)
            part = b[0] * q / cur
            gain = q * p - cost - part
            r = self.realized.setdefault(u[:4], [0.0, 0.0])
            r[1 if _days(b[1], u) > 365 else 0] += gain
            b[0] -= part
            if q >= cur - 1e-12:
                self.basis.pop(s, None)

    def value(self, data, t):
        return self.cash + sum(q * px_close(data[s], t) for s, q in self.sh.items())

    def rebalance(self, data, u, prev_t, targets):
        """Trade to the target weights at the open of day u. Names without a bar that day are left alone."""
        val = self.cash
        for s, q in self.sh.items():
            p = px_open(data[s], u)
            val += q * (p if p is not None else px_close(data[s], prev_t))
        invest = val * (1 - 2 * self.slip)                   # leave room for the costs of a full turnover
        for s in sorted(set(self.sh) | set(targets)):
            p = px_open(data[s], u)
            if p is None:
                continue
            cur = self.sh.get(s, 0.0)
            tgt = targets.get(s, 0.0) * invest / p
            d = tgt - cur
            if d == 0:
                continue
            tv = abs(d) * p
            cost = tv * self.slip
            self._book(s, d, p, cost, u)
            self.cash -= d * p + cost
            self.traded += tv
            self.costs += cost
            if tgt <= 1e-12:
                self.sh.pop(s, None)
            else:
                self.sh[s] = tgt

    def trade_names(self, data, u, sells, buy_w, prev_t):
        """l500_dip: sell whole positions in `sells`, then buy each name in `buy_w` at that weight of portfolio value (cash permitting)."""
        for s in sells:
            p, q = px_open(data[s], u), self.sh.get(s, 0.0)
            if p is None or q <= 0:
                continue
            tv = q * p
            self._book(s, -q, p, tv * self.slip, u)
            self.cash += tv - tv * self.slip
            self.traded += tv; self.costs += tv * self.slip
            self.sh.pop(s, None)
        val = self.cash + sum(q * (px_open(data[s], u) or px_close(data[s], prev_t)) for s, q in self.sh.items())
        for s, w in sorted(buy_w.items()):
            p = px_open(data[s], u)
            if p is None or s in self.sh:
                continue
            tv = min(w * val, self.cash / (1 + self.slip))
            if tv <= 0:
                continue
            self._book(s, tv / p, p, tv * self.slip, u)
            self.cash -= tv * (1 + self.slip)
            self.traded += tv; self.costs += tv * self.slip
            self.sh[s] = tv / p

    def buffer_rebalance(self, data, u, prev_t, ranked, top, scale, spx):
        """Addendum 7 hold buffer: keep holdings still ranked in the top BUFFER_N (no trims unless exposure must fall),
        sell the rest, fill the free slots with the best-ranked new names; stock exposure = scale x value; the rest in cash or the S&P."""
        px = lambda s: px_open(data[s], u) or px_close(data[s], prev_t)
        stocks = [s for s in self.sh if s != SPX]
        top_n = set(ranked[:BUFFER_N])
        sells = [s for s in stocks if s not in top_n and px_open(data[s], u) is not None]
        self.trade_names(data, u, sells, {}, prev_t)
        if spx and SPX in self.sh and px_open(data[SPX], u) is not None:
            self.trade_names(data, u, [SPX], {}, prev_t)       # the S&P sleeve is reset each month
        val = self.value_at(data, u, prev_t)
        keep = [s for s in self.sh if s != SPX]
        want = scale * val * (1 - 2 * self.slip)
        kept = sum(self.sh[s] * px(s) for s in keep)
        if kept > want and kept > 0:                           # exposure must fall: trim kept names pro rata
            f = want / kept
            for s in keep:
                p = px_open(data[s], u)
                if p is None:
                    continue
                d = self.sh[s] * (f - 1)
                cost = abs(d) * p * self.slip
                self._book(s, d, p, cost, u)
                self.cash -= d * p + cost
                self.traded += abs(d) * p; self.costs += cost
                self.sh[s] += d
            kept = want
        new = [s for s in ranked if s not in self.sh][:max(0, top - len(keep))]
        if new and want > kept:
            each = min((want - kept) / len(new), scale * val / top)
            self.trade_names(data, u, [], {s: each / val for s in new}, prev_t)
        if spx and SPX in data and px_open(data[SPX], u) is not None:
            rest = self.value_at(data, u, prev_t) - sum(q * px(s) for s, q in self.sh.items())
            if rest > 0:
                self.trade_names(data, u, [], {SPX: rest / self.value_at(data, u, prev_t) / (1 + self.slip)}, prev_t)

    def value_at(self, data, u, prev_t):
        return self.cash + sum(q * (px_open(data[s], u) or px_close(data[s], prev_t)) for s, q in self.sh.items())


def run(data, idx, sim_days, equity0, slip, top):
    ports = {n: Port(equity0, slip) for n in STRATS}
    curves = {n: [] for n in STRATS}
    held_days = {n: 0 for n in STRATS}
    nhold = {n: 0 for n in STRATS}
    log, pending, dip_pend, dip_base = [], None, None, {}
    for k, t in enumerate(sim_days):
        if pending and pending[0] == t:
            for n, tg in pending[1].items():
                if isinstance(tg, tuple):
                    ports[n].buffer_rebalance(data, t, sim_days[k - 1], tg[1], top, tg[2], tg[3])
                else:
                    ports[n].rebalance(data, t, sim_days[k - 1], tg)
            pending = None
        if dip_pend and dip_pend[0] == t:
            ports["l500_dip"].trade_names(data, t, dip_pend[1], dip_pend[2], sim_days[k - 1])
            dip_pend = None
        if k > 0:
            for n in STRATS:
                curves[n].append(ports[n].value(data, t))
                held_days[n] += bool(ports[n].sh)
                nhold[n] += len(ports[n].sh)
        if k < len(sim_days) - 1 and (k == 0 or sim_days[k + 1][:7] != t[:7]):      # month-end (and the start)
            snap, on = snapshot(data, t), regime_on(idx, t)
            dv = dollar_volumes(data, t)
            tg = {n: targets_for(c["kind"], snap, top, on or not c["regime"], dv) for n, c in STRATS.items()}
            sc = vol_scale([equity0] + curves["mom20_l500"])
            tg["l500_vol"] = {s: w * sc for s, w in tg["l500_vol"].items()}
            tg["l500_vol_sec"] = {s: w * sc for s, w in tg["l500_vol_sec"].items()}
            big = sorted(snap, key=lambda x: -dv.get(x[0], 0.0))[:LARGE_N]
            ranked = [x[0] for x in sorted(big, key=lambda x: -x[1])]
            for n, (vt, use_spx, buf) in A7.items():
                scn = vol_scale([equity0] + curves["mom20_l500"], vt)
                if buf:
                    tg[n] = ("BUFFER", ranked, scn, use_spx and SPX in data)
                else:
                    tg[n] = {s: w * scn for s, w in tg[n].items()}
                    if use_spx and SPX in data and scn < 1:
                        tg[n][SPX] = 1 - scn
            if idx:
                rs = residual_scores(data, idx, t, [x[0] for x in big])
                rpick = sorted(rs, key=lambda s_: -rs[s_])[:top]
            else:                                              # no index data (offline tests): plain momentum
                rpick = ranked[:top]
            tg["res_l500"] = {s_: 1.0 / len(rpick) for s_ in rpick} if rpick else {}
            scr = vol_scale([equity0] + curves["res_l500"])
            tg["res_spx"] = {s_: w * scr for s_, w in tg["res_l500"].items()}
            if SPX in data and scr < 1 and tg["res_spx"]:
                tg["res_spx"][SPX] = 1 - scr
            dip_base = dict(tg["l500_dip"])
            tg["l500_dip"] = {s: w for s, w in dip_base.items() if above_sma(data[s], t)}
            pending = (sim_days[k + 1], tg)
            mom = dict(snap)
            for n in ("mom20", "mom20_regime", "mom20_l500"):
                for s, w in tg[n].items():
                    log.append({"signal_date": t, "trade_date": sim_days[k + 1], "strategy": n, "symbol": s,
                                "weight": round(w, 4), "momentum_12_1": round(mom[s], 4)})
        elif k < len(sim_days) - 1 and dip_base:                                    # l500_dip: daily chart check
            p = ports["l500_dip"]
            sells = [s for s in p.sh if not above_sma(data[s], t)]
            buys = {s: w for s, w in dip_base.items() if s not in p.sh and data[s]["d"][bisect.bisect_right(data[s]["d"], t) - 1] == t
                    and above_sma(data[s], t)}
            if sells or buys:
                dip_pend = (sim_days[k + 1], sells, buys)
    return ports, curves, held_days, nhold, log


# ------------------------------------------------------------------ statistics
def seg(dates, vals, equity0, lo, hi):
    prev, sv = equity0, []
    for d, v in zip(dates, vals):
        if lo is not None and d <= lo:
            prev = v
            continue
        if hi is not None and d > hi:
            break
        sv.append(v)
    if not sv:
        return None
    allv = [prev] + sv
    return {"ret": allv[-1] / prev - 1, "sharpe": mx.sharpe(mx.daily_returns(allv)), "dd": mx.max_drawdown(allv), "days": len(sv)}


def stats(dates, vals, equity0, bench_vals):
    allv = [equity0] + vals
    rets = mx.daily_returns(allv)
    nd = len(vals)
    lw, up, _ = mx.underwater(allv)
    months = mx.period_returns(dates, vals, equity0, 7)
    ba = mx.beta_alpha(rets, mx.daily_returns(bench_vals)) if bench_vals and len(bench_vals) == len(allv) else None
    mdd, cg = mx.max_drawdown(allv), mx.cagr(equity0, allv[-1], nd)
    return {"end": allv[-1], "net": allv[-1] - equity0, "ret": allv[-1] / equity0 - 1, "cagr": cg, "vol": mx.stdev(rets) * math.sqrt(252),
            "sharpe": mx.sharpe(rets), "sortino": mx.sortino(rets), "mdd": mdd, "calmar": cg / abs(mdd) if mdd < 0 else None,
            "longest_dd": lw, "pct_dd": 100 * up, "months": months, "years": mx.period_returns(dates, vals, equity0, 4),
            "ba": ba, "pct_up_months": 100.0 * sum(1 for m in months if m[2] > 0) / len(months) if months else 0.0}


def better(m, c):
    return m is not None and c is not None and m["ret"] > c["ret"] and m["sharpe"] > c["sharpe"]


# ------------------------------------------------------------------ main
def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--days", type=int, default=0, help="trading days to test; 0 = as many as the cached history allows")
    ap.add_argument("--end")
    ap.add_argument("--equity", type=float, default=10000.0)
    ap.add_argument("--slippage-pct", type=float, default=0.05)
    ap.add_argument("--top", type=int, default=20, help="pre-registered value is 20; change only for exploration")
    ap.add_argument("--split-date", default="2026-06-04")
    ap.add_argument("--out-dir", default="trader")
    a = ap.parse_args(argv)

    od = os.path.join(a.out_dir, "momentum")
    os.makedirs(od, exist_ok=True)
    rf = open(os.path.join(od, "report.txt"), "w", encoding="utf-8")
    sys.stdout = rf

    def say(*args):
        print(*args)
        print(*args, file=sys.__stdout__)
        sys.__stdout__.flush()

    uni, cache = os.path.join(a.out_dir, "universe.txt"), os.path.join(a.out_dir, "cache")
    if not os.path.exists(uni) or not os.path.isdir(cache):
        raise SystemExit("Run scan.py universe and a full scan first (needs trader/universe.txt and trader/cache).")
    t0 = time.time()
    data = bt.load_data(uni, cache)
    ref = max(data, key=lambda s: len(data[s]["d"]))
    cal = data[ref]["d"]
    if a.end and a.end not in cal:
        raise SystemExit("--end %s is not a trading day in the cached data" % a.end)
    e = cal.index(a.end) if a.end else len(cal) - 1
    maxn = e - 252 - 1
    n = maxn if a.days <= 0 else min(a.days, maxn)
    if n < 60:
        raise SystemExit("Not enough cached history (need a 5-year download: scan.py scan --refresh --range 5y).")
    sim_days = cal[e - n:e + 1]
    idx = None
    try:
        idx = scan.fetch_bars(bt.INDEX_SYMBOL, cache, cache_hours=24 * 365)
        if idx["d"][0] > sim_days[0]:
            idx = scan.fetch_bars(bt.INDEX_SYMBOL, cache, refresh=True, rng="5y")
    except Exception as ex:
        say("note: could not load the S&P 500 (%s): regime strategies stay invested and there is no benchmark" % ex)
    sp = os.path.join(a.out_dir, "sectors.json")
    if os.path.exists(sp):
        SECTORS.update(json.load(open(sp)).get("sector", {}))
    say("loaded %d symbols (%.0fs; sectors for %d); testing %s -> %s (%d trading days)" % (
        len(data), time.time() - t0, sum(1 for s in data if s in SECTORS), sim_days[1], sim_days[-1], len(sim_days) - 1))
    if idx:
        data[SPX] = idx                                    # tradable only by the Addendum 7 S&P variants (snapshot skips it)
    ports, curves, held_days, nhold, log = run(data, idx, sim_days, a.equity, a.slippage_pct / 100.0, a.top)
    dates = sim_days[1:]
    bench_vals = None
    if idx:
        bd, bc = idx["d"], idx["c"]
        bench_vals = [bc[max(0, bisect.bisect_right(bd, t) - 1)] for t in sim_days]
    st = {nm: stats(dates, curves[nm], a.equity, bench_vals) for nm in STRATS}
    spx = None
    if bench_vals:
        spx = stats(dates, [a.equity * v / bench_vals[0] for v in bench_vals[1:]], a.equity, bench_vals)
    split = a.split_date if sim_days[1] < a.split_date < sim_days[-1] else sim_days[len(sim_days) // 2]
    segs = {nm: (seg(dates, curves[nm], a.equity, None, split), seg(dates, curves[nm], a.equity, split, None)) for nm in STRATS}
    full = {nm: {"ret": st[nm]["ret"], "sharpe": st[nm]["sharpe"]} for nm in STRATS}

    # ---- active return vs the matching control (monthly), bootstrap
    active = {}
    for m_, c_ in PAIRS.items():
        cm = {k: r for k, _, r in st[c_]["months"]}
        diffs = [r - cm[k] for k, _, r in st[m_]["months"] if k in cm]
        active[m_] = mx.boot_mean(diffs, 2000, 1) if diffs else None

    # ---- full report (file only)
    W = 14
    print("MOMENTUM BACKTEST (pre-registered: PREREGISTERED.md, Addenda 3-8)  %s -> %s | start $%.0f | cost %.2f%%/side | top %d" % (
        sim_days[1], sim_days[-1], a.equity, a.slippage_pct, a.top))
    print("\nHEADLINE")
    h = "%-*s %10s %11s %8s %7s %7s %8s %7s %7s %10s" % (W, "strategy", "net P&L", "end equity", "return", "CAGR", "Sharpe", "Sortino", "Calmar", "maxDD", "longest DD")
    print(h); print("-" * len(h))
    rows_out = [(nm, st[nm]) for nm in STRATS] + ([("S&P 500", spx)] if spx else [])
    for nm, s in rows_out:
        print("%-*s %+10.2f %11.2f %7.1f%% %6.1f%% %7.2f %8.2f %7s %6.1f%% %7d d" % (
            W, nm, s["net"], s["end"], 100 * s["ret"], 100 * s["cagr"], s["sharpe"], s["sortino"],
            ("%.2f" % s["calmar"]) if s["calmar"] is not None else "n/a", 100 * s["mdd"], s["longest_dd"]))
    print("\nBEFORE / AFTER THE SPLIT (%s) and the pass rule: strategy must beat its control on return AND Sharpe" % split)
    h = "%-*s | %9s %7s | %9s %7s | %9s %7s | %s" % (W, "strategy", "bef ret", "bef Shp", "aft ret", "aft Shp", "full ret", "full Shp", "vs control (before / after / full)")
    print(h); print("-" * len(h))
    verdicts = {}
    for nm in STRATS:
        b4, af = segs[nm]
        v = ""
        if nm in PAIRS:
            c_ = PAIRS[nm]
            vb, va, vf = better(b4, segs[c_][0]), better(af, segs[c_][1]), better(full[nm], full[c_])
            verdicts[nm] = (vb, va, vf)
            v = "vs %s: %s / %s / %s" % (c_, "BETTER" if vb else "not better", "better" if va else "not better", "better" if vf else "not better")
        f = lambda x, k, fm: (fm % (100 * x[k] if k == "ret" else x[k])) if x else "n/a"
        print("%-*s | %8s%% %7s | %8s%% %7s | %8.1f%% %7.2f | %s" % (W, nm, f(b4, "ret", "%.1f"), f(b4, "sharpe", "%.2f"), f(af, "ret", "%.1f"), f(af, "sharpe", "%.2f"),
                                                                    100 * full[nm]["ret"], full[nm]["sharpe"], v))
    print("\nADDENDA 5-6 RISK VARIANTS (pass, judged BEFORE the split: higher Sharpe than the comparison AND max drawdown smaller by at least:"
          " l500_vol/l500_dip 10 points vs mom20_l500; l500_vol_sec 0 points vs l500_vol)")
    risk_verdicts = {}
    for m_, c_ in RISK_PAIRS.items():
        for lab, i in (("before", 0), ("after", 1)):
            x, y = segs[m_][i], segs[c_][i]
            if x and y:
                ok = x["sharpe"] > y["sharpe"] and (x["dd"] - y["dd"]) >= DD_NEED[m_] - 1e-12
                if i == 0:
                    risk_verdicts[m_] = ok
                print("  %-9s %-6s ret %+7.1f%% (vs %+7.1f%%)  Sharpe %5.2f (vs %5.2f)  maxDD %6.1f%% (vs %6.1f%%)  %s" % (
                    m_, lab, 100 * x["ret"], 100 * y["ret"], x["sharpe"], y["sharpe"], 100 * x["dd"], 100 * y["dd"],
                    ("PASS" if ok else "NOT PASSED") if i == 0 else ("better" if ok else "not better")))
        print("  %-9s full   ret %+7.1f%% (vs %+7.1f%%)  Sharpe %5.2f (vs %5.2f)  maxDD %6.1f%% (vs %6.1f%%)" % (
            m_, 100 * st[m_]["ret"], 100 * st[c_]["ret"], st[m_]["sharpe"], st[c_]["sharpe"], 100 * st[m_]["mdd"], 100 * st[c_]["mdd"]))
    print("\nADDENDUM 7 RETURN BOOSTERS vs l500_vol (pass, BEFORE the split: higher return AND Sharpe no more than 0.05 lower AND maxDD no more than 10 points worse)")
    a7_verdicts = {}
    for m_ in A7:
        c_ = "l500_vol"
        for lab, i in (("before", 0), ("after", 1)):
            x, y = segs[m_][i], segs[c_][i]
            if x and y:
                ok = x["ret"] > y["ret"] and x["sharpe"] >= y["sharpe"] - 0.05 and (x["dd"] - y["dd"]) >= -0.10
                if i == 0:
                    a7_verdicts[m_] = ok
                print("  %-10s %-6s ret %+7.1f%% (vs %+7.1f%%)  Sharpe %5.2f (vs %5.2f)  maxDD %6.1f%% (vs %6.1f%%)  %s" % (
                    m_, lab, 100 * x["ret"], 100 * y["ret"], x["sharpe"], y["sharpe"], 100 * x["dd"], 100 * y["dd"],
                    ("PASS" if ok else "NOT PASSED") if i == 0 else ("better" if ok else "not better")))
        print("  %-10s full   ret %+7.1f%% (vs %+7.1f%%)  Sharpe %5.2f (vs %5.2f)  maxDD %6.1f%% (vs %6.1f%%)" % (
            m_, 100 * st[m_]["ret"], 100 * st[c_]["ret"], st[m_]["sharpe"], st[c_]["sharpe"], 100 * st[m_]["mdd"], 100 * st[c_]["mdd"]))
    print("  realized gains by year (short-term / long-term $) for the after-tax view: trader/momentum/realized.csv -> aftertax.py")
    print("\nADDENDUM 8 RESIDUAL MOMENTUM (pass, BEFORE the split: higher Sharpe AND smaller max drawdown than the comparison)")
    a8_verdicts = {}
    for m_, c_ in A8_PAIRS.items():
        for lab, i in (("before", 0), ("after", 1)):
            x, y = segs[m_][i], segs[c_][i]
            if x and y:
                ok = x["sharpe"] > y["sharpe"] and x["dd"] > y["dd"]
                if i == 0:
                    a8_verdicts[m_] = ok
                print("  %-9s vs %-10s %-6s ret %+7.1f%% (vs %+7.1f%%)  Sharpe %5.2f (vs %5.2f)  maxDD %6.1f%% (vs %6.1f%%)  %s" % (
                    m_, c_, lab, 100 * x["ret"], 100 * y["ret"], x["sharpe"], y["sharpe"], 100 * x["dd"], 100 * y["dd"],
                    ("PASS" if ok else "NOT PASSED") if i == 0 else ("better" if ok else "not better")))
        print("  %-9s vs %-10s full   ret %+7.1f%% (vs %+7.1f%%)  Sharpe %5.2f (vs %5.2f)  maxDD %6.1f%% (vs %6.1f%%)" % (
            m_, c_, 100 * st[m_]["ret"], 100 * st[c_]["ret"], st[m_]["sharpe"], st[c_]["sharpe"], 100 * st[m_]["mdd"], 100 * st[c_]["mdd"]))
    print("\nACTIVE RETURN vs CONTROL (monthly, % points; 95% bootstrap interval over months; spans zero = not distinguishable from zero)")
    for m_, c_ in PAIRS.items():
        ci = active[m_]
        if ci:
            print("  %-13s minus %-10s mean %+.2f%%/month [%+.2f%%, %+.2f%%]  P(>0) %.0f%%  (about %+.1f%% per year)  months: %d" % (
                m_, c_, 100 * ci["mean"], 100 * ci["lo"], 100 * ci["hi"], 100 * ci["p_pos"], 100 * ((1 + ci["mean"]) ** 12 - 1), len(st[m_]["months"])))
    print("\nMARKET LINK AND MONTHS (alpha/beta vs the S&P 500 from daily returns)")
    h = "%-*s %7s %6s %6s %-20s %-20s %6s" % (W, "strategy", "alpha", "beta", "corr", "best month", "worst month", "% up")
    print(h); print("-" * len(h))
    for nm in STRATS:
        s = st[nm]; ba = s["ba"]
        bm = max(s["months"], key=lambda m: m[2]) if s["months"] else None
        wm = min(s["months"], key=lambda m: m[2]) if s["months"] else None
        print("%-*s %7s %6s %6s %-20s %-20s %5.0f%%" % (W, nm, ("%+.1f%%" % (100 * ba[1])) if ba else "n/a", ("%.2f" % ba[0]) if ba else "n/a",
                                                          ("%.2f" % ba[2]) if ba else "n/a", ("%s %+.1f%%" % (bm[0], 100 * bm[2])) if bm else "n/a",
                                                          ("%s %+.1f%%" % (wm[0], 100 * wm[2])) if wm else "n/a", s["pct_up_months"]))
    years = sorted({y for nm in STRATS for y, _, _ in st[nm]["years"]})
    print("\nEQUITY CHANGE BY CALENDAR YEAR ($)")
    h = "%-*s " % (W, "strategy") + " ".join("%9s" % y for y in years)
    print(h); print("-" * len(h))
    for nm, s in rows_out:
        d = {y: p for y, p, _ in s["years"]}
        print("%-*s " % (W, nm) + " ".join(("%+9.0f" % d[y]) if y in d else "%9s" % "-" for y in years))
    yrs = len(dates) / 252.0
    print("\nIMPLEMENTATION")
    h = "%-*s %10s %12s %14s %12s" % (W, "strategy", "avg names", "% days held", "turnover/year", "costs paid")
    print(h); print("-" * len(h))
    for nm in STRATS:
        p = ports[nm]
        print("%-*s %10.1f %11.0f%% %13.0f%% %12.2f" % (W, nm, nhold[nm] / len(dates), 100.0 * held_days[nm] / len(dates),
                                                         100.0 * p.traded / (sum(curves[nm]) / len(curves[nm])) / yrs, p.costs))
    print("\nNOTES: fractional shares; today's stock list (survivorship bias shared by the controls); the controls are the honest comparison, the S&P is informational.")

    # ---- files
    with open(os.path.join(od, "equity.csv"), "w", newline="") as f:
        w = csv.writer(f); w.writerow(["date"] + list(STRATS) + (["spx_scaled"] if spx else []))
        for i, d in enumerate(dates):
            w.writerow([d] + [round(curves[nm][i], 2) for nm in STRATS] + ([round(a.equity * bench_vals[i + 1] / bench_vals[0], 2)] if spx else []))
    with open(os.path.join(od, "monthly_returns.csv"), "w", newline="") as f:
        w = csv.writer(f); w.writerow(["month"] + list(STRATS))
        ms = sorted({k for nm in STRATS for k, _, _ in st[nm]["months"]})
        look = {nm: {k: r for k, _, r in st[nm]["months"]} for nm in STRATS}
        for k in ms:
            w.writerow([k] + [round(look[nm].get(k, 0.0), 5) for nm in STRATS])
    if log:
        with open(os.path.join(od, "holdings_mom20.csv"), "w", newline="") as f:
            w = csv.DictWriter(f, fieldnames=list(log[0].keys())); w.writeheader(); w.writerows(log)
    rows = []
    for nm, s in rows_out:
        b4, af = segs.get(nm, (None, None))
        ci = active.get(nm)
        v = verdicts.get(nm)
        rows.append({"strategy": nm, "net_pnl": round(s["net"], 2), "end_equity": round(s["end"], 2), "return_pct": round(100 * s["ret"], 2),
                     "cagr_pct": round(100 * s["cagr"], 2), "sharpe": round(s["sharpe"], 3), "sortino": round(s["sortino"], 3),
                     "calmar": round(s["calmar"], 3) if s["calmar"] is not None else "", "max_drawdown_pct": round(100 * s["mdd"], 2),
                     "longest_underwater_days": s["longest_dd"], "before_return_pct": round(100 * b4["ret"], 2) if b4 else "",
                     "before_sharpe": round(b4["sharpe"], 3) if b4 else "", "after_return_pct": round(100 * af["ret"], 2) if af else "",
                     "after_sharpe": round(af["sharpe"], 3) if af else "", "beats_control_before": ("yes" if v[0] else "no") if v else "",
                     "beats_control_after": ("yes" if v[1] else "no") if v else "", "beats_control_full": ("yes" if v[2] else "no") if v else "",
                     "active_monthly_pct": round(100 * ci["mean"], 3) if ci else "", "active_ci_lo_pct": round(100 * ci["lo"], 3) if ci else "",
                     "active_ci_hi_pct": round(100 * ci["hi"], 3) if ci else "", "alpha_pct": round(100 * s["ba"][1], 2) if s["ba"] else "",
                     "beta": round(s["ba"][0], 3) if s["ba"] else "",
                     "before_maxdd_pct": round(100 * b4["dd"], 2) if b4 else "", "after_maxdd_pct": round(100 * af["dd"], 2) if af else "",
                     "addendum5_pass": ("yes" if risk_verdicts[nm] else "no") if nm in risk_verdicts else "",
                     "addendum7_pass": ("yes" if a7_verdicts[nm] else "no") if nm in a7_verdicts else "",
                     "addendum8_pass": ("yes" if a8_verdicts[nm] else "no") if nm in a8_verdicts else ""})
    with open(os.path.join(od, "realized.csv"), "w", newline="") as f:
        w = csv.writer(f); w.writerow(["strategy", "year", "short_term_gain", "long_term_gain"])
        for nm in STRATS:
            for y in sorted(ports[nm].realized):
                stg, ltg = ports[nm].realized[y]
                w.writerow([nm, y, round(stg, 2), round(ltg, 2)])
    with open(os.path.join(od, "summary.csv"), "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys())); w.writeheader(); w.writerows(rows)

    # ---- screen
    say("\n%-14s %10s %8s %7s %7s %7s" % ("strategy", "net P&L", "return", "CAGR", "Sharpe", "maxDD"))
    for nm, s in rows_out:
        say("%-14s %+10.2f %7.1f%% %6.1f%% %7.2f %6.1f%%" % (nm, s["net"], 100 * s["ret"], 100 * s["cagr"], s["sharpe"], 100 * s["mdd"]))
    for m_, c_ in PAIRS.items():
        vb, va, vf = verdicts[m_]
        ci = active[m_]
        say("%s vs %s: before the split %s; full period %s%s" % (m_, c_, "BETTER" if vb else "not better", "better" if vf else "not better",
            ("; active return %+.2f%%/month, interval spans zero" % (100 * ci["mean"])) if ci and ci["lo"] < 0 < ci["hi"] else ""))
    say("\nFull report: %s\nOne row per strategy: %s   <- send me these, not screen text" % (os.path.join(od, "report.txt"), os.path.join(od, "summary.csv")))
    sys.stdout.flush(); rf.close(); sys.stdout = sys.__stdout__


if __name__ == "__main__":
    main()
