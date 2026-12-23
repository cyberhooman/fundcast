"""Fundcast demo miners on one box: 3 honest models, a copier, a Sybil pair and a sprayer.

Every hour, once Hyperliquid has posted the print for hour H, each miner seals its
forecast for window H with drand timelock and commits it on chain (channel H % 2,
so a new forecast never overwrites one that has not opened yet). The chain opens
it at H+1. Nobody can read it before then, the validator included.
honest3 joined on 23 Dec like any newcomer: its forecasts stay sealed 26 hours until it is paid.

    python miners.py --netuid N
"""
import argparse
import random
import time

import bittensor as bt
from bittensor import timelock

import regress
from fundcast import COINS, HOUR, QS, decode, encode, free_forecast, lanes, sign, target, trailing, update

WALLET = "fundcast"


def blend(prints, h):
    """honest2's point guess: part 24h mean, part 7-day mean (funding drifts back)."""
    a, b = trailing(prints, h), trailing(prints, h, 168)
    return None if a is None or b is None else 0.6 * a + 0.4 * b


def slow(prints, h):
    return trailing(prints, h, 72)


def ranged(prints, h, predict, days=30):
    """A point guess plus this coin's own past errors of that guess, at the 5 quantiles."""
    errs = sorted(y - p for k in range(h - days * 24, h - 25)
                  if (p := predict(prints, k)) is not None and (y := target(prints, k)) is not None)
    p = predict(prints, h)
    return [p + errs[int(q * (len(errs) - 1))] for q in QS]


def spray(prints, h):
    """A random guess with a random width: what a sprayer sends on each hotkey."""
    m = trailing(prints, h)
    c, w = m * random.uniform(-1, 3), random.choice([0.1, 0.3, 3, 10])
    return [c + w * (x - m) for x in ranged(prints, h, trailing)]


def last_opened(sub, netuid, hotkey, h):
    """The forecast this hotkey made for window h, if the chain has opened it."""
    cc = sub.read("channel_commitment", netuid=netuid, channel=h % 2, hotkey_ss58=hotkey)
    for rev in reversed(cc.revealed if cc else []):
        try:
            k, fc = decode(rev["data"].partition("|")[0])
        except Exception:
            continue
        if k == h:
            return fc
    return None


def forecasts(prints, h):
    fc = {
        "honest1": free_forecast(prints, h),  # the free forecast, so anyone can read it on chain. It earns nothing
        "honest2": {c: ranged(prints[c], h, blend) for c in COINS},
        "sybil1": {c: ranged(prints[c], h, slow) for c in COINS},
        "sprayer": {c: spray(prints[c], h) for c in COINS},
    }
    fc["sybil2"] = fc["sybil1"]  # same owner, same model, second UID
    return fc


def commit(sub, netuid, name, h, fc, lane=0):
    _, channel, opens = lanes(h)[lane]
    text = sign(encode(h, fc), bt.Wallet(WALLET, name).hotkey.ss58_address)
    intent = bt.SetChannelCommitment(netuid=netuid, channel=channel, data=text,
                                     reveal_round=timelock.round_at(opens))
    try:
        r = sub.execute(intent, bt.Wallet(WALLET, name))
        print(f"hour {h} {name}: {'ok' if r.success else r.message} fee {r.fee}", flush=True)
    except Exception as e:
        print(f"hour {h} {name}: {e}", flush=True)


def paid(sub, netuid, name):
    """On the paid list? Then the chain shows a share of the pay for this hotkey."""
    m = sub.read("metagraph", netuid=netuid)
    hk = bt.Wallet(WALLET, name).hotkey.ss58_address
    return hk in m["hotkeys"] and float(m["incentives"][m["hotkeys"].index(hk)]) > 0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--netuid", type=int, required=True)
    ap.add_argument("--network", default="test")
    args = ap.parse_args()
    sub = bt.Subtensor(args.network)
    done, prints = None, {}
    while True:
        h = int(time.time() // HOUR)
        if h != done and time.time() - h * HOUR > 60:
            update(prints, 102, h, pause=5)  # honest3 learns from 60 days and their 30 days before
            missing = [c for c in COINS if h not in prints[c]]
            if missing:
                print(f"hour {h}: no print yet for {missing}", flush=True)
            else:
                for name, fc in forecasts(prints, h).items():
                    commit(sub, args.netuid, name, h, fc)
                try:
                    commit(sub, args.netuid, "honest3", h, regress.forecast(prints, h), lane=0 if paid(sub, args.netuid, "honest3") else 1)
                except Exception as e:  # the newest miner must never stop the others
                    print(f"hour {h} honest3: {e!r}", flush=True)
                # The copier can only see honest1's forecast from the hour before (the current one
                # is sealed). The chain opens it a block or two after the hour, so keep looking.
                honest1 = bt.Wallet(WALLET, "honest1").hotkey.ss58_address
                for _ in range(20):
                    if copied := last_opened(sub, args.netuid, honest1, h - 1):
                        commit(sub, args.netuid, "copier", h, copied)
                        break
                    time.sleep(30)
                else:
                    print(f"hour {h} copier: nothing opened to copy", flush=True)
                done = h
        time.sleep(30)


if __name__ == "__main__":
    main()
