#!/usr/bin/env python3
"""After-tax view of the momentum backtest (reads trader/momentum/equity.csv). Python 3.8+, standard library only.

  py aftertax.py                         # defaults: short-term 33%, long-term 24% (24% federal bracket + ~9% state: change to yours)
  py aftertax.py --st 0.32 --lt 0.15

Active strategies: if trader/momentum/realized.csv exists (momentum.py writes it), each year's REALIZED short- and long-term gains are
taxed at their rates (losses offset gains and carry forward); unrealized gains stay untaxed until sold. Otherwise every year's net
gain is taxed at the short-term rate (conservative). Either way the tax leaves the account at year end and stops compounding.
S&P 500: buy and hold, taxed once at the LONG-term rate when sold at the end (also shown unsold, 0 tax).
Ignores wash sales, the $3,000 loss deduction and dividends (the S&P series is price-only, so it understates the index by ~1-1.5%/yr).
Not tax advice.
"""
import argparse, csv, os

def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--st", type=float, default=0.33)
    ap.add_argument("--lt", type=float, default=0.24)
    ap.add_argument("--equity", type=float, default=10000.0)
    ap.add_argument("--file", default=os.path.join("trader", "momentum", "equity.csv"))
    ap.add_argument("--only", default="mom20_l500,l500_vol,l500_spx,l500_buf,l500_v35,l500_combo,spx_scaled")
    a = ap.parse_args()
    rows = list(csv.DictReader(open(a.file)))
    rp = os.path.join(os.path.dirname(a.file), "realized.csv")
    realized = {}
    if os.path.exists(rp):
        for r in csv.DictReader(open(rp)):
            realized.setdefault(r["strategy"], {})[r["year"]] = (float(r["short_term_gain"]), float(r["long_term_gain"]))
    cols = [c for c in a.only.split(",") if c in rows[0]]
    out = []
    for c in cols:
        v = [float(r[c]) for r in rows]
        if c == "spx_scaled":
            gain = v[-1] - a.equity
            sold = v[-1] - a.lt * max(0.0, gain)
            out.append(("S&P 500 (sold, LT tax)", v[-1], sold, v[-1] - sold))
            continue
        eq, scale, carry, start, taxes = a.equity, 1.0, 0.0, a.equity, 0.0
        for i, r in enumerate(rows):
            eq = v[i] * scale
            last_of_year = i == len(rows) - 1 or rows[i + 1]["date"][:4] != r["date"][:4]
            if last_of_year:
                if c in realized:
                    stg, ltg = realized[c].get(r["date"][:4], (0.0, 0.0))
                    stg -= carry                                 # carried losses offset short-term first
                    if stg < 0:
                        ltg += stg; stg = 0.0
                    if ltg < 0:
                        stg += ltg; ltg = 0.0
                    carry = -stg if stg < 0 else 0.0
                    stg = max(0.0, stg)
                    tax = a.st * stg + a.lt * ltg
                else:
                    d = eq - start                               # this year's net gain or loss
                    taxable = max(0.0, d - carry) if d > 0 else 0.0
                    carry = max(0.0, carry - d) if d > 0 else carry - d
                    tax = a.st * taxable
                if tax > 0:
                    scale *= (eq - tax) / eq
                    eq -= tax
                    taxes += tax
                start = eq
        out.append((c + (" *" if c in realized else ""), v[-1], eq, taxes))
    print("AFTER TAX (short-term %.0f%%, long-term %.0f%%) | start $%.0f | %s -> %s" % (100 * a.st, 100 * a.lt, a.equity, rows[0]["date"], rows[-1]["date"]))
    print("%-24s %11s %9s %11s %9s %10s" % ("strategy", "pre-tax", "return", "after-tax", "return", "taxes paid"))
    for n, pre, post, tx in out:
        print("%-24s %11.0f %8.1f%% %11.0f %8.1f%% %10.0f" % (n, pre, 100 * (pre / a.equity - 1), post, 100 * (post / a.equity - 1), tx))
    if realized:
        print("* taxed on realized short/long-term gains; tax on gains still open at the end is deferred, as for the S&P held")

if __name__ == "__main__":
    main()
