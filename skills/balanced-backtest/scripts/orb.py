#!/usr/bin/env python3
"""The original day-trader-skill's default trade, replayed on 5-minute bars (exploratory, Addendum 18). Python 3.9+ (zoneinfo).

  py orb.py [--out-dir trader]     # needs trader/intraday/*.json from fetch_intraday.py

Opening-range breakout as in trader-entry + trader-exit defaults: range = high/low of 9:30-9:45; entry at the close of the first
5-minute bar (9:45-15:30) that closes above the range high; stop = range midpoint; target = 2R (entry + 2 x (entry - stop));
out at 15:55 otherwise. 0.05% per side. Long only. Each day the money is split equally over that day's trades (all trades in
the 100 most-traded stocks), idle otherwise. 'gappers' = only stocks that opened 2%+ above the prior close ("in play").
"""
import argparse, glob, json, os, statistics as S
from datetime import datetime
from zoneinfo import ZoneInfo
NY = ZoneInfo("America/New_York"); SLIP = 0.0005


def days(path):
    r = json.load(open(path))["chart"]["result"][0]; q = r["indicators"]["quote"][0]; out = {}
    for i, ts in enumerate(r.get("timestamp") or []):
        if None in (q["open"][i], q["high"][i], q["low"][i], q["close"][i]): continue
        t = datetime.fromtimestamp(ts, NY); out.setdefault(t.strftime("%Y-%m-%d"), []).append((t.strftime("%H:%M"), q["open"][i], q["high"][i], q["low"][i], q["close"][i]))
    return out


def trade(bars):
    rng = [b for b in bars if "09:30" <= b[0] < "09:45"]
    if len(rng) < 3: return None
    hi, lo = max(b[2] for b in rng), min(b[3] for b in rng); stop = (hi + lo) / 2
    after = [b for b in bars if b[0] >= "09:45"]
    for i, b in enumerate(after):
        if b[0] > "15:25": return None
        if b[4] > hi:
            e = b[4]; tgt = e + 2 * (e - stop)
            for c in after[i + 1:]:
                if c[3] <= stop: x = min(c[1], stop); break
                if c[2] >= tgt: x = max(c[1], tgt); break
                if c[0] >= "15:50": x = c[4]; break
            else:
                x = after[-1][4]
            return x * (1 - SLIP) / (e * (1 + SLIP)) - 1
    return None


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--out-dir", default="trader"); a = ap.parse_args()
    d = os.path.join(a.out_dir, "intraday"); D = {}
    for f in glob.glob(os.path.join(d, "*.json")):
        D[os.path.basename(f)[:-5].replace("%5E", "^")] = days(f)
    spx = D.pop("^GSPC", {})
    cal = sorted(spx)
    res = {"all": {}, "gappers": {}}
    for t, dd in D.items():
        prev = None
        for day in sorted(dd):
            r = trade(dd[day])
            if r is not None:
                res["all"].setdefault(day, []).append(r)
                if prev and dd[day][0][1] >= prev * 1.02: res["gappers"].setdefault(day, []).append(r)
            prev = dd[day][-1][4]
    print("ORIGINAL ORB (15-min range, stop = range middle, target 2R, flat 15:55) | %s -> %s, %d days, %d stocks" % (cal[0], cal[-1], len(cal), len(D)))
    for k, v in res.items():
        tr = [x for day in v.values() for x in day]
        eq = 1.0
        for day in cal: eq *= 1 + (S.mean(v[day]) if day in v else 0)
        print("  %-8s trades %5d  win %3.0f%%  avg/trade %+.3f%%  compounded (money split over each day's trades) %+.1f%%" % (
            k, len(tr), 100 * sum(x > 0 for x in tr) / max(1, len(tr)), 100 * S.mean(tr) if tr else 0, 100 * (eq - 1)))
    if cal:
        print("  S&P 500 same days: %+.1f%% (close to close)" % (100 * (spx[cal[-1]][-1][4] / spx[cal[0]][0][1] - 1)))
    print("  first day %s, last day %s: compare res_spx in trader/paper or momentum/equity.csv over the same dates" % (cal[0], cal[-1]))


if __name__ == "__main__":
    main()
