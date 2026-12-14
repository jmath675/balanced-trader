import datetime as dt, unittest
import corp_events as ce


class Items(unittest.TestCase):
    def test_extract_and_merge(self):
        block = {"form": ["8-K", "8-K/A", "10-Q", "8-K", "8-K"],
                 "items": ["2.02,9.01", "2.02", "", "5.02", "1.01,9.01"],
                 "filingDate": ["2025-02-03", "2025-02-04", "2025-02-05", "2025-02-03", "2019-01-01"],
                 "acceptanceDateTime": ["2025-02-03T21:30:00.000Z", "", "", "2025-02-04T13:00:00.000Z", ""]}
        ev = ce.extract_items(block, "2020-01-01")
        self.assertEqual(ev, [["2025-02-04", "2.02,9.01"], ["2025-02-04", "5.02"]])   # after-close filing -> next day
        self.assertEqual(ce.merge_same_day(ev), [["2025-02-04", "2.02,5.02,9.01"]])

    def test_quarters(self):
        q = ce.quarters(2025, dt.date(2026, 5, 1))
        self.assertEqual(q[0], (2025, 1))
        self.assertEqual(q[-1], (2026, 1))                    # the running quarter is not requested
        self.assertEqual(len(q), 5)


class Frames(unittest.TestCase):
    def test_eps_keeps_only_quarters(self):
        js = {"data": [{"cik": 1, "start": "2025-01-01", "end": "2025-03-31", "val": 1.2},
                       {"cik": 2, "start": "2024-04-01", "end": "2025-03-31", "val": 4.0},
                       {"cik": 3, "start": "2025-01-01", "end": "2025-03-31", "val": None}]}
        self.assertEqual(ce.parse_eps_frame(js), {"1": ("2025-01-01", "2025-03-31", 1.2)})
        self.assertEqual(ce.parse_eps_frame(None), {})

    def test_shares(self):
        js = {"data": [{"cik": 5, "end": "2025-04-20", "val": 1e9}, {"cik": 6, "end": "2025-04-20", "val": 0}]}
        self.assertEqual(ce.parse_shares_frame(js), {"5": ("2025-04-20", 1e9)})


if __name__ == "__main__":
    unittest.main()
