#!/bin/bash
# Research queue for the GitHub job. Outputs go to trader/research/ (committed). Edit and push to rerun. Run 2026-12-15 (Addendum 28: GitHub traders)
set -x
S=skills/balanced-backtest/scripts
O=trader/research; mkdir -p $O
ETFS=$(python -c "import sys; sys.path.insert(0,'$S'); import paper; print(' '.join(paper.ETFS))")
python - <<PY
import sys, os; sys.path.insert(0, 'skills/balanced-scanner/scripts'); import scan
for t in "$ETFS".split():
    for root, rng in (("trader10", "10y"), ("trader", "5y")):
        p = os.path.join(root, "cache", t + ".json")
        try:
            scan.fetch_bars(t, os.path.join(root, "cache"), cache_hours=1e6, refresh=not os.path.exists(p), rng=rng)
        except Exception as ex:
            print("ETF", t, root, "failed:", ex)
PY
python $S/ghtraders.py --out-dir trader10 --start 2017-11-30 --end 2026-11-20 --half 2022-11-30 --etfs "$ETFS" --ref $O/add25_10/grid2_equity.csv > /dev/null
mkdir -p $O/ghtraders_10 && cp trader10/ghtraders/* $O/ghtraders_10/
python $S/ghtraders.py --out-dir trader --start 2022-11-30 --end 2026-11-20 --half 2024-11-29 --etfs "$ETFS" --ref $O/add25_5/grid2_equity.csv > /dev/null
mkdir -p $O/ghtraders_5 && cp trader/ghtraders/* $O/ghtraders_5/
