#!/usr/bin/env python3
"""Download 60 days of 5-minute bars (Yahoo's free limit) for trader/intraday/tickers.txt -> trader/intraday/<T>.json. Run on your PC.

  py fetch_intraday.py [--out-dir trader]
"""
import argparse, os, sys, time
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "balanced-scanner", "scripts"))
import scan
URL = "https://query1.finance.yahoo.com/v8/finance/chart/{t}?range=60d&interval=5m&includePrePost=false"
ap = argparse.ArgumentParser(); ap.add_argument("--out-dir", default="trader"); a = ap.parse_args()
d = os.path.join(a.out_dir, "intraday"); ok = 0
for t in open(os.path.join(d, "tickers.txt")).read().split():
    try:
        q = t.replace("^", "%5E")
        open(os.path.join(d, q + ".json"), "w").write(scan.http_get(URL.format(t=q)))
        ok += 1
    except Exception as ex:
        print("skip", t, ex)
    time.sleep(0.3)
print("saved %d files in %s" % (ok, d))
