# Funding inside the Donchian short: the first short filter with a pulse

2026-12-13, late. The two tests before this one each answered half the question. The regime split showed
the live short rule sits on the only positive short cell, on 18 trades. The out-of-sample funding test
showed funding above zero beats funding below zero on unconditional shorts, while every cell lost money.
Neither tested what would actually change: does prior-day funding sort the trades of the short rule we
trade?

## Result

Donchian short, 15 coins, 2021-01 to 2026-12-01, 469 trades with a funding tag:

| split | n | avgR | win% |
|---|---|---|---|
| all trades | 418 | -0.068 | 31% |
| funding > 0, longs paying | 272 | **+0.053** | 35% |
| funding <= 0, shorts paying | 146 | **-0.292** | 23% |
| funding top third | 140 | +0.180 | 39% |
| funding bottom third | 140 | -0.275 | 24% |

The gap between the two funding states is **+0.345R**, in the same direction as both earlier tests.

## It is not just a regime proxy

Funding is positive when longs are crowded, which is most of a bull market, so the obvious worry is that
this is the 200 day trend wearing a hat. The split survives inside the trend cells:

| own 200dma | BTC 200dma | n | avgR | gap, funding+ minus funding- |
|---|---|---|---|---|
| below | below | 190 | -0.022 | +0.371 |
| below | above | 122 | -0.138 | +0.476 |
| above | above | 88 | -0.246 | -0.002 |

Two cells keep the gap, one does not. Independence is partial, not proven.

## And it holds in the half the filter was not found in

The funding filter's reputation was built on 2025-2026. The earlier years are the honest test:

| window | n | funding > 0 | funding <= 0 | gap |
|---|---|---|---|---|
| 2021-2024, out of sample for the filter | 256 | -0.056 (n=186) | -0.494 (n=70) | **+0.438** |
| 2025-2026, in sample | 213 | +0.101 (n=113) | -0.261 (n=100) | **+0.362** |

Two periods, both directions, four years apart. That is the strongest thing the short side has shown.

## What it is and is not

- It is a **skip**, not a signal. Funding above zero does not make the short rule good (-0.056R to
  +0.101R depending on the period, which is flat). Funding at or below zero makes it clearly bad
  (-0.26R to -0.49R), and that state is 27 to 47% of all trades.
- It does **not** license a change to `rel-weak-short` yet. The live rule's own cell has 18 trades, of
  which 14 had funding above zero. Four observations on the other side cannot validate a filter. Fitting
  a rule to four trades is exactly the failure this desk keeps catching itself in.
- The pooled 469 trades are strong enough to write down, not strong enough to trade.

## Decision

No change to the live book tonight. `rel-weak-short` stays at 5% risk, probation, unfiltered. What the
evidence does support is the next step, which is pre-registered rather than retrofitted:

1. From the next short entry onward, record prior-day funding at entry, in a file that changes nothing
   about how trades are taken.
2. After 15 closed shorts, compare the funding-positive and funding-negative outcomes against the
   numbers above. If funding at or below zero keeps producing the losers, adopt "no new short when
   funding is at or below zero" as a rule, with the forward window as its evidence rather than a
   backtest.
3. If the forward sample disagrees with six years of pooled data, believe the forward sample and drop
   the idea. That has happened here before.

## Method

`funding_regime_test.py`, reading the pinned daily and funding caches, every trade tagged at entry with
the previous day's summed funding, the coin's own 200 day state and BTC's. Fees 19 bps each way, as
everywhere else. Two runs, identical output.
