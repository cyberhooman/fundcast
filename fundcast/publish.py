"""Turn the validator's ledger into the public page's data file (site/data.json).

Everything in it can be rebuilt by anyone: the forecasts are on the Bittensor chain and the
truth is on Hyperliquid. The page reads the newest forecast from the chain itself. This file adds
the track record and the raw payloads of the last 24 settled windows, for re-scoring in the browser.

    python publish.py --ledger data/ledger.json --out site/data.json
"""
import argparse
import json
import os
import time

os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")  # small arrays: one thread is 3 times faster than many

import rules
from book import flat, make_book, too_late
from fundcast import COINS, HOUR, QS, UNIT, rolling, save, update, with_range

CHECK = 24  # windows the browser can re-score
OWNER = "5EWNDG9nkSFmyvAJd2SKJEKDDy9HKSx43YDSAhyKygSZqVYo"  # the validator, which also publishes the feed
ROLES = {   # our own miners, labelled on the page so nobody mistakes them for outsiders
    "5HH2T8wrNLF8Zv6USavXzi89ZZaEc9PS82UcuG7NwPxZJCXo": ("honest1", "sends the free forecast as it is"),
    "5CymMvnowr8K3g5qvCVrXffMM8nnEcYM2buPzDJe6QweQT4e": ("honest2", "mixes the last day with the last week"),
    "5G4QfRFbcB3mn9eko4bSS8Rep9FHNZEDx3oUtB6GQbPwTZdq": ("honest3", "a regression fit again every day, joined 23 Dec"),
    "5F1zDUgyWKEJjVHui7V9GE6brnfewgFVNro15rmhbdH6UzYJ": ("copier", "cheat: resends honest1's last forecast"),
    "5GgMWwaAU3uHC19AnLDgAcrQNY7kkNRtFs98N6v2W9NyhGAL": ("sybil1", "cheat: one model on two keys"),
    "5CVKLaWu3gHx6Hr755QTdYQgZQFZZ8yBQWgBKxwUugBmPK5r": ("sybil2", "cheat: one model on two keys"),
    "5CFMKkfvupdipgyUX35tdqdwinbxwvBysqCWVyhmBTHcPqbU": ("sprayer", "cheat: random guesses"),
}


def pubkey(ss58):
    """The hotkey as the chain stores it: 32 bytes, hex."""
    n = 0
    for ch in ss58:
        n = n * 58 + "123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz".index(ch)
    return n.to_bytes(35, "big")[1:33].hex()


def average(prints, h):
    """The number people look at today: the last 24h average, with a range from its own past errors."""
    out = {}
    for c in COINS:
        m = rolling(prints[c], h - 720, h)
        out[c] = with_range(m, m, h)
    return flat(out)


def build(st, book, now):
    miners, last = list(st["info"]), st["scored_to"]
    first = min(k for f in book.forecasts.values() for k in f)
    rows, in80, in50, per_coin = [], 0, 0, {c: [0, 0] for c in COINS}
    for h in range(first + 27, last + 1):
        # What a reader had at the time: the pay list from the newest window already settled. Nobody on it = the free forecast.
        listed = st["lists"][str(h - 27)]
        row, truth = flat(book.feed(h, listed)), book.truth(h)
        for i, c in enumerate(COINS):
            q, y = row[i * 5:i * 5 + 5], truth[i * 5]
            in80 += bool(q[0] <= y <= q[4])
            in50 += bool(q[1] <= y <= q[3])
            per_coin[c][0] += bool(q[0] <= y <= q[4])
            per_coin[c][1] += 1
        rows.append((h, rules.loss(row, truth), rules.loss(book.free(h), truth), rules.loss(average(book.prints, h), truth)))
    listed, w = st["lists"][str(last)], rules.weights(st["lists"][str(last)])
    span = range(last - rules.WINDOWS + 1, last + 1)
    latest = max((h for h in range(last, last + 28) if any(h in book.forecasts.get(m, {}) for m in (w or book.forecasts))), default=last)
    skill = lambda r, against=3: 1 - sum(x[1] for x in r) / sum(x[against] for x in r)
    n = len(rows) * len(COINS)
    return {
        "updated": int(now), "netuid": 667, "coins": COINS, "qs": QS, "unit": UNIT, "feed_key": pubkey(OWNER),
        "rules": {"windows": rules.WINDOWS, "join": rules.JOIN, "stay": rules.STAY, "trial": rules.TRIAL, "since": st["sealed_from"]},
        "window": latest, "forecast": {c: [round(v / UNIT) for v in q] for c, q in book.feed(latest, listed).items()},
        "record": {"windows": len(rows), "calls": n, "since": rows[0][0], "to": last, "in80": in80 / n, "in50": in50 / n,
                   "per_coin": {c: a / b for c, (a, b) in per_coin.items()}, "skill": skill(rows), "over_free": skill(rows, 2), "free_skill": 1 - sum(x[2] for x in rows) / sum(x[3] for x in rows),
                   "paid_windows": sum(any(v["pay"] for v in st["lists"][str(r[0] - 27)].values()) for r in rows),
                   "daily": [[rows[i][0], round(skill(rows[i:i + 24]), 3)] for i in range(0, len(rows) - 23, 24)]},
        "miners": sorted([{"hotkey": hk, "pub": pubkey(hk), "name": ROLES.get(hk, ("outside miner", ""))[0], "what": ROLES.get(hk, ("", ""))[1],
                           "ours": hk in ROLES, "weight": round(w.get(hk, 0), 4), "listed": hk in listed,
                           "score": round(st["info"][hk]["score"], 4), "adds": round(st["info"][hk]["adds"], 4),
                           "counted": sum(k in book.forecasts.get(hk, {}) for k in span),
                           "sent": len(book.forecasts.get(hk, {})) + sum("sealed" in s for s in st["seals"].get(hk, {}).values())} for hk in miners],
                         key=lambda m: (-m["weight"], -m["counted"] * (m["score"] > -1), -m["score"])),
        "check": [{"h": h, "raw": {m: book.forecasts[m][h] for m in miners if h in book.forecasts.get(m, {})},
                   "free": rules.loss(book.free(h), book.truth(h)) * UNIT,
                   "loss": {m: rules.loss(book.sent(m, h), book.truth(h)) * UNIT for m in miners if h in book.forecasts.get(m, {})}}
                  for h in range(last - CHECK + 1, last + 1)],
    }


def replay(st, book):
    """Settle every window again from the raw forecasts. The ledger must say the same."""
    first = min(k for f in book.forecasts.values() for k in f)
    listed = {}
    for h in range(first, st["scored_to"] + 1):
        listed, _ = book.settle(h, list(st["info"]), listed, lambda m, k: too_late(st, m, k))
        want = st["lists"][str(h)]
        assert set(listed) == set(want) and all(abs(listed[m]["pay"] - want[m]["pay"]) < 1e-9 for m in listed), f"window {h}: the ledger differs"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--ledger", default="data/ledger.json")
    ap.add_argument("--out", default="site/data.json")
    ap.add_argument("--rivals", default="fundcast/rivals.json", help="forecasts of the paid miners, for mine.py test")
    ap.add_argument("--funding", default="data/funding.json", help="where to keep the funding between runs")
    a = ap.parse_args()
    with open(a.ledger) as f:
        st = json.load(f)
    prints = {}
    if os.path.exists(a.funding):
        with open(a.funding) as f:
            prints = {c: {int(k): v for k, v in d.items()} for c, d in json.load(f).items()}
    now = int(time.time() // HOUR)
    update(prints, (now - min(int(k) for f in st["forecasts"].values() for k in f)) // 24 + 49, now)
    save(prints, a.funding)
    book = make_book(st, prints)
    replay(st, book)
    out = build(st, book, time.time())
    save(out, a.out)
    last = st["scored_to"]
    save({"to": last, "miners": {ROLES.get(m, (m,))[0]: {str(k): book.forecasts[m][k] for k in range(last - rules.WINDOWS - 59, last + 1) if k in book.forecasts[m]}
                                 for m, v in st["lists"][str(last)].items() if v["pay"]}}, a.rivals)
    r = out["record"]
    print(f"every window settled again, same as the ledger. window {out['window']}: {r['calls']} calls, against the 24h average {r['skill']:+.3f}, against free {r['over_free']:+.3f}, inside 80% range {r['in80']:.3f}, inside 50% {r['in50']:.3f}")
    print("days", [d[1] for d in r["daily"]])
    for m in out["miners"]:
        print(f"  {m['name']:14} pay {m['weight']:.0%} listed {m['listed']} score {m['score']:+.3f} adds {m['adds']:+.3f} counted {m['counted']} sent {m['sent']}")


if __name__ == "__main__":
    main()
