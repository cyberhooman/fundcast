# Fundcast

Tomorrow's funding on Hyperliquid as a range, on Bittensor subnet 667. Miners are paid only for making it better.

A trader is about to open a $100,000 short in SOL to collect funding, and the only number on the screen is what the last hour paid. Fundcast shows what that short will probably pay over the next 24 hours, from a bad case to a good case, before the trade is opened.

![The page: what the last payment says a $100,000 short will collect, and what Fundcast says](assets/forecast.png)

[Open the live page](https://fundcast-667.vercel.app/). No wallet, no login.

## Why the last number is not enough

Funding is the fee longs and shorts pay each other on a perp. Hyperliquid charges it every hour. People short a coin and hold the same coin on the side just to collect it.

It does not always go their way. SOL paid the wrong way for 22 days in a row, from 29 January to 19 February 2026. A $10 million short paid $127,228 over those days instead of earning. Over the last year a short on these ten coins paid instead of earning in 20.6% of all 24 hour windows.

I tested the last hourly payment as a guess for the next 24 hours. Over almost two years and 173,550 forecasts its error is 13.2% bigger than the error of a plain 24 hour average. The script is `research/claims.py`.

It matters most when the two disagree. In 37% of the hours since January 2025 the last payment and my free forecast were more than 5% a year apart. In those hours, on a $100,000 short:

| The guess | Misses by, per day |
|---|---:|
| The last hourly payment | $32 |
| Plain 24 hour average | $24 |
| The free forecast on the page | $21 |

What it can't do: when the last payment says you earn and my forecast says you pay, the forecast is right only 48% of the time. That is a coin toss, so read the range and not the sign. The script is `research/disagree.py`, on 166,330 forecasts.

## Check it in 2 minutes

You need no wallet for any of these.

1. [Open the page](https://fundcast-667.vercel.app/) and pick a coin. The range is read from the Bittensor chain while the page loads.
2. Press [Check our scores, no wallet](https://fundcast-667.vercel.app/#check). Your browser gets the real funding from Hyperliquid, scores every forecast of 24 hours, and puts its numbers next to my validator's.
3. Look at [the validator setting the pay on chain](https://polkadot.js.org/apps/?rpc=wss%3A%2F%2Ftest.finney.opentensor.ai%3A443#/explorer/query/8724963), extrinsic 8724963-0006 on the Bittensor testnet.
4. Read the feed yourself with plain Python: `python fundcast/read_feed.py HYPE 50000`. It sends one request to the chain and needs no library.
5. Play the cheats against the pay rules: `pip install numpy`, then `python fundcast/test_rules.py`. It takes about a minute.

![The browser scores 24 hours again and gets the same numbers as the validator](assets/check.png)

## Where it stands on 24 December 2026

- Subnet 667 has run on the Bittensor testnet since 3 December. My 7 miners send a sealed forecast every hour.
- The track record on the page is worked out again every hour, for every hour since the start. The job stops if one of them no longer matches what my validator paid out.
- The free forecast has 4,410 calls that already came true. Its error is 14% smaller than the plain 24 hour average. The 8 in 10 range held 90% of the time. It should be 80%, so it has been too wide.
- Nobody is paid right now. I found out on 23 December that a miner that always answers 0 could get paid under my old rules. I made the free forecast better and the rules stricter, and none of my first miners is good enough for that. So the pay is burned, and the feed is the free forecast. The 4,410 calls are that free forecast, worked out again for every hour since 4 December.
- My newest miner, honest3, started the same day. It is in its trial and can be paid from about 29 December.

![How often the range was right, one forecast a day](assets/record.png)

## How it works

```mermaid
flowchart LR
    M["Miners<br/>10 coins, 5 numbers each"] -->|"sealed with a drand time lock,<br/>every hour"| C[("Bittensor chain")]
    C -->|"opens when the hour is over"| V["Validator<br/>rules.py"]
    H["Hyperliquid<br/>the real funding, 24 hours later"] --> V
    V -->|"pay, set every hour"| C
    V -->|"one mixed forecast"| C
    C --> P["Page, bot or vault"]
```

1. Every hour a miner sends 5 numbers for each of 10 coins: a low, a high and three in between, for the average funding of the next 24 hours.
2. The forecast goes on chain inside a time lock. Nobody can open it before the hour is over, me included. A paid miner's forecast opens after 1 hour. A newcomer's stays shut for 26 hours, so nobody can copy it on its way in.
3. 24 hours later Hyperliquid has published the answer. The validator scores the last 240 hours again.
4. It mixes the paid miners into one feed and puts that on chain, under one key, for anyone to read.

Miners need no server and open no port. The forecasts are on the Bittensor chain and the answer is on Hyperliquid, so every score can be worked out again without asking me.

## How a miner gets paid

The feed starts as a free forecast that anyone can work out: half from the last 24 hours, half from the usual range of the last 30 days. A miner is paid for the error it takes away from that. Nothing else counts. The pay is split by how much each one takes away, so a miner that is alone on the list gets all of it, even for a small gain.

- The miners are mixed in one by one, the best one first. The validator finds how much of each forecast, and how wide a range, would have cut the error most.
- To join, a newcomer needs 120 forecasts in the last 240 hours. It must cut another 4% of the error, on top of what the paid miners already cut.
- It must also add 2% to each simple answer: the 24 hour, 72 hour and 7 day averages, and the usual range of the last 30 days.
- Miners are compared two by two. One that adds less than 0.3% to what the other already showed is a follower and loses its place.
- A paid miner that has not helped over the last 10 days earns nothing. After 72 hours of that it is off the list.
- If nobody is good enough, the pay is burned.

The whole thing is `fundcast/rules.py`, about 160 lines with no chain code in it.

![Who gets paid, and what each miner adds](assets/paid.png)

## What the cheats earned

I played each trick hour by hour on real Hyperliquid funding, against my best miner. There are five stretches of 66 days. I set the rules on four of them. The fifth, March to May 2025, I only ran once, after the rules were final.

| Trick, and what it earned | Mar to May 2025 | Aug to Oct 2025 | Jan to Mar 2026 | May to Aug 2026 | Oct to Dec 2026 |
|---|---:|---:|---:|---:|---:|
| Copy the paid miner: as it is, 1 number moved, 2% higher, refreshed, or on 20 keys with noise | 0% | 0% | 0% | 0% | 0% |
| Run its open code on 1 or 20 keys, or only in calm hours | 0% | 0% | 0% | 0% | 0% |
| Run its open code with 20 range widths | 0% | 0% | 0% | 0% | 0% |
| Run its open code with 20 other settings | 41% | 3% | 0% | 0% | 0% |
| Send the free forecast, the 24 hour average, or 20 random versions | 0% | 0% | 0% | 0% | 0% |
| Send 20 blends of the 24 hour, 72 hour and 7 day averages | 9% | 0% | 0% | 0% | 0% |
| Always answer 0, alone on an empty list: starts that got paid | 0 of 18 | 0 of 18 | 0 of 18 | 0 of 18 | 0 of 18 |
| My weak miner honest2, alone on an empty list: starts that got paid | 8 of 18 | 0 of 18 | 7 of 18 | 0 of 18 | 2 of 18 |
| My good model honest3: starts that got paid within 20 days | 18 of 18 | 18 of 18 | 18 of 18 | 18 of 18 | 18 of 18 |
| Its usual wait before the first pay (27 hours longer live, because a score needs the real funding first) | 121 hours | 121 hours | 121 hours | 162 hours | 170 hours |
| Error it takes away from the free forecast | 3.8% | 3.6% | 11.6% | 17.3% | 4.7% |

What the rules do not stop yet:

- 20 other settings of my open code took 41% of the pay in the stretch I had not looked at. The feed got better from it, from 4.5% to 6.5% less error, so part of that is fair.
- 20 blends of simple averages took 9% there, and the feed got a little worse, from 4.5% to 3.2%.
- A paid miner that stops its own work and copies a newcomer kept 29% of the pay in that stretch, and the feed got 2 points worse.
- When nobody is paid, a weak miner can still get in after a lucky 10 days. My honest2 did in 17 of 90 starts.
- A paid miner that stops working keeps its pay for 3 to 10 more days, because the score looks back over 10 days.
- The range misses sudden drops. For the day after 4 December, 22:00 UTC it said DOGE would pay between -5.8% and +12.0% a year. It came in at -30.4%.

All of this can be run again. `python research/fetch_periods.py` gets the funding, `research/all_periods.sh` plays the tricks, and `research/table.py` prints the table above.

## Compared with a real market

[Boros](https://boros.pendle.finance) is a market where people trade Hyperliquid funding with real money. I took 69 of its markets that ended between October 2025 and November 2026, and compared its price 24 hours before the end with my models at the same hour.

| Forecast | Average error, points a year |
|---|---:|
| Boros, the market price | 3.34 |
| honest3, my newest miner | 3.38 |
| The free forecast | 3.61 |
| Plain 24 hour average | 4.18 |
| Last hourly payment | 4.89 |

honest3 was closer than Boros on 8 of the 14 end dates. That is a small test. I also picked what honest3 looks at on data from the same months, which helps it a little, and its 8 in 10 range held only 71% on these markets. What Boros does not have is a range, a fresh 24 hours every hour, and most of the ten coins. The script is `research/boros_test.py`.

![All ten coins, best paid first](assets/coins.png)

## Why this is a subnet

Any single model for funding gets old. The market changes, and the person who built it has to notice. Here a better model can start earning after 6 to 8 days, and nobody has to approve it. The answer arrives by itself every hour from a public source, so the scoring needs no judge and no trust in me.

## Who it is for

People who are paid by funding: vaults that short on Hyperliquid and hold the coin, traders who do the same by hand, and bots that move between venues. The ten coins pay about $469 million of funding a year. That is last year's average rate on today's open positions. Traders already pay between $20 and $1,999 a month for market data tools like Hyperdash and CoinGlass. None of the ones I looked at sells a funding forecast.

The plan is a free feed for one position at a time, and $199 a month for all coins by API with the history of every range. A mainnet slot cost about $28,700 on 23 December, so 12 customers for a year would pay for the slot, not for my time or a server. Nobody has paid yet. Finding the first ones is my work for January.

## Mine it

You change one function. The test plays it on 10 days of real funding against the miners that are paid now and tells you if you would be paid. It works on any computer with Python and takes about half a minute.

```
git clone https://github.com/cyberhooman/fundcast
cd fundcast/fundcast
pip install numpy
python mine.py test
```

Open `mine.py`, change `predict()`, run it again. As it comes it sends the same as my miner honest2, which is not good enough. When the test says you would be paid, send it (Linux, because the Bittensor library has no Windows version):

```
pip install bittensor
btcli -n test tx burned-register --netuid 667
python mine.py send --wallet NAME --hotkey NAME
```

Joining cost me 0.0005 test TAO on 23 December.

## Files

- `fundcast/rules.py` how the pay is worked out, `fundcast/test_rules.py` the cheats against it.
- `fundcast/fundcast.py` the shared parts: Hyperliquid funding, the free forecast, the 104 byte message.
- `fundcast/validator.py` stores the sealed forecasts, opens them, sets the pay and publishes the feed.
- `fundcast/miners.py` my 7 demo miners, `fundcast/regress.py` the model honest3 sends.
- `fundcast/mine.py` for your own miner, `fundcast/read_feed.py` to read the feed.
- `fundcast/publish.py` settles every window again from the raw forecasts and writes the page's data file.
- `site/` the page. `research/` every test behind a number in this text. `python research/fetch_periods.py` gets the data for them.

To run the validator you need Linux, Python 3.10 or newer and the subnet's validator key: `python validator.py --netuid 667`.

## What comes next

- 29 December: see if honest3 passes its trial, and write down the result either way.
- January: outside miners, and the first people who use the range before they open a trade.
- Not part of this: other exchanges, other time frames, any trading.

## About me

I build trading tools on my own, from Indonesia. This is my entry for the Bittensor Global Hackathon, Track 1. A forecast is not advice.
