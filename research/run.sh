#!/bin/bash
# Research queue for the GitHub job. Outputs go to trader/research/ (committed). Edit and push to rerun. Run 2026-12-14d (Addendum 25)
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
G="c7_w,c10_w,c20_w"
python $S/grid2.py --out-dir trader10 --start 2017-11-30 --end 2026-11-20 --etfs "$ETFS" > $O/grid2_10.log 2>&1
python $S/conc.py --out-dir trader10 --start 2017-11-30 --end 2026-11-20 --core-file trader10/grid2/equity.csv --core-col fw_u500_etf --half 2022-11-30 --configs $G --weights 0.1,0.2 --name add25 > /dev/null
mkdir -p $O/add25_10 && cp trader10/add25/* $O/add25_10/ && cp trader10/grid2/equity.csv $O/add25_10/grid2_equity.csv
python $S/grid2.py --out-dir trader --start 2022-11-30 --end 2026-11-20 --etfs "$ETFS" > $O/grid2_5.log 2>&1
python $S/conc.py --out-dir trader --start 2022-11-30 --end 2026-11-20 --core-file trader/grid2/equity.csv --core-col fw_u500_etf --half 2024-11-29 --configs $G --weights 0.1,0.2 --name add25 > /dev/null
mkdir -p $O/add25_5 && cp trader/add25/* $O/add25_5/ && cp trader/grid2/equity.csv $O/add25_5/grid2_equity.csv
