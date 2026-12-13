# Is the short side bad, or badly timed?

2026-12-13. Pooled over five years, Donchian shorts lose (-0.068R over 418 trades) and Donchian longs
win (+0.469R over 396). The honest question is not which side is better on average, it is whether the
short side has a condition under which it works. This splits the same rule by the regime at entry.

## Method

The rule is unchanged from the one the desk trades: enter when the close clears the prior 20 day
extreme, 10% stop, exit on the opposite 10 day extreme or after 60 days, 19 bps fee each way. Fifteen
coins, daily bars, 2021-01 to 2026-12-01, same data cache and fingerprint as every other test this
week. Each trade is tagged at entry with two booleans: whether that coin's close is below its own
200 day average, and whether BTC's is.

Two runs, byte identical output. The numbers below are reproducible with:

    ~/.venv-chart/bin/python regime_test.py --side both

## Long side

| coin below 200dma | BTC below 200dma | n | avgR | win% |
|---|---|---|---|---|
| yes | yes | 128 | **+0.495** | 27% |
| yes | no | 81 | +0.348 | 23% |
| no | yes | 30 | +1.243 | 33% |
| no | no | 157 | +0.363 | 32% |
| pooled | | 396 | +0.469 | 29% |

Every cell is positive. Buying new highs works whether the market is in an uptrend or a drawdown, which
is the useful part: the long rule does not need a regime switch, and adding one would be fitting noise.
The +1.243R cell is 30 trades and should not be read as a filter, for the reason below.

## Short side

| coin below 200dma | BTC below 200dma | n | avgR | win% |
|---|---|---|---|---|
| yes | yes | 190 | -0.022 | 32% |
| yes | no | 122 | -0.138 | 31% |
| no | yes | 18 | **+0.806** | 50% |
| no | no | 88 | -0.246 | 24% |
| pooled | | 418 | -0.068 | 31% |

Three of four cells lose. The one that pays is coin **above** its 200 day average while BTC is **below**
its own: a strong coin in a weak market, breaking a 20 day low. The three losing cells are the obvious
ones, including the tempting "everything is falling, short anything", which is the worst cell of the
four at -0.246R.

## The uncomfortable part

That positive cell is 18 trades. It is not a discovery, and it is close to worthless as evidence on its
own:

- 8 of the 18 are exactly -1.04R, a clean stop.
- Median is +0.16R. Mean is +0.806R, and +0.431R without the single best trade (NEAR, +7.16R, 2022-04).
- They are spread over eleven coins and five years, so this is not one episode dressed up as a pattern,
  but eighteen observations is eighteen observations.

## Why it still matters

Because it is the live rule. `rel-weak-short` enters on exactly that condition: a coin above its own
200 day average while BTC is below, on a close breaking a 20 day low. Before today the rule was on
5% risk probation with a walk-forward that failed, and the only thing known about it was that shorts
lose on average. Now there is one more reason to keep it small and one reason not to retire it: it sits
on the only short cell that pays, on a sample too small to promote.

Nothing about the live book changes. The pre-agreed promotion bar stays: 15 closed trades net positive
or a forward slice at +0.2R, decided by `self_review.py`, not by this table.

## What this note does not claim

- **Not a new filter.** A condition chosen because it is positive on 18 trades is precisely the kind of
  selection the funding filter had to survive an out-of-sample test to earn. This one has not had that
  test, so it does not go into the rule.
- **Not a stop or size change.** The 10% stop stays, at 5% risk, at probation.
- **The pooled long here is +0.469R, not the pinned +0.571R.** Same code, same window, same 450 trades
  before splitting: the 54 trade difference is the 200 day average not existing yet early in the window,
  so those trades cannot be tagged and are dropped. Verified by running the split's own trade function
  with the regime filter removed, which returns the 450 and +0.571R exactly.

## Suggested next step

The same test on the short side with the funding filter at entry, since funding is the one entry
condition on this desk that has already passed an out-of-sample test. If "strong coin, weak market,
longs paying" is a cell with mass, it is worth a rule. If it is another 18 trade cell, it is not.
