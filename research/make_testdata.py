"""Real data for fundcast/test_rules.py: 69 days of funding and what honest3's model says for the last 30 days."""
import json, sys, time
sys.path.insert(0, "fundcast")
from fundcast import COINS, encode, save
from regress import Regression
P = {c: {} for c in COINS}
for f in ("funding_older", "funding150"):
    for c, d in json.load(open(f"data/{f}.json")).items(): P[c].update({int(k): v for k, v in d.items()})
end = min(max(d) for d in P.values()); last = end - 25; R = Regression(P, end); t = time.time()
save({"funding": {c: {str(k): P[c][k] for k in range(end - 69 * 24 + 1, end + 1)} for c in COINS}, "honest3": {str(h): encode(h, R.forecast(h)) for h in range(last - 719, last + 1)}}, "fundcast/testdata.json"); print(last, round(time.time() - t), "s")
