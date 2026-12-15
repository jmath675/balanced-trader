#!/bin/bash
# Research queue for the GitHub job. Outputs go to trader/research/ (committed). Edit and push to rerun. Run 2026-12-15j (Addendum 38 metric combinations)
set -x
S=skills/balanced-backtest/scripts
O=trader/research; mkdir -p $O
ETFS=$(python -c "import sys; sys.path.insert(0,'$S'); import paper; print(' '.join(paper.ETFS))")
python - <<PY
import sys, os; sys.path.insert(0, 'skills/balanced-scanner/scripts'); import scan
for t in "$ETFS".split() + ["%5EVIX"]:
    for root, rng in (("trader10", "10y"), ("trader", "5y")):
        p = os.path.join(root, "cache", t + ".json")
        try:
            scan.fetch_bars(t, os.path.join(root, "cache"), cache_hours=1e6, refresh=t.startswith("%5E") or not os.path.exists(p), rng=rng)
        except Exception as ex:
            print("fetch", t, root, "failed:", ex)
PY
# 38: metric combinations x conditions next to the stock core, 10y and 5y, then the family-level judge
python $S/grid2.py --out-dir trader10 --start 2017-11-30 --end 2026-11-20 --etfs "$ETFS" > /dev/null
time python $S/combos38.py run --out-dir trader10 --start 2017-11-30 --end 2026-11-20 --half 2022-11-30 --core trader10/grid2/equity.csv > /dev/null
mkdir -p $O/combos38_10 && cp trader10/combos38/* $O/combos38_10/
python $S/grid2.py --out-dir trader --start 2022-11-30 --end 2026-11-20 --etfs "$ETFS" > /dev/null
time python $S/combos38.py run --out-dir trader --start 2022-11-30 --end 2026-11-20 --half 2024-11-29 --core trader/grid2/equity.csv > /dev/null
mkdir -p $O/combos38_5 && cp trader/combos38/* $O/combos38_5/
time python $S/combos38.py judge $O/combos38_10 $O/combos38_5 --out $O/combos38
