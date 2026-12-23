"""Candidate rule D: the feed starts as the free forecast. Miners are mixed in one by one, best own score first, each with
the share that would have cut the feed's error most over the last 240 windows. Pay = the error it cut.
   python feed_rule.py single|attacks|split|coast|luck [funding file]"""
import json, os, sys, time
import numpy as np
sys.path.insert(0, "fundcast")
from fundcast import COINS, QS, UNIT, decode, encode, free_forecast, rolling, target, with_range
Q = np.tile(QS, 10); W = 240; SH = (.25, .5, .75, 1.0)
NAMES = {"funding_fifth": "fifth", "funding_fourth": "fourth", "funding_third": "third", "funding_older": "older", "funding150": "recent"}
def data(path):
    """The free forecast, the truth and what each model sent. "good" = the daily regression that honest3 sends, "light" = the same with a
    hard pull to the free forecast, so a weaker but real model. good, light and the 20 settings come from research/settings.py."""
    name = NAMES[path.split("/")[-1].split(".")[0]]
    F = {c: {int(k): v for k, v in d.items()} for c, d in json.load(open(path)).items()}
    lo, hi = max(min(d) for d in F.values()), min(max(d) for d in F.values()); s0 = lo + 168 + 76 * 24; H = range(s0, hi - 25)
    m24, m72, m168 = ({c: rolling(F[c], lo + 168, hi, n) for c in COINS} for n in (24, 72, 168))
    P = {"slow72h": m72, "slow7d": m168, "honest2": {c: {k: .6 * m24[c][k] + .4 * m168[c][k] for k in m168[c]} for c in COINS}, "avg24": m24}
    flat = lambda f: [v / UNIT for c in COINS for v in f[c]]
    M = {n: np.array([flat({c: with_range(p[c], m24[c], h) for c in COINS}) for h in H]).round() for n, p in P.items()}
    M["free"] = np.array([flat(free_forecast(F, h)) for h in H]).round()
    sets = np.concatenate([np.load(f"data/set_{name}_{k}.npy") for k in (0, 1)])[:, :len(H)]; clip = lambda x: np.clip(x, -32767, 32767).round()
    st = np.load(f"data/stack_{name}.npy"); t0 = np.flatnonzero(np.isfinite(st[0, :, 0]))[0]
    M["good"] = clip(st[:, t0:t0 + len(H)].transpose(1, 0, 2).reshape(len(H), 50) * 100); M["light"] = clip(sets[13].astype(float)); M["sets"] = clip(sets.astype(float))
    return M, np.repeat(np.array([[target(F[c], h) / UNIT for c in COINS] for h in H]), 5, axis=1)
def stretch(k, w): m = np.repeat(k[..., 2::5], 5, -1); return m + w * (k - m)
QT = np.tile(QS, 10 * W); FITS = int(sys.argv[10]) if len(sys.argv) > 10 else 8
def L(P, Y): d = Y - P; return np.maximum(Q * d, (Q - 1) * d).sum(-1)
JOIN, TRIAL = float(sys.argv[3]) if len(sys.argv) > 3 else .04, int(sys.argv[4]) if len(sys.argv) > 4 else 120
STAY, GRACE = float(sys.argv[5]) if len(sys.argv) > 5 else .003, int(sys.argv[6]) if len(sys.argv) > 6 else 72
SEAL, ORIG = int(sys.argv[7]) if len(sys.argv) > 7 else 26, int(sys.argv[8]) if len(sys.argv) > 8 else 1
BEAT = float(os.environ.get("BEAT", .02))  # what a newcomer must add to each simple public forecast
MARGIN = float(sys.argv[9]) if len(sys.argv) > 9 else .02
def run(free, Y, keys, join=None, stay=None, trial=None, start=W, step=4, senior=(), copies=(), pub=()):
    """keys: arrays [T,50], NaN rows = nothing sent. copies: (copier, target, from hour): the copier resends what it can see of the target.
    1. Miners are compared two by two. One that adds less than STAY to what it could have copied from the other is a follower and
       off the list, unless the other adds as little to it (both seen SEAL hours old, so it is fair). Least original first.
    2. The rest are mixed in, best own score first, each with the share that cuts most. Pay = the error it cut. Below STAY for GRACE hours: off.
    3. A newcomer joins after TRIAL hours if it still cuts JOIN more.
    Returns pay [n,T], share [n,T], feed loss realised at t+26 and the free loss there."""
    stay = STAY if stay is None else stay; join, trial = JOIN if join is None else join, TRIAL if trial is None else trial; keys = [np.array(k, float) for k in keys]
    T, n = len(Y), len(keys); on = set(senior); weak = {}; pay, sh = np.zeros((n, T)), np.zeros((n, T)); real = np.full(T, np.nan); b0 = L(free, Y)
    sent = np.array([np.cumsum(~np.isnan(k[:, 0])) for k in keys]); 
    noise = np.random.default_rng(9).normal(0, .1, (n, T // 24 + 1, 10))
    vis = []  # what others could see of each miner when they sealed window u
    for i in range(n):
        g = 1 if i in on else SEAL; v = np.full((T, 50), np.nan); v[g:start + 1] = keys[i][:start + 1 - g]; vis.append(v)
    for t in range(start, T, step):
        w = slice(t - W + 1, t + 1); y = Y[w]; base = b0[w].sum()
        def add(feed, cur, k):
            mid = np.repeat(k[:, 2::5], 5, 1); st, ar, d0 = np.nan_to_num(mid - feed).ravel(), np.nan_to_num(k - mid).ravel(), (y - feed).ravel(); c = lambda d: (QT[:d.size] * d).sum() - np.minimum(d, 0).sum()
            e, a, b = min((c(d0 - s * st - s * ar), s, s) for s in SH); eps = .02 * np.abs(d0).mean() + 1e-9; x = a, b
            for _ in range(FITS):  # weighted least squares, moves to the exact best share a and width b
                d = d0 - x[0] * st - x[1] * ar; g = np.where(d > 0, QT[:d.size], 1 - QT[:d.size]) / np.maximum(np.abs(d), eps); gs, ga = g * st, g * ar; ss, sa, aa, sy, ay = gs @ st, gs @ ar, ga @ ar, gs @ d0, ga @ d0; det = ss * aa - sa * sa
                if det <= 1e-9 * ss * aa: break
                a1 = (sy * aa - ay * sa) / det; a1, b1 = min(max(a1, 0), 1), None
                b1 = min(max((ay - a1 * sa) / aa, 0), 3); a1 = min(max((sy - b1 * sa) / ss, 0), 1); x = a1, b1
            e2 = c(d0 - x[0] * st - x[1] * ar)
            if e2 < e: e, a, b = e2, *x
            return feed + (a * st + b * ar).reshape(feed.shape), e, (a, b), (cur - e) / base
        F = free[w]; memo = {}; first = {i: -add(F, base, keys[i][w])[3] for i in range(n)}; rank = first.get  # best first = what it adds to the free forecast at its best share and width
        def beyond(j, i, aged=False):  # what j adds to free + what it could see of i (aged: i's forecast from SEAL hours before)
            if (j, i, aged) not in memo:
                v = keys[i][max(w.start - SEAL, 0):w.stop - SEAL] if aged else vis[i][w]; v = np.concatenate([np.full((W - len(v), 50), np.nan), v]) if len(v) < W else v
                f, e, _, g = add(F, base, v); f, e = (f, e) if g > 0 else (F, base); memo[j, i, aged] = add(f, e, keys[j][w])[3]
            return memo[j, i, aged]
        def follows(j, i): return beyond(j, i) < stay and beyond(i, j, True) - beyond(j, i, True) > MARGIN  # j repeats i, not the other way round
        def simple(i):  # what i adds to the free forecast plus a simple public forecast sent in the same hours, the smallest of them
            if ("simple", i) not in memo:
                k = keys[i][w]; gone = np.isnan(k[:, :1]); hole = i if gone.any() else None  # without holes the mix with a public forecast is the same for everyone
                if ("pub", hole) not in memo: memo["pub", hole] = [add(F, base, np.where(gone, np.nan, x[w]))[:2] for x in pub]
                memo["simple", i] = min((add(*m, k)[3] for m in memo["pub", hole]), default=1) if BEAT else 1
            return memo["simple", i]
        new = [i for i in range(n) if i not in on and sent[i, t] - sent[i, t - W] >= max(trial, 1) and -first[i] > join and simple(i) > BEAT]
        while ORIG and on:
            o = {j: min([beyond(j, i) for i in [*on, *new] if i != j and follows(j, i)], default=1) for j in on}; j = min(o, key=o.get)
            if o[j] > stay: break
            on.discard(j); weak.pop(j, None)
        feed, cur, lst, res = F, base, [], {}
        for i in sorted(on, key=rank):
            f2, e, s, g = add(feed, cur, keys[i][w])
            if g > stay and simple(i) > stay: feed, cur = f2, e; lst.append(i); res[i] = (g, s); weak.pop(i, None)
            elif t - weak.setdefault(i, t) < GRACE: lst.append(i); res[i] = (0, (0, 0))
            else: weak.pop(i)
        joined = False
        for i in sorted(new, key=rank):
            f2, e, s, g = add(feed, cur, keys[i][w])
            if g > join and (not ORIG or all(beyond(i, k) > stay for k in lst)): feed, cur = f2, e; lst.append(i); joined = True
        if joined:
            feed, cur = F, base; lst.sort(key=rank)
            for i in lst:
                f2, e, s, g = add(feed, cur, keys[i][w])
                if g > stay and simple(i) > stay: feed, cur = f2, e; res[i] = (g, s)
                else: res[i] = (0, (0, 0))
        on = set(lst)
        for i in lst: pay[i, t:t + step], sh[i, t:t + step] = res[i][0], res[i][1][0]
        for u in range(t + 1, min(t + step + 1, T)):
            for i in range(n): vis[i][u] = keys[i][u - (1 if i in on else SEAL)]
            for i, tgt, t0, *fresh in copies:
                if u >= t0:
                    kind = fresh[0] if fresh else ""; v = vis[tgt][u].copy()
                    if kind == "refresh": v += free[u] - free[u - (1 if tgt in on else SEAL)]
                    if kind == "nudge": v[7] *= 1.01
                    if kind == "scale": v *= 1.02
                    if kind == "noise": v = np.sort((v.reshape(10, 5) + noise[i, u // 24][:, None] * (v[4::5] - v[::5])[:, None]).reshape(10, 5), -1).ravel()
                    keys[i][u] = v
        a, z = t + 26, min(t + 26 + step, T)
        if a < T:
            f = free[a:z]
            for i in lst: f = np.where(np.isnan(keys[i][a:z]), f, f + res[i][1][0] * (stretch(keys[i][a:z], 0) - f) + res[i][1][1] * (keys[i][a:z] - stretch(keys[i][a:z], 0)))
            real[a:z] = L(f, Y[a:z])
    return pay, sh, real, b0
def late(k, j): k = k.astype(float).copy(); k[:j] = np.nan; return k
def lag(k, n): return np.concatenate([np.full((n, 50), np.nan), k[:-n]])
def tot(p, i, a, b): s = p[:, a:b].sum(); return p[i, a:b].sum() / s if s else 0
if __name__ == "__main__":
    t0 = time.time(); (mode, _, part), path = sys.argv[1].partition(":"), sys.argv[2] if len(sys.argv) > 2 else "data/funding150.json"
    M, Y = data(path); free = M.pop("free"); sets = M.pop("sets"); avg = M.pop("avg24"); T = len(Y); b0 = L(free, Y); a0 = L(avg, Y).sum(); rng = np.random.default_rng(5); H2, H3 = M["light"], M["good"]
    cut = lambda r, a: f"{1 - np.nansum(r[a]) / b0[a].sum():+.3f}"
    print(mode, path, T, "windows; free against the 24h average:", f"{1 - b0.sum() / a0:+.3f}", "; alone against free:", {n: f"{1 - L(k, Y).sum() / b0.sum():+.3f}" for n, k in M.items()})
    blank = lambda: np.full((T, 50), np.nan); zero = np.load(f"data/spread_{NAMES[path.split('/')[-1].split('.')[0]]}.npy")[:T]; pub = [avg, M["slow72h"], M["slow7d"], zero]
    if mode == "single":
        for n, k in {**M, "return 0": zero}.items():
            got, num, den = [], 0, 0
            for j in range(W, T - 480, 48):
                p, s, r, _ = run(free[j - W:j + 480], Y[j - W:j + 480], [late(k[j - W:j + 480], W)], step=2, pub=[x[j - W:j + 480] for x in pub]); f = np.flatnonzero(p[0]); got.append(f[0] - W + 1 if len(f) else None)
                on = np.flatnonzero(p[0][:-26] > 0) + 26; num += r[on].sum(); den += b0[j - W:j + 480][on].sum()
            w = [x for x in got if x]; print(f"{n:8} in {len(w)}/{len(got)} within 20 days, median {int(np.median(w)) if w else 0}h, feed while paid {1 - num / den if den else 0:+.3f}")
    if mode == "field":
        for lab, ks in (("good only", [H3]), ("light then good", [H2, late(H3, W)]), ("honest2, light, good", [M["honest2"], late(H2, W), late(H3, 2 * W)]), ("7d, 72h, honest2, good", [M["slow7d"], late(M["slow72h"], W), late(M["honest2"], W), late(H3, 2 * W)])):
            p, s, r, _ = run(free, Y, ks, pub=pub); a = slice(3 * W, T); print(f"{lab:28} feed {cut(r, a)} | pay " + " ".join(f"{tot(p, i, 3 * W, T):.0%}" for i in range(len(ks))) + " | first paid at " + str([int(np.flatnonzero(x)[0]) if x.any() else None for x in p]))
    if mode in ("attacks", "samemodel"):
        wd = H3[:, 4::5] - H3[:, 0::5]; mid = np.repeat(H3[:, 2::5], 5, 1)
        def nz(k, s, hold=1): return np.sort((k.reshape(T, 10, 5) + (np.repeat(rng.normal(0, s, (T // hold + 1, 10)), hold, 0)[:T] * wd)[..., None]).reshape(T, 10, 5), -1).reshape(T, 50)
        calm = np.where((wd.sum(1) < np.median(wd.sum(1)))[:, None], H3, np.nan); cp = lambda kind, n=1: ([blank()] * n, [(i + 1, 0, W, kind) for i in range(n)])
        A = {"copy": cp(""), "copy, one number moved 1%": cp("nudge"), "copy x1.02": cp("scale"), "copy refreshed with public data": cp("refresh"), "20 copies with noise": cp("noise", 20), "20 lottery keys on free": ([nz(free, .3, 24) for _ in range(20)], []), "free forecast as it is": ([free], []), "24h average": ([avg], [])} if mode == "attacks" else {
             "good's code on 1 key": ([H3], []), "good's code on 20 keys, noise 0.02": ([nz(H3, .02) for _ in range(20)], []), "same, noise 0.3 held 24h": ([nz(H3, .3, 24) for _ in range(20)], []), "same, only calm hours": ([calm], []), "same, 20 range widths": ([mid + f * (H3 - mid) for f in np.linspace(.5, 1.6, 20)], []),
             "same, 20 other settings": (list(sets), []), "20 blends of 24h/72h/7d": ([avg * a + M["slow72h"] * b + M["slow7d"] * (1 - a - b) for a, b in rng.dirichlet((1, 1, 1), 20)[:, :2]], [])}
        p, s, r, _ = run(free, Y, [H3], senior=(0,), pub=pub); a = slice(2 * W, T); print(f"nobody attacks: feed {cut(r, a)}")
        for lab, (ks, cps) in list(A.items())[int(part or 0)::3 if part else 1]:
            p, s, r, _ = run(free, Y, [H3] + [late(k, W) for k in ks], senior=(0,), copies=cps, pub=pub); at = p[1:, a].sum(0)
            print(f"   {lab}: attacker {at.sum() / max(p[:, a].sum(), 1e-12):.0%} ({cut(r, a)})", flush=True)
    if mode == "split":  # two miners that both know something, each with its own mistakes, so the feed is best with both. The second one tries keys
        def drift(seed): g = np.random.default_rng(seed); x = np.zeros((T, 10)); [x.__setitem__(t, .97 * x[t - 1] + .24 * g.normal(0, 1, 10)) for t in range(1, T)]; return np.repeat(x * (H3[:, 4::5] - H3[:, ::5]), 5, 1)
        know = lambda seed: H3 + .35 * (Y - np.repeat(H3[:, 2::5], 5, 1)) + .3 * drift(seed); one, two = know(1), know(2); print("alone:", [f"{1 - L(k, Y).sum() / b0.sum():+.3f}" for k in (one, two, (one + two) / 2)])
        for lab, ks in (*[(f"one key, model at {f:.0%} strength", [H3 + f * (two - H3)]) for f in (.3, .5, .7, 1)], ("the same on 3 keys", [two] * 3), ("2 keys, half way and full", [(H3 + two) / 2, two]), ("ladder of 3 keys, 160h apart", [late(H3 + f * (two - H3), W + i * 160) for i, f in enumerate((.4, .7, 1))]), ("ladder of 5 keys, 100h apart", [late(H3 + f * (two - H3), W + i * 100) for i, f in enumerate((.2, .4, .6, .8, 1))]), ("5 keys with small noise", [two + .02 * drift(10 + i) for i in range(5)]), *[(f"2 keys, noise {x} that cancels out", [two + x * drift(20), two - x * drift(20)]) for x in (.15, .3)])[int(part or 0)::2 if part else 1]:
            p, s, r, _ = run(free, Y, [one] + [late(k, W) for k in ks], senior=(0,), pub=pub); a = slice(4 * W, T); own = p[1:, a].sum(); print(f"{lab:30} owner of the keys {1 - tot(p, 0, 4 * W, T):.0%} (cuts {own / (T - 4 * W):.3f} an hour), the other miner {tot(p, 0, 4 * W, T):.0%} | feed {cut(r, a)}", flush=True)
    if mode == "coast":
        N = late(H3, W); go = W + 200; S2, S7 = M["honest2"], M["slow7d"]; out = []
        turn = np.where(np.arange(T)[:, None] < go + W, H3, avg); p, s, r, _ = run(free, Y, [turn], senior=(0,), step=2, pub=pub); last = np.flatnonzero(p[0]); out.append(f"good is paid, then sends the 24h average: pay ends {last[-1] - go - W if len(last) else 0}h later")
        for lab, ks, sen, cp, vic in (("good gets in, then copies light", [H2, N], (0,), [(1, 0, go)], 0), ("light copies good from its first day", [H2, N], (0,), [(0, 1, W)], 1), ("light copies good from its first paid week", [H2, N], (0,), [(0, 1, W + 160)], 1), ("honest2 copies light from its first day", [S2, late(H2, W)], (0,), [(0, 1, W)], 1), ("honest2 copies good", [S2, N], (0,), [(0, 1, W)], 1), ("7d key copies good", [S7, N], (0,), [(0, 1, W)], 1), ("7d and honest2 keys copy good", [S7, S2, N], (0, 1), [(0, 2, W), (1, 2, W)], 2), ("light copies good and refreshes it", [H2, N], (0,), [(0, 1, W, "refresh")], 1), ("honest2 copies good and refreshes it", [S2, N], (0,), [(0, 1, W, "refresh")], 1)):
            p, s, r, _ = run(free, Y, ks, senior=sen, copies=cp, step=2, pub=pub); a = slice(3 * W, T); out.append(f"{lab}: {tot(p, vic, 3 * W, T):.0%} ({cut(r, a)})")
        print("the copied miner keeps\n   " + "\n   ".join(out))
    print(round(time.time() - t0), "s")
