"""Mine on Fundcast. Change predict(), test it, send it.

1. Test your idea against the miners that are paid right now. No wallet, works on any computer, about half a minute:
       pip install numpy
       python mine.py test
2. When the test says you would be paid, join testnet subnet 667 and leave this running (Linux):
       pip install bittensor
       python mine.py send --wallet YOUR_WALLET --hotkey YOUR_HOTKEY

Your forecasts stay sealed for 26 hours until you are paid, so nobody can copy you on your way in.
After that they open after 1 hour, because readers need them fresh.
"""
import argparse
import json
import math
import os
import sys
import time

import rules
from book import Book
from fundcast import COINS, HOUR, encode, lanes, rolling, sign, trailing, update, with_range

RIVALS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "rivals.json")


def predict(prints, h):
    """Your guess for one coin: the mean hourly funding over hours h+2 .. h+25.

    prints = {unix hour: funding rate} for this coin, up to and including hour h, about 45 days.
    This example mixes the last day with the last week. That is what honest2 on the subnet sends.
    It is not good enough to be paid. Beat it."""
    return 0.6 * trailing(prints, h, 24) + 0.4 * trailing(prints, h, 168)


def guesses(prints, lo, hi):
    """predict() for every coin and hour from lo to hi. It never sees a payment from after the hour."""
    out = {}
    for c in COINS:
        out[c], known = {}, {k: v for k, v in prints[c].items() if k < lo}
        for h in range(lo, hi + 1):
            if h in prints[c]:
                known[h] = prints[c][h]
            try:
                g = predict(known, h)
            except Exception as e:
                raise SystemExit(f"predict() failed for {c}, hour {h}: {e!r}")
            if not isinstance(g, (int, float)) and not hasattr(g, "__float__") or not math.isfinite(float(g)):
                raise SystemExit(f"predict() gave {g!r} for {c}, hour {h}. It must give a number, for example 0.0000125.")
            out[c][h] = float(g)
    return out


def payload(point, prints, h):
    """The guesses for window h with a range from their own errors over the 30 days before, ready to send."""
    return encode(h, {c: with_range(point[c], rolling(prints[c], h - 720, h), h) for c in COINS})


def test():
    with open(RIVALS) as f:
        saved = json.load(f)
    last, days = saved["to"], (time.time() / HOUR - saved["to"]) / 24
    rivals = {m: {int(k): v for k, v in f.items()} for m, f in saved["miners"].items()}
    lo = last - rules.WINDOWS + 1
    print("Reading 50 days of public funding from Hyperliquid ...")
    prints = update({}, 50, last + 25)
    point = guesses(prints, lo - 30 - 720, last)
    mine = {h: payload(point, prints, h) for h in range(lo - 30, last + 1)}
    book = Book(prints, {**rivals, "you": mine}, {"you": {h: 26 for h in mine}})
    paid = {m: {"since": 0, "pay": 0.05, "share": 1.0, "width": 1.0, "weak": None, "alone": 0.05} for m in rivals}
    listed, info = book.settle(last, [*rivals, "you"], paid)
    share = rules.weights(listed)
    print(f"\n{rules.WINDOWS} hours up to {time.strftime('%d %b %H:00 UTC', time.gmtime(last * HOUR))}, 10 coins"
          + (f" (the rival file is {days:.0f} days old, git pull gets a new one)" if days > 4 else ""))
    print(f"  {'':10}{'error cut alone':>17}{'adds to the feed':>19}{'share of pay':>15}")
    for m in sorted(info, key=lambda m: -share.get(m, 0)):
        print(f"  {m:10}{info[m]['score']:>16.1%} {info[m]['adds']:>18.1%} {share.get(m, 0):>14.0%}")
    if share.get("you"):
        print("\nYou would be paid. Now send it for real, see the top of this file.")
    else:
        print(f"\nNot paid yet. A newcomer must add {rules.JOIN:.0%} to the feed, you add {info['you']['adds']:.1%}.")
        if info["you"]["over_simple"] is not None:
            print(f"It must also add {rules.BEAT:.0%} to every simple public forecast (24h, 72h and 7 day averages, usual 30 day range). You add {info['you']['over_simple']:.1%} to the nearest one.")


def send(wallet, hotkey, netuid, network):
    import bittensor as bt
    from bittensor import timelock
    sub, w, prints, done = bt.Subtensor(network), bt.Wallet(wallet, hotkey), {}, None
    me = w.hotkey.ss58_address
    while True:
        h = int(time.time() // HOUR)
        try:
            if h != done and time.time() - h * HOUR > 60:
                update(prints, 50, h)
                if all(h in prints[c] for c in COINS):
                    m = sub.read("metagraph", netuid=netuid)
                    if me not in m["hotkeys"]:
                        sys.exit(f"{me} is not registered on subnet {netuid} yet. The README shows the one command for it.")
                    paid = float(m["incentives"][m["hotkeys"].index(me)]) > 0
                    hours, channel, opens = lanes(h)[0 if paid else 1]
                    text = sign(payload(guesses(prints, h - 720, h), prints, h), me)
                    r = sub.execute(bt.SetChannelCommitment(netuid=netuid, channel=channel, data=text,
                                                            reveal_round=timelock.round_at(opens)), w)
                    print(f"hour {h}: " + (f"sent, opens {hours}h after the hour ends" if r.success else str(r.message)), flush=True)
                    if r.success:
                        done = h
        except Exception as e:
            print("will try again:", repr(e)[:200], flush=True)
        time.sleep(30)


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("what", choices=["test", "send"])
    ap.add_argument("--wallet", default="default")
    ap.add_argument("--hotkey", default="default")
    ap.add_argument("--netuid", type=int, default=667)
    ap.add_argument("--network", default="test")
    a = ap.parse_args()
    test() if a.what == "test" else send(a.wallet, a.hotkey, a.netuid, a.network)
