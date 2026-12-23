"""Lines up what was sent, what others could read at the time, and what came true. rules.py does the rest."""
import numpy as np

import rules
from fundcast import COINS, HOUR, QS, UNIT, decode, free_forecast, rolling, simple_forecasts, target


def flat(forecast):
    """{coin: 5 quantiles} -> 50 numbers in units of 1e-8."""
    return np.array([v / UNIT for c in COINS for v in forecast[c]]).round()


def unflat(row):
    return {c: [float(v) * UNIT for v in row[i * 5:i * 5 + 5]] for i, c in enumerate(COINS)}


class Book:
    def __init__(self, prints, forecasts, hours=None):
        """prints = {coin: {hour: rate}}, forecasts = {miner: {window: payload text}},
        hours = {miner: {window: hours it stayed sealed after its own hour}}, 1 when not given."""
        self.prints, self.forecasts, self.hours = prints, forecasts, hours or {}
        self.truths, self.frees, self.plain, self.rows = {}, {}, {}, {}
        self.means = None
        self.nothing = np.full(len(COINS) * len(QS), np.nan)

    def truth(self, h):
        if h not in self.truths:
            t = [target(self.prints[c], h) for c in COINS]
            if None in t:
                return None
            self.truths[h] = np.repeat(np.array(t) / UNIT, len(QS))
        return self.truths[h]

    def free(self, h):
        if h not in self.frees:
            self.frees[h] = flat(free_forecast(self.prints, h))
        return self.frees[h]

    def simple(self, h):
        if h not in self.plain:
            if self.means is None:
                self.means = {c: [rolling(p, min(p), max(p), n) for n in (24, 72, 168)] for c, p in self.prints.items()}
            self.plain[h] = np.array([flat(f) for f in simple_forecasts(self.means, h)])
        return self.plain[h]

    def sent(self, m, h):
        if (m, h) not in self.rows:
            text = self.forecasts.get(m, {}).get(h)
            if text is None:
                return self.nothing
            self.rows[m, h] = flat(decode(text)[1])
        return self.rows[m, h]

    def seen(self, m, h):
        """The newest forecast of m that was already open when window h was being sealed."""
        for k in range(h - 1, h - 60, -1):
            if k in self.forecasts.get(m, {}) and k + 1 + (self.hours.get(m, {}).get(k, 1) if self.hours.get(m, {}).get(k, 1) > 1 else 0) <= h:
                return self.sent(m, k)
        return self.nothing

    def settle(self, h, miners, before, skip=lambda m, k: False):
        """The pay list after window h, from the list before it. skip(miner, window) = that one does not count."""
        span = range(h - rules.WINDOWS + 1, h + 1)
        stack = lambda f: np.array([f(k) for k in span])
        return rules.settle(h, stack(self.truth), stack(self.free), np.array([self.simple(k) for k in span]).swapaxes(0, 1),
                            {m: stack(lambda k: self.nothing if skip(m, k) else self.sent(m, k)) for m in miners},
                            {m: stack(lambda k: self.seen(m, k)) for m in miners},
                            {m: stack(lambda k: self.sent(m, k - 27)) for m in miners}, before)

    def feed(self, h, listed):
        """The subnet's forecast for window h, as {coin: 5 quantiles}."""
        have = {m: self.sent(m, h) for m in listed if h in self.forecasts.get(m, {})}
        return unflat(np.sort(rules.make_feed(self.free(h), have, listed).reshape(len(COINS), len(QS)), axis=1).ravel())


def make_book(st, prints):
    ints = lambda d: {hk: {int(k): v for k, v in f.items()} for hk, f in d.items()}
    hours = {hk: {int(k): s["hours"] for k, s in f.items()} for hk, f in st["seals"].items()}
    return Book(prints, ints(st["forecasts"]), hours)


def too_late(st, hk, h):
    """A paid miner's forecast must open after 1 hour, readers need it fresh. It has 3 hours to notice it is paid."""
    seal = st["seals"].get(hk, {}).get(str(h))
    return bool(seal and seal["hours"] == 26 and all(st["lists"].get(str(k), {}).get(hk, {}).get("pay") for k in (h - 28, h - 29, h - 30)))
