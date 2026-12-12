# 2026-12-05: the fail-retest rule measured, and it is not what I hoped

confidence: high on the arithmetic, low on how much it carries to live trading

## What was tested

`paper/backtest.py`, daily bars 2016-2026 from Yahoo, one position at a time, no lookahead:

- level = highest high (short) or lowest low (long) of the previous 10 days
- signal = today's high reached the level but closed back below it (short), or today's low
  broke the level but closed back above it (long)
- entry = that close, stop = 6.5%, trail = 8% once in profit, time stop = 10 days
- sizing = 10% of equity risked per trade, so the equity column compounds R
- daily bars cannot order the high and the low inside a day, so the engine always assumes
  the adverse one happened first. Results are biased against the strategy on purpose.

## Results

BTC-USD, 3,992 bars, buy and hold +9,552%:

| rule | n | win | avgR | equity at 10% risk | maxDD |
|---|---|---|---|---|---|
| short, no filter | 227 | 41% | +0.02 | -42% | -87% |
| short, 200dma filter | 69 | 48% | +0.10 | +50% | -33% |
| long, no filter | 174 | 49% | +0.34 | +6,937% | -50% |
| long, 200dma filter | 124 | 50% | +0.39 | +3,440% | -48% |

ETH-USD, 3,314 bars, buy and hold +313%:

| rule | n | win | avgR | equity at 10% risk | maxDD |
|---|---|---|---|---|---|
| short, no filter | 194 | 40% | +0.12 | +132% | -78% |
| short, 200dma filter | 68 | 47% | +0.25 | +205% | -61% |
| long, no filter | 138 | 47% | +0.42 | +6,607% | -52% |
| long, 200dma filter | 83 | 49% | +0.44 | +1,398% | -30% |

Parameter sweep, 27 combinations of lookback (5/10/20), stop (4/6.5/10%) and trail (5/8/15%)
on the filtered short: median avgR +0.08 on BTC and +0.13 on ETH. Best in-sample combo +0.15
and +0.26. So the weakness is not one bad parameter choice.

## What I take from it

- The short side of this rule is close to no edge. +0.10R on BTC over ten years, with a -33%
  drawdown, is not a trading business.
- The same logic inverted, buying a breakdown that fails, is roughly four times stronger in
  both assets. Crypto's long-run drift does most of that work, so it is not a license to buy
  in a downtrend, but it does say the asymmetry is real and it points up.
- Trailing helped the shorts and hurt nothing much elsewhere, so keep it, but it is not the
  source of the edge. Entry selection is.
- Everything above is in-sample on one asset class. Treat it as a filter for bad ideas, not
  as a forecast.

## Decisions

- Trade 7 (BTC short, fail-retest at 46,000) halved to 0.00075. Its rule has thin expectancy,
  so it gets half size until it earns more.
- No long-rule trade queued now: BTC is well below its 200-day average, and the long edge in
  the table comes from periods exactly unlike this one.
- The trend-long rule becomes the primary candidate to test properly when BTC reclaims its
  200-day average, and it should be tested on C25 and SPY as well, not just crypto.

## Update 2026-12-06: the same rules on equities and indices

Ran the identical engine on SPY, OMXC25 and NVDA, 2016-2026.

| instrument | short avgR | long avgR | buy and hold | long rule equity at 10% risk |
|---|---|---|---|---|
| SPY | -0.10 (-0.08 filtered) | +0.07 (+0.08) | +262% | +131%, maxDD -19% |
| C25 | -0.04 (-0.07) | +0.07 (+0.08) | +105% | +79%, maxDD -29% |
| NVDA | -0.18 (-0.24) | +0.35 (+0.32) | +17,053% | +3,038%, maxDD -34% |
| BTC | +0.02 (+0.10) | +0.34 (+0.39) | +9,552% | +6,937% |
| ETH | +0.12 (+0.25) | +0.42 (+0.44) | +313% | +6,607% |

Three conclusions, in order of how much they change behaviour:

1. The fail-retest short loses money on equities and indices, in every variant. It is a crypto-only
   rule, and even there it is thin. Nothing we hold should be a short outside crypto.
2. The long version has a consistent but small edge on indices (+0.07 to +0.08 R) and it still
   loses to simply holding them: +131% against +262% on SPY. The rule is not worth the work on an
   index. Buy and hold is the index strategy.
3. The long rule only beats holding on single names with violent trends, NVDA being the example.

Which means the current book is roughly right by accident: C25 as a hold, crypto as the only place
we speculate, and no short ideas outside crypto at all.
