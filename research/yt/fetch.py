"""Research only: pull TheTradingFraternity transcripts, and prices for tickers in calls.csv.

Runs in GitHub Actions (see .github/workflows/yt-research.yml). Writes:
  research/yt/videos.csv, research/yt/text/<date>_<id>.txt, research/yt/fetch_log.txt
  research/yt/prices/<SYM>.csv  (only when research/yt/calls.csv exists)
"""
import csv
import glob
import json
import os
import re
import subprocess
import sys
import time
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
CHANNEL = "https://www.youtube.com/@TheTradingFraternity"
AFTER = os.environ.get("YT_AFTER", "20261114")
LOG = []


def log(msg):
    print(msg, flush=True)
    LOG.append(msg)


def ytdlp(*args, timeout=300):
    cmd = [sys.executable, "-m", "yt_dlp", "--no-warnings", "--sleep-requests", "1", *args]
    p = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
    if p.returncode:
        log(f"yt-dlp failed ({' '.join(args[:3])}...): {p.stderr.strip()[-400:]}")
    return p.stdout


def list_videos():
    rows = {}
    for tab in ("videos", "shorts", "streams"):
        out = ytdlp("--flat-playlist", "--playlist-end", "60", "-J", f"{CHANNEL}/{tab}")
        try:
            entries = json.loads(out).get("entries") or []
        except json.JSONDecodeError:
            continue
        for e in entries:
            if e and e.get("id"):
                rows[e["id"]] = {"id": e["id"], "title": e.get("title", ""), "tab": tab}
    # flat lists lack dates; fetch per-video metadata and stop once older than AFTER
    vids = []
    for vid, row in rows.items():
        out = ytdlp("-J", "--skip-download", f"https://www.youtube.com/watch?v={vid}")
        try:
            meta = json.loads(out)
        except json.JSONDecodeError:
            continue
        date = meta.get("upload_date", "")
        if date and date >= AFTER:
            row.update(date=date, duration=meta.get("duration"), views=meta.get("view_count"))
            vids.append(row)
    vids.sort(key=lambda r: r["date"])
    return vids


def vtt_to_text(vtt):
    lines, last, stamp = [], None, ""
    for line in vtt.splitlines():
        if "-->" in line or not line.strip() or line.startswith(("WEBVTT", "Kind:", "Language:")):
            m = re.match(r"(\d\d:\d\d:\d\d)", line)
            if m:
                stamp = m.group(1)
            continue
        text = re.sub(r"<[^>]+>", "", line).strip()
        if text and text != last:
            lines.append(f"[{stamp}] {text}" if stamp else text)
            last = text
    # collapse rolling auto-caption duplicates
    out, seen = [], set()
    for l in lines:
        body = l.split("] ", 1)[-1]
        if body in seen:
            continue
        seen.add(body)
        out.append(l)
    return "\n".join(out)


def transcripts(vids):
    tdir, sdir = os.path.join(HERE, "text"), os.path.join(HERE, "subs")
    os.makedirs(tdir, exist_ok=True)
    os.makedirs(sdir, exist_ok=True)
    for v in vids:
        dest = os.path.join(tdir, f"{v['date']}_{v['id']}.txt")
        if os.path.exists(dest):
            continue
        ytdlp("--skip-download", "--write-subs", "--write-auto-subs", "--sub-langs", "en.*,en",
              "--sub-format", "vtt", "-o", os.path.join(sdir, "%(id)s.%(ext)s"),
              f"https://www.youtube.com/watch?v={v['id']}")
        files = sorted(glob.glob(os.path.join(sdir, f"{v['id']}*.vtt")), key=lambda f: ("orig" in f, len(f)))
        if not files:
            log(f"no subtitles: {v['id']} {v['title']}")
            continue
        with open(files[0], encoding="utf-8") as fh:
            text = vtt_to_text(fh.read())
        with open(dest, "w", encoding="utf-8") as fh:
            fh.write(f"# {v['title']}\n# {v['date']} https://youtu.be/{v['id']}\n\n{text}\n")
        log(f"ok: {v['id']} {v['date']} {len(text)} chars")


def prices():
    path = os.path.join(HERE, "calls.csv")
    if not os.path.exists(path):
        return
    with open(path, encoding="utf-8") as fh:
        syms = {r["ticker"].strip().upper() for r in csv.DictReader(fh) if r.get("ticker")}
    syms.add("SPY")
    pdir = os.path.join(HERE, "prices")
    os.makedirs(pdir, exist_ok=True)
    for s in sorted(syms):
        url = f"https://query1.finance.yahoo.com/v8/finance/chart/{s}?range=6mo&interval=1d&includePrePost=false"
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
            data = json.loads(urllib.request.urlopen(req, timeout=20).read())["chart"]["result"][0]
            q = data["indicators"]["quote"][0]
            with open(os.path.join(pdir, f"{s}.csv"), "w", newline="") as fh:
                w = csv.writer(fh)
                w.writerow(["date", "open", "high", "low", "close"])
                for i, t in enumerate(data["timestamp"]):
                    if q["close"][i] is None:
                        continue
                    w.writerow([time.strftime("%Y-%m-%d", time.gmtime(t)), q["open"][i], q["high"][i], q["low"][i], q["close"][i]])
            log(f"prices ok: {s}")
        except Exception as exc:  # noqa: BLE001
            log(f"prices failed: {s}: {exc}")
        time.sleep(0.5)


def main():
    if not os.path.exists(os.path.join(HERE, "calls.csv")):
        vids = list_videos()
        with open(os.path.join(HERE, "videos.csv"), "w", newline="", encoding="utf-8") as fh:
            w = csv.DictWriter(fh, fieldnames=["date", "id", "tab", "title", "duration", "views"])
            w.writeheader()
            w.writerows(vids)
        log(f"videos since {AFTER}: {len(vids)}")
        transcripts(vids)
    prices()
    with open(os.path.join(HERE, "fetch_log.txt"), "w", encoding="utf-8") as fh:
        fh.write("\n".join(LOG) + "\n")


if __name__ == "__main__":
    main()
