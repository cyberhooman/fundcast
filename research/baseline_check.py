"""Can anything beat 'next 24h funding = last hourly funding' on Hyperliquid? 30 days, 10 coins."""
import json, time, urllib.request, statistics as st

def post(b):
    r = urllib.request.Request("https://api.hyperliquid.xyz/info", data=json.dumps(b).encode(),
                               headers={"Content-Type": "application/json"})
    return json.load(urllib.request.urlopen(r, timeout=30))

COINS = ["BTC", "ETH", "SOL", "XRP", "DOGE", "HYPE", "SUI", "AVAX", "LINK", "BNB"]
H = 24
start = int((time.time() - 86400 * 40) * 1000)
err = {"last_hour": [], "mean_8h": [], "mean_24h": [], "mean_72h": [], "half_24h": []}
for c in COINS:
    rows, t = [], start
    while True:  # API returns at most 500 rows per call
        page = post({"type": "fundingHistory", "coin": c, "startTime": t})
        rows += page
        if len(page) < 500: break
        t = page[-1]["time"] + 1
        time.sleep(1.2)
    f = [float(r["fundingRate"]) * 1e6 for r in rows]  # in millionths per hour
    for i in range(72, len(f) - H, 6):
        y = st.mean(f[i:i + H])
        past = f[:i]
        preds = {"last_hour": past[-1], "mean_8h": st.mean(past[-8:]), "mean_24h": st.mean(past[-24:]),
                 "mean_72h": st.mean(past[-72:]), "half_24h": 0.5 * st.mean(past[-24:]) + 0.5 * 12.5}
        for k, p in preds.items(): err[k].append(abs(p - y))
    time.sleep(1.2)
base = st.mean(err["last_hour"])
print(f"{len(err['last_hour'])} forecasts, 10 coins, 40 days. MAE of next-24h mean funding (x1e-6/h):")
for k, v in err.items():
    print(f"  {k:10s} {st.mean(v):7.2f}  ({(st.mean(v) / base - 1) * 100:+.0f}% vs last_hour)")
assert len(err["last_hour"]) > 500
