# The edge is eight trades

2026-12-17. Jonas asked for more research and more trades, because eight trades in the live ledger is
not evidence of anything. So the two rules were rebuilt over the whole record: fifteen coins, 2021 to
today, the same engine the walk-forward uses, every trade written down. 472 trades came out.

The answer is not the one the site has been implying.

## What the long rule actually is

456 long trades, 2021-01-01 to 2026-12-17, 15 coins, 10% stop, 60-day cap, 9 bps a side.

| | value |
|---|---|
| trades | 456 |
| mean | **+0.860R** |
| median | **-1.038R** |
| win rate | 28.3% |
| total | +392R |
| worst drawdown | -56.5R |

The median trade is a full stop plus costs. More than seven trades in ten lose, and the average is
carried by a tail: the eight best trades account for **+298.5R of the +392R total**, 76% of everything
the rule has ever earned. Remove those eight and the remaining 448 trades average +0.209R.

The eight are all the same trade, taken in different coins: a twenty-day breakout in January 2021, a
sixty-day hold, in a market where SOL went from 1.84 to 14.09 in sixty days and AVAX from
3.66 to 27.22 over the same sixty. SOL alone accounts for +66R. That is not a strategy finding, it is a description of one bull market.

## Year by year

| year | trades | mean R | total R | win rate |
|---|---|---|---|---|
| 2021 | 66 | +4.161 | +274.6 | 34.8% |
| 2022 | 54 | -0.643 | -34.7 | 11.1% |
| 2023 | 78 | +1.370 | +106.8 | 37.2% |
| 2024 | 101 | +0.716 | +72.3 | 31.7% |
| 2025 | 72 | -0.292 | -21.0 | 22.2% |
| 2026 | 85 | -0.069 | -5.9 | 27.1% |

Excluding 2021 entirely: 390 trades, **+0.301R** a trade. That is the number that should be on the
site, not +0.571R and certainly not +0.860R.

2022, 2025 and 2026 are all negative. Three of the last five years. And 2021 is a third of the
history and 70% of the profit, which means the pooled figure is not an average of anything stable, it
is a mania plus a long flat stretch.

## What this does to the 2025 question

The open research thread was "why did 2025 break the breakout rule". This reframes it. 2025 did not
break the rule: 2025 is what the rule looks like when no market is trending hard. 2021 is the
exception, not the baseline, and the baseline we have been quoting (2021-2026 pooled) blends the two
into a number that describes neither.

The question worth carrying forward is not "why 2025" but "how much of any of this is trend
availability, which we cannot forecast, and how much is the rule". Which is the same conclusion the
regime split reached from a different angle, and it makes the case for trading this at small size
permanently rather than as a probation.

## The short rule

The same reconstruction with the live filter (coin above its own 200dma, BTC below its, close breaks
the 20-day low) gives **16 trades, +0.587R**. Sixteen. It is not a rule with an edge, it is a rule
with a story, and half size is still too much for it.

Note the filter here is applied to engine entries at the entry bar, which is when the live rule checks
it, so 16 trades rather than the 18 the regime-split note quotes. The difference is the window, not
the logic.

## Why this is the argument for the %-based desk

The live ledger has eight trades in twenty days. That is not bad luck: with a minimum commission that
costs a few percent of the account per round trip, a 60% margin cap and a twelve-round-trips-a-month
limit, the desk refuses most of its own signals because a ticket is too small to survive its fees. An account sized to make costs negligible
would have taken roughly fifteen times as many trades over the same period.

That is why the sizing should be R and percent, not kroner: the evidence is in R, the strategy's
behaviour is a distribution with a fat tail, and the only way to observe it is many small independent
bets. An account that small cannot observe it. A paper desk that imitates one is collecting the
wrong data on purpose.

## What this does not say

- It does not say the rule is worthless. A positive mean over 390 trades outside the mania year, with
  a median of -1R, is a trend-following signature: thin, convex, and dependent on position size
  discipline. It says the edge is smaller and rarer than the site has been claiming.
- It does not replace the walk-forward. The walk-forward fits parameters and checks them forward; this
  is the same parameters applied to everything. Neither is forward evidence.
- The stop-through cost is modelled as exactly the stop price. Real fills through a stop are worse,
  and the 2021 tail is where that matters least.

## Next, in order

1. Restate the site's headline numbers on the 2022-2026 window (+0.301R) and say why.
2. Re-run the walk-forward pinned baseline after the restatement, so the gate pins the new claim.
3. Size the live desk in R with a virtual notional account large enough that fees stop deciding which
   signals are taken, and publish only R.
4. Only then go looking for new rules. With a median of -1R, more rules is more sampling noise.
