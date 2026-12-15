import datetime as dt, random, unittest
import news_vol as nv


def synth(lead=True, n=1500, seed=1):
    rnd = random.Random(seed)
    d0 = dt.date(2018, 1, 1)
    days = [str(d0 + dt.timedelta(days=i)) for i in range(n) if (d0 + dt.timedelta(days=i)).weekday() < 5]
    spikes = set(range(70, len(days) - 10, 37))
    news = {d: 1.0 + 0.1 * rnd.random() for d in days}
    xle, spx, px, ps = [], [], 100.0, 100.0
    hot = set()
    for i in spikes:
        news[days[i]] = 6.0
        hot.update(range(i + 1, i + 6))
    for i, d in enumerate(days):
        px *= 1 + rnd.gauss(0, 0.03 if (i in hot and lead) else 0.01)
        ps *= 1 + rnd.gauss(0, 0.01)
        xle.append(px); spx.append(ps)
    return news, {"d": days, "c": xle}, {"d": days, "c": spx}


class T(unittest.TestCase):
    def test_spearman(self):
        self.assertAlmostEqual(nv.spearman([1, 2, 3, 4, 5], [1, 4, 9, 16, 25]), 1.0)
        self.assertAlmostEqual(nv.spearman([1, 2, 3, 4, 5], [5, 4, 3, 2, 1]), -1.0)
        # known value with ties: ranks x=[1,2,3,4.5,4.5] vs y=[2,1,4,3,5]
        self.assertAlmostEqual(nv.spearman([1, 2, 3, 4, 4], [2, 1, 4, 3, 5]), nv.pearson([1, 2, 3, 4.5, 4.5], [2, 1, 4, 3, 5]))

    def test_spike_uses_only_past(self):
        base = [1.0] * 80
        a = base + [3.5] + [1.0] * 20
        b = a[:81] + [50.0] * 20           # change only the future
        self.assertEqual(nv.spike_flags(a)[80], True)
        self.assertEqual(nv.spike_flags(a)[:80], nv.spike_flags(a)[:80])
        # median rule alone (top-5% off): value 3x past median flagged, 2.9x not
        s = [1.0] * 70 + [2.9, 3.0]
        f = nv.spike_flags(s, top=0.0)
        self.assertFalse(f[70]); self.assertTrue(f[71])
        # future values cannot change an earlier flag under the median rule
        t = [1.0] * 70 + [3.0] + [100.0] * 10
        self.assertEqual(nv.spike_flags(t, top=0.0)[70], nv.spike_flags(t[:71], top=0.0)[70])

    def test_lead_planted(self):
        news, x, s = synth(True)
        r = nv.analyze(news, x, s, nboot=300)
        self.assertGreater(r["vol"][1], 0)
        self.assertTrue(r["verdict"].startswith("LEAD"), r["verdict"])
        self.assertNotIn("TRADEABLE", r["verdict"])

    def test_no_link(self):
        news, x, s = synth(False, seed=2)
        r = nv.analyze(news, x, s, nboot=300)
        self.assertEqual(r["verdict"], "no link")

    def test_verdict_logic(self):
        self.assertEqual(nv.verdict(0.5, 0.2, (1, 0.5, 2), (0.01, 0.005, 0.02), 0.01, 0.02), "TRADEABLE LEAD")
        self.assertTrue(nv.verdict(0.5, 0.2, (1, 0.5, 2), (0.01, -0.005, 0.02), 0.01, 0.02).startswith("LEAD"))
        self.assertTrue(nv.verdict(0.5, 0.2, (1, -0.5, 2), (0, -1, 1), 0, 0).startswith("news coincides"))
        self.assertEqual(nv.verdict(0.1, -0.2, (1, -0.5, 2), (0, -1, 1), 0, 0), "no link")

    def test_parse(self):
        j = '{"timeline":[{"series":"x","data":[{"date":"20200101T000000Z","value":2,"norm":100},{"date":"20200101T001500Z","value":3,"norm":100}]}]}'
        self.assertEqual(nv.parse_timeline(j), {"2020-01-01": [5.0, 200.0]})


if __name__ == "__main__":
    unittest.main()
