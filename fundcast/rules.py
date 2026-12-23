"""How Fundcast pays. No chain code, so anyone can rerun it from public data.

The feed starts as the free forecast: half the last 24 hours, half the usual spread of the last 30 days
(free_forecast in fundcast.py). Every hour the last 240 windows are scored again, and miners are paid for the error they cut.

1. No followers. Miners are compared two by two. One that adds less than 0.3% to the other's newest
   forecast it could already read is a follower and loses its place, unless the other one follows
   it just as much. Both sides are compared at the same age. A copy adds nothing to what it copied.
2. Best first. The rest are mixed into the feed one by one, starting with the one that adds most to the free
   forecast by itself. The validator finds the share and the range width that would have cut the error most,
   so nobody gains from sending the same forecast shifted, wider or narrower. Pay = the error it cut.
   Under 0.3% that is nothing, and after 72 hours of that the place is lost.
3. Joining. A newcomer needs 120 forecasts in the last 240 hours and must cut another 4%. It must also add 2% to each
   simple public forecast: the 24h, 72h and 7 day averages and the usual spread of 30 days. A paid miner that adds
   less than 0.3% to one of those earns nothing.
4. If nobody is on the list, the pay is burned.
"""
import numpy as np

from fundcast import COINS, QS

WINDOWS, TRIAL, JOIN, STAY, GRACE, MARGIN, BEAT = 240, 120, 0.04, 0.003, 72, 0.02, 0.02
Q = np.tile(QS, len(COINS))


def cost(miss, q=Q):
    """Pinball loss of what is left over (truth minus forecast), summed over quantiles, coins and hours."""
    return float((q * miss).sum() - np.minimum(miss, 0).sum())


def loss(fc, truth):
    return cost(truth - fc)


def parts(feed, fc):
    """The way from the feed to the miner's middle, and the miner's range around that middle.
    Both are 0 in hours the miner did not send, so the feed stays as it is there."""
    middle = np.repeat(fc[..., 2::5], 5, axis=-1)
    return np.nan_to_num(middle - feed), np.nan_to_num(fc - middle)


def mix_in(feed, fc, truth):
    """Mix a forecast in with the share and the range width that cut the error most.
    Returns the new feed, (share, width) and the error left."""
    step, around = parts(feed, fc)
    s, a, miss = step.ravel(), around.ravel(), (truth - feed).ravel()
    q = np.tile(Q, len(feed))
    err = lambda share, width: cost(miss - share * s - width * a, q)
    best, share = min((err(x, x), x) for x in (0.25, 0.5, 0.75, 1.0))
    width, x, y = share, share, share
    floor = 0.02 * np.abs(miss).mean() + 1e-9
    for _ in range(8):  # weighted least squares, moves to the exact best pair
        left = miss - x * s - y * a
        w = np.where(left > 0, q, 1 - q) / np.maximum(np.abs(left), floor)
        ws, wa = w * s, w * a
        ss, sa, aa, sm, am = ws @ s, ws @ a, wa @ a, ws @ miss, wa @ miss
        det = ss * aa - sa * sa
        if det <= 1e-9 * ss * aa:
            break
        x = min(max((sm * aa - am * sa) / det, 0), 1)
        y = min(max((am - x * sa) / aa, 0), 3)
        x = min(max((sm - y * sa) / ss, 0), 1)
    if (e := err(x, y)) < best:
        best, share, width = e, float(x), float(y)
    return feed + share * step + width * around, (share, width), best


def settle(h, truth, free, simple, sent, seen, aged, before):
    """The pay list after window h.

    truth, free: arrays [240, 50] for the windows up to h.
    simple:      the simple public forecasts for the same windows, a list of such arrays.
    sent[m]:     what miner m forecast, NaN where it sent nothing.
    seen[m]:     the newest forecast of m that others could already read when they sealed theirs.
    aged[m]:     the forecast m made 27 hours earlier, to compare two miners at the same age.
    before:      the list one window earlier, {m: {"since", "pay", "share", "width", "alone", "weak"}}.
    Returns (list, info). info[m] = {"score": own error cut, "adds": what it adds to the feed,
    "over_simple": what it adds to the nearest simple forecast, None when that was not needed}."""
    base = loss(free, truth)
    score = {m: 1 - loss(np.where(np.isnan(fc), free, fc), truth) / base for m, fc in sent.items()}
    alone = {m: (base - mix_in(free, fc, truth)[2]) / base for m, fc in sent.items()}
    order = lambda ms: sorted(ms, key=lambda m: -alone[m])
    memo, plain = {}, {}

    def over_simple(m):
        """What m adds to the free forecast plus a simple public one sent in the same hours. The smallest of them counts."""
        if m not in plain:
            gone = np.isnan(sent[m][:, :1])
            mixed = [mix_in(free, np.where(gone, np.nan, s), truth) for s in simple]
            plain[m] = min((err - mix_in(feed, sent[m], truth)[2]) / base for feed, _, err in mixed)
        return plain[m]

    def beyond(m, other, old):
        """What m adds to the free forecast plus an older forecast of the other miner."""
        if (m, other, old is seen) not in memo:
            feed, _, err = mix_in(free, old[other], truth)
            if err >= base:
                feed, err = free, base
            memo[m, other, old is seen] = (err - mix_in(feed, sent[m], truth)[2]) / base
        return memo[m, other, old is seen]

    def follows(m, other):
        """m repeats the other miner, and not the other way round."""
        return beyond(m, other, seen) < STAY and beyond(other, m, aged) - beyond(m, other, aged) > MARGIN

    listed = {m: dict(v) for m, v in before.items() if m in sent}
    new = [m for m, fc in sent.items() if m not in listed and alone[m] > JOIN and (~np.isnan(fc[:, 0])).sum() >= TRIAL
           and over_simple(m) > BEAT]
    while True:  # the clearest follower goes first, then look again without it
        found = {m: min(beyond(m, o, seen) for o in [*listed, *new] if o != m and follows(m, o))
                 for m in listed if any(follows(m, o) for o in [*listed, *new] if o != m)}
        if not found:
            break
        del listed[min(found, key=found.get)]

    def build(ms):
        feed, err, out = free, base, {}
        for m in order(ms):
            f, how, e = mix_in(feed, sent[m], truth)
            gain = (err - e) / base
            helps = gain > STAY and over_simple(m) > STAY
            out[m] = (gain, *how) if helps else (0.0, 0.0, 0.0)
            if helps:
                feed, err = f, e
        return feed, err, out

    feed, err, cut = build(listed)
    for m, (gain, share, width) in cut.items():
        weak = None if gain else listed[m]["weak"] or h
        listed[m].update(pay=gain, share=share, width=width, weak=weak)
        if weak and h - weak >= GRACE:
            del listed[m]
    adds = {m: listed[m]["pay"] if m in listed else (err - mix_in(feed, sent[m], truth)[2]) / base for m in sent}
    joined = []
    for m in order(new):
        f, _, e = mix_in(feed, sent[m], truth)
        if (err - e) / base > JOIN and all(beyond(m, o, seen) > STAY for o in [*listed, *joined]):
            feed, err = f, e
            joined.append(m)
    if joined:
        listed.update({m: {"since": h, "weak": None} for m in joined})
        for m, (gain, share, width) in build(listed)[2].items():
            listed[m].update(pay=gain, share=share, width=width)
    for m in listed:
        listed[m]["alone"] = alone[m]  # the mixing order, for make_feed
    return listed, {m: {"score": score[m], "adds": adds[m], "over_simple": plain.get(m)} for m in sent}


def weights(listed):
    total = sum(v["pay"] for v in listed.values())
    return {m: v["pay"] / total for m, v in listed.items() if v["pay"] > 0} if total else {}


def make_feed(free, forecasts, listed):
    """The subnet's forecast for one window: the free one, with every paid miner mixed in by its share."""
    feed = np.array(free, float)
    for m in sorted(listed, key=lambda m: -listed[m].get("alone", 0)):
        if m in forecasts:
            step, around = parts(feed, np.array(forecasts[m], float))
            feed = feed + listed[m]["share"] * step + listed[m]["width"] * around
    return feed
