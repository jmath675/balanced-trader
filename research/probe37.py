"""One-off reachability probe for Addendum 37 macro sources from the GitHub runner (FRED timed out twice)."""
import urllib.request, time, sys
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36"
URLS = ["https://fred.stlouisfed.org/graph/fredgraph.csv?id=SAHMREALTIME",
        "https://fred.stlouisfed.org/data/SAHMREALTIME.txt",
        "https://api.stlouisfed.org/fred/series/observations?series_id=SAHMREALTIME&file_type=json",
        "https://alfred.stlouisfed.org/graph/alfredgraph.csv?id=SAHMREALTIME",
        "https://api.bls.gov/publicAPI/v1/timeseries/data/CUUR0000SA0",
        "https://api.db.nomics.world/v22/series/BLS/cu/CUUR0000SA0?observations=1",
        "https://api.db.nomics.world/v22/series/BLS/ln/LNS14000000?observations=1",
        "https://oui.doleta.gov/unemploy/csv/ar539.csv",
        "https://markets.newyorkfed.org/api/rates/unsecured/effr/last/1.json",
        "https://www.federalreserve.gov/releases/h15/current/h15.htm",
        "https://www.federalreserve.gov/monetarypolicy/openmarket.htm"]
out = []
for u in URLS:
    t = time.time()
    try:
        r = urllib.request.urlopen(urllib.request.Request(u, headers={"User-Agent": UA, "Accept": "*/*"}), timeout=40)
        b = r.read(); out.append("OK   %5.1fs %7d bytes %s | %r" % (time.time() - t, len(b), u, b[:150]))
    except Exception as e:
        out.append("FAIL %5.1fs %s | %s" % (time.time() - t, u, e))
open(sys.argv[1], "w").write("\n".join(out) + "\n"); print("\n".join(out))
