import datetime as dt, json, os, tempfile, time, unittest
import earnings as E


class TimeLogic(unittest.TestCase):
    def test_et_conversion_and_dst_edges(self):
        f = lambda s: E.et_from_utc(dt.datetime.strptime(s, "%Y-%m-%dT%H:%M:%S"))
        self.assertEqual(f("2026-02-10T21:04:13"), dt.datetime(2026, 2, 10, 16, 4, 13))      # winter: UTC-5
        self.assertEqual(f("2026-07-23T20:30:00"), dt.datetime(2026, 7, 23, 16, 30))          # summer: UTC-4
        self.assertEqual(f("2026-03-08T06:59:00"), dt.datetime(2026, 3, 8, 1, 59))            # before DST starts
        self.assertEqual(f("2026-03-08T07:00:00"), dt.datetime(2026, 3, 8, 3, 0))             # DST starts
        self.assertEqual(f("2026-11-01T05:59:00"), dt.datetime(2026, 11, 1, 1, 59))           # before DST ends
        self.assertEqual(f("2026-11-01T06:00:00"), dt.datetime(2026, 11, 1, 1, 0))            # DST ends

    def test_reaction_date(self):
        self.assertEqual(E.reaction_date("2026-02-10", "2026-02-10T21:04:13.000Z"), "2026-02-11")   # after the close
        self.assertEqual(E.reaction_date("2026-02-10", "2026-02-10T12:30:00.000Z"), "2026-02-10")   # pre-market
        self.assertEqual(E.reaction_date("2026-02-13", "2026-02-13T22:00:00.000Z"), "2026-02-16")   # Friday after close -> Monday
        self.assertEqual(E.reaction_date("2026-02-10", None), "2026-02-10")                          # timing unknown


def sample_block():
    return {"form": ["8-K", "4", "8-K", "8-K/A", "10-Q", "8-K"],
            "items": ["2.02,9.01", "", "5.02", "2.02", "", "2.02"],
            "filingDate": ["2026-02-10", "2026-02-10", "2026-02-12", "2026-02-13", "2026-03-01", "2020-01-05"],
            "acceptanceDateTime": ["2026-02-10T21:04:13.000Z", "x", "x", "x", "x", "2020-01-05T12:00:00.000Z"]}


class Parsing(unittest.TestCase):
    def test_only_8k_item_202_since_cutoff(self):
        self.assertEqual(E.extract_events(sample_block(), "2021-01-01"), ["2026-02-11"])

    def test_older_files_are_followed(self):
        recent = {"filings": {"recent": sample_block(), "files": [{"name": "old.json", "filingTo": "2024-01-01"},
                                                                    {"name": "ancient.json", "filingTo": "2019-01-01"}]}}
        old = {"form": ["8-K"], "items": ["2.02"], "filingDate": ["2023-05-04"], "acceptanceDateTime": ["2023-05-04T11:00:00.000Z"]}
        calls = []
        def get(url):
            calls.append(url)
            return recent if "CIK" in url and "old" not in url else old
        ev = E.fetch_events(320193, "2021-01-01", get)
        self.assertEqual(ev, ["2023-05-04", "2026-02-11"])
        self.assertFalse(any("ancient" in c for c in calls))                       # too old to bother

    def test_user_agent_required(self):
        os.environ.pop("SEC_USER_AGENT", None)
        with self.assertRaises(SystemExit):
            E.resolve_user_agent(None, "/nonexistent.json")
        self.assertEqual(E.resolve_user_agent("A B a@b.com", "/nonexistent.json"), "A B a@b.com")


class Runner(unittest.TestCase):
    def test_resume_only_fetches_what_is_missing(self):
        d = tempfile.mkdtemp(); out = os.path.join(d, "earnings.json")
        calls = []
        def get(url):
            calls.append(url)
            return {"filings": {"recent": {"form": ["8-K"], "items": ["2.02"], "filingDate": ["2025-05-01"],
                                           "acceptanceDateTime": ["2025-05-01T12:00:00.000Z"]}, "files": []}}
        ciks = {"AAA": 1, "BBB": 2, "CCC": 3}
        st, n = E.run(["AAA", "BBB", "ZZZ"], ciks, "2020-01-01", get, out, workers=2)
        self.assertEqual((n, sorted(st["events"]), st["no_cik"]), (3, ["AAA", "BBB"], ["ZZZ"]))
        calls.clear()
        st2, n2 = E.run(["AAA", "BBB", "CCC", "ZZZ"], ciks, "2020-01-01", get, out, existing=json.load(open(out)), workers=2)
        self.assertEqual(n2, 1)                                                     # only CCC is new
        self.assertEqual(len(calls), 1)
        self.assertEqual(sorted(st2["events"]), ["AAA", "BBB", "CCC"])

    def test_rate_limiter_spaces_requests(self):
        lim = E.RateLimiter(100)
        t0 = time.monotonic()
        for _ in range(6):
            lim.wait()
        self.assertGreaterEqual(time.monotonic() - t0, 0.045)


if __name__ == "__main__":
    unittest.main()
