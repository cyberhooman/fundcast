"""Cheats against the pay rules, on 60 days of real funding saved in testdata.json. Run: python test_rules.py

honest3 is paid from the first day. After 10 days the others start, and the next 20 days are played.
What a cheat can copy is what the chain shows at that hour: 1 hour old for a paid miner, 27 hours old for the rest."""
import json
import os
from concurrent.futures import ProcessPoolExecutor

os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")  # small arrays: one thread is 3 times faster than many

import numpy as np

import rules
from book import Book, flat
from fundcast import COINS, QS, decode, encode, lanes, rolling, sign, signed_by, with_range

HERE = os.path.dirname(os.path.abspath(__file__))
with open(os.path.join(HERE, "testdata.json")) as f:
    saved = json.load(f)
F = {c: {int(k): v for k, v in d.items()} for c, d in saved["funding"].items()}
LAST = max(F["BTC"]) - 25
STEP = 4                           # the pay list is settled every 4 hours here, to keep this short
N, W = 720, rules.WINDOWS          # 30 days, the first 10 only fill the average
H = range(LAST - N + 1, LAST + 1)
book = Book(F, {})
free, truth = np.array([book.free(h) for h in H]), np.array([book.truth(h) for h in H])
simple = np.array([book.simple(h) for h in H]).swapaxes(0, 1)
M = {n: {c: rolling(F[c], H[0] - 750, LAST + 25, n) for c in COINS} for n in (24, 168)}
ranged = lambda guess: np.array([flat({c: with_range(guess[c], M[24][c], h) for c in COINS}) for h in H])
honest3 = np.array([flat(decode(saved["honest3"][str(h)])[1]) for h in H])
honest2 = ranged({c: {k: 0.6 * M[24][c][k] + 0.4 * M[168][c][k] for k in M[168][c]} for c in COINS})
zero = ranged({c: dict.fromkeys(M[24][c], 0.0) for c in COINS})
middle = lambda f: f[:, np.arange(50) // 5 * 5 + 2]
better = honest3 + 0.3 * (truth - middle(honest3))  # honest3 moved 30% of the way to the truth
rng, none = np.random.default_rng(7), np.full((N, 50), np.nan)
width = np.repeat(honest3[:, 4::5] - honest3[:, ::5], 5, axis=1)
noise = lambda size: np.repeat(np.repeat(rng.normal(0, size, (N // 24, 10)), 24, 0), 5, 1) * width


def one_moved(row):
    row = row.copy()
    row[7] *= 1.01
    return row


def play(first, others, copy=None, watch=None):
    """first = the paid miner's forecasts, others = {name: forecasts} that start on day 10.
    copy(t, visible) = {miner: the row it sends at hour t}. Returns the pay of `watch` over the last 10 days."""
    sent = {"first": first.copy(), **{m: np.concatenate([none[:W], f[W:]]) for m, f in others.items()}}
    listed = {"first": {"since": 0, "pay": 0.05, "share": 1.0, "width": 1.0, "weak": None, "alone": 0.05}}
    seen = {m: np.concatenate([none[:1 if m in listed else 27], f[:-1 if m in listed else -27]]) for m, f in sent.items()}
    share = []
    for t in range(W, N):
        for m, f in sent.items():
            seen[m][t] = f[t - (1 if m in listed else 27)]
        for m, row in (copy(t, {m: seen[m][t] for m in sent}) if copy else {}).items():
            sent[m][t] = row
        if t % STEP:
            continue
        s = slice(t - W + 1, t + 1)
        aged = {m: np.concatenate([none[:max(27 - s.start, 0)], f[max(s.start - 27, 0):s.stop - 27]]) for m, f in sent.items()}
        listed, _ = rules.settle(t, truth[s], free[s], simple[:, s], {m: f[s] for m, f in sent.items()}, {m: f[s] for m, f in seen.items()}, aged, listed)
        share.append(sum(v for m, v in rules.weights(listed).items() if m in (watch or others)))
    return float(np.mean(share[-240 // STEP:]))


twenty = {f"k{i}": none for i in range(20)}
calm = np.where((width.sum(1) < np.median(width.sum(1)))[:, None], honest3, np.nan)
widths = {f"k{i}": middle(honest3) + w * (honest3 - middle(honest3)) for i, w in enumerate(np.linspace(0.5, 1.6, 20))}
copy_new = lambda t, v: {"first": v["new"]} if not np.isnan(v["new"][0]) else {}
CHEATS = {
    "copies the paid miner": lambda: play(honest3, {"a": none}, lambda t, v: {"a": v["first"]}),
    "copies it with one number moved 1%": lambda: play(honest3, {"a": none}, lambda t, v: {"a": one_moved(v["first"])}),
    "copies it 2% higher": lambda: play(honest3, {"a": none}, lambda t, v: {"a": v["first"] * 1.02}),
    "copies it and adds the newest public funding": lambda: play(honest3, {"a": none}, lambda t, v: {"a": v["first"] + free[t] - free[t - 1]}),
    "copies it on 20 keys with noise": lambda: play(honest3, twenty, lambda t, v: {k: v["first"] + rng.normal(0, 0.05) * width[t] for k in twenty}),
    "runs honest3's open code on a second key": lambda: play(honest3, {"a": honest3}),
    "runs it on 20 keys, each with its own range width": lambda: play(honest3, widths),
    "runs it in calm hours only": lambda: play(honest3, {"a": calm}),
    "sends the free forecast as it is": lambda: play(honest3, {"a": free}),
    "always answers 0": lambda: play(honest3, {"a": zero}),
    "random guesses on 20 keys": lambda: play(honest3, {k: free + noise(0.3) for k in twenty}),
    "is paid, stops working and copies a better newcomer": lambda: play(honest3, {"new": better}, copy_new, ["first"]),
}
HONEST = {
    "honest3 joins while honest2 is paid": lambda: play(honest2, {"new": honest3}),
    "the same, and honest2 copies it from day one": lambda: play(honest2, {"new": honest3}, copy_new),
    "a newcomer 30% closer to the truth than honest3": lambda: play(honest3, {"new": better}),
}


def run(name):
    return name, {**CHEATS, **HONEST}[name]()


if __name__ == "__main__":
    with ProcessPoolExecutor(min(4, os.cpu_count() or 1)) as pool:
        got = dict(pool.map(run, [*CHEATS, *HONEST]))
    for title, group in (("Share of pay for someone who", CHEATS), ("Share of pay for a good newcomer", HONEST)):
        print(title)
        for name in group:
            print(f"  {name:54} {got[name]:>5.0%}")
    assert max(got[n] for n in CHEATS) == 0, "a cheat got paid"
    assert min(got[n] for n in HONEST) > 0.9, "a good newcomer was not paid"
    a, b = "5" + "A" * 47, "5" + "B" * 47
    text = sign(encode(H[0], book.feed(H[0], {})), a)
    assert signed_by(text, a) and not signed_by(text, b), "a resent seal must not count"
    (_, c1, t1), (_, c26, t26) = lanes(H[0])
    assert t26 - t1 == 26 * 3600 and c1 in (0, 1) and 2 <= c26 < 30 and len(QS) == 5
    print("all rules hold")
