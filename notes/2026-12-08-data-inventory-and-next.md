# What the data we now hold can actually answer

2026-12-08, end of day. Not research results, just an inventory and an honest list of what each piece
of it unlocks, ranked by what it would tell us about money rather than what would be fun to compute.

## Inventory (OWN RECORD, measured just now)

| what | coverage | size |
|---|---|---|
| BTCUSDT minute bars | 2025-01 to 2026-12, 1,017,680 bars, zero gaps | 18 MB |
| Binance daily klines, 15 coins | 2021-01 to 2026-12 (short coins start at listing) | 4.2 MB |
| Binance funding, 10 coins | 2019-09 (BTC) or 2021-01 (rest) to 2026-12, 8h steps | 7.9 MB |
| Yahoo daily bars, 4 instruments | 2016-01 to 2026-12 | 416 KB |
| Ledger | 8 trades, 3 closed, 22 equity history rows | trivial |
| Funding snapshots | 1 day, will grow daily | trivial |

All mirrored to the NAS nightly under `Bibbity Server/research/`.

## Ranked by usefulness

**1. A proper walk-forward, which is the only thing that can kill or confirm everything above.**
Right now every number came from choosing a rule after looking at the same window it was measured in.
With 15 coins and 5 years we can do it honestly: fit on 2021-2023, test 2024, refit, test 2025, test
2026. If breakout-long survives three unseen slices with +0.2R or better, it is a real edge and the
desk should size it properly. If it only exists in the full-sample average, we have been reading tea
leaves, and it is better to learn that now than with money. **Highest value item on this list.**

**2. Minute data for SOL and NEAR, not BTC.** The rules now trade breakout on SOL/NEAR/XRP and we only
have minute bars for BTC, where the breakout edge was the weakest of the majors (+0.37R against SOL's
+2.08R). Two years of 1m for two coins is about 40 MB and 15 minutes of fetching. It answers whether
the 10% daily stop is optimistic on the coins we actually trade, and whether an ATR stop can risk less
for the same edge.

**3. Intrabar truth for the existing stop assumptions.** Every result so far assumes the stop fills at
its level. On minute data we can measure how often price gapped through the stop instead, and how much
worse the real fill was. That turns "8 bps of slippage assumed" into a measured distribution, and it is
the single number most likely to make a good backtest look bad in reality.

**4. Coin selection as a measurable question rather than a hunch.** DOGE +2.17R and TON -0.56R under the
same rule suggests selection matters more than parameters. With daily klines for 15 coins we can test
whether a simple pre-filter (market cap rank, realised volatility, average volume, price above 200dma at
listing) would have kept us in the good half. That is a rule about which coins to allow, which is
cheaper to trade than a rule about when.

**5. Funding as a forward signal rather than a filter.** We have 7.9 MB of funding history, including
the rare days when funding flips hard negative. Those days are where squeezes start. Testable question:
after a day of strongly negative funding, what does the next 10 days look like, per coin? This is the
only dataset here that is genuinely predictive rather than descriptive, because funding is a price
people pay to hold a position.

**6. The carry trade, properly costed.** We know most coins pay 11 to 14% annualised. What we have not
modelled is the real friction: two legs, 19 bps each, plus the risk that the perp and spot diverge while
we hold. With funding history per coin we can compute the net-of-fees return of a delta-neutral harvest
with monthly rebalancing, and compare it to simply holding. At our size it is pocket change; at 10x it
is the most reliable thing on this page.

**7. Things I would not spend time on.** Hour-of-day seasonality, RSI thresholds, chart patterns, and
anything measured on a single coin over a single year. All of them will produce a pretty number and
none of them will survive a walk-forward.

## What I would do with a couple of hours

Run item 1 first, because it decides whether items 2 to 6 matter. Then item 2, because the rules we
just wired trade coins for which we have no minute data at all. Items 3 to 6 are a week's work and
should wait until walk-forward says the edge is real.

## The honest summary

We hold enough data to test this properly now, and the first thing that testing should do is try to
break our own best result. Breakout-long at +0.571R is either the desk's engine or the most convincing
artefact we have produced, and one evening of walk-forward settles which.

_Re-measured 2026-12-12: on the current data cache this script prints +0.860R over 465
trades, not +0.571R over 450. The code is unchanged, the cached bars are not. The
out-of-sample numbers this desk is sized on were produced the same day as the re-measurement,
so the conclusion stands, but the in-sample figure above should be read as +0.86R. See
`2026-12-12-reproducibility.md`._
