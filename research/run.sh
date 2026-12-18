#!/bin/bash
# Research queue for the GitHub job. Outputs go to trader/research/ (committed). Edit and push to rerun. Run 2026-12-15i (Addendum 36 luck check)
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
# 35B long history (index + sector funds), with equity/regime dumps
python $S/longhist.py fetch --dir trader_long
python $S/longhist.py run --dir trader_long --start 1999-12-01 --end 2026-11-20 --half 2013-01-01 --out $O/luck36/long --dump
# 35A stock sleeves x new indicators, 10y and 5y, with equity/regime dumps
python $S/grid2.py --out-dir trader10 --start 2017-11-30 --end 2026-11-20 --etfs "$ETFS" > /dev/null
python $S/regime35.py run --out-dir trader10 --start 2017-11-30 --end 2026-11-20 --half 2022-11-30 --core trader10/grid2/equity.csv --dump > /dev/null
mkdir -p $O/luck36/r35_10 && cp trader10/regime35/* $O/luck36/r35_10/
python $S/grid2.py --out-dir trader --start 2022-11-30 --end 2026-11-20 --etfs "$ETFS" > /dev/null
python $S/regime35.py run --out-dir trader --start 2022-11-30 --end 2026-11-20 --half 2024-11-29 --core trader/grid2/equity.csv --dump > /dev/null
mkdir -p $O/luck36/r35_5 && cp trader/regime35/* $O/luck36/r35_5/
# Addendum 36 luck-check analysis (scripts being written separately; each line is allowed to fail without stopping the queue)
python $S/luckcheck.py audit $O/sleeves34_10 --set2 $O/sleeves34_5 --half 2022-11-30 --half2 2024-11-29 --n-prev 136 --out $O/luck36/audit34 || true
python $S/luckcheck.py audit $O/luck36/r35_10 --set2 $O/luck36/r35_5 --half 2022-11-30 --half2 2024-11-29 --n-prev 168 --out $O/luck36/audit35a || true
python $S/luckcheck.py audit $O/luck36/long --half 2013-01-01 --n-prev 18 --out $O/luck36/audit35b || true
for D in sleeves34_10:2022-11-30 luck36/r35_10:2022-11-30 luck36/long:2013-01-01 ; do set=${D%%:*}; h=${D##*:}; n=$(basename $set); python $S/luck_sim.py placebo $O/$set --half $h --n 1000 --out $O/luck36/placebo_$n || true; python $S/luck_sim.py power $O/$set --half $h --out $O/luck36/power_$n || true; done
python $S/luck_sim.py walk $O/luck36/long --start-oos 2005-11-30 --out $O/luck36/walk_long || true
python $S/luck_sim.py walk $O/sleeves34_10 --start-oos 2020-11-30 --out $O/luck36/walk34 || true
python $S/luck_sim.py walk $O/luck36/r35_10 --start-oos 2020-11-30 --out $O/luck36/walk35a || true
