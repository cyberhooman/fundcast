"""Models against the fair free bar: half the 24h average with its range, half the plain spread of the last 30 days.
A linear quantile regression per level, pooled over the coins, fit again every day on the 60 days before. No lookahead.
   python research/model_lab.py recent|older|third|fourth [premium]"""
import json, os, sys, time
import numpy as np
sys.path.insert(0, "fundcast")
from fundcast import COINS, QS
P = {c: {} for c in COINS}
for f in (*(("funding_fifth",) if "fifth" in sys.argv else ()), "funding_fourth", "funding_third", "funding_older", "funding150"):
    for c, d in json.load(open(f"data/{f}.json")).items(): P[c].update({int(k): v for k, v in d.items()})
lo, hi = min(P["BTC"]), max(P["BTC"]); N = hi - lo + 1
f = np.array([[P[c][h] for h in range(lo, hi + 1)] for c in COINS]) * 1e6       # [10, N]
Q = np.array(QS)
def roll(x, n):
    c = np.cumsum(np.pad(x, ((0, 0), (1, 0))), 1); o = np.full_like(x, np.nan); o[:, n - 1:] = (c[:, n:] - c[:, :-n]) / n; return o
m = {n: roll(f, n) for n in (1, 4, 8, 24, 72, 168)}
y = np.full_like(f, np.nan); y[:, :-25] = m[24][:, 25:]
def spread(x, n):  # quantiles of the last n values, ending now
    o = np.full((*x.shape, 5), np.nan); idx = (Q * (n - 1)).astype(int)
    for i in range(len(x)):
        w = np.lib.stride_tricks.sliding_window_view(x[i], n)
        for a in range(0, len(w), 2000): o[i, n - 1 + a:n - 1 + a + len(w[a:a + 2000])] = np.sort(w[a:a + 2000], 1)[:, idx]
    return o
def ranged(point, days=30):  # a guess plus its own past errors, the same as with_range()
    n = days * 24 - 25; e = np.full_like(point, np.nan); e[:, 25:] = m[24][:, 25:] - point[:, :-25]
    return point[..., None] + spread(e, n)
F0 = ranged(m[24]); C = {d: spread(m[24], d * 24 - 25) for d in (7, 14, 30)}; BAR = (F0 + C[30]) / 2
loss = lambda q, t: np.maximum(Q * (y[:, t, None] - q[:, t]), (Q - 1) * (y[:, t, None] - q[:, t])).sum((0, 2))
STARTS = {"fourth": 0, "third": None, "older": None, "recent": None}
import calendar
def period(name):
    file = {"fifth": "funding_fifth", "fourth": "funding_fourth", "third": "funding_third", "older": "funding_older", "recent": "funding150"}[name]
    k = [int(x) for x in json.load(open(f"data/{file}.json"))["BTC"]]; s = min(k) + 168 + 76 * 24
    return np.arange(s - lo, min(max(k) - 24, hi - 25) - lo)
def fit_predict(X, T, days=60, pull=.1, prior=None, every=24, iters=12, eps=2.0, w=None):
    """X [10, N, 5, K] inputs per level, prior [K]. Returns forecasts [10, N, 5], filled for the hours T."""
    out = np.full((*f.shape, 5), np.nan)
    for d in range(T[0] - T[0] % every, T[-1] + 1, every):
        k = np.arange(max(d - days * 24, 1000), d - 24); use = np.arange(max(d, T[0]), min(d + every, T[-1] + 1))
        if not len(use): continue
        for j, q in enumerate(Q):
            A = X[:, k, j].reshape(-1, X.shape[-1]); b = y[:, k].ravel(); ok = np.isfinite(A).all(1) & np.isfinite(b); A, b = A[ok], b[ok]; beta = prior.copy()
            for _ in range(iters):
                r = b - A @ beta; wt = np.where(r > 0, q, 1 - q) / np.maximum(np.abs(r), eps)
                G = (A * wt[:, None]).T @ A; D = np.diag(pull * np.diag(G) + 1e-9); beta = np.linalg.solve(G + D, (A * wt[:, None]).T @ b + D @ prior)
            out[:, use, j] = X[:, use, j] @ beta
    return np.sort(out, -1)
def inputs(names):
    wide = lambda x: np.repeat(x[..., None], 5, 2); sd = np.sqrt(np.maximum(roll(f ** 2, 168) - m[168] ** 2, 0)); z = np.array([-1.28, -.67, 0, .67, 1.28])
    box = {"F0": F0, "C30": C[30], "C14": C[14], "C7": C[7], **{f"m{n}": wide(m[n]) for n in m}, "base": np.full((*f.shape, 5), 12.5), "sd": sd[..., None] * z}
    if any(n.startswith("p") for n in names):
        d = json.load(open("data/premium_all.json")); p = np.array([[d[c].get(str(h), [np.nan])[0] for h in range(lo, hi + 1)] for c in COINS]) * 1e6
        for i in range(10):
            bad = np.isnan(p[i]); p[i, bad] = np.interp(np.flatnonzero(bad), np.flatnonzero(~bad), p[i, ~bad])
        p = np.clip(p, -3000, 3000) / 8  # per hour, like funding
        box.update({f"p{n}": wide(roll(p, n)) for n in (1, 8, 24, 72, 168)}); g = np.minimum(np.maximum(roll(p, 24), -50), 75); box["pc24"] = wide(g)
    return np.stack([box[n] for n in names], -1)
def show(name, T, models):
    b, b0 = loss(BAR, T).sum(), loss(F0, T).sum()
    for n, q in models.items():
        e = loss(q, T); bb = loss(BAR, T); days = [1 - e[i:i + 240].sum() / bb[i:i + 240].sum() for i in range(0, len(T) - 239, 120)]
        print(f"{name:7} {n:34} against the bar {1 - e.sum() / b:+.3f}  against today's free {1 - e.sum() / b0:+.3f}  worst/best 10 days {min(days):+.2f} {max(days):+.2f}  over 2% in {np.mean(np.array(days) > .02):.0%}", flush=True)
if __name__ == "__main__":
    t0 = time.time(); name = sys.argv[1]; T = period(name); prem = "premium" in sys.argv
    h2 = ranged(.6 * m[24] + .4 * m[168]); half = lambda n: np.array([.5 if x in ("F0", "C30") else 0 for x in n])
    A = ["F0", "C30"]; B = A + ["m1", "m8", "m24", "m72", "m168", "base"]; D = B + ["C14", "sd"]; sets = {"stack F0+C30": A, "+ means": B, "+ means, C14, sd": D}
    if prem: sets = {"+ means": B, "+ means + premium": B + ["p1", "p8", "p24", "p72"], "+ clipped premium": B + ["pc24"], "all": D + ["p1", "p8", "p24", "p72", "p168"]}
    models = {} if prem else {"24h average": F0, "honest2": h2, "honest2 half, spread half": (h2 + C[30]) / 2}
    for n, s in sets.items(): models[n] = fit_predict(inputs(s), T, prior=half(s))
    if not prem: models["+ means, 90 days"] = fit_predict(inputs(B), T, days=90, prior=half(B)); models["+ means, pull 0.5"] = fit_predict(inputs(B), T, pull=.5, prior=half(B)); models["+ means, pull 0.02"] = fit_predict(inputs(B), T, pull=.02, prior=half(B))
    show(name, T, models); print(round(time.time() - t0), "s")
