"""honest3's model: one linear formula per quantile, fit again every day on public funding.

Each formula is shared by the 10 coins and fit at 00:00 UTC on the 60 days before. Its 8 inputs per coin:
  - the last 24 hour average plus that average's own errors over the last 30 days, at this quantile
  - the plain spread of the 24 hour averages over the last 30 days, at this quantile
  - the average funding over the last 1, 8, 24, 72 and 168 hours
  - Hyperliquid's base rate of 0.00125% an hour
With little to learn from it falls back to half of the first and half of the second, which is the free forecast.
"""
import hashlib

import numpy as np

from fundcast import COINS, QS, decode, encode

SPANS = (1, 8, 24, 72, 168)
START = np.array([0.5, 0.5, 0, 0, 0, 0, 0, 0])   # what the formula falls back to
DAYS, PULL, SPREAD = 60, 0.01, 30 * 24 - 25      # a 24 hour average is known 25 hours after its forecast hour
NEED = (DAYS + 30) * 24 + 168 + 60               # hours of funding needed before the first forecast
_fits = {}                                       # (day, fingerprint of the data) -> weights, a day is fit once


def means(x, n):
    """out[:, t] = mean of the n values up to and including t."""
    c = np.cumsum(np.pad(x, ((0, 0), (1, 0))), axis=1)
    out = np.full_like(x, np.nan)
    out[:, n - 1:] = (c[:, n:] - c[:, :-n]) / n
    return out


def spread(x, t):
    """The 5 quantiles of the SPREAD values up to and including each t. x [10, n] -> [10, len(t), 5]."""
    pick = (np.array(QS) * (SPREAD - 1)).astype(int)
    windows = np.lib.stride_tricks.sliding_window_view(x, SPREAD, axis=1)
    return np.stack([np.sort(windows[:, k - SPREAD + 1], axis=1)[:, pick] for k in t], axis=1)


class Regression:
    def __init__(self, prints, last, least=DAYS):
        """prints = {coin: {hour: rate}}. Uses the unbroken stretch of funding that ends at `last`.
        least = the fewest days to fit on. Below DAYS only for old test data, scores always use the full 60."""
        self.first, self.least = last, least
        while all(self.first - 1 in prints[c] for c in COINS):
            self.first -= 1
        f = np.array([[prints[c][k] for k in range(self.first, last + 1)] for c in COINS]) * 1e6
        self.mean = {n: means(f, n) for n in SPANS}
        m24 = self.mean[24]
        self.truth = np.full_like(f, np.nan)
        self.truth[:, :-25] = m24[:, 25:]
        self.miss = np.full_like(f, np.nan)     # how far off the 24 hour average was, at the hour that became known
        self.miss[:, 25:] = m24[:, 25:] - m24[:, :-25]

    def inputs(self, t):
        """[10, len(t), 5, 8] for the array positions t."""
        same = [np.repeat(self.mean[n][:, t, None], 5, axis=2) for n in SPANS]
        base = np.full((len(COINS), len(t), 5), 12.5)
        return np.stack([self.mean[24][:, t, None] + spread(self.miss, t), spread(self.mean[24], t), *same, base], axis=-1)

    def weights(self, day):
        """Fit on the windows whose 24 payments were all in by hour `day`."""
        t = np.arange(day - DAYS * 24, day - 24) - self.first
        t = t[t >= SPREAD + 48]
        if len(t) < self.least * 24 - 24:
            raise ValueError("not enough funding history")
        key = day, hashlib.sha256(self.mean[1][:, t[0] - SPREAD - 48:day - self.first + 1].round(4).tobytes()).hexdigest()
        if key not in _fits:
            X, y = self.inputs(t).reshape(-1, 5, 8), self.truth[:, t].ravel()
            _fits[key] = np.array([self.fit(X[:, j], y, q) for j, q in enumerate(QS)])
        return _fits[key]

    @staticmethod
    def fit(X, y, q):
        """Least pinball loss, found with 12 rounds of weighted least squares and a light pull to START."""
        w = START.astype(float)
        for _ in range(12):
            miss = y - X @ w
            weight = np.where(miss > 0, q, 1 - q) / np.maximum(np.abs(miss), 2.0)
            G = (X * weight[:, None]).T @ X
            pull = np.diag(PULL * np.diag(G) + 1e-9)
            w = np.linalg.solve(G + pull, (X * weight[:, None]).T @ y + pull @ START)
        return w

    def forecast(self, h):
        """{coin: 5 quantiles} for window h, rounded like a miner's payload."""
        W = self.weights(h - h % 24)
        rows = np.sort((self.inputs(np.array([h - self.first]))[:, 0] * W).sum(-1), axis=1) * 1e-6
        return decode(encode(h, {c: [float(v) for v in row] for c, row in zip(COINS, rows)}))[1]


def forecast(prints, h):
    return Regression(prints, h).forecast(h)
