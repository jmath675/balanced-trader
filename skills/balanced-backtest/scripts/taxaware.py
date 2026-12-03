#!/usr/bin/env python3
"""Tax-aware versions of res_spx (exploratory, PREREGISTERED.md Addendum 15). Python 3.8+.

  py taxaware.py [--out-dir trader]     # writes trader/taxaware/equity.csv + realized.csv; then: py aftertax.py --file trader\\taxaware\\equity.csv --only res_spx,res_buf,res_lt,res_harv,spx_scaled

res_spx : the current strategy (top 20 residual momentum, full monthly rebalance, S&P for the volatility-scaled remainder).
res_buf : same picks, but keep a holding while it ranks in the top 40 (fewer sales, fewer short-term gains).
res_lt  : res_buf + never sell a winning position 300-365 days old unless it falls out of the top 100 (let it turn long-term).
res_lean: exactly the top 20, but no monthly trims of kept names and the S&P slice is only sold as needed (not reset).
res_lean_lt: res_lean + the 300-365 day rule.
res_harv: res_lt + at the December rebalance sell every position showing a loss (it may be bought back 30+ days later).
"""
import argparse, csv, os, sys
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import momentum as mo, dips

VARS = ["res_spx", "res_buf", "res_lt", "res_harv", "res_lean", "res_lean_lt"]


class TPort(mo.Port):
    def tax_rebalance(self, data, u, prev_t, ranked, top, scale, lt, harv, bufn=None, lean=False):
        px = lambda s: mo.px_open(data[s], u) or mo.px_close(data[s], prev_t)
        stocks = [s for s in self.sh if s != mo.SPX and mo.px_open(data[s], u) is not None]
        top_n, top100 = set(ranked[:bufn or mo.BUFFER_N]), set(ranked[:100])
        def protect(s):
            b = self.basis.get(s)
            return lt and b and s in top100 and 300 <= mo._days(b[1], u) <= 365 and self.sh[s] * px(s) > b[0]
        sells = [s for s in stocks if (s not in top_n and not protect(s)) or (harv and self.sh[s] * px(s) < self.basis.get(s, [0])[0])]
        self.trade_names(data, u, sells, {}, prev_t)
        if mo.SPX in self.sh and mo.px_open(data[mo.SPX], u) is not None and not lean:
            self.trade_names(data, u, [mo.SPX], {}, prev_t)
        val = self.value_at(data, u, prev_t)
        keep = [s for s in self.sh if s != mo.SPX]
        want = scale * val * (1 - 2 * self.slip)
        kept = sum(self.sh[s] * px(s) for s in keep)
        if kept > want and kept > 0:
            f = want / kept
            for s in keep:
                p = mo.px_open(data[s], u)
                if p is None:
                    continue
                d = self.sh[s] * (f - 1); cost = abs(d) * p * self.slip
                self._book(s, d, p, cost, u); self.cash -= d * p + cost
                self.traded += abs(d) * p; self.costs += cost; self.sh[s] += d
            kept = want
        if lean and mo.SPX in self.sh:                       # sell only the S&P slice the new stock buys need
            p = mo.px_open(data[mo.SPX], u)
            need = (scale * val * (1 - 2 * self.slip)) - kept - self.cash
            if p and need > 0:
                d = -min(self.sh[mo.SPX], need / p); cost = abs(d) * p * self.slip
                self._book(mo.SPX, d, p, cost, u); self.cash -= d * p + cost
                self.traded += abs(d) * p; self.costs += cost; self.sh[mo.SPX] += d
        banned = set(sells) if harv else set()
        new = [s for s in ranked if s not in self.sh and s not in banned][:max(0, top - len(keep))]
        if new and want > kept:
            each = min((want - kept) / len(new), scale * val / top)
            self.trade_names(data, u, [], {s: each / val for s in new}, prev_t)
        rest = self.value_at(data, u, prev_t) - sum(q * px(s) for s, q in self.sh.items())
        if rest > 0 and mo.px_open(data[mo.SPX], u) is not None:
            self.trade_names(data, u, [], {mo.SPX: rest / self.value_at(data, u, prev_t) / (1 + self.slip)}, prev_t)


def main(argv=None):
    ap = argparse.ArgumentParser(); ap.add_argument("--out-dir", default="trader"); ap.add_argument("--top", type=int, default=20)
    ap.add_argument("--start", default="2022-11-30"); ap.add_argument("--end", default="2026-11-20")
    a = ap.parse_args(argv)
    data, idx = dips.load(a.out_dir); data[mo.SPX] = idx
    cal = [d for d in idx["d"] if a.start <= d <= a.end]
    E, slip = 10000.0, 0.0005
    ports = {n: TPort(E, slip) for n in VARS + ["res_l500"]}
    curves = {n: [] for n in ports}
    pending = None
    for k, t in enumerate(cal):
        if pending and pending[0] == t:
            for n, tg in pending[1].items():
                if isinstance(tg, dict):
                    ports[n].rebalance(data, t, cal[k - 1], tg)
                else:
                    ports[n].tax_rebalance(data, t, cal[k - 1], tg[0], a.top, *tg[1:4], *tg[4:])
            pending = None
        if k > 0:
            for n in ports:
                curves[n].append(ports[n].value(data, t))
        if k < len(cal) - 1 and (k == 0 or cal[k + 1][:7] != t[:7]):
            names = dips.universe(data, t)
            rs = mo.residual_scores(data, idx, t, names)
            ranked = sorted(rs, key=lambda s: -rs[s])
            pick = ranked[:a.top]
            sc = mo.vol_scale([E] + curves["res_l500"])
            tg = {"res_l500": {s: 1.0 / len(pick) for s in pick}}
            tg["res_spx"] = {s: sc / len(pick) for s in pick}
            if sc < 1:
                tg["res_spx"][mo.SPX] = 1 - sc
            dec = cal[k + 1][5:7] == "12"
            tg["res_buf"] = (ranked, sc, False, False)
            tg["res_lt"] = (ranked, sc, True, False)
            tg["res_harv"] = (ranked, sc, True, dec)
            tg["res_lean"] = (ranked, sc, False, False, a.top, True)
            tg["res_lean_lt"] = (ranked, sc, True, False, a.top, True)
            pending = (cal[k + 1], tg)
    od = os.path.join(a.out_dir, "taxaware"); os.makedirs(od, exist_ok=True)
    with open(os.path.join(od, "equity.csv"), "w", newline="") as f:
        w = csv.writer(f); w.writerow(["date"] + VARS + ["spx_scaled"])
        i0 = mo.px_close(idx, cal[0])
        w.writerow([cal[0]] + [E] * len(VARS) + [E])
        for i, d in enumerate(cal[1:]):
            w.writerow([d] + [round(curves[n][i], 2) for n in VARS] + [round(E * mo.px_close(idx, d) / i0, 2)])
    with open(os.path.join(od, "realized.csv"), "w", newline="") as f:
        w = csv.writer(f); w.writerow(["strategy", "year", "short_term_gain", "long_term_gain"])
        for n in VARS:
            for y in sorted(ports[n].realized):
                w.writerow([n, y] + [round(x, 2) for x in ports[n].realized[y]])
    for n in VARS:
        p = ports[n]
        print("%-9s end %9.0f  turnover %5.1fx  realized ST %+8.0f LT %+8.0f" % (n, curves[n][-1], p.traded / E,
              sum(v[0] for v in p.realized.values()), sum(v[1] for v in p.realized.values())))


if __name__ == "__main__":
    main()
