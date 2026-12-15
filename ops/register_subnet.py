"""Register the Fundcast subnet on testnet as soon as the chain-wide window opens.

The chain allows one new subnet every NetworkRateLimit blocks (720 on testnet),
counted from the last registration by anyone. Waits for the window, sends
register-subnet, and retries if another team takes the slot first.
Run on the VPS inside /root/fundcast/.venv.
"""
import os
import subprocess
import time

from async_substrate_interface.sync_substrate import SubstrateInterface

URL = "wss://test.finney.opentensor.ai:443"
CMD = ["btcli", "-n", "test", "tx", "register-subnet", "-w", "fundcast", "-H", "validator", "-y", "--json"]

for attempt in range(20):
    s = SubstrateInterface(URL)  # fresh socket each round: the wait can be long
    limit = s.query("SubtensorModule", "NetworkRateLimit").value
    blk = s.get_block_number(None)
    last = s.query("SubtensorModule", "LastRateLimitedBlock", ["NetworkLastRegistered"]).value
    left = limit - (blk - last)
    if left > 0:
        print(f"block {blk}: window opens in {left} blocks", flush=True)
        time.sleep(left * 12 + 6)
        continue
    r = subprocess.run(CMD, capture_output=True, text=True)
    print(f"block {blk}: sent\n{r.stdout[-2000:]}{r.stderr[-500:]}", flush=True)
    if '"success": true' in r.stdout:
        os._exit(0)  # the substrate client can hang on normal exit
    time.sleep(30)
os._exit(1)
