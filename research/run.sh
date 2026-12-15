#!/bin/bash
# Research queue for the GitHub job. Outputs go to trader/research/ (committed). Edit and push to rerun. Run 2026-12-15f (Addendum 29: university research ideas)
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
FF=trader10/french; mkdir -p $FF
curl -sSfL -o $FF/ff5.zip https://mba.tuck.dartmouth.edu/pages/faculty/ken.French/ftp/F-F_Research_Data_5_Factors_2x3_daily_CSV.zip || echo "ff5 download failed"
curl -sSfL -o $FF/mom.zip https://mba.tuck.dartmouth.edu/pages/faculty/ken.French/ftp/F-F_Momentum_Factor_daily_CSV.zip || echo "mom download failed"
python $S/academic.py --out-dir trader10 --start 2017-11-30 --end 2026-11-20 --half 2022-11-30 --etfs "$ETFS" --ff5 $FF/ff5.zip --mom $FF/mom.zip --trials $O/ghtraders_10/equity.csv > /dev/null
mkdir -p $O/academic_10 && cp trader10/academic/* $O/academic_10/
python $S/academic.py --out-dir trader --start 2022-11-30 --end 2026-11-20 --half 2024-11-29 --etfs "$ETFS" --ff5 $FF/ff5.zip --mom $FF/mom.zip --trials $O/ghtraders_5/equity.csv > /dev/null
mkdir -p $O/academic_5 && cp trader/academic/* $O/academic_5/
exit 0
# Addendum 28 commands, kept for reference (already run; results in $O/ghtraders_10, ghtraders_5)
python $S/grid2.py --out-dir trader10 --start 2017-11-30 --end 2026-11-20 --etfs "$ETFS" > /dev/null
python $S/ghtraders.py --out-dir trader10 --start 2017-11-30 --end 2026-11-20 --half 2022-11-30 --etfs "$ETFS" --ref trader10/grid2/equity.csv > /dev/null
mkdir -p $O/ghtraders_10 && cp trader10/ghtraders/* $O/ghtraders_10/ && cp trader10/grid2/equity.csv $O/ghtraders_10/grid2_equity.csv
python $S/grid2.py --out-dir trader --start 2022-11-30 --end 2026-11-20 --etfs "$ETFS" > /dev/null
python $S/ghtraders.py --out-dir trader --start 2022-11-30 --end 2026-11-20 --half 2024-11-29 --etfs "$ETFS" --ref trader/grid2/equity.csv > /dev/null
mkdir -p $O/ghtraders_5 && cp trader/ghtraders/* $O/ghtraders_5/ && cp trader/grid2/equity.csv $O/ghtraders_5/grid2_equity.csv
