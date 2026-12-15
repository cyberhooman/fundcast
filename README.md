# Fundcast

A Bittensor subnet where miners forecast the next 24 hours of funding on Hyperliquid perps, and only get paid when they beat a plain 24-hour average.

![Fundcast](assets/logo.png)

It is 08:00 UTC and a vault manager is picking which Hyperliquid perps to farm funding on for the next day. The number on the screen is the last hourly funding print. I tested that number on 10 coins over 40 days. As a guess for the next 24 hours it is 14% worse than a plain average of the last 24 hours. Fundcast gives that manager a range for tomorrow's funding on each coin, from miners who earn nothing unless they beat the average.

## Live on testnet

- Subnet 667 on the Bittensor testnet, registered 3 Dec 2026. The first window was scored from 19:00 UTC that day.
- One validator and 6 demo miners run around the clock on a small Linux server.
- Since 4 Dec every miner has sent a forecast every hour, and the validator scores every window once the real funding is in.

Measured on 15 Dec 2026, over 253 scored hourly windows (about 10.5 days):

| Miner | What it does | Mean skill |
|---|---|---:|
| honest2 | 0.6 x 24h mean + 0.4 x 7-day mean, with a range from its own past errors | +0.303 |
| honest1 | 24h mean, with a range from its own past errors | +0.231 |
| sybil1 and sybil2 | the same 72h model on two UIDs | +0.102 each |
| copier | sends honest1's forecast from the hour before | 0 |
| sprayer | random guesses | -1.25, floored to 0 |

Skill is 1 minus the miner's pinball loss over the pinball loss of the free number (the trailing 24h mean). +0.30 means 30% less loss than the free number. 0 means no better.

What the numbers show:

- Both honest models beat the free number in all but 1 or 2 of the 253 windows. The one that also looks at the 7-day mean does better.
- The copier earned nothing. Every one of its forecasts matched one that was already public, and a copy earns 0.
- The two Sybil UIDs split one reward. Running the same model twice does not double the pay.
- The sprayer lost to the free number in 251 of 253 windows and gets 0 weight.

## How it works

1. Every hour each miner sends 5 quantiles (10%, 25%, 50%, 75%, 90%) of the mean funding rate over the next 24 hours, for 10 perps: BTC, ETH, SOL, XRP, DOGE, HYPE, SUI, AVAX, LINK, BNB.
2. The forecast goes on chain as a sealed commitment, locked with drand timelock. Nobody can read it until the hour is over, not other miners and not the validator. Miners run no server and open no port.
3. The chain opens it after the hour. 25 hours later the real funding is public on Hyperliquid.
4. The validator scores each window with pinball loss against the free number, and keeps a 240-window average per miner. Weights follow the averages, with commit-reveal weights on.

Rules in the validator:

- A forecast that matches one already public (any miner, the 2 windows before) earns 0.
- Matching forecasts in the same window split one reward.
- A window with no forecast counts as 0, so skipping hard days does not pay.

Anyone can check the scores. The forecasts are on the Bittensor chain and the truth is on Hyperliquid's public API.

## Files

- `fundcast/fundcast.py`: shared code. Hyperliquid funding, encoding a forecast into 104 bytes, pinball loss, the copy check.
- `fundcast/miners.py`: the 6 demo miners in one process.
- `fundcast/validator.py`: collects opened forecasts, scores them, sets weights.
- `fundcast/test_scoring.py`: scoring tests.
- `fundcast/deploy/`: the two systemd units, capped at 400 MB and half a CPU each.
- `ops/register_subnet.py`: waits for the chain-wide registration window and registers the subnet.
- `research/baseline_check.py`: the test behind "the last print is 14% worse than the 24h mean".

## Run it

Needs Linux and Python 3.10+ (the Bittensor SDK v11 has no Windows wheel).

```
python -m venv .venv && . .venv/bin/activate
pip install bittensor
cd fundcast
python test_scoring.py
python miners.py --netuid 667      # needs the demo hotkeys registered on the subnet
python validator.py --netuid 667   # needs the owner hotkey
```

## What comes next

- A combined forecast from all miners, compared with the 24h mean as pinball loss in %.
- A public page that shows tomorrow's range per coin and how often past ranges held.
- Open the subnet to outside miners.

Cut on day one: other venues, other horizons, any trading.

## About

Solo builder from Indonesia. Built for the Bittensor Global Hackathon, Track 1.
