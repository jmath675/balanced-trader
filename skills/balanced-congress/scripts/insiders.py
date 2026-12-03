#!/usr/bin/env python3
"""SEC insider trades (Forms 3/4/5) for backtesting. Python 3.8+, standard library only.

  py insiders.py download --user-agent "Your Name you@example.com"     # 2022 Q1 .. latest quarter, ~20 ZIPs (resumable)
  (or set SEC_USER_AGENT, or "sec_user_agent" in trader/config.json, as for earnings.py)

Source: the SEC's free "Insider Transactions Data Sets", one ZIP per quarter of structured tab-separated files
(https://www.sec.gov/dera/data/form-345). Saved to trader/insiders/zips/. Quarters not yet published are skipped.
"""
import argparse, csv, datetime as dt, io, os, sys, time, urllib.error, urllib.request, zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "..", "balanced-scanner", "scripts"))
import earnings as er

URL = "https://www.sec.gov/files/structureddata/data/insider-transactions-data-sets/{y}q{q}_form345.zip"


def cmd_download(a):
    ua = er.resolve_user_agent(a.user_agent, os.path.join(a.out_dir, "config.json"))
    d = os.path.join(a.out_dir, "insiders", "zips")
    os.makedirs(d, exist_ok=True)
    today = dt.date.today()
    y0 = int(a.since)
    for y in range(y0, today.year + 1):
        for q in range(1, 5):
            if (y, q) >= (today.year, (today.month - 1) // 3 + 1):
                break
            p = os.path.join(d, "%dq%d_form345.zip" % (y, q))
            if os.path.exists(p) and os.path.getsize(p) > 1000:
                print("have %dq%d" % (y, q)); continue
            req = urllib.request.Request(URL.format(y=y, q=q), headers={"User-Agent": ua})
            try:
                with urllib.request.urlopen(req, timeout=120) as r:
                    data = r.read()
                with open(p, "wb") as f:
                    f.write(data)
                print("got  %dq%d  %.1f MB" % (y, q, len(data) / 1e6), flush=True)
            except urllib.error.HTTPError as ex:
                print("skip %dq%d: HTTP %s" % (y, q, ex.code))
            time.sleep(1.0)


MON = {m: i + 1 for i, m in enumerate(["JAN", "FEB", "MAR", "APR", "MAY", "JUN", "JUL", "AUG", "SEP", "OCT", "NOV", "DEC"])}


def iso(s):
    try:
        d, m, y = s.strip().split("-")
        return "%s-%02d-%02d" % (y, MON[m.upper()], int(d))
    except Exception:
        return ""


def tsv(z, name):
    with z.open(name) as f:
        yield from csv.DictReader(io.TextIOWrapper(f, encoding="utf-8", errors="replace"), delimiter="\t")


def cmd_extract(a):
    """Open-market purchases (Form 4, code P, acquired) -> trader/insiders/purchases.csv"""
    d = os.path.join(a.out_dir, "insiders", "zips")
    out = os.path.join(a.out_dir, "insiders", "purchases.csv")
    n = 0
    with open(out, "w", newline="") as fo:
        w = csv.writer(fo)
        w.writerow(["filed", "trade_date", "ticker", "issuer", "owner_cik", "owner", "relationship", "title", "shares", "price", "value"])
        for fn in sorted(os.listdir(d)):
            if not fn.endswith(".zip"):
                continue
            z = zipfile.ZipFile(os.path.join(d, fn))
            sub = {r["ACCESSION_NUMBER"]: r for r in tsv(z, "SUBMISSION.tsv") if r["DOCUMENT_TYPE"] in ("4", "4/A")}
            own = {}
            for r in tsv(z, "REPORTINGOWNER.tsv"):
                own.setdefault(r["ACCESSION_NUMBER"], r)
            for r in tsv(z, "NONDERIV_TRANS.tsv"):
                if r["TRANS_CODE"] != "P" or r["TRANS_ACQUIRED_DISP_CD"] != "A" or r["ACCESSION_NUMBER"] not in sub:
                    continue
                try:
                    sh, px = float(r["TRANS_SHARES"] or 0), float(r["TRANS_PRICEPERSHARE"] or 0)
                except ValueError:
                    continue
                if sh <= 0 or px <= 0:
                    continue
                s, o = sub[r["ACCESSION_NUMBER"]], own.get(r["ACCESSION_NUMBER"], {})
                tk = (s["ISSUERTRADINGSYMBOL"] or "").strip().upper()
                if not tk or tk in ("NONE", "N/A"):
                    continue
                w.writerow([iso(s["FILING_DATE"]), iso(r["TRANS_DATE"]), tk, s["ISSUERNAME"], o.get("RPTOWNERCIK", ""), o.get("RPTOWNERNAME", ""),
                            o.get("RPTOWNER_RELATIONSHIP", ""), o.get("RPTOWNER_TITLE", ""), sh, px, round(sh * px, 2)])
                n += 1
            print("%s done (%d purchases so far)" % (fn, n), flush=True)
    print("open-market purchases: %d -> %s" % (n, out))


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("command", choices=["download", "extract"])
    ap.add_argument("--user-agent")
    ap.add_argument("--since", default="2022")
    ap.add_argument("--out-dir", default="trader")
    a = ap.parse_args(argv)
    cmd_download(a) if a.command == "download" else cmd_extract(a)


if __name__ == "__main__":
    main()
