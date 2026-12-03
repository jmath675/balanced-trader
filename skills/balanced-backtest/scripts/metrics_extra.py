"""Extra performance metrics for the backtest report (standard library only)."""
import math, random


# ---------------------------------------------------------------- basic series stats
def daily_returns(vals):
    return [vals[i] / vals[i - 1] - 1 for i in range(1, len(vals))]


def mean(x):
    return sum(x) / len(x) if x else 0.0


def stdev(x):
    if len(x) < 2:
        return 0.0
    m = mean(x)
    return math.sqrt(sum((v - m) ** 2 for v in x) / (len(x) - 1))


def cagr(start, end, ndays):
    return (end / start) ** (252.0 / ndays) - 1 if ndays > 0 and start > 0 and end > 0 else 0.0


def sharpe(rets):
    s = stdev(rets)
    return mean(rets) / s * math.sqrt(252) if s > 0 else 0.0


def sortino(rets):
    dd = math.sqrt(sum(min(r, 0.0) ** 2 for r in rets) / len(rets)) if rets else 0.0
    return mean(rets) / dd * math.sqrt(252) if dd > 0 else 0.0


def max_drawdown(vals):
    peak, mdd = vals[0], 0.0
    for v in vals:
        peak = max(peak, v)
        mdd = min(mdd, v / peak - 1)
    return mdd


def underwater(vals):
    """(longest stretch of sessions below a prior peak, share of sessions below a peak, drawdown at the end)."""
    peak, cur, longest, under = vals[0], 0, 0, 0
    for v in vals[1:]:
        if v >= peak:
            peak, cur = v, 0
        else:
            cur += 1
            under += 1
            longest = max(longest, cur)
    return longest, under / max(1, len(vals) - 1), vals[-1] / peak - 1


def period_returns(dates, vals, start, keylen):
    """[(period, $ change, % return)] for calendar months (keylen=7) or years (keylen=4)."""
    out, prev, key, last = [], start, None, None
    for d, v in zip(dates, vals):
        k = d[:keylen]
        if key is not None and k != key:
            out.append((key, last - prev, last / prev - 1))
            prev = last
        key, last = k, v
    if key is not None:
        out.append((key, last - prev, last / prev - 1))
    return out


def beta_alpha(rs, rb):
    """Regression of strategy daily returns on benchmark daily returns: (beta, annualized alpha, correlation)."""
    n = min(len(rs), len(rb))
    if n < 3:
        return None
    rs, rb = rs[:n], rb[:n]
    mb, ms = mean(rb), mean(rs)
    var = sum((b - mb) ** 2 for b in rb)
    cov = sum((b - mb) * (s - ms) for b, s in zip(rb, rs))
    if var == 0:
        return None
    beta = cov / var
    vs = sum((s - ms) ** 2 for s in rs)
    corr = cov / math.sqrt(var * vs) if vs > 0 else 0.0
    return beta, (ms - beta * mb) * 252, corr


# ---------------------------------------------------------------- trade stats
def longest_losing_streak(trades):
    best = cur = 0
    for t in sorted(trades, key=lambda t: t["exit_date"]):
        cur = cur + 1 if t["pnl"] <= 0 else 0
        best = max(best, cur)
    return best


def trade_quality(trades, ndays, slip_pct):
    n = len(trades)
    wins, losses = [t for t in trades if t["pnl"] > 0], [t for t in trades if t["pnl"] <= 0]
    aw = mean([t["pnl"] for t in wins])
    al = mean([t["pnl"] for t in losses])
    gp, gl = sum(t["pnl"] for t in wins), -sum(t["pnl"] for t in losses)
    gaps = [t for t in trades if t["exit_reason"].startswith("stop (gap")]
    return {
        "trades": n, "win_rate_pct": 100.0 * len(wins) / n if n else 0.0,
        "avg_win_usd": aw, "avg_loss_usd": al, "payoff_ratio": aw / abs(al) if al else None,
        "profit_factor": gp / gl if gl > 0 else None,
        "expectancy_R": mean([t["r_multiple"] for t in trades]),
        "longest_losing_streak": longest_losing_streak(trades),
        "avg_days_held": mean([t["days_held"] for t in trades]),
        "trades_per_year": n / (ndays / 252.0) if ndays else 0.0,
        "gap_stop_exits": len(gaps), "gap_stop_pnl": sum(t["pnl"] for t in gaps),
        "worse_than_minus2R": sum(1 for t in trades if t["r_multiple"] < -2),
        "worst_R": min([t["r_multiple"] for t in trades], default=0.0),
        "est_costs_usd": 2 * (slip_pct / 100.0) * sum(t["shares"] * t["entry"] for t in trades),
    }


# ---------------------------------------------------------------- bootstrap
def _pct(sorted_vals, q):
    return sorted_vals[min(len(sorted_vals) - 1, max(0, int(q * len(sorted_vals))))]


def boot_mean(vals, B=2000, seed=1, groups=None):
    """Mean with a 95% interval and P(mean > 0). With `groups` (lists of values, e.g. one per entry month) whole groups
    are resampled, which respects clustering: trades in the same market move are not independent."""
    if not vals:
        return None
    rng = random.Random(seed)
    means = []
    if groups:
        sums, cnts, k = [sum(g) for g in groups], [len(g) for g in groups], len(groups)
        for _ in range(B):
            s = c = 0
            for _ in range(k):
                i = rng.randrange(k)
                s += sums[i]; c += cnts[i]
            means.append(s / c)
    else:
        n = len(vals)
        for _ in range(B):
            means.append(sum(rng.choices(vals, k=n)) / n)
    means.sort()
    return {"mean": mean(vals), "lo": _pct(means, 0.025), "hi": _pct(means, 0.975), "p_pos": sum(1 for m in means if m > 0) / B}


def boot_diff(a, b, B=2000, seed=2):
    """b minus a (unpaired). Returns difference of means, 95% interval, P(diff > 0)."""
    if not a or not b:
        return None
    rng = random.Random(seed)
    na, nb, diffs = len(a), len(b), []
    for _ in range(B):
        diffs.append(sum(rng.choices(b, k=nb)) / nb - sum(rng.choices(a, k=na)) / na)
    diffs.sort()
    return {"diff": mean(b) - mean(a), "lo": _pct(diffs, 0.025), "hi": _pct(diffs, 0.975), "p_pos": sum(1 for d in diffs if d > 0) / B}


def month_groups(trades):
    g = {}
    for t in trades:
        g.setdefault(t["entry_date"][:7], []).append(t["r_multiple"])
    return list(g.values())


# ---------------------------------------------------------------- the report
def detail_report(names, runs, equity0, bench_vals, split, slip_pct, boot=2000):
    """Prints extra tables and returns everything as a dict. bench_vals: index closes aligned to [start day] + curve days."""
    info = {}
    for n in names:
        r = runs[n]
        dates = [d for d, _, _ in r["curve"]]
        vals = [e for _, e, _ in r["curve"]]
        allv = [equity0] + vals
        rets = daily_returns(allv)
        nd = len(vals)
        lw, up, cur_dd = underwater(allv)
        months = period_returns(dates, vals, equity0, 7)
        closed = sum(t["pnl"] for t in r["trades"])
        ba = beta_alpha(rets, daily_returns(bench_vals)) if bench_vals and len(bench_vals) == len(allv) else None
        info[n] = {
            "end_equity": allv[-1], "net_pnl": allv[-1] - equity0, "closed_pnl": closed, "open_pnl": r["open_pnl"],
            "cagr": cagr(equity0, allv[-1], nd), "ann_vol": stdev(rets) * math.sqrt(252), "sharpe": sharpe(rets),
            "sortino": sortino(rets), "max_dd": max_drawdown(allv), "calmar": None,
            "longest_underwater_days": lw, "pct_days_underwater": 100 * up, "ending_drawdown": cur_dd,
            "best_month": max(months, key=lambda m: m[2]) if months else None,
            "worst_month": min(months, key=lambda m: m[2]) if months else None,
            "pct_positive_months": 100.0 * sum(1 for m in months if m[2] > 0) / len(months) if months else 0.0,
            "beta_alpha_corr": ba, "years": period_returns(dates, vals, equity0, 4),
            "quality": trade_quality(r["trades"], nd, slip_pct),
        }
        if info[n]["max_dd"] < 0:
            info[n]["calmar"] = info[n]["cagr"] / abs(info[n]["max_dd"])

    W = 16
    print("\nDOLLARS (start $%.0f; net of costs; costs shown are an estimate: 2 x slippage x entry value)" % equity0)
    h = "%-*s %11s %11s %11s %11s %11s" % (W, "config", "net P&L", "end equity", "closed", "still open", "est. costs")
    print(h); print("-" * len(h))
    for n in names:
        i = info[n]
        print("%-*s %+11.2f %11.2f %+11.2f %+11.2f %11.2f" % (W, n, i["net_pnl"], i["end_equity"], i["closed_pnl"], i["open_pnl"], i["quality"]["est_costs_usd"]))

    print("\nRETURN AND RISK (annualized; Sortino counts only down days; Calmar = CAGR / max drawdown)")
    h = "%-*s %7s %7s %7s %8s %7s %7s %10s %9s" % (W, "config", "CAGR", "vol", "Sharpe", "Sortino", "Calmar", "maxDD", "longest DD", "% in DD")
    print(h); print("-" * len(h))
    for n in names:
        i = info[n]
        print("%-*s %6.1f%% %6.1f%% %7.2f %8.2f %7s %6.1f%% %7d d %8.0f%%" % (
            W, n, 100 * i["cagr"], 100 * i["ann_vol"], i["sharpe"], i["sortino"],
            ("%.2f" % i["calmar"]) if i["calmar"] is not None else "n/a", 100 * i["max_dd"], i["longest_underwater_days"], i["pct_days_underwater"]))
    print("\nMONTHS AND MARKET LINK (alpha/beta from daily returns against the S&P 500)")
    h = "%-*s %-20s %-20s %7s %7s %6s %6s" % (W, "config", "best month", "worst month", "% up", "alpha", "beta", "corr")
    print(h); print("-" * len(h))
    for n in names:
        i = info[n]
        bm, wm = i["best_month"], i["worst_month"]
        ba = i["beta_alpha_corr"]
        print("%-*s %-20s %-20s %6.0f%% %7s %6s %6s" % (
            W, n, ("%s %+.1f%%" % (bm[0], 100 * bm[2])) if bm else "n/a", ("%s %+.1f%%" % (wm[0], 100 * wm[2])) if wm else "n/a",
            i["pct_positive_months"], ("%+.1f%%" % (100 * ba[1])) if ba else "n/a", ("%.2f" % ba[0]) if ba else "n/a", ("%.2f" % ba[2]) if ba else "n/a"))

    print("\nTRADE QUALITY")
    h = "%-*s %6s %9s %9s %7s %7s %8s %7s %8s %6s %7s %7s" % (W, "config", "win%", "avg win$", "avg loss$", "payoff", "exp R", "loss run", "days", "per year", "gaps", "<-2R", "worst R")
    print(h); print("-" * len(h))
    for n in names:
        q = info[n]["quality"]
        print("%-*s %5.1f%% %9.2f %9.2f %7s %+7.3f %8d %7.1f %8.0f %6d %7d %7.2f" % (
            W, n, q["win_rate_pct"], q["avg_win_usd"], q["avg_loss_usd"], ("%.2f" % q["payoff_ratio"]) if q["payoff_ratio"] else "n/a",
            q["expectancy_R"], q["longest_losing_streak"], q["avg_days_held"], q["trades_per_year"], q["gap_stop_exits"], q["worse_than_minus2R"], q["worst_R"]))
    print("(loss run = longest string of losing trades; gaps = exits where the open was already through the stop)")

    years = sorted({y for n in names for y, _, _ in info[n]["years"]})
    print("\nEQUITY CHANGE BY CALENDAR YEAR ($; first and last years may be partial)")
    h = "%-*s " % (W, "config") + " ".join("%9s" % y for y in years)
    print(h); print("-" * len(h))
    for n in names:
        d = {y: p for y, p, _ in info[n]["years"]}
        print("%-*s " % (W, n) + " ".join(("%+9.0f" % d[y]) if y in d else "%9s" % "-" for y in years))

    print("\nHOW SURE ARE WE? expectancy per trade in R, 95%% interval from resampling whole entry-months (%d resamples)" % boot)
    print("P(>0) = share of resamples with a positive average. Rule of thumb: an interval that spans zero is not evidence of an edge.")
    h = "%-*s | %-31s | %-31s | %s" % (W, "config", "all trades", "before split", "vs baseline, before split (unpaired)")
    print(h); print("-" * len(h))
    base = names[0]
    cis = {}
    for n in names:
        tr = runs[n]["trades"]
        row = []
        for tag, sub in (("all", tr), ("before", [t for t in tr if t["exit_date"] <= split])):
            ci = boot_mean([t["r_multiple"] for t in sub], boot, 1, month_groups(sub))
            cis[(n, tag)] = ci
            row.append("%+.3f [%+.3f,%+.3f] %3.0f%%" % (ci["mean"], ci["lo"], ci["hi"], 100 * ci["p_pos"]) if ci else "n/a")
        if n == base:
            d = "baseline"
        else:
            a_ = [t["r_multiple"] for t in runs[base]["trades"] if t["exit_date"] <= split]
            b_ = [t["r_multiple"] for t in runs[n]["trades"] if t["exit_date"] <= split]
            bd = boot_diff(a_, b_, boot)
            d = ("%+.3f [%+.3f,%+.3f] P(>0) %.0f%%" % (bd["diff"], bd["lo"], bd["hi"], 100 * bd["p_pos"])) if bd else "n/a"
        print("%-*s | %-31s | %-31s | %s" % (W, n, row[0], row[1], d))
        info[n]["bootstrap"] = {k[1]: v for k, v in cis.items() if k[0] == n}

    reasons = {}
    for t in runs[base]["trades"]:
        e = reasons.setdefault(t["exit_reason"], [0, 0.0, 0.0, 0])
        e[0] += 1; e[1] += t["pnl"]; e[2] += t["r_multiple"]; e[3] += t["pnl"] > 0
    print("\nEXIT REASONS (%s)" % base)
    h = "%-24s %6s %11s %8s %6s" % ("reason", "trades", "P&L $", "avg R", "win%")
    print(h); print("-" * len(h))
    for k, (c, p, rr, w) in sorted(reasons.items(), key=lambda kv: -kv[1][0]):
        print("%-24s %6d %+11.2f %+8.3f %5.0f%%" % (k, c, p, rr / c, 100.0 * w / c))
    return info
