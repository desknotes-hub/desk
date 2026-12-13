# The funding filter, tested on years the search never touched

2026-12-13. The strongest entry filter this desk has found is funding: on a perp, the crowded side pays
the other side every hour, and prior-day funding split forward returns on shorts six coins out of six
when it was first measured. Finding a pattern and believing it in the same dataset is how backtests lie,
so this asks the same question on 2019 to 2024, years the search never touched.

The short answer: **the ordering survives, the level does not.** Shorting when longs pay is consistently
less bad than shorting when shorts pay, in both windows, by a margin that halves out of sample. It is
not a standalone edge on BTC, and it is not promoted on this evidence.

## The test

Unconditional short: at every session, sell the open, 5% stop against the daily high, exit after 10
days or at the stop, 19 bps fee each way. Trades are split by the previous day's summed funding. This
is deliberately *not* the Donchian rule, so it measures the filter and not the pattern.

Two windows, same code, same data source:

- in sample for the filter's reputation: 2025-01 to 2026-11, 661 trades
- out of sample: 2019-09 to 2024-12, 1903 trades

    ~/.venv-chart/bin/python funding_oos.py --source binance --from 2019-09 --until 2024-12

## Out of sample, 2019 to 2024

| split | n | avgR | win% |
|---|---|---|---|
| baseline, all shorts | 1903 | -0.215 | 30% |
| funding > 0, longs pay | 1675 | **-0.187** | 31% |
| funding <= 0, shorts pay | 228 | **-0.418** | 26% |
| funding top third | 979 | -0.179 | 30% |
| funding bottom third | 635 | -0.360 | 28% |
| far below 20d high, funding > 0 | 497 | -0.122 | 32% |
| far below 20d high, funding <= 0 | 138 | -0.462 | 25% |

## In sample, 2025 to 2026

| split | n | avgR | win% |
|---|---|---|---|
| baseline, all shorts | 661 | +0.043 | 44% |
| funding > 0, longs pay | 561 | **+0.104** | 45% |
| funding <= 0, shorts pay | 100 | **-0.299** | 36% |
| funding top third | 221 | +0.301 | 53% |
| funding bottom third | 221 | -0.241 | 34% |
| far below 20d high, funding > 0 | 176 | +0.495 | 52% |
| far below 20d high, funding <= 0 | 45 | -0.252 | 38% |

## What the two tables say together

- **The sign is stable.** Funding above zero beats funding at or below zero in both windows: +0.403R
  apart in sample, **+0.231R apart out of sample**. Top third against bottom third is +0.542R in sample
  and +0.181R out of sample. Three different cuts, same direction, six years apart.
- **The size is not.** The gap roughly halves, which is what a real but small effect does when the
  selection is removed.
- **The absolute level fails.** Every cell in the out-of-sample window loses money, so on BTC, taken
  unconditionally, this cannot be a rule. What it can be is a tilt on a rule that already works.
- **The best-looking in-sample cell is too thin.** "Far below the 20 day high while longs pay" is
  +0.495R in sample on 176 trades and -0.122R out of sample on 497. The second number is the one that
  counts.

## A data-source problem found on the way

`funding_oos.py` predated the cache provenance work and read a Yahoo BTC-USD dump with no recorded
fetch window, so its numbers could not be pinned like every other test this week. It now reads the same
provenance-checked Binance daily cache as the rest, and keeps the old path behind `--source yahoo`
only to show what the switch does. On the identical window: baseline -0.175R on Yahoo against -0.215R
on Binance, funding>0 -0.146R against -0.187R, funding<=0 -0.389R against -0.418R. Every cell moves by
about 0.03 to 0.04R, the ordering does not change, and the conclusion is unaffected. The numbers that
go in the record are the Binance ones.

The old output also printed net sums in kroner. That column is gone: R is the unit, and a mixed-currency
sum on a fixed position size was never a measurement.

## Decision

No change. The funding filter is not added to either live rule. A tilt that changes the size of a loss
by a fifth of an R on six years of data is not worth a new moving part in a rule already at probation.
It does justify the next test: the same split inside the Donchian short rather than on unconditional
shorts, since that is the rule it would be attached to.

Nothing here is in `research_check.py` yet, deliberately: the pinned baselines cover the numbers the
notes quote about the live rules, and a gate that checks a number nobody trades is a false sense of
coverage.
