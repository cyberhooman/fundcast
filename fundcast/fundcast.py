"""Shared pieces of the Fundcast subnet: coins, Hyperliquid funding, payload format, scoring.

A forecast is made in window hour H (unix hours). It covers the mean hourly funding
rate over the 24 prints at hours H+2 .. H+25. The print at H+1 is skipped on purpose:
the forecast opens on chain at H+1, so a late miner could know that print.
"""
import base64
import json
import os
import struct
import time
import urllib.error
import urllib.request

COINS = ["BTC", "ETH", "SOL", "XRP", "DOGE", "HYPE", "SUI", "AVAX", "LINK", "BNB"]
QS = (0.10, 0.25, 0.50, 0.75, 0.90)
HOUR = 3600
UNIT = 1e-8  # payload values: funding per hour in units of 1e-8, int16 (|rate| up to 3.3e-4)
FMT = ">I50h"  # window hour, then 5 quantiles for each of the 10 coins


def post(body):
    req = urllib.request.Request("https://api.hyperliquid.xyz/info", json.dumps(body).encode(),
                                 {"Content-Type": "application/json"})
    for wait in (15, 30, 45, None):
        try:
            return json.load(urllib.request.urlopen(req, timeout=30))
        except urllib.error.HTTPError as e:
            if e.code != 429 or wait is None:
                raise
            time.sleep(wait)  # Hyperliquid allows about 25 full pages a minute per address


def funding(coin, start_hour, end_hour, pause=0, premium=None):
    """Hourly funding prints {unix hour: rate} from start_hour to end_hour. `pause` seconds between full pages.
    premium = a dict that gets the premium behind each payment, from the same answer."""
    out, t = {}, start_hour * HOUR * 1000
    while True:
        page = post({"type": "fundingHistory", "coin": coin, "startTime": t, "endTime": end_hour * HOUR * 1000 + 999})
        for r in page:
            out[round(r["time"] / 1000 / HOUR)] = float(r["fundingRate"])
            if premium is not None:
                premium[round(r["time"] / 1000 / HOUR)] = float(r["premium"])
        if len(page) < 500:  # the API pages at 500 rows
            return out
        t = page[-1]["time"] + 1
        time.sleep(pause)


def update(prints, days, end, pause=0, premium=None):
    """Bring {coin: {hour: rate}} up to hour `end`, `days` deep. Only fetches what is missing.
    premium = another {coin: {hour: value}} to keep up to date in the same way."""
    for c in COINS:
        have = prints.setdefault(c, {})
        more = None if premium is None else premium.setdefault(c, {})
        start = end - days * 24
        if have and min(have) <= start + 2:
            hole = next((k for k in range(start + 3, end) if k not in have), end)  # a payment that was posted late
            have.update(funding(c, min(max(have) - 2, hole), end, pause, more))
        else:
            have.update(funding(c, start, end, pause, more))
        for k in range(min(have, default=end) + 1, end - 48):  # two days late, it is not coming: use the hour before
            have.setdefault(k, have[k - 1])
        for d in (have, more or {}):
            for k in [k for k in d if k < start - 48]:
                del d[k]
    return prints


def save(obj, path):
    with open(path + ".tmp", "w") as f:
        json.dump(obj, f, separators=(",", ":"))
    os.replace(path + ".tmp", path)


def sign(text, hotkey):
    """What gets sealed: the forecast plus the sender's own key. Sealed bytes are public, so without
    this anyone could resend another miner's seal as their own before it opens."""
    return f"{text}|{hotkey[-16:]}"


def signed_by(text, hotkey):
    return text.partition("|")[2] == hotkey[-16:]


def lanes(h):
    """The two ways to seal a forecast for window h: (hours sealed, channel, unix time it opens).

    1h: opens when the hour ends. For miners on the paid list, so the feed is fresh.
    26h: opens after the answer is known, so nobody can copy a newcomer on its way in."""
    return [(1, h % 2, (h + 1) * HOUR), (26, 2 + h % 28, (h + 27) * HOUR)]


def mean_of(prints, hours):
    vals = [prints.get(h) for h in hours]
    return None if None in vals else sum(vals) / len(vals)


def trailing(prints, h, n=24):
    """The free number: mean of the last n prints known in window h (h-n+1 .. h)."""
    return mean_of(prints, range(h - n + 1, h + 1))


def target(prints, h):
    """The truth for window h: mean of the prints at h+2 .. h+25, or None if not all in."""
    return mean_of(prints, range(h + 2, h + 26))


def rolling(prints, lo, hi, n=24):
    """{k: mean of the n prints ending at k} for k in lo..hi, skipping any k with a print missing."""
    out, run, have = {}, 0.0, 0
    for k in range(lo - n + 1, hi + 1):
        if k in prints:
            run, have = run + prints[k], have + 1
        if k - n >= lo - n + 1 and k - n in prints:
            run, have = run - prints[k - n], have - 1
        if k >= lo and have == n:
            out[k] = run / n
    return out


def with_range(point, m24, h, days=30):
    """Turn a point guess into 5 quantiles by adding this guess's own past errors.

    point = {hour: guess}, m24 = {hour: 24h mean}. The truth of window k is m24[k + 25],
    so only windows already settled at h (k <= h - 26) are used."""
    errs = sorted(m24[k + 25] - point[k] for k in range(h - days * 24, h - 25) if k in point and k + 25 in m24)
    return [point[h] + errs[int(q * (len(errs) - 1))] for q in QS]


def simple_forecasts(means, h, days=30):
    """Four answers anyone can work out in a line: the 24h, 72h and 7 day averages, each with a range from its own past
    errors, and the usual spread of the 24h means over the last 30 days. A newcomer has to add something to each of them.
    means = {coin: [rolling 24h, 72h and 168h means]}."""
    out = [{}, {}, {}, {}]
    for c in COINS:
        m = means[c][0]
        for o, point in zip(out, means[c]):
            o[c] = with_range(point, m, h)
        usual = sorted(m[k] for k in range(h - days * 24 + 26, h + 1) if k in m)
        out[3][c] = [usual[int(q * (len(usual) - 1))] for q in QS]
    return out


def free_forecast(prints, h, days=30):
    """What anyone gets for free, per coin. Half of it is the last 24h mean with a range from its own past errors,
    half is the plain spread of the 24h means over the last 30 days. Miners are paid for what they add to this."""
    out = {}
    for c in COINS:
        m = rolling(prints[c], h - days * 24, h)
        usual = sorted(m[k] for k in range(h - days * 24 + 26, h + 1) if k in m)
        out[c] = [(a + usual[int(q * (len(usual) - 1))]) / 2 for a, q in zip(with_range(m, m, h), QS)]
    return decode(encode(h, out))[1]  # same rounding as a miner's payload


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
