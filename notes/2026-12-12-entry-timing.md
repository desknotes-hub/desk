# The live rule enters at the wrong price, and it costs about 0.04R

2026-12-12. The backtest fills a breakout at the next open. `rules.py` fills at the signal close,
because a daily scan at 01:10 cannot travel back to yesterday's open. That is a silent difference
between the rule being measured and the rule being traded, so this measures the difference instead of
hoping it is small. Code: `paper/entry_timing.py`.

Same entry condition, same 10% stop, same 10-day exit, same 60-day cap, 15 coins, 2021-01 to 2026-12.
The only change is the fill price: the signal day's close versus the next day's open. Risk is sized
against each trade's own entry, so the comparison is not a sizing artefact.

| coin | close avgR | open avgR | gap |
|---|---|---|---|
| BTC | +0.357 | +0.466 | -0.109 |
| SOL | +3.311 | +3.396 | -0.085 |
| AVAX | +2.888 | +3.184 | -0.296 |
| NEAR | +1.297 | +1.366 | -0.068 |
| DOGE | +2.304 | +2.326 | -0.022 |
| LINK | -0.278 | -0.268 | -0.010 |
| pooled | +0.825 | +0.860 | **-0.035** |

Negative means the close entry is worse than the open entry, which is the direction you want: the live
book is being conservative relative to the published backtest by about 0.035R per trade, roughly 4% of
the edge. The win rate moves by a tenth of a percentage point, so this is not a hit-rate story, it is a
few trades buying a slightly worse price at a moment when the market has just broken out.

That is worth knowing for two reasons. It means our published numbers are optimistic by a small,
measured amount rather than an unknown one. And it means the fix, if we ever want it, is to run the
scan after the daily close rather than at 01:10, which would let the fill be the open of the next bar
on the same data.

Caveat on the absolute levels: these pooled R values do not match the +0.571 in the breakout note
exactly, because this script loads a 30-day buffer before the window for the lookback and then filters
entries back to the window, which admits a handful of late-2020 and January-2021 trades that the
original run never saw. Only the gap between the two columns is the finding; the levels are window-edge
artefacts and should not be quoted as a new result.

## What was changed as a result

`rules.py` now separates the signal price from the fill price. The signal is still the daily close
(that is what the rule is defined on), but the trade is written at the live price at scan time, fetched
from Binance's ticker, with the stop computed from that fill. Since the scan runs at 01:10, ten minutes
after the daily close, the live price is the closest available thing to the next open the backtest
uses. If the live price is unavailable the code falls back to the close and says so in the log, which
keeps the old conservative behaviour rather than inventing a number.
