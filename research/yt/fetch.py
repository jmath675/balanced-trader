"""Research only: pull TheTradingFraternity transcripts, and prices for tickers in calls.csv.

Runs in GitHub Actions (.github/workflows/yt-research.yml). YouTube blocks GitHub runners from
reading videos ("confirm you're not a bot"), so transcripts come from the Supadata API
(secret SUPADATA_API_KEY; free tier 100 credits/month). Channel listing uses yt-dlp's flat
listing and the channel RSS feed, which still work from runners.

Writes: research/yt/videos.csv, research/yt/text/<date>_<id>.txt, research/yt/fetch_log.txt,
        research/yt/prices/<SYM>.csv (when research/yt/calls.csv exists)
"""
import csv
import json
import os
import re
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
CHANNEL = "https://www.youtube.com/@TheTradingFraternity"
AFTER = os.environ.get("YT_AFTER", "20261114")
API = "https://api.supadata.ai/v1"
KEY = os.environ.get("SUPADATA_API_KEY", "")
LOG = []


def log(msg):
    print(msg, flush=True)
    LOG.append(msg)


def ytdlp(*args, timeout=300):
    cmd = [sys.executable, "-m", "yt_dlp", "--no-warnings", *args]
    p = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
    if p.returncode:
        log(f"yt-dlp failed ({' '.join(args[-1:])}): {p.stderr.strip()[-300:]}")
    return p.stdout


def supadata(path, **params):
    url = f"{API}/{path}?" + urllib.parse.urlencode(params)
    req = urllib.request.Request(url, headers={"x-api-key": KEY, "User-Agent": "balanced-trader-research"})
    for attempt in range(3):
        try:
            return json.loads(urllib.request.urlopen(req, timeout=90).read())
        except urllib.error.HTTPError as exc:
            if exc.code == 429 and attempt < 2:
                time.sleep(5 * (attempt + 1))
                continue
            log(f"supadata {path} failed: HTTP {exc.code} {exc.read()[:200]!r}")
            return None
        except Exception as exc:  # noqa: BLE001
            log(f"supadata {path} failed: {exc}")
            return None


def rss_dates(channel_id):
    try:
        url = f"https://www.youtube.com/feeds/videos.xml?channel_id={channel_id}"
        xml = urllib.request.urlopen(url, timeout=20).read().decode("utf-8")
    except Exception as exc:  # noqa: BLE001
        log(f"rss failed: {exc}")
        return {}
    dates = {}
    for entry in re.findall(r"<entry>(.*?)</entry>", xml, re.S):
        vid = re.search(r"<yt:videoId>([^<]+)<", entry)
        pub = re.search(r"<published>(\d{4})-(\d\d)-(\d\d)", entry)
        if vid and pub:
            dates[vid.group(1)] = "".join(pub.groups())
    log(f"rss dates: {len(dates)}")
    return dates


def list_videos():
    tabs, channel_id = [], ""
    for tab in ("videos", "shorts", "streams"):
        out = ytdlp("--flat-playlist", "--playlist-end", "40", "-J", f"{CHANNEL}/{tab}")
        try:
            data = json.loads(out)
        except json.JSONDecodeError:
            continue
        channel_id = channel_id or data.get("channel_id") or ""
        tabs.append([(e["id"], e.get("title", ""), tab) for e in (data.get("entries") or []) if e and e.get("id")])
    dates = rss_dates(channel_id) if channel_id else {}
    vids = []
    for entries in tabs:  # each tab is newest first: stop at the first video older than AFTER
        for vid, title, tab in entries:
            date = dates.get(vid)
            if not date and KEY:
                meta = supadata("metadata", url=f"https://www.youtube.com/watch?v={vid}") or {}
                date = str(meta.get("uploadDate") or "")[:10].replace("-", "")
            if not date:
                log(f"no date for {vid}; skipped")
                continue
            if date < AFTER:
                break
            vids.append({"date": date, "id": vid, "tab": tab, "title": title})
    vids.sort(key=lambda r: r["date"])
    log(f"videos since {AFTER}: {len(vids)}")
    return vids


def transcripts(vids):
    if not KEY:
        log("SUPADATA_API_KEY secret is not set; skipping transcripts")
        return
    tdir = os.path.join(HERE, "text")
    os.makedirs(tdir, exist_ok=True)
    for v in vids:
        dest = os.path.join(tdir, f"{v['date']}_{v['id']}.txt")
        if os.path.exists(dest):
            continue
        data = supadata("transcript", url=f"https://www.youtube.com/watch?v={v['id']}", lang="en", mode="native")
        content = (data or {}).get("content")
        if not content:
            log(f"no transcript: {v['id']} {v['title']}")
            continue
        if isinstance(content, list):
            content = "\n".join(
                f"[{time.strftime('%H:%M:%S', time.gmtime((c.get('offset') or 0) / 1000))}] {c.get('text', '')}"
                for c in content)
        with open(dest, "w", encoding="utf-8") as fh:
            fh.write(f"# {v['title']}\n# {v['date']} https://youtu.be/{v['id']}\n\n{content}\n")
        log(f"ok: {v['id']} {v['date']} {len(content)} chars")


def prices():
    path = os.path.join(HERE, "calls.csv")
    if not os.path.exists(path):
        return
    with open(path, encoding="utf-8") as fh:
        syms = {r["ticker"].strip().upper() for r in csv.DictReader(fh) if r.get("ticker", "").strip()}
    syms.add("SPY")
    pdir = os.path.join(HERE, "prices")
    os.makedirs(pdir, exist_ok=True)
    for s in sorted(syms):
        url = f"https://query1.finance.yahoo.com/v8/finance/chart/{urllib.parse.quote(s)}?range=6mo&interval=1d&includePrePost=false"
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
            data = json.loads(urllib.request.urlopen(req, timeout=20).read())["chart"]["result"][0]
            q = data["indicators"]["quote"][0]
            with open(os.path.join(pdir, f"{s}.csv"), "w", newline="") as fh:
                w = csv.writer(fh)
                w.writerow(["date", "open", "high", "low", "close"])
                for i, t in enumerate(data["timestamp"]):
                    if q["close"][i] is not None:
                        w.writerow([time.strftime("%Y-%m-%d", time.gmtime(t)), q["open"][i], q["high"][i], q["low"][i], q["close"][i]])
            log(f"prices ok: {s}")
        except Exception as exc:  # noqa: BLE001
            log(f"prices failed: {s}: {exc}")
        time.sleep(0.5)


def main():
    if not os.path.exists(os.path.join(HERE, "calls.csv")):
        vids = list_videos()
        with open(os.path.join(HERE, "videos.csv"), "w", newline="", encoding="utf-8") as fh:
            w = csv.DictWriter(fh, fieldnames=["date", "id", "tab", "title"])
            w.writeheader()
            w.writerows(vids)
        transcripts(vids)
    prices()
    with open(os.path.join(HERE, "fetch_log.txt"), "w", encoding="utf-8") as fh:
        fh.write("\n".join(LOG) + "\n")


if __name__ == "__main__":
    main()
