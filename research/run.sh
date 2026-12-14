#!/bin/bash
# Research queue for the GitHub job. Outputs go to trader/research/ (committed). Edit and push to rerun. Run 2026-12-14b
set -x
S=skills/balanced-backtest/scripts
O=trader/research; mkdir -p $O
python $S/grid.py --out-dir trader10 --start 2017-11-30 --end 2026-11-20 > $O/grid10.log 2>&1
cp trader10/grid/equity.csv $O/grid10_equity.csv
# Addendum 22 on 10 years (core r20_h)
python $S/bullbear.py --cache trader10/cache --start 2017-11-30 --end 2026-11-20 --core-file trader10/grid/equity.csv --core-col r20_h --out $O/bullbear10 > /dev/null
# Addendum 23 on 10 years (primary) and 5 years
python $S/conc.py --out-dir trader10 --start 2017-11-30 --end 2026-11-20 --core-file trader10/grid/equity.csv --half 2022-11-30 > /dev/null
mkdir -p $O/conc10 && cp trader10/conc/* $O/conc10/
python $S/grid.py --out-dir trader --start 2022-11-30 --end 2026-11-20 > $O/grid5.log 2>&1
python $S/conc.py --out-dir trader --start 2022-11-30 --end 2026-11-20 --core-file trader/grid/equity.csv --half 2024-11-29 > /dev/null
mkdir -p $O/conc5 && cp trader/conc/* $O/conc5/
ls -la $O
