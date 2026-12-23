"""fundcast/rules.py hour by hour against research/feed_rule.py on real funding, with copiers, a leaver and noise."""
import sys, time
F = sys.argv[1] if len(sys.argv) > 1 else "data/funding150.json"; sys.argv = ["x", "none"]; sys.path.insert(0, "research"); sys.path.insert(0, "fundcast")
import numpy as np
import feed_rule as R, rules
M, Y = R.data(F); free = M.pop("free"); M.pop("sets"); PUB = [M.pop("avg24"), M["slow72h"], M["slow7d"], np.load(f"data/spread_{R.NAMES[F[5:-5]]}.npy")]; n0 = 900; Y, free = Y[:n0], free[:n0]; PUB = np.array([p[:n0] for p in PUB]); M = {k: v[:n0] for k, v in M.items()}; W = 240
rng = np.random.default_rng(2); noisy = R.late(R.lag(M["good"], 27), 420); noisy[600:640] = np.nan; gone = R.late(M["slow7d"], 0); gone[500:] = np.nan
keys = [M["honest2"].astype(float), M["light"].astype(float), R.late(M["good"], 300), noisy, gone]; names = list("abcde")
t0 = time.time(); pay, sh, *_ = R.run(free, Y, keys, senior=(0,), step=1, pub=PUB); t1 = time.time(); big = 0
listed, bad, seen = {"a": {"since": 0, "pay": 0, "share": 0, "weak": None}}, 0, {m: np.full((n0, 50), np.nan) for m in names}
for i, m in enumerate(names): g = 1 if m in listed else 26; seen[m][g:W + 1] = keys[i][:W + 1 - g]
old = {m: R.lag(keys[i], 26) for i, m in enumerate(names)}
for t in range(W, n0):
    w = slice(t - W + 1, t + 1); listed, info = rules.settle(t, Y[w], free[w], PUB[:, w], {m: keys[i][w] for i, m in enumerate(names)}, {m: seen[m][w] for m in names}, {m: old[m][w] for m in names}, listed)
    for i, m in enumerate(names):
        a = listed.get(m, {"pay": 0, "share": 0}); dp, ds = a["pay"] - pay[i, t], a["share"] - sh[i, t]; big = max(big, abs(dp), abs(ds)); miss = abs(dp) > 1e-9 or abs(ds) > 1e-9; bad += miss
        if miss: print("hour", t, "key", m, "pay", a["pay"], pay[i, t], "share", a["share"], sh[i, t])
        if t + 1 < n0: seen[m][t + 1] = keys[i][t + 1 - (1 if m in listed else 26)]
print(F, "hours", n0 - W, "differences", bad, f"biggest {big:.1e}", "| hours paid per key", (pay > 0).sum(1), f"| test version {t1 - t0:.0f}s, rules.py {time.time() - t1:.0f}s")
