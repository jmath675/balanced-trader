"""Debug (Addendum 28 reproduction): log the first weeks of target weights from grid2 fw_u500_etf and ghtraders core, print differences."""
import sys, os
sys.path.insert(0, "skills/balanced-backtest/scripts")
import momentum as mo, grid2, ghtraders as gt, dips, json
LOG = {}
orig = mo.Port.rebalance
def rec(self, data, u, prev_t, targets):
    LOG.setdefault(id(self), []).append((u, {k: round(v, 4) for k, v in targets.items()}))
    return orig(self, data, u, prev_t, targets)
mo.Port.rebalance = rec
RS = []
orig_rs = mo.residual_scores
def rs_rec(data, idx, t, names):
    out = orig_rs(data, idx, t, names)
    if t[:7] in ("2017-12", "2022-12"):
        top = sorted(out, key=lambda s: -out[s])[:5]
        RS.append((t, len(names), names[:3], names[-3:], top, [round(out[x], 3) for x in top]))
    return out
mo.residual_scores = rs_rec
out, start, end, etfs = sys.argv[1], sys.argv[2], sys.argv[3], sys.argv[4]
grid2.main(["--out-dir", out, "--start", start, "--end", end, "--etfs", etfs])
g = dict(LOG); LOG.clear(); mo._IDX_RET.clear()
print("grid2 residual calls:"); [print(" ", x) for x in RS]; RS.clear()
data, idx = dips.load(out); data[mo.SPX] = idx
E = []
for t in etfs.split():
    p = os.path.join(out, "cache", t + ".json")
    if os.path.exists(p):
        b = json.load(open(p)); data[t] = {k: b[k] for k in ("d", "o", "h", "l", "c", "v")}; E.append(t)
cal = [d for d in idx["d"] if start <= d <= end]
gt.simulate(data, idx, cal, E, lines=["core"])
h = list(LOG.values())[0]
# grid2 port order: P[c] created per cfg in order; the fw_u500_etf P is the 7th+... find the one whose first targets match best
cands = [v for v in g.values() if len(v) == len(h)]
print("grid2 ports with same rebalance count:", len(cands), "of", len(g), "; ghtraders rebalances", len(h))
for v in cands:
    diffs = [(a[0], sorted(set(a[1]) ^ set(b[1]))) for a, b in zip(v, h) if a[1] != b[1]]
    print("port: %d differing rebalances; first: %s" % (len(diffs), diffs[:4]))
print("ghtraders residual calls:"); [print(" ", x) for x in RS]
for v in cands:
    for a, b in zip(v, h):
        if a[1] != b[1] and len([1 for a2, b2 in zip(v, h) if a2[1] != b2[1]]) <= 3:
            print("DIFF", a[0], "grid2:", sorted(a[1]), "ghtraders:", sorted(b[1]))
