"""When Fundcast and the last hourly rate disagree about the next 24 hours, who is right?

python research/disagree.py    reads data/funding_*.json, made by research/fetch_periods.py
The forecast here is free_forecast() from fundcast/fundcast.py, its middle number, for every hour since January 2025.
The plain 24 hour average is shown next to it, because anyone can work that out alone."""
import json, sys, time
import numpy as np
sys.path.insert(0, "fundcast")
from fundcast import COINS, free_forecast

P = {}
for f in ("funding_fifth", "funding_fourth", "funding_third", "funding_older", "funding150"):
    for c, d in json.load(open(f"data/{f}.json")).items():
        P.setdefault(c, {}).update({int(k): v for k, v in d.items()})
lo, hi = max(min(P[c]) for c in COINS), min(max(P[c]) for c in COINS)
n, W, Q = hi - lo + 1, 30 * 24, 2        # 30 days of history, Q = the middle of the 5 numbers
roll = lambda x, k: np.concatenate([np.full(k - 1, np.nan), np.convolve(x, np.ones(k) / k, "valid")])
last, avg, mid, y = [], [], [], []
for c in COINS:
    x = np.array([P[c].get(h, np.nan) for h in range(lo, hi + 1)])
    m = roll(x, 24)
    err = np.full(n, np.nan); err[:-25] = m[25:] - m[:-25]          # err[k]: truth of window k minus the average known at k
    f = np.full(n, np.nan)
    for i in range(W + 24, n):
        e = np.sort(err[i - W:i - 25]); u = np.sort(m[i - W + 26:i + 1])
        if np.isnan(e[-1]) or np.isnan(u[-1]): continue
        f[i] = (m[i] + e[int(.5 * (len(e) - 1))] + u[int(.5 * (len(u) - 1))]) / 2
    t = np.full(n, np.nan); t[:-25] = m[25:]
    last.append(x); avg.append(m); mid.append(f); y.append(t)
last, avg, mid, y = map(np.array, (last, avg, mid, y))
for i in (W + 500, n // 2, n - 60):                                 # same numbers as the live code
    got = free_forecast(P, lo + i)
    assert all(abs(got[c][Q] - mid[j][i]) < 2e-8 for j, c in enumerate(COINS)), i
ok = ~np.isnan(last + avg + mid + y)
day = lambda h: time.strftime("%d %b %Y", time.gmtime(h * 3600))
first = int(np.argmax(ok.all(0)))
print(f"{day(lo + first)} to {day(hi - 25)}, {ok.sum():,} forecasts, 10 coins")
YEAR = 24 * 365 * 100
def boot(good, use, reps=1000, block=168):
    """95% range of a share: draws whole weeks again, all coins together, because hours next to each other move together."""
    rng, w = np.random.default_rng(1), np.arange(n) // block
    g = np.array([(good & use)[:, w == k].sum() for k in range(w[-1] + 1)]); u = np.array([use[:, w == k].sum() for k in range(w[-1] + 1)])
    d = rng.integers(0, len(g), (reps, len(g)))
    return np.percentile(g[d].sum(1) / np.maximum(1, u[d].sum(1)), [2.5, 97.5])
def show(name, use, good):
    a, b = boot(good, use)
    print(f"  {name:62} {(good & use).sum() / max(1, use.sum()):6.1%}  ({a:.0%} to {b:.0%})  of {use.sum():,}, {use.sum() / ok.sum():.1%} of the time")
for title, part in (("ALL", np.ones(n, bool)), ("2025", np.array([lo + i < 1767225600 // 3600 for i in range(n)])), ("2026", np.array([lo + i >= 1767225600 // 3600 for i in range(n)]))):
    use = ok & part
    sign = use & ((last > 0) != (mid > 0))
    print(title)
    show("they disagree if you get paid at all: Fundcast right", sign, (mid > 0) == (y > 0))
    show("   same hours, the plain 24 hour average right", sign, (avg > 0) == (y > 0))
    show("last rate says you get paid, Fundcast says you pay: right", sign & (mid < 0), y < 0)
    show("last rate says you pay, Fundcast says you get paid: right", sign & (mid > 0), y > 0)
    for gap in (3, 5, 10):
        far = use & (np.abs(last - mid) * YEAR > gap)
        show(f"more than {gap}% a year apart: Fundcast closer to the truth", far, np.abs(mid - y) < np.abs(last - y))
    show("   more than 5% apart: Fundcast closer than the 24 hour average", use & (np.abs(last - mid) * YEAR > 5), np.abs(mid - y) < np.abs(avg - y))
    far = use & (np.abs(last - mid) * YEAR > 5)
    k = 1e5 * 24
    print(f"  on a $100,000 short, those hours: last rate is off by ${np.abs(last - y)[far].mean() * k:.2f} a day, Fundcast by ${np.abs(mid - y)[far].mean() * k:.2f}, the 24 hour average by ${np.abs(avg - y)[far].mean() * k:.2f}")
