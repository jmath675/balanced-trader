#!/bin/bash
# Research queue for the GitHub job. Outputs go to trader/research/ (committed). Edit and push to rerun. Run 2026-12-15j (Addendum 37 round 1 rerun: FRED fetch fix)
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
# 37 test A: long history (Yahoo + FRED)
python $S/envregime.py fetch --dir trader_long
python $S/envregime.py longrun --dir trader_long --start 1999-12-01 --end 2026-11-20 --half 2013-01-01 --out $O/env37_long
# 37 test B: next to the stock core, 10y and 5y
python $S/grid2.py --out-dir trader10 --start 2017-11-30 --end 2026-11-20 --etfs "$ETFS" > /dev/null
python $S/envregime.py corerun --out-dir trader10 --long-dir trader_long --core trader10/grid2/equity.csv --start 2017-11-30 --end 2026-11-20 --half 2022-11-30 > /dev/null
mkdir -p $O/env37_10 && cp trader10/env37/* $O/env37_10/
python $S/grid2.py --out-dir trader --start 2022-11-30 --end 2026-11-20 --etfs "$ETFS" > /dev/null
python $S/envregime.py corerun --out-dir trader --long-dir trader_long --core trader/grid2/equity.csv --start 2022-11-30 --end 2026-11-20 --half 2024-11-29 > /dev/null
mkdir -p $O/env37_5 && cp trader/env37/* $O/env37_5/
python $S/envregime.py judge $O/env37_10/summary.csv $O/env37_5/summary.csv --long $O/env37_long/summary.csv --out $O/env37
