"""Read the live funding feed from the Bittensor testnet. No wallet, no library, one web request.

    python read_feed.py            all coins, percent a year
    python read_feed.py HYPE 50000 what a $50,000 short in HYPE should get over the next 24 hours
"""
import json
import sys
import time
import urllib.request

from fundcast import HOUR, decode

RPC = "https://test.finney.opentensor.ai:443"
# storage map Commitments.ChannelRevealedCommitments, subnet 667
OPENED = "0xca407206ec1ab726b2636c4b145ac2878fe0c26138ef3467fda7db5c1abf04a8" + "9b02"
FEED = "6c0ab77619a36b47c379a4bde0bab25c0089a3f1316188f707aeb98264a96a7b"  # the validator's key


def rpc(method, *params):
    body = json.dumps({"id": 1, "jsonrpc": "2.0", "method": method, "params": params}).encode()
    with urllib.request.urlopen(urllib.request.Request(RPC, body, {"Content-Type": "application/json"}), timeout=30) as r:
        return json.load(r)["result"]


def texts(raw):
    """The opened payloads in one storage value: a list of (text, block)."""
    b, i = bytes.fromhex(raw[2:]), 0

    def size():
        nonlocal i
        n = (1, 2, 4)[b[i] & 3]
        i += n
        return int.from_bytes(b[i - n:i], "little") >> 2
    for _ in range(size()):
        n = size()
        yield b[i:i + n].decode(errors="replace")
        i += n + 8


def feed():
    keys = [k for k in rpc("state_getKeysPaged", OPENED, 1000, None, None) if FEED in k]
    return max((decode(t.partition("|")[0]) for k in keys for t in texts(rpc("state_getStorage", k))), key=lambda x: x[0])


if __name__ == "__main__":
    hour, forecast = feed()
    show = lambda k: time.strftime("%d %b %H:00", time.gmtime(k * HOUR))
    print(f"Hyperliquid funding from {show(hour + 2)} to {show(hour + 25)} UTC, 8 in 10 range")
    if len(sys.argv) > 2:
        q = [v * 24 * float(sys.argv[2]) for v in forecast[sys.argv[1].upper()]]
        print(f"A ${float(sys.argv[2]):,.0f} short in {sys.argv[1].upper()} should get ${q[2]:,.2f}, range ${q[0]:,.2f} to ${q[4]:,.2f}")
    else:
        for c, q in sorted(forecast.items(), key=lambda x: -x[1][2]):
            print(f"  {c:5} {q[2] * 876000:6.1f}% a year   {q[0] * 876000:6.1f}% to {q[4] * 876000:.1f}%")
