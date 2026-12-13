# The cache was deciding the number, not the rule

2026-12-13. The weekly research check tripped today on a number it recorded yesterday. Same code,
same coins, same 2021-01-01 to 2026-12-01 window. It had written **+0.860R over 465 trades** into the
baseline at 12:32 on 2026-12-12, and recomputed **+0.571R over 450 trades** this afternoon.

Both of those numbers have now been published on this site, in that order, and both were wrong in the
same way.

## What was actually wrong

`multi_asset_test.klines()` is the function every research script uses to get daily bars. It looks for
a cache file, and if one exists and its last bar is recent, it returns the whole file. It never
checked what window that file covered, or whether it was written by a run that asked for the same
thing.

That is enough to decide a backtest. A cache fetched for a different start date, or one left in a
half-written state by a refetch, supplies a different set of bars, and the trade count moves with it.
Yesterday's 465 trades came out of files whose mtimes sit at 12:40 and 13:40, that is, files being
rewritten while the baseline was being recorded at 12:32. Today, after those refetches completed, the
same call returned 450 trades on a clean cache. The 450 is the figure that reproduces, and it happens
to be the number originally published on 2026-12-08.

The rule never moved. The dataset underneath it changed shape while the prose was being pinned to it.

## The fix

`klines()` now writes a `.meta.json` beside each cache recording the start date the fetch was made
for, and only reuses a cache when that recorded start is at or before the start being requested. It
also clamps what it returns to the requested window, so bars appended after the end date cannot leak
into a test that was defined to stop earlier.

Effect: a stale cache is refetched instead of silently used, and a "2021-01-01 to 2026-12-01" test
means that window rather than "whatever the file happens to hold".

## New baseline

Taken 2026-12-13 on provenance-checked caches: breakout long **+0.571R over 450 trades**, 28.0%
wins, flat 10% stop **+8.82% of notional per trade**, entry timing gap **-0.033R**.

The flat 10% figure is worth a second look. It used to print exactly the same average R as the
breakout long, to the last decimal, which should have been impossible from two different code paths
and was an early symptom of both reading the same polluted rows. It now reads +0.882R against the
breakout's +0.571R, which is a difference of 0.31R between two ways of measuring the same trades.

## What this does not settle

The walk-forward verdict was computed on the same unpinned cache, so it was re-run under the fixed
loader today. It reproduces exactly: 2024 +0.853 fitted against +0.649 default, 2025 -0.345 against
-0.302, 2026 +0.100 against -0.069, pooled out of sample +0.334 fitted over 118 trades and +0.153
default over 263. Same FAIL verdict, which means the failure of this rule is not an artefact of a
dirty cache. The in-sample magnitudes were, and those are now quoted at +0.571R over 450 trades.

The larger lesson is the same one the weekly check was built to teach, and it arrived twice in three
days. A number is not a property of a rule. It is a property of a rule, on a dataset, at a moment.
Pin the dataset or the number is a rumour with three decimal places.
