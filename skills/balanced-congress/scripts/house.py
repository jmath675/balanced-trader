#!/usr/bin/env python3
"""House members' stock trades (Periodic Transaction Reports) for backtesting. Python 3.8+.

  py house.py download --years 2023-2026 --limit 30   # pilot: 30 PTR PDFs per year (resumable; rerun without --limit for all)
  py house.py parse                                    # PDFs -> trader/congress/trades.csv + a coverage summary

Data: the House Clerk's public disclosure index (<YEAR>FD.zip) and each PTR PDF. Reading PDFs uses `pdftotext` (poppler) if it is
installed, otherwise the pypdf package (`py -m pip install pypdf`). Handwritten or scanned PTRs have no text and are counted, not guessed.
The row parser is the original day-trader-skill's ptr.py (MIT, vendored next to this file).
Disclosures are public and arrive up to 45 days after the trade: a backtest must act on the FILING date. Not financial advice.
"""
import argparse, csv, os, sys, time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import ptr


def years_arg(s):
    if "-" in s:
        a, b = s.split("-")
        return list(range(int(a), int(b) + 1))
    return [int(x) for x in s.split(",")]


def cmd_download(a):
    base = os.path.join(a.out_dir, "congress", "pdfs")
    total = got = 0
    for y in years_arg(a.years):
        rows = [r for r in ptr.load_index(y) if r["type"] == "P" and r["doc_id"]]
        rows.sort(key=lambda r: r["doc_id"])
        if a.limit:
            rows = rows[:a.limit]
        d = os.path.join(base, str(y))
        os.makedirs(d, exist_ok=True)
        for r in rows:
            total += 1
            p = os.path.join(d, r["doc_id"] + ".pdf")
            if os.path.exists(p) and os.path.getsize(p) > 0:
                got += 1
                continue
            try:
                data = ptr.download(ptr.PTR_URL % (y, r["doc_id"]))
                with open(p, "wb") as f:
                    f.write(data)
                got += 1
            except Exception as ex:
                print("  skip %s/%s: %s" % (y, r["doc_id"], ex))
            time.sleep(0.4)                                  # polite: about 2 requests per second
        with open(os.path.join(d, "index.csv"), "w", newline="") as f:
            w = csv.writer(f); w.writerow(["doc_id", "name", "district", "filed"])
            for r in rows:
                w.writerow([r["doc_id"], r["name"], r["district"], r["filed"]])
        print("%d: %d PTRs listed" % (y, len(rows)), flush=True)
    print("PDFs on disk: %d of %d" % (got, total))


def pdf_text(path):
    t = ptr.pdf_to_text(path)
    if t:
        return t
    try:
        import pypdf
    except ImportError:
        raise SystemExit("Need pdftotext or pypdf: run  py -m pip install pypdf")
    r = pypdf.PdfReader(path)
    out = []
    for pg in r.pages:
        try:
            out.append(pg.extract_text(extraction_mode="layout") or "")
        except TypeError:
            out.append(pg.extract_text() or "")
    return "\n".join(out)


def cmd_parse(a):
    base = os.path.join(a.out_dir, "congress", "pdfs")
    out = os.path.join(a.out_dir, "congress", "trades.csv")
    n_pdf = n_text = n_rows_pdf = n_rows = n_tick = n_stock = 0
    fields = ["member", "district", "doc_id", "filed", "owner", "ticker", "asset_type", "type", "trade_date",
              "amount_low", "amount_high", "asset"]
    with open(out, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields); w.writeheader()
        for y in sorted(os.listdir(base)):
            d = os.path.join(base, y)
            idx = {}
            ip = os.path.join(d, "index.csv")
            if os.path.exists(ip):
                idx = {r["doc_id"]: r for r in csv.DictReader(open(ip))}
            for fn in sorted(x for x in os.listdir(d) if x.endswith(".pdf")):
                n_pdf += 1
                doc = fn[:-4]
                meta = idx.get(doc, {})
                try:
                    text = pdf_text(os.path.join(d, fn))
                except SystemExit:
                    raise
                except Exception:
                    text = ""
                if len(text.strip()) < 50:
                    continue
                n_text += 1
                rep = ptr.parse_ptr_text(text, filed=meta.get("filed") or None)
                if rep["rows"]:
                    n_rows_pdf += 1
                for r in rep["rows"]:
                    n_rows += 1
                    n_tick += bool(r.get("ticker"))
                    n_stock += r.get("asset_type") == "ST"
                    w.writerow({"member": meta.get("name") or rep.get("name"), "district": meta.get("district") or rep.get("district"),
                                "doc_id": doc, "filed": rep.get("filed"), "owner": r.get("owner"), "ticker": r.get("ticker"),
                                "asset_type": r.get("asset_type"), "type": r.get("type"), "trade_date": r.get("date"),
                                "amount_low": r.get("amount_low"), "amount_high": r.get("amount_high"), "asset": r.get("asset")})
    print("PDFs %d | with text %d | with trades %d | trade rows %d (ticker %d, stock %d) -> %s" % (
        n_pdf, n_text, n_rows_pdf, n_rows, n_tick, n_stock, out))


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("command", choices=["download", "parse"])
    ap.add_argument("--years", default="2023-2026")
    ap.add_argument("--limit", type=int, help="PTRs per year (pilot)")
    ap.add_argument("--out-dir", default="trader")
    a = ap.parse_args(argv)
    cmd_download(a) if a.command == "download" else cmd_parse(a)


if __name__ == "__main__":
    main()
