#!/bin/bash
# Research queue for the GitHub job. Outputs go to trader/research/ (committed). Edit and push to rerun. Run 2026-12-15g (Addendum 35 A/B/C)
set -x
S=skills/balanced-backtest/scripts
O=trader/research; mkdir -p $O
ETFS=$(python -c "import sys; sys.path.insert(0,'$S'); import paper; print(' '.join(paper.ETFS))")
python - <<PY
import sys, os; sys.path.insert(0, 'skills/balanced-scanner/scripts'); import scan
for t in "$ETFS".split() + ["%5EVIX", "%5EDJI"]:
    for root, rng in (("trader10", "10y"), ("trader", "5y")):
        p = os.path.join(root, "cache", t + ".json")
        try:
            scan.fetch_bars(t, os.path.join(root, "cache"), cache_hours=1e6, refresh=t.startswith("%5E") or not os.path.exists(p), rng=rng)
        except Exception as ex:
            print("fetch", t, root, "failed:", ex)
PY
# 35C first (network only, quick)
python $S/news_vol.py fetch --out $O/news35
python $S/news_vol.py fetch-prices --cache trader10/cache
python $S/news_vol.py run --cache trader10/cache --out $O/news35
# 35B long history
python $S/longhist.py fetch --dir trader_long
python $S/longhist.py run --dir trader_long --start 1999-12-01 --end 2026-11-20 --half 2013-01-01 --out $O/longhist35
# 35A stock sleeves x new indicators
python $S/grid2.py --out-dir trader10 --start 2017-11-30 --end 2026-11-20 --etfs "$ETFS" > /dev/null
python $S/regime35.py run --out-dir trader10 --start 2017-11-30 --end 2026-11-20 --half 2022-11-30 --core trader10/grid2/equity.csv > /dev/null
mkdir -p $O/regime35_10 && cp trader10/regime35/* $O/regime35_10/
python $S/grid2.py --out-dir trader --start 2022-11-30 --end 2026-11-20 --etfs "$ETFS" > /dev/null
python $S/regime35.py run --out-dir trader --start 2022-11-30 --end 2026-11-20 --half 2024-11-29 --core trader/grid2/equity.csv > /dev/null
mkdir -p $O/regime35_5 && cp trader/regime35/* $O/regime35_5/
python $S/regime35.py judge $O/regime35_10/summary.csv $O/regime35_5/summary.csv --out $O/regime35
