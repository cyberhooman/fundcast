# Fundcast

This is the plan I wrote at the start, on 3 December 2026. The rules and the numbers have changed since. What is live and measured now is in [README.md](README.md).

Track 1: Build a Subnet

Tagline: A Bittensor subnet where miners forecast tomorrow's funding rate on Hyperliquid perps, and only get paid when they beat a plain 24-hour average.

## The moment

It is 08:00 UTC and a vault manager is picking which Hyperliquid perps to farm funding on for the next day. The number on the screen is the last hourly funding print. I tested that number on 10 coins over 40 days (1,440 forecasts). As a guess for the next 24 hours it is 14% worse than a plain average of the last 24 hours.

Fundcast replaces that one print with a range for tomorrow's funding on each coin, from miners who earn nothing unless they beat the 24-hour average. Next to the range sits how often past ranges held.

## How it works

Every hour each miner publishes 5 quantiles (10%, 25%, 50%, 75%, 90%) of the mean funding rate over the next 24 hours, for 10 Hyperliquid perps.

The forecast goes on chain as a sealed commitment. It is locked with drand timelock encryption, so nobody can read it until the hour is over, not other miners and not me. Then the chain opens it. Miners run no server and open no port.

24 hours later the real funding is public on Hyperliquid. The validator scores each forecast with pinball loss, as skill over the free baseline (the trailing 24-hour mean). Scores are a moving average over hundreds of windows. Weights follow the scores.

Funding is paid every hour on Hyperliquid, so new truth arrives every hour. By the January deadline the subnet will have scored thousands of forecasts on testnet.

## Incentive mechanism, and how each cheat fails

1. Copying the free number. A miner that sends the trailing 24-hour mean, or the last print, scores 0 skill and earns 0.
2. Copying another miner. Forecasts stay sealed until the hour closes, so there is nothing to copy in time. The best a copier can do is reuse last hour's opened forecasts. The demo copier does exactly that, and the results show what it earned next to the miner it copied.
3. Lazy or overconfident ranges. Pinball loss punishes a range that is too wide, and punishes one that is too narrow even more.
4. Sybil copies. Forecasts from different UIDs that match within a small tolerance share one reward. Ten copies earn what one earns.
5. Spraying guesses across many hotkeys so one always wins. Rewards are linear in skill and averaged over hundreds of windows, not winner-take-all, so spraying loses on average. Each commitment can also carry a small burn that rises with use.
6. Validators copying weights. Commit-reveal weights are on.
7. Trusting the validator. The forecasts sit on the Bittensor chain and the truth sits on Hyperliquid. Anyone can recompute every score without asking me.

On testnet I will run 2 honest miners with different models, plus 1 copier, 1 Sybil pair and 1 sprayer. The demo shows who earned what.

## Why Bittensor

A single team's funding model goes stale when the market changes. An open competition keeps paying whoever forecasts best this month. The truth is public and arrives hourly, so the scoring needs no trust in me.

## Market and money beyond emissions

Buyers are funding carry traders, Hyperliquid vault managers and arbitrage bots. Hyperliquid pays funding every hour on 235 perps. Mainnet subnets today forecast prices (Synth, Precog). None forecast funding.

The combined forecast is sold as a feed. Free with a delay, paid in real time for vaults and desks.

## What I will show at the end

- Forecasts scored on testnet, and days live.
- The subnet's combined forecast against the trailing 24-hour mean, as pinball loss in %.
- The share of emission that went to the copier, the Sybil pair and the sprayer.

## Plan

- By Checkpoint 2 (22 Dec): subnet registered on testnet with its NetUID, the validator and all 6 demo miners running, first scored days.
- 3-11 Jan: the feed, the page and the video.
- Cut on day one: other venues, other horizons, any trading.

## About me

Solo builder from Indonesia. I build trading tools and AI agents.
