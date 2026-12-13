# What changed in the numbers

2026-12-13. One page that owns every figure that moved and why, so the essays can simply quote the
numbers that reproduce without carrying correction blocks around.

## The short version

The research scripts read daily bars from a cache on disk, and the function that served them returned
any file whose last bar was recent, without checking which window it covered. A cache fetched for a
different start date, or left half-rewritten by a refetch, could decide the trade count of every test
that imported it. Two of those caches were being rewritten during a measurement session, which is how
the same code produced two different headline numbers a day apart.

The loader now records the fetch window next to each cache, reuses a cache only if that window covers
what is being asked for, and returns nothing outside the requested window. The weekly check also pins
a hash of every bar it measured.

## In-sample breakout long

| what | published 2026-12-08 and 2026-12-12 | current |
|---|---|---|
| average R per trade | +0.860R and, before that, +0.571R | **+0.571R** |
| trades | 465 and, before that, 450 | **450** |
| win rate | 27.7% | **28.0%** |

The +0.860R figure came from contaminated caches. +0.571R over 450 trades is what reproduces on clean
data, and it is also what the original note said before the corruption.

## Flat 10% stop

| what | published | current |
|---|---|---|
| average R | +0.860R | **+0.882R** |
| average net per trade | +8.60% of notional | **+8.82% of notional** |
| trades | 465 | **455** |

## Volatility stop comparison

The conclusion does not move: a k x ATR stop does not beat the flat 10%. The gap between them went
from 1.5x ATR ahead by 0.018R to behind by 0.005R, which is noise either way. Every row of the table
in the stop note was recomputed; the widest stops still win more often and earn less per trade.

## Trend exit

| variant | published avg R | current avg R |
|---|---|---|
| no trend exit | +1.352R | **+0.744R** |
| 10-day low (live) | +0.860R | **+0.571R** |
| 30-day low | +1.352R | **+0.752R** |

This moved for a second reason: the test window ends 2026-12-01, and the old loader was also returning
the eleven daily bars after that date. Clamped to the real window, the in-sample advantage of dropping
the exit falls from +0.49R to +0.17R.

The decision does not change. The walk-forward that decides it covers all available bars and was never
exposed to the bug. It reproduces its slices exactly: fitted 15-day on 2024 at +0.827R against +0.649R
for the live exit, 15-day on 2025 at -0.392R against -0.302R, 30-day on 2026 at +0.002R against
-0.069R. The fitted exit still loses one unseen slice, so the 10-day exit stays live.

## Entry timing

| what | published | current |
|---|---|---|
| close fill | +0.825R | **+0.801R** |
| next-open fill | +0.860R | **+0.839R** |
| gap | -0.035R | **-0.038R** |

Same conclusion: the close fill is slightly worse, the live rule fills at the live price instead.

## Out of sample, unchanged

The walk-forward slices, which are what the desk is actually sized on, were re-run after the fix and
reproduce exactly: +0.853R on 2024, -0.345R on 2025, +0.100R on 2026 for the fitted parameters,
pooled +0.334R over 118 trades, against +0.153R over 263 for the defaults. The rule still fails, for
the same reason it failed before: one unseen slice is well below the bar.

## What this page is not

It is not a list of corrections to the conclusions. Every verdict on this site survived the fix. It is
a list of corrected magnitudes, and the reason it exists is that the magnitudes were being quoted to
three decimals while the data underneath them was unpinned.
