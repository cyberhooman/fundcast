"""Fundcast's models against Boros, the market where people trade Hyperliquid funding.

A Boros market pays the average funding until it expires, so 24 hours before the end its price is a
forecast of the last 24 hours. Every model here sees only what was public at that same hour.
Error = mean absolute error in percentage points a year."""
import json, os, sys, time, urllib.request
import numpy as np
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "fundcast"))
import regress
from fundcast import COINS, free_forecast

API, A, CACHE = "https://api-boros.pendle.finance/apis/v1/markets", 876000, "data/boros.json"


def get(url):
    for i in range(4):
        try:
            return json.load(urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "curl/8"}), timeout=30))
        except Exception as e:
            err = e; time.sleep(3)
    raise err


def markets():
    if os.path.exists(CACHE):
        return json.load(open(CACHE))
    found, token, skip = [], None, 0
    while True:
        d = get(f"{API}?limit=100" + (f"&resumeToken={token}" if token else f"&skip={skip}"))
        found += d["results"]; token = d.get("resumeToken"); skip += 100
        if len(d["results"]) < 100:
            break
        time.sleep(1)
    out = []
    for m in found:
        coin, end = m["metadata"]["underlyingSymbol"], m["imData"]["maturity"]
        if m["platform"]["name"] == "Hyperliquid" and not m["metadata"].get("isSpreadMarket") and coin in COINS and end < time.time():
            j = get(f"{API}/ohlcv?marketId={m['marketId']}&timeFrame=1h&startTimestamp={end - 80 * 3600}&endTimestamp={end}")
            out.append([m["imData"]["name"], coin, end, {int(x["ts"]) // 3600: [x["c"], x["v"]] for x in j.get("results", [])}]); time.sleep(.3)
    json.dump(out, open(CACHE, "w")); return out


if __name__ == "__main__":
    P = {c: {} for c in COINS}
    for f in ("funding_fourth", "funding_third", "funding_older", "funding150"):
        for c, d in json.load(open(f"data/{f}.json")).items():
            P[c].update({int(k): v for k, v in d.items()})
    rows, made = [], {}
    for name, c, end, candles in markets():
        t = end // 3600 - 24
        k = candles.get(str(t - 1)) or candles.get(t - 1)
        if not k or not k[0] or t + 24 not in P[c] or t - 101 * 24 < min(P[c]):
            continue
        if t not in made:
            known = {x: {h: P[x][h] for h in range(t - 101 * 24, t + 1) if h in P[x]} for x in COINS}
            made[t] = regress.forecast(known, t), free_forecast(known, t)
        m = lambda n: np.mean([P[c][h] for h in range(t - n + 1, t + 1)]) * A
        y = np.mean([P[c][h] for h in range(t + 1, t + 25)]) * A
        q = [v * A for v in made[t][0][c]]
        rows.append((t, k[0] * 100, q[2], made[t][1][c][2] * A, .6 * m(24) + .4 * m(168), m(24), P[c][t] * A, y, q[0] <= y <= q[4], k[1]))
    R = np.array(rows, float); y = R[:, 7]; names = ["Boros", "honest3", "free forecast", "honest2", "24h average", "last payment"]
    err = np.abs(R[:, 1:7] - y[:, None]); half = np.abs((R[:, 1] + R[:, 2]) / 2 - y)
    days = sorted(set(R[:, 0])); per = np.array([err[R[:, 0] == d].mean(0) for d in days])
    print(f"{len(R)} markets that ended on {len(days)} dates, {time.strftime('%d %b %Y', time.gmtime(days[0] * 3600))} to {time.strftime('%d %b %Y', time.gmtime(days[-1] * 3600))}")
    for i, n in enumerate(names):
        print(f"  {n:13} {err[:, i].mean():5.2f}   by date {per[:, i].mean():5.2f}   Boros better on {(per[:, 0] < per[:, i]).sum()} of {len(days)}")
    print(f"  half Boros, half honest3 {half.mean():.2f}")
    z = per[:, 0] - per[:, 1]
    print(f"  Boros minus honest3 by date {z.mean():+.2f} +- {z.std(ddof=1) / len(z) ** .5:.2f}; honest3's 8 in 10 range held {R[:, 8].mean():.0%}")
    print("  coins", {c: sum(1 for m in markets() if m[1] == c) for c in COINS})
