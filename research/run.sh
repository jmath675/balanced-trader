#!/bin/bash
# Research queue for the GitHub job. Outputs go to trader/research/ (committed). Edit and push to rerun. Run 2026-12-15d (Addendum 28 reproduction debug)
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
python research/core_diff.py trader 2022-11-30 2023-02-15 "$ETFS" > $O/core_diff_5.log 2>&1
python research/core_diff.py trader10 2017-11-30 2018-02-15 "$ETFS" > $O/core_diff_10.log 2>&1
