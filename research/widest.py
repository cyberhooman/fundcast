"""The page opens on the coin where the last payment and Fundcast are furthest apart. How does that pick do on old funding?

    python research/widest.py     (from the project folder, reads data/funding_*.json, made by research/fetch_periods.py)

For every hour: take the ten coins, keep the one with the widest gap between the last payment and the middle number of
free_forecast() (fundcast/fundcast.py), and see what the next 24 hours really paid. Same data and same recipe as research/disagree.py."""
import json, sys, time
import numpy as np
sys.dont_write_bytecode = True
sys.path.insert(0, "fundcast")
from fundcast import COINS, free_forecast

P = {}
for f in ("funding_fifth", "funding_fourth", "funding_third", "funding_older", "funding150"):
    for c, d in json.load(open(f"data/{f}.json")).items():
        P.setdefault(c, {}).update({int(k): v for k, v in d.items()})
lo, hi = max(min(P[c]) for c in COINS), min(max(P[c]) for c in COINS)
n, W, QS = hi - lo + 1, 30 * 24, (.1, .5, .9)
roll = lambda x, k: np.concatenate([np.full(k - 1, np.nan), np.convolve(x, np.ones(k) / k, "valid")])
last, avg, y, f = [], [], [], np.full((3, len(COINS), n), np.nan)
for j, c in enumerate(COINS):
    x = np.array([P[c].get(h, np.nan) for h in range(lo, hi + 1)])
    m = roll(x, 24)
    err = np.full(n, np.nan); err[:-25] = m[25:] - m[:-25]
    for i in range(W + 24, n):
        e = np.sort(err[i - W:i - 25]); u = np.sort(m[i - W + 26:i + 1])
        if np.isnan(e[-1]) or np.isnan(u[-1]): continue
        for k, q in enumerate(QS): f[k, j, i] = (m[i] + e[int(q * (len(e) - 1))] + u[int(q * (len(u) - 1))]) / 2
    t = np.full(n, np.nan); t[:-25] = m[25:]
    last.append(x); avg.append(m); y.append(t)
last, avg, y = map(np.array, (last, avg, y))
for i in (W + 500, n // 2, n - 60):                     # same numbers as the live code
    got = free_forecast(P, lo + i)
    assert all(abs(got[c][k] - f[a, j, i]) < 2e-8 for j, c in enumerate(COINS) for a, k in enumerate((0, 2, 4))), i
ok = ~np.isnan(last + avg + y + f.sum(0))
usd = 1e5 * 24                                           # a rate per hour -> dollars a day on $100,000
far = ok & (np.abs(last - f[1]) * 876000 > 5)
print(f"check against disagree.py, more than 5% a year apart: last {np.abs(last - y)[far].mean() * usd:.2f}, Fundcast {np.abs(f[1] - y)[far].mean() * usd:.2f} (it prints 31.67 and 21.46)")

I = np.where(ok.all(0))[0]
gap = np.abs(last - f[1])[:, I]
top = gap.argmax(0)
g = gap.max(0) * usd
pick = lambda a: a[top, I]
L, A, M, Y = pick(last), pick(avg), pick(f[1]), pick(y)
off = lambda a: np.abs(a - Y) * usd
print(f"\n{time.strftime('%d %b %Y', time.gmtime((lo + I[0]) * 3600))} to {time.strftime('%d %b %Y', time.gmtime((lo + I[-1]) * 3600))}, {len(I):,} hours, one coin an hour, $100,000")
print(f"misses by, a day: last payment ${off(L).mean():.2f}, 24 hour average ${off(A).mean():.2f}, Fundcast ${off(M).mean():.2f}")
wk = np.arange(len(I)) // 168; rng = np.random.default_rng(1); s = np.array([[off(v)[wk == k].sum() for v in (L, A, M)] + [(wk == k).sum()] for k in range(wk[-1] + 1)])
b = np.array([(lambda r: r[:3] / r[3])(s[rng.integers(0, len(s), len(s))].sum(0)) for _ in range(2000)])
print("95% ranges, whole weeks drawn again:", [f"${p:.0f} to ${q:.0f}" for p, q in np.percentile(b, [2.5, 97.5], axis=0).T], f"last minus Fundcast ${np.percentile(b[:, 0] - b[:, 2], 2.5):.0f} to ${np.percentile(b[:, 0] - b[:, 2], 97.5):.0f}, average minus Fundcast ${np.percentile(b[:, 1] - b[:, 2], 2.5):.1f} to ${np.percentile(b[:, 1] - b[:, 2], 97.5):.1f}")
print(f"Fundcast closer than the last payment: {(off(M) < off(L)).mean():.1%}, closer than the average: {(off(M) < off(A)).mean():.1%}")
print(f"the 8 in 10 range held {((pick(f[0]) <= Y) & (Y <= pick(f[2]))).mean():.1%}")
d = (L > 0) != (M > 0)
print(f"they disagree on who pays in {d.mean():.1%}, then Fundcast is right in {((M > 0) == (Y > 0))[d].mean():.1%}. Last says a short collects: {((M > 0) == (Y > 0))[d & (L > 0)].mean():.1%} of {(d & (L > 0)).sum()}, last says a short pays: {((M > 0) == (Y > 0))[d & (L <= 0)].mean():.1%} of {(d & (L <= 0)).sum()}")
print(f"widest gap: middle ${np.median(g):.0f}, below 5% a year ($13.70) in {(g < 13.7).mean():.1%} of the hours")
for name, part in (("2025", (lo + I) * 3600 < 1767225600), ("2026", (lo + I) * 3600 >= 1767225600)):
    print(f"{name}: last ${off(L)[part].mean():.2f}, average ${off(A)[part].mean():.2f}, Fundcast ${off(M)[part].mean():.2f}")
