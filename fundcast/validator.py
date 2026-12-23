"""Fundcast validator: record sealed forecasts, open them, score them with rules.py, set weights.

Every few minutes, during hour H, it stores the sealed bytes each miner has on chain for window H.
Later it opens those stored bytes itself with the public drand key. A forecast sent, changed or
replaced after the hour ended was never stored, so it does not count.
Once the 24 prints of a window are in (H+2 .. H+25) and every seal for it is open (H+27) it is scored. See rules.py.
Every hour it also puts the finished feed on chain, under its own key, for anyone to read.

    python validator.py --netuid N
"""
import argparse
import hashlib
import json
import os
import time
import urllib.request

os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")  # small arrays: one thread is 3 times faster than many

import bittensor as bt
from bittensor import timelock

import rules
from book import make_book, too_late
from fundcast import HOUR, decode, encode, lanes, save, sign, signed_by, update

WALLET, HOTKEY = "fundcast", "validator"
QUICKNET = "52db9ba70e0cc0f6eaf7803dd07447a1f5477735fd3f661792ba94600c84e971"
DRAND = ("https://drand.cloudflare.com", "https://api3.drand.sh", "https://api2.drand.sh", "https://api.drand.sh")
_keys = {}
DATA = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data")
LEDGER, OLD, PRINTS = (os.path.join(DATA, f) for f in ("ledger.json", "state.json", "funding.json"))


def load(now_hour):
    try:
        with open(LEDGER) as f:
            st = json.load(f)
    except FileNotFoundError:
        # First run: keep every forecast the first validator collected since 3 Dec. Those have no stored
        # seal. Every miner before `sealed_from` was run by the subnet owner.
        with open(OLD) as f:
            st = {"forecasts": json.load(f)["forecasts"], "sealed_from": now_hour + 1, "seals": {}, "missed": {}}
    if st.get("rules") != 5:  # other pay rules: keep what was sent, settle every window again
        st = {k: st[k] for k in ("forecasts", "sealed_from", "seals", "missed")}
        st.update(rules=5, lists={}, info={}, scored_to=None, sent=None, feed_sent=None, feeds={})
    return st


def load_prints():
    try:
        with open(PRINTS) as f:
            return {c: {int(k): v for k, v in d.items()} for c, d in json.load(f).items()}
    except FileNotFoundError:
        return {}


def record_seals(sub, netuid, miners, st):
    """Store the sealed bytes on chain for the current window, one RPC per miner and lane."""
    h = int(time.time() // HOUR)
    for hk in miners:
        for hours, ch, opens in lanes(h):
            try:
                cc = sub.read("channel_commitment", netuid=netuid, channel=ch, hotkey_ss58=hk)
                box = next((f["TimelockEncrypted"] for f in (cc.fields if cc else []) if "TimelockEncrypted" in f), None)
                if not box or int(box["reveal_round"]) != timelock.round_at(opens):
                    continue
            except Exception as e:  # the SDK cannot read everything a miner can write, the others must go on
                print(f"hour {h} {hk} channel {ch}: {e!r}"[:200], flush=True)
                continue
            if time.time() < (h + 1) * HOUR:  # still inside the hour after the read came back
                st["seals"].setdefault(hk, {})[str(h)] = {"block": cc.block, "hours": hours, "sealed": box["encrypted"]}


def drand_key(rnd):
    """The key drand publishes for one round. It opens every seal locked to that moment, so it is fetched once."""
    if rnd not in _keys:
        for host in DRAND:
            try:
                with urllib.request.urlopen(urllib.request.Request(f"{host}/{QUICKNET}/public/{rnd}", headers={"User-Agent": "fundcast"}), timeout=5) as r:
                    _keys[rnd] = json.load(r)["signature"]
                    break
            except Exception as e:  # ask the next mirror
                print(f"{host}: {e!r}"[:160], flush=True)
    return _keys.get(rnd)


def open_seals(st):
    """Open every stored seal whose time has come. Keeps the hash and block as proof."""
    for hk, h, s in [(hk, h, s) for hk, seals in st["seals"].items() for h, s in seals.items() if "sealed" in s]:
        opens = (int(h) + (1 if s["hours"] == 1 else 27)) * HOUR
        if time.time() < opens + 6:
            continue
        key = drand_key(timelock.round_at(opens))
        if key is None:  # drand cannot be reached. The key will still be there later, so nobody loses a forecast
            continue
        raw = s["sealed"]
        try:
            text = timelock._core.decrypt_with_signature(timelock.Timelocked.parse(raw).ciphertext, key)
        except (KeyboardInterrupt, SystemExit):
            raise
        except BaseException as e:  # with the right key it opens now or never
            text, why = None, f"cannot be opened: {e}"
        if text is not None:
            try:
                text = text.decode()
                if int(h) >= st["sealed_from"] and not signed_by(text, hk):
                    raise ValueError("sealed by someone else")
                text = text.partition("|")[0]
                window, _ = decode(text)
                if window != int(h):
                    raise ValueError(f"says window {window}")
                st["forecasts"].setdefault(hk, {})[h] = text
            except Exception as e:  # anyone can put anything in a seal, it must never stop the others
                text, why = None, repr(e)
        if text is None:
            st["missed"].setdefault(hk, {})[h] = why[:80]
        s["sha256"] = hashlib.sha256(raw.encode()).hexdigest()
        del s["sealed"]


def score(st, book, miners):
    """Settle every window that is ready, in order, and move the pay list along."""
    ready = int(time.time() // HOUR) - 27  # the 26h seals of window h open at h+27
    first = min(int(k) for f in st["forecasts"].values() for k in f)
    for h in range(first if st["scored_to"] is None else st["scored_to"] + 1, ready + 1):
        if book.truth(h) is None or any("sealed" in s.get(str(h), {}) for s in st["seals"].values()):
            break  # a payment is missing, or a forecast is not open yet
        before = {hk: v for hk, v in st["lists"].get(str(h - 1), {}).items() if hk in miners}
        st["lists"][str(h)], st["info"] = book.settle(h, miners, before, lambda m, k: too_late(st, m, k))
        st["scored_to"] = h


def publish_feed(sub, netuid, st, book, me):
    """Put the feed for the hour that just ended on chain, so a page, a bot or a vault reads one place."""
    h = int(time.time() // HOUR) - 1
    paid = {hk: v for hk, v in st["lists"].get(str(st["scored_to"]), {}).items() if v["pay"]}
    late = time.time() > (h + 1) * HOUR + 900
    if st["feed_sent"] == h or not (late or all(str(h) in st["forecasts"].get(hk, {}) for hk in paid)):
        return
    if any(h not in p for p in book.prints.values()):
        return
    text = encode(h, book.feed(h, paid))
    r = sub.execute(bt.SetChannelCommitment(netuid=netuid, channel=h % 2, data=sign(text, me), reveal_round=timelock.round_at(time.time() + 20)), bt.Wallet(WALLET, HOTKEY))
    if not r.success:
        raise RuntimeError(r.message)
    st["feed_sent"], st["feeds"][str(h)] = h, text
    print(f"window {h}: feed is on chain, made from {len(paid)} paid miners", flush=True)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--netuid", type=int, required=True)
    ap.add_argument("--network", default="test")
    ap.add_argument("--dry", action="store_true", help="score everything once, print it, send nothing")
    args = ap.parse_args()
    sub = bt.Subtensor(args.network)
    st, prints, fresh = load(int(time.time() // HOUR)), load_prints(), None
    me = bt.Wallet(WALLET, HOTKEY).hotkey.ss58_address
    while True:
        try:
            hotkeys = sub.read("metagraph", netuid=args.netuid)["hotkeys"]
            miners = [hk for hk in hotkeys if hk != me]
            if not args.dry:
                record_seals(sub, args.netuid, miners, st)
                save(st, LEDGER)  # these bytes are gone from the chain after the hour, keep them before anything can fail
                open_seals(st)
                save(st, LEDGER)
            now = int(time.time() // HOUR)
            if fresh != now or (st["scored_to"] or 0) < now - 27:
                first = min(int(k) for f in st["forecasts"].values() for k in f)
                update(prints, (now - first) // 24 + 49, now, pause=5)  # before the first window: 10 days of scoring + 30 of past errors + 7 for the averages
                fresh = now
                if not args.dry:
                    save(prints, PRINTS)
            book = make_book(st, prints)
            score(st, book, miners)
            if not args.dry:
                save(st, LEDGER)
            listed = st["lists"][str(st["scored_to"])]
            if args.dry:
                print(f"window {st['scored_to']}: weights would be {rules.weights(listed)}")
                for hk, i in st["info"].items():
                    print(f"  {hk} score {i['score']:+.4f} adds {i['adds']:+.4f} {listed.get(hk, '')}")
                return
            try:
                publish_feed(sub, args.netuid, st, book, me)
            except Exception as e:  # the feed can wait for the next round, the pay goes on
                print("feed:", repr(e)[:300], flush=True)
            if st["sent"] != st["scored_to"]:  # retried every round until the chain takes it
                # Nobody on the pay list: give the pay to the owner's own key, which the chain burns.
                w = {hotkeys.index(hk): v for hk, v in rules.weights(listed).items() if hk in hotkeys} or {hotkeys.index(me): 1.0}
                r = bt.set_weights(args.netuid, w, wallet=WALLET, hotkey=HOTKEY, network=args.network)
                if not r.success:
                    raise RuntimeError(r.message)
                st["sent"] = st["scored_to"]
                print(f"window {st['scored_to']}: weights set {w} ({r.extrinsic_id})", flush=True)
            save(st, LEDGER)
        except Exception as e:
            print("error:", repr(e)[:300], flush=True)
            if args.dry:
                raise
        time.sleep(min(300, HOUR - time.time() % HOUR + 20))  # and look right after the hour, when seals open


if __name__ == "__main__":
    main()
