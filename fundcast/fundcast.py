"""Shared pieces of the Fundcast subnet: coins, Hyperliquid funding, payload format, scoring.

A forecast is made in window hour H (unix hours). It covers the mean hourly funding
rate over the 24 prints at hours H+2 .. H+25. The print at H+1 is skipped on purpose:
the forecast opens on chain at H+1, so a late miner could know that print.
"""
import base64
import json
import struct
import urllib.request

COINS = ["BTC", "ETH", "SOL", "XRP", "DOGE", "HYPE", "SUI", "AVAX", "LINK", "BNB"]
QS = (0.10, 0.25, 0.50, 0.75, 0.90)
HOUR = 3600
UNIT = 1e-8  # payload values: funding per hour in units of 1e-8, int16 (|rate| up to 3.3e-4)
FMT = ">I50h"  # window hour, then 5 quantiles for each of the 10 coins


def post(body):
    req = urllib.request.Request("https://api.hyperliquid.xyz/info", json.dumps(body).encode(),
                                 {"Content-Type": "application/json"})
    return json.load(urllib.request.urlopen(req, timeout=30))


def funding(coin, start_hour, end_hour):
    """Hourly funding prints {unix hour: rate} from start_hour to end_hour."""
    out, t = {}, start_hour * HOUR * 1000
    while True:
        page = post({"type": "fundingHistory", "coin": coin, "startTime": t, "endTime": end_hour * HOUR * 1000 + 999})
        for r in page:
            out[round(r["time"] / 1000 / HOUR)] = float(r["fundingRate"])
        if len(page) < 500:  # the API pages at 500 rows
            return out
        t = page[-1]["time"] + 1


def mean_of(prints, hours):
    vals = [prints.get(h) for h in hours]
    return None if None in vals else sum(vals) / len(vals)


def trailing(prints, h, n=24):
    """The free number: mean of the last n prints known in window h (h-n+1 .. h)."""
    return mean_of(prints, range(h - n + 1, h + 1))


def target(prints, h):
    """The truth for window h: mean of the prints at h+2 .. h+25, or None if not all in."""
    return mean_of(prints, range(h + 2, h + 26))


def encode(h, forecast):
    """{coin: 5 quantiles} -> base64 text (140 chars) for a channel commitment."""
    vals = [max(-32767, min(32767, round(v / UNIT))) for c in COINS for v in sorted(forecast[c])]
    return base64.b64encode(struct.pack(FMT, h, *vals)).decode()


def decode(text):
    h, *vals = struct.unpack(FMT, base64.b64decode(text, validate=True))
    return h, {c: [v * UNIT for v in vals[i * 5:i * 5 + 5]] for i, c in enumerate(COINS)}


def pinball(quantiles, y):
    """Pinball loss summed over the 5 quantiles. A single number p scores 2.5 x |y - p|."""
    return sum(max(q * (y - p), (q - 1) * (y - p)) for q, p in zip(QS, quantiles))


def same(a, b):
    """Two forecasts match if every value is within 0.5% (or 2 units)."""
    return all(abs(x - y) <= max(2 * UNIT, 0.005 * abs(y)) for c in COINS for x, y in zip(a[c], b[c]))


if __name__ == "__main__":
    fc = {c: [i * 1e-6 for i in range(1, 6)] for c in COINS}
    text = encode(491234, fc)
    h, back = decode(text)
    assert h == 491234 and len(text) == 140 and same(back, fc), text
    assert abs(pinball([5e-6] * 5, 7e-6) - 2.5 * 2e-6) < 1e-15
    p = {h: 1e-5 for h in range(100)}
    assert trailing(p, 50) == 1e-5 and target(p, 50) == 1e-5 and target(p, 80) is None
    print("ok", text[:24] + "...")
