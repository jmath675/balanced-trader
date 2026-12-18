#!/bin/bash
# Research queue for the GitHub job. Outputs go to trader/research/ (committed). Edit and push to rerun. Run 2026-12-16 (Addendum 39 five follow-ups)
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
# 39: long-history references, then per window: grid2 core, envregime round-2 rerun (on_h1/on_h2, new folder), ideas39 test B; then the judge
python $S/envregime.py fetch --dir trader_long
time python $S/ideas39.py longrun --dir trader_long --out $O/ideas39_long > /dev/null
python $S/grid2.py --out-dir trader10 --start 2017-11-30 --end 2026-11-20 --etfs "$ETFS" > /dev/null
time python $S/envregime.py corerun --round 2 --out-dir trader10 --long-dir trader_long --core trader10/grid2/equity.csv --start 2017-11-30 --end 2026-11-20 --half 2022-11-30 > /dev/null
mkdir -p $O/env39r2_10 && cp trader10/env37r2/* $O/env39r2_10/
time python $S/ideas39.py corerun --out-dir trader10 --long-dir trader_long --core trader10/grid2/equity.csv --start 2017-11-30 --end 2026-11-20 --half 2022-11-30 > /dev/null
mkdir -p $O/ideas39_10 && cp trader10/ideas39/* $O/ideas39_10/
python $S/grid2.py --out-dir trader --start 2022-11-30 --end 2026-11-20 --etfs "$ETFS" > /dev/null
time python $S/envregime.py corerun --round 2 --out-dir trader --long-dir trader_long --core trader/grid2/equity.csv --start 2022-11-30 --end 2026-11-20 --half 2024-11-29 > /dev/null
mkdir -p $O/env39r2_5 && cp trader/env37r2/* $O/env39r2_5/
time python $S/ideas39.py corerun --out-dir trader --long-dir trader_long --core trader/grid2/equity.csv --start 2022-11-30 --end 2026-11-20 --half 2024-11-29 > /dev/null
mkdir -p $O/ideas39_5 && cp trader/ideas39/* $O/ideas39_5/
mkdir -p $O/ideas39
time python $S/ideas39.py judge $O/ideas39_10/summary.csv $O/ideas39_5/summary.csv --long $O/ideas39_long/summary.csv --env37 $O/env39r2_10/summary.csv $O/env39r2_5/summary.csv --out $O/ideas39
