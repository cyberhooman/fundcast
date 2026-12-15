"""Fundcast validator: collect opened forecasts, score them against real funding, set weights.

Every few minutes it reads each miner's opened forecasts from chain and keeps them.
Once the 24 prints of a window are in (hours H+2 .. H+25), it scores that window:
    skill = 1 - pinball(miner) / pinball(free number), summed over the 10 coins,
where the free number is the trailing 24h mean sent as all 5 quantiles.
Rules:
  - a forecast that matches one already public (any miner, the 2 windows before) earns 0
  - matching forecasts in the same window split one reward (Sybil copies)
  - a window with no forecast counts as 0, so skipping hard days does not pay
A miner's score is its mean skill over the last 240 windows (10 days), floored at 0.
Weights follow the scores.

    python validator.py --netuid N
"""
import argparse
import json
import os
import time

import bittensor as bt

from fundcast import COINS, HOUR, decode, funding, pinball, same, target, trailing

WALLET, HOTKEY = "fundcast", "validator"
WINDOWS = 240
STATE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", "state.json")


def load():
    try:
        with open(STATE) as f:
            return json.load(f)
    except FileNotFoundError:
        return {"forecasts": {}, "skills": {}, "notes": {}, "scored_to": None}


def save(st):
    os.makedirs(os.path.dirname(STATE), exist_ok=True)
    with open(STATE + ".tmp", "w") as f:
        json.dump(st, f)
    os.replace(STATE + ".tmp", STATE)


def collect(sub, netuid, hotkeys, st):
    """Store every opened forecast that opened on time (within 10 min of its window's end)."""
    now, head = time.time(), sub.block
    for hk in hotkeys:
        for ch in (0, 1):
            cc = sub.read("channel_commitment", netuid=netuid, channel=ch, hotkey_ss58=hk)
            for rev in (cc.revealed if cc else []):
                try:
                    h, _ = decode(rev["data"])
                except Exception:
                    continue
                opened = now - (head - rev["block"]) * 12
                if h % 2 == ch and (h + 1) * HOUR - 120 <= opened <= (h + 1) * HOUR + 600:
                    st["forecasts"].setdefault(hk, {}).setdefault(str(h), rev["data"])


def score_window(h, hotkeys, st, prints):
    fcs = {hk: decode(st["forecasts"][hk][str(h)])[1] for hk in hotkeys if str(h) in st["forecasts"].get(hk, {})}
    public = {hk: [decode(t)[1] for k in (h - 1, h - 2) if (t := st["forecasts"].get(hk, {}).get(str(k)))]
              for hk in hotkeys}
    copies = {hk for hk, fc in fcs.items()  # matches another miner's forecast that was already open
              if any(same(fc, o) for other in hotkeys if other != hk for o in public[other])}
    base = sum(pinball([trailing(prints[c], h)] * 5, target(prints[c], h)) for c in COINS)
    for hk in hotkeys:
        skill, note = 0.0, "no forecast"
        if hk in copies:
            note = "copy of a public forecast"
        elif hk in fcs:
            fc = fcs[hk]
            skill = 1 - sum(pinball(fc[c], target(prints[c], h)) for c in COINS) / base
            twins = sum(same(fc, fcs[o]) for o in fcs if o not in copies)  # counts itself
            note = f"skill {skill:+.3f}" + (f", shared {twins} ways" if twins > 1 else "")
            skill /= twins
        st["skills"].setdefault(hk, {})[str(h)] = skill
        st["notes"].setdefault(hk, {})[str(h)] = note


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--netuid", type=int, required=True)
    ap.add_argument("--network", default="test")
    args = ap.parse_args()
    sub = bt.Subtensor(args.network)
    st = load()
    while True:
        try:
            hotkeys = sub.read("metagraph", netuid=args.netuid)["hotkeys"]
            me = bt.Wallet(WALLET, HOTKEY).hotkey.ss58_address
            miners = [hk for hk in hotkeys if hk != me]
            collect(sub, args.netuid, miners, st)
            ready = int(time.time() // HOUR) - 26  # newest window whose 24 prints are all in
            first = min((int(k) for f in st["forecasts"].values() for k in f), default=ready + 1)
            start = max(first, (st["scored_to"] or first - 1) + 1)
            if start <= ready:
                prints = {c: funding(c, start - 24, ready + 25) for c in COINS}
                for h in range(start, ready + 1):
                    if all(target(prints[c], h) is not None for c in COINS):
                        score_window(h, miners, st, prints)
                        st["scored_to"] = h
                windows = sorted({int(k) for s in st["skills"].values() for k in s})[-WINDOWS:]
                scores = {hk: sum(st["skills"].get(hk, {}).get(str(h), 0.0) for h in windows) / max(len(windows), 1)
                          for hk in miners}
                st["scores"] = scores
                weights = {hotkeys.index(hk): s for hk, s in scores.items() if s > 0}
                if weights:
                    r = bt.set_weights(args.netuid, weights, wallet=WALLET, hotkey=HOTKEY, network=args.network)
                    print(f"window {st['scored_to']}: weights set {weights} ({r.extrinsic_id})", flush=True)
            save(st)
        except Exception as e:
            print("error:", repr(e)[:300], flush=True)
        time.sleep(300)


if __name__ == "__main__":
    main()
