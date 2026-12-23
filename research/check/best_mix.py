"""How close is the quick search to the true best share and width? Compared with a fine grid on real forecasts."""
import sys; F = sys.argv[1]; sys.argv = ["x"]; sys.path.insert(0, "research")
import numpy as np, feed_rule as R
M, Y = R.data(F); g = np.random.default_rng(1); worst = {}
def cost(feed, k, y, a, b): m = np.repeat(k[:, 2::5], 5, 1); return R.L(feed + a * (m - feed) + b * (k - m), y).sum()
for _ in range(25):
    t = int(g.integers(240, len(Y))); w = slice(t - 239, t + 1); f, y = M["free"][w], Y[w]; k = M[["good", "honest2", "light"][_ % 3]][w]; base = R.L(f, y).sum()
    fine = min(cost(f, k, y, a, b) for a in np.linspace(0, 1, 21) for b in np.linspace(0, 2.4, 25)); mid = np.repeat(k[:, 2::5], 5, 1); st, ar, d0 = (mid - f).ravel(), (k - mid).ravel(), (y - f).ravel(); eps = .02 * np.abs(d0).mean()
    for n in (3, 6, 12):
        x = min((R.L(f + s * (k - f), y).sum(), s, s) for s in R.SH)[1:]
        for _i in range(n):
            d = d0 - x[0] * st - x[1] * ar; q = R.QT[:d.size]; h = np.where(d > 0, q, 1 - q) / np.maximum(np.abs(d), eps); ss, sa, aa, sy, ay = (h * st) @ st, (h * st) @ ar, (h * ar) @ ar, (h * st) @ d0, (h * ar) @ d0; a = np.clip((sy * aa - ay * sa) / (ss * aa - sa * sa), 0, 1); b = np.clip((ay - a * sa) / aa, 0, 3); x = (np.clip((sy - b * sa) / ss, 0, 1), b)
        worst.setdefault(n, []).append((cost(f, k, y, *x) - fine) / base)
print(F, {n: f"worst {max(v):+.4f} mean {np.mean(v):+.4f}" for n, v in worst.items()})
