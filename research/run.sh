#!/bin/bash
# Research queue for the GitHub job. Outputs go to trader/research/ (committed). Edit and push to rerun. Run 2026-12-14c (Addendum 24)
set -x
S=skills/balanced-backtest/scripts
O=trader/research; mkdir -p $O
G="c3_w,c3_w_stop,c5_w,c5_w_stop,c7_w,c7_w_stop,c10_w,c10_w_stop,c3_h,c3_h_stop,c5_h,c5_h_stop,c7_h,c7_h_stop,c10_h,c10_h_stop"
python $S/grid.py --out-dir trader10 --start 2017-11-30 --end 2026-11-20 > $O/grid10.log 2>&1
python $S/conc.py --out-dir trader10 --start 2017-11-30 --end 2026-11-20 --core-file trader10/grid/equity.csv --half 2022-11-30 --configs $G --weights 0.1,0.2,0.3 --name grid24 > /dev/null
mkdir -p $O/grid24_10 && cp trader10/grid24/* $O/grid24_10/
python $S/grid.py --out-dir trader --start 2022-11-30 --end 2026-11-20 > $O/grid5.log 2>&1
python $S/conc.py --out-dir trader --start 2022-11-30 --end 2026-11-20 --core-file trader/grid/equity.csv --half 2024-11-29 --configs $G --weights 0.1,0.2,0.3 --name grid24 > /dev/null
mkdir -p $O/grid24_5 && cp trader/grid24/* $O/grid24_5/
