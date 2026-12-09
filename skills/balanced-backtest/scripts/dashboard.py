#!/usr/bin/env python3
"""Build the results dashboard: one self-contained web page from the files under trader/. Python 3.8+, standard library only.

  py skills\\balanced-backtest\\scripts\\dashboard.py            # -> docs\\index.html (open it in a browser)
  py skills\\balanced-backtest\\scripts\\dashboard.py --out x.html

Tabs: backtest equity vs the S&P 500 with drawdowns, every momentum variant and its addendum result, paper trading,
the live account's latest order list, and the retired experiments. The data is embedded in the page as CSV blocks, so it opens
straight from disk (charts load d3 from a CDN, so it needs internet). The daily GitHub job rebuilds it after each paper run.
Reads only trader/ result files: never your brokerage exports. Not financial advice.
"""
import argparse, csv, datetime as dt, glob, io, json, os, re

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
PAGE = os.path.join(HERE, "dashboard_page.html")
D3 = "https://cdn.jsdelivr.net/npm/d3@7.9.0/dist/d3.min.js"


def rows(path, cols=None):
    if not os.path.exists(path):
        return []
    with open(path, newline="") as f:
        out = list(csv.DictReader(f))
    return [{c: r.get(c, "") for c in cols} for r in out] if cols else out


def collect(trader):
    p = lambda *a: os.path.join(trader, *a)
    data = {}
    eq = rows(p("momentum", "equity.csv"))
    data["momentum_equity"] = eq
    summ = rows(p("momentum", "summary.csv"))
    for r in summ:
        passed = [f"A{n}" for n in (5, 7, 8) if r.get(f"addendum{n}_pass") == "yes"]
        failed = any(r.get(f"addendum{n}_pass") == "no" for n in (5, 7, 8))
        r["addendum_pass"] = "; ".join(passed) or ("failed" if failed else "")
    data["momentum_summary"] = [{c: r.get(c, "") for c in ["strategy", "return_pct", "cagr_pct", "sharpe", "max_drawdown_pct",
                                "longest_underwater_days", "before_return_pct", "after_return_pct", "alpha_pct", "beta", "addendum_pass", "end_equity"]} for r in summ]
    spx = {r["date"]: r.get("spx_scaled", "") for r in eq}
    names = ["growth", "gapfilter", "confirm", "runner", "combo", "earnings"]
    merged = {}
    for n in names:
        for r in rows(p("backtest", f"{n}_equity.csv")):
            merged.setdefault(r["date"], {})[n] = r["equity"]
    data["setups_equity"] = [dict({"date": d}, **{n: v.get(n, "") for n in names}, spx=spx.get(d, "")) for d, v in sorted(merged.items())]
    data["setups_summary"] = rows(p("backtest", "summary.csv"), ["config", "return_pct", "sharpe", "max_drawdown_pct", "trades",
                                  "win_rate_pct", "expectancy_R", "expectancy_ci_lo", "expectancy_ci_hi", "alpha_pct", "beta"])
    data["paper_ledger"] = rows(p("paper", "ledger.csv"))
    data["live_orders"] = live_orders(trader)
    other = []
    for study, f in (("Congress trades (2024-02 on)", p("congress_bt", "summary.csv")), ("Insider buys (2022-04 on)", p("insiders_bt", "summary.csv"))):
        for r in rows(f):
            other.append({"study": study, "strategy": r["strategy"], "return_pct": r["return_pct"], "sharpe": r["sharpe"], "max_drawdown_pct": r["max_drawdown_pct"]})
    data["other_studies"] = other
    data["earnings_drift"] = rows(p("earnings_drift", "summary.csv"), ["group", "period", "events", "mean_abnormal_pct", "ci_lo_pct", "ci_hi_pct", "win_pct"])
    return data


def live_orders(trader):
    files = sorted(glob.glob(os.path.join(trader, "live", "orders_*.md")), key=os.path.getmtime)
    if not files:
        return []
    text = open(files[-1], encoding="utf-8").read()
    try:
        held = json.load(open(os.path.join(trader, "live", "state.json"))).get("sh", {})
    except (OSError, ValueError):
        held = {}
    buys = text.split("**Buy**", 1)[1] if "**Buy**" in text else ""
    out = []
    for m in re.finditer(r"^- (\S+): \$([\d.,]+)", buys, re.M):
        sym = m.group(1)
        out.append({"symbol": sym, "dollars": m.group(2).replace(",", ""), "shares": str(round(held.get(sym, 0), 4)),
                    "kind": "Index fund" if sym == "VOO" else ("ETF" if sym in ETFS else "Stock")})
    out.sort(key=lambda r: -float(r["dollars"]))
    return out


ETFS = set(("XLK XLF XLE XLV XLI XLY XLP XLU XLB XLRE XLC SMH IGV XBI KRE ITB XOP GDX QQQ IWM MDY EFA EEM VGK EWJ EWZ EWG EWU "
            "EWT EWY INDA FXI GLD SLV USO DBC TLT IEF HYG TIP").split())

SHIM = """<script>
// stand-in for the hosted dashboard runtime: data embedded at build time, drawings rerun on resize
(() => {
  const DATA = {};
  document.querySelectorAll('script[type="text/csv"][data-id]').forEach((s) => { DATA[s.dataset.id] = d3.csvParse(s.textContent.trim()); });
  const draws = {}, calcs = {};
  const visible = (el) => !el.closest('[hidden]');
  window.dash = {
    colors: ['var(--c0)', 'var(--c1)', 'var(--c2)', 'var(--c3)', 'var(--c4)', 'var(--c5)', 'var(--c6)', 'var(--c7)'],
    data(id) {
      if (calcs[id]) { try { return { status: 'ok', data: calcs[id].fn(...calcs[id].inputs.map((i) => DATA[i] || [])) }; } catch (e) { console.error(e); return { status: 'error', data: null }; } }
      return id in DATA ? { status: 'ok', data: DATA[id] } : { status: 'missing', data: [] };
    },
    calc(id, o) { calcs[id] = o; },
    draw(name, fn) {
      if (fn) { draws[name] = fn; return; }
      document.querySelectorAll('[data-draw="' + name + '"]').forEach((el) => { if (visible(el) && draws[name]) draws[name](el); });
    },
    drawAll() { Object.keys(draws).forEach((n) => dash.draw(n)); },
    setLink(name) { history.replaceState(null, '', '#' + name); setTimeout(() => dash.drawAll(), 0); },
    onData(fn) { fn(); },
  };
  window.addEventListener('DOMContentLoaded', () => dash.drawAll());
  let t = null; window.addEventListener('resize', () => { clearTimeout(t); t = setTimeout(() => dash.drawAll(), 150); });
  window.addEventListener('beforeprint', () => setTimeout(() => dash.drawAll(), 0));
})();
</script>"""

HEAD = """<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="robots" content="noindex">
<title>Balanced Trader dashboard</title>
<style>
:root { color-scheme: light dark;
  --color-fg: #1f1e1d; --color-fg-muted: #6b6a66; --color-bg: #faf9f5; --color-panel: #ffffff; --color-border-line: #e5e3dc;
  --color-ok: #2f7d4f; --color-warn: #b7791f; --color-bad: #b4433a;
  --cds-chart-muted: #9a9890; --cds-chart-grid: #eceae4; --cds-chart-axis: #c9c6bd; --cds-chart-reference: #8a877f; --cds-text-secondary: #6b6a66;
  --cds-surface-popover: #ffffff; --cds-border: #dcd9d0; --cds-shadow-popover: 0 4px 16px rgba(0,0,0,.12);
  --c0: #257de0; --c1: #f47230; --c2: #00b894; --c3: #f2a600; --c4: #ee7fac; --c5: #008a17; --c6: #6a4ce2; --c7: #ec4647;
  --font-anthropic-sans: system-ui, -apple-system, "Segoe UI", sans-serif; --font-anthropic-serif: Georgia, "Times New Roman", serif;
  --cds-font-size-caption: 12px; --cds-font-size-body: 15px; --cds-font-size-heading: 18px; --cds-font-size-title: 28px; --cds-font-weight-medium: 600;
  --cds-gap-xs: 4px; --cds-gap-sm: 8px; --cds-gap-md: 12px; --cds-gap-lg: 20px; --cds-gap-xl: 32px;
  --cds-pad-xs: 4px; --cds-pad-sm: 8px; --cds-pad-md: 12px; --cds-pad-lg: 16px; --cds-pad-xl: 24px; --cds-radius: 10px; }
@media (prefers-color-scheme: dark) { :root {
  --color-fg: #eceae4; --color-fg-muted: #a3a097; --color-bg: #1c1b19; --color-panel: #262523; --color-border-line: #3a3935;
  --color-ok: #5cc28a; --color-bad: #ef7a6f; --cds-chart-muted: #8a877f; --cds-chart-grid: #33322e; --cds-chart-axis: #55534d;
  --cds-chart-reference: #8a877f; --cds-text-secondary: #a3a097; --cds-surface-popover: #2e2d2a; --cds-border: #45433e;
  --c0: #338ced; --c1: #e76624; --c2: #00a888; --c3: #d28e05; --c4: #e24d8b; --c5: #0aac23; --c6: #9887ef; --c7: #eb6263; } }
body { margin: 0; background: var(--color-bg); color: var(--color-fg); font-family: var(--font-anthropic-sans); font-size: var(--cds-font-size-body); line-height: 1.45; }
#dash-root { max-width: 1200px; margin: 0 auto; padding: 24px 16px 48px; }
.bt-built { font-size: var(--cds-font-size-caption); color: var(--color-fg-muted); margin-top: var(--cds-gap-lg); }
</style>
<script src="__D3__"></script>
</head><body><div id="dash-root">
"""


def to_csv(rows_):
    if not rows_:
        return ""
    buf = io.StringIO()
    w = csv.DictWriter(buf, list(rows_[0].keys()), lineterminator="\n")
    w.writeheader()
    w.writerows(rows_)
    return buf.getvalue().replace("</", "<\\/")


def build(trader, out):
    data = collect(trader)
    page = open(PAGE, encoding="utf-8").read()
    blob = "".join(f'<script type="text/csv" data-id="{k}">\n{to_csv(v)}</script>\n' for k, v in data.items())
    built = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    last = data["paper_ledger"][-1]["date"] if data["paper_ledger"] else "none yet"
    html = (HEAD.replace("__D3__", D3) + blob + SHIM + "\n" + page
            + f'\n<p class="bt-built">Built {built} from trader/ in the balanced-trader repo. Latest paper mark: {last}. Not financial advice.</p>\n</div></body></html>\n')
    os.makedirs(os.path.dirname(os.path.abspath(out)), exist_ok=True)
    with open(out, "w", encoding="utf-8") as f:
        f.write(html)
    return data


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--trader", default=os.path.join(ROOT, "trader"), help="results folder (default: trader/)")
    ap.add_argument("--out", default=os.path.join(ROOT, "docs", "index.html"), help="page to write (default: docs/index.html)")
    a = ap.parse_args()
    data = build(a.trader, a.out)
    print(f"dashboard -> {a.out} ({', '.join(f'{k} {len(v)}' for k, v in data.items())})")


if __name__ == "__main__":
    main()
