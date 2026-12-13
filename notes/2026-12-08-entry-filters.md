# Entry filters: where the short rule actually makes money

2026-12-08. Follow-up to `2026-12-08-intraday-trail-test.md`. Exit mechanics topped out at +0.03 to
+0.06R, so this asks the other question: which days should we refuse? All OWN RECORD, minute data
2025-01-01 to 2026-12-08 (1,017,680 bars, zero gaps), fixed exit rule of a 5% stop and a 10-day time
stop so the only thing varying is the filter. Baseline over 677 trades: **+0.076R**.

**In one line.** Prior-day funding is the strongest single filter we have (top fifth +0.40R against
bottom fifth -0.34R), the distance below the 20-day high is second, and the combination is better than
either, though the sample overlaps itself.
## What each observable feature tells us

**Distance below the 20-day high at entry** (negative = below the high)

| fifth | range | n | avgR | win% |
|---|---|---|---|---|
| 1 | -34.1% to -11.6% | 136 | +0.144 | 45% |
| 2 | -11.6% to -7.0% | 135 | **+0.516** | 56% |
| 3 | -7.0% to -4.6% | 135 | +0.031 | 47% |
| 4 | -4.6% to -2.6% | 135 | -0.161 | 44% |
| 5 | -2.6% to flat | 136 | -0.148 | 40% |

Shorting right after a bounce into the high is the worst bucket. The sweet spot is 7 to 12% below it.

**Prior day's summed funding** (Binance BTCUSDT, positive = longs pay shorts)

| fifth | range | n | avgR | win% |
|---|---|---|---|---|
| 1 | -0.03% to 0 | 136 | -0.335 | 33% |
| 2 | 0 to +0.01% | 135 | -0.027 | 44% |
| 3 | +0.01% to +0.02% | 135 | +0.064 | 47% |
| 4 | +0.02% | 135 | +0.283 | 50% |
| 5 | +0.02% to +0.03% | 136 | **+0.397** | 58% |

This is the strongest single signal found. When shorts are paying (negative funding), the short rule
loses; when longs are paying, it works. That is also the intuitive story: crowded longs are the ones
who get liquidated in a slide.

**Prior day's range** was non-monotonic: the quietest fifth lost (-0.154R), the 1.8 to 2.5% fifth made
+0.275R. **5-day return** had no usable shape. **200-day average** barely split the sample at all
(+0.174R below against +0.209R above), which is a warning that the regime filter everyone reaches for
is not doing much here.

## The best combination

Deep below the 20-day high **and** funding positive: n=180, avgR **+0.567**, win 54%, and a pooled
+102R across those trades.
Same distance with funding negative: n=46, avgR -0.234. Near the 20-day high with funding negative:
n=36, avgR -0.553, win 19%. The two features look additive rather than redundant.

## Out of sample, 2019-09 to 2024-12

Found on 2025-2026 and believed in 2025-2026 is how backtests lie, so the same split was run on 1,910
daily sessions the search never touched:

| split | n | avgR | win% |
|---|---|---|---|
| baseline, all days | 1910 | -0.175 | 32% |
| funding > 0 | 1682 | -0.146 | 32% |
| funding <= 0 | 228 | -0.389 | 27% |
| far below 20d high | 637 | -0.139 | 31% |
| near 20d high | 637 | -0.198 | 31% |
| far below high & funding > 0 | 499 | **-0.055** | 33% |

Honest reading: the **sign replicates, the magnitude does not**. Positive funding is consistently the
better half, and the same combination is the least bad again, but shorting across 2019 to 2024 lost
money no matter what, because those were mostly up years for bitcoin. So the filter is a real
improvement in relative terms and not a standalone edge.

## Caveats worth more than the numbers

- **Overlapping windows.** A 10-day hold means 180 "trades" are really about 18 independent episodes
  counted ten times. Treat n as a tenth of what the table says.
- One asset, one venue proxy: Binance spot prices, Binance funding, our venue is a Hyperliquid perp.
- The 2025-2026 window was chosen because that is the data we have, and the filters were chosen after
  looking at it. The out-of-sample run is the only defence, and it only half-defends.
- Funding quintiles are narrow (0 to 0.03% a day), so the difference between buckets is small in
  absolute terms even where R spreads widely.

## What went into the desk

`paper.py` now raises a funding warning on any crypto perp short: if the coin's current 24h funding
is negative it says shorts are paying and quotes the two buckets, if positive it says longs are
paying. Warning, not blocker, because this is one in-sample finding on one asset. Verified on a
throwaway ledger: the trade records `WARN: BTC funding +0.027% per day, longs are paying`.

## What I would not do yet

Not wire the +0.567R combination in as a hard rule, and not raise size on the strength of it. The
honest next step is 15 to 20 closed live paper trades with the funding warning visible, then compare
which bucket they landed in. If the warning is right, the trade log will show it.

## Next test worth running

The same filter on the **long** side, which the backtest said is the stronger side of the rule
(+0.34 to +0.44R). If negative funding predicts good shorts the way positive funding predicts bad
ones, the symmetric statement is that we should be buying when shorts are paying, and that is a much
bigger claim than anything in this note.
