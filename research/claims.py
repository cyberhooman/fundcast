"""Every market number on the page and in the README, computed again from Hyperliquid's own funding history.

python research/claims.py    reads data/funding_*.json, made by research/fetch_periods.py"""
import calendar, json, time
import numpy as np

P = {}
for f in ("funding_fifth", "funding_fourth", "funding_third", "funding_older", "funding150"):
    for c, d in json.load(open(f"data/{f}.json")).items():
        P.setdefault(c, {}).update({int(k): v for k, v in d.items()})
lo, hi = max(min(p) for p in P.values()), min(max(p) for p in P.values())
day = lambda h: time.strftime("%d %b %Y", time.gmtime(h * 3600))
X = {c: np.array([p.get(h, np.nan) for h in range(lo, hi + 1)]) for c, p in P.items()}
print(f"{day(lo)} to {day(hi)}, {len(P)} coins, missing payments {sum(int(np.isnan(x).sum()) for x in X.values())}")
back = lambda x, n: np.convolve(x, np.ones(n) / n)[n - 1:len(x)]      # back[i] = mean of x[i .. i+n-1]
wrong, e_avg, e_last = [], [], []
for c, x in X.items():
    m = back(x, 24)                       # m[i] covers i .. i+23
    y = m[24:]                            # the 24 hours after hour i+23
    avg, last = m[:-24], x[23:-24]
    e_avg.append(np.abs(avg - y)); e_last.append(np.abs(last - y))
    wrong.append((m[-365 * 24:] < 0).mean())
print(f"last year: a short paid instead of getting paid in {np.mean(wrong):.1%} of the 24 hour windows",
      {c: round(float(w), 2) for c, w in zip(X, wrong)})
print(f"error of the last payment is {np.sum(e_last) / np.sum(e_avg) - 1:.1%} bigger than the error of the 24 hour average, {len(e_avg) * len(e_avg[0]):,} forecasts")
for c, s, e in (("SOL", (2026, 1, 29), (2026, 2, 20)), ("ETH", (2026, 4, 14), (2026, 4, 22))):
    s, e = calendar.timegm((*s, 0, 0, 0)) // 3600, calendar.timegm((*e, 0, 0, 0)) // 3600
    d = [np.sum(X[c][k - lo:k - lo + 24]) for k in range(s, e, 24)]
    print(f"{c} {day(s)} to {day(e - 1)}: {len(d)} days, {sum(v < 0 for v in d)} negative, a short paid {-sum(d):.2%} of its size, ${-sum(d) * 1e7:,.0f} on $10M; day before {np.sum(X[c][s - 24 - lo:s - lo]):+.4%}, day after {np.sum(X[c][e - lo:e + 24 - lo]):+.4%}")
