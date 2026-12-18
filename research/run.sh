#!/bin/bash
# Research queue for the GitHub job. Outputs go to trader/research/ (committed). Edit and push to rerun. Run 2026-12-15h (Addendum 35B/C rerun)
set -x
S=skills/balanced-backtest/scripts
O=trader/research; mkdir -p $O
python $S/longhist.py fetch --dir trader_long
python $S/longhist.py run --dir trader_long --start 1999-12-01 --end 2026-11-20 --half 2013-01-01 --out $O/longhist35
python $S/news_vol.py fetch --out $O/news35
python $S/news_vol.py fetch-prices --cache trader10/cache
python $S/news_vol.py run --cache trader10/cache --out $O/news35
