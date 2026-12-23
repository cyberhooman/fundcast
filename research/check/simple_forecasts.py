"""The simple public forecasts in fundcast/book.py against the ones in research/feed_rule.py, on real funding."""
import json, sys, time
sys.argv = ["x"]; sys.path[:0] = ["fundcast", "research"]
import numpy as np
import feed_rule as R
from book import Book
M, Y = R.data("data/funding150.json"); F = {c: {int(k): v for k, v in d.items()} for c, d in json.load(open("data/funding150.json")).items()}
b, s0, usual, bad = Book(F, {}), min(F["BTC"]) + 168 + 76 * 24, np.load("data/spread_recent.npy"), 0; b.simple(s0); t = time.time(); hours = range(1, 1500, 60)
for i in hours: bad = max(bad, max(np.abs(a - x[i]).max() for a, x in zip(b.simple(s0 + i), (M["avg24"], M["slow72h"], M["slow7d"], usual))))
print("biggest difference", bad, "in units of 1e-8 an hour |", round((time.time() - t) / len(hours) * 1000), "ms a window")
