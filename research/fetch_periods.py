"""Fetch the five stretches of Hyperliquid funding used to test the pay rules (150 days each, 10 coins).

    python research/fetch_periods.py            all five, about 20 minutes because of Hyperliquid's rate limit
    python research/fetch_periods.py fifth      one of them
Then: python research/settings.py fifth 0, the same with 1, and JOBS=4 bash research/all_periods.sh mine one fifth
The last 66 days of each stretch are played, the days before only feed the models."""
import json, os, sys
sys.path.insert(0, "fundcast")
from fundcast import COINS, funding
FIRST = {"recent": 495848, "older": 492448, "third": 489048, "fourth": 485648, "fifth": 482047}  # first hour, unix time / 3600
FILE = {"recent": "funding150"}

if __name__ == "__main__":
    os.makedirs("data", exist_ok=True)
    for name in sys.argv[1:] or FIRST:
        a = FIRST[name]
        out = {c: funding(c, a, a + 3600, pause=2.5) for c in COINS}
        with open(f"data/{FILE.get(name, 'funding_' + name)}.json", "w") as f:
            json.dump(out, f)
        print(name, {c: len(v) for c, v in out.items()}, flush=True)
