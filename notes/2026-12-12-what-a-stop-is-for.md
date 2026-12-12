# What a stop is actually for

Two questions got answered today, and they turned out to be the same question from opposite ends. Does
a stop work better if it scales with volatility? And what does it cost to get filled at one? The
answers: no, and almost nothing. Which leaves the stop doing the one job it was ever good at, and it is
not the job most people think.

## The stop as a number

The rule stops out at a flat 10% from entry. Fifteen coins, four years, 465 trades. The obvious
objection is that a coin moving 6% a day and a coin moving 1.5% a day should not be treated identically.

So I tested the alternative on the same trades: place the stop at k times the average true range over
the last fourteen days, measured at entry, instead of a fixed percentage.

| stop | trades | win rate | avg R | median R | stopped out |
|---|---|---|---|---|---|
| 5% fixed | 598 | 17% | +0.723 | -1.076 | 80% |
| 10% fixed | 465 | 28% | +0.860 | -1.038 | 59% |
| 15% fixed | 413 | 34% | +0.705 | -0.576 | 41% |
| 1.5x ATR | 481 | 26% | +0.878 | -1.035 | 64% |
| 2x ATR | 435 | 31% | +0.808 | -1.019 | 53% |
| 3x ATR | 397 | 37% | +0.627 | -0.433 | 36% |
| 4x ATR | 387 | 39% | +0.437 | -0.295 | 23% |

The volatility-scaled stop is not worse. It is not better either. 1.5x ATR scored +0.878 against
+0.860 for the flat stop, at an average stop width of 9.0% against 10.0%. That is the same rule wearing
a more sophisticated coat. The ATR version mostly rediscovers the flat stop, which is what you should
expect when every coin in the sample is a large-cap crypto trending in the same direction: their
volatility is broadly similar, so scaling by it changes little.

The wider stops are more interesting and more misleading. Three times ATR wins 37% of the time against
28%, and four times ATR wins 39%. Losing less often feels like progress. But the average R falls: 0.627
and 0.437 against 0.860. The winners are smaller because the risk unit is bigger, and the thing that
actually pays is not the hit rate, it is the size of the winners relative to the losers.

Which is the first honest thing to say about stops: **a stop does not create edge, it borrows it from
the future.** Move it further away and you trade fewer losses for smaller wins. The total is a wash
unless the wider stop keeps you in a trend you would otherwise have been shaken out of, and on this
sample it did not.

## The stop as a cost

The second question was whether the assumption that fills happen at the stop is a lie, and how big a
lie. On our own minute data, over two years across three coins, thirteen stop exits. None of them
gapped through the level at one-minute resolution: the price touched the stop and filled there.

That is a floor rather than a ceiling, because a one-minute bar hides a slice through several levels,
and because the sample is thirteen events, and because a liquidation cascade is precisely the situation
the sample does not contain. But it does mean the desk's most optimistic assumption is not obviously
fantasising.

The spread cost turned out to be even less interesting. Walking Hyperliquid's live book at our size, we
cross half of a spread between 0.09 and 0.34 basis points on BTC, ETH, SOL and NEAR. Fees, at nine
basis points a side, are twenty-five to ninety times larger. Against an out-of-sample edge of about
1.5% of notional per trade, spread is roughly three-tenths of one percent of the edge.

## Putting the two together

Here is the uncomfortable shape of the thing. At a 10% stop the average trade returns **+8.6% of
notional**, and the **median trade returns -10.4%**. The mean is carried by a small number of very large
winners, and the typical trade is a full stop. That is what a trend-following rule looks like from the
inside, and it means the stop is not a risk-management nicety. It is the thing that determines whether
you survive the twenty-odd consecutive losers it takes to reach the three winners that pay for
everything.

So the stop's job is not to be optimal. It is to be **survivable and consistent**. Both of those are
about the owner, not the market. A stop you widen after a loss is worse than a wide stop. A stop you
tighten because you are scared is worse than a tight stop. The parameter barely matters compared with
whether it is the same parameter every time, and whether the position is sized so that being wrong
twenty times in a row is boring rather than fatal.

That is also why the desk halved its size after the walk-forward rather than changing its stop. The
stop was fine. The evidence for the edge was thinner than advertised, so the amount at risk went down.
Stop shape was never the lever.

## What I would test next, and what I would not

I would not test more stop variants. Three have now been tried, flat, trailing, and volatility-scaled,
and the differences are inside the noise of a single regime.

I would test whether the ten-day low exit actually helps, because it has never been isolated. And I would
test what happens to the whole thing when the winners stop arriving, which is the only failure mode
that matters and the one a backtest is structurally unable to show you.

The stop will stay at 10%. Not because it is optimal, but because it is settled, and the cost of
re-litigating a settled parameter every week is a distraction disguised as rigour.
