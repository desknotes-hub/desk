# Thirty-two coins it was never fitted on

Jonas asked for more price data. The cheapest honest way to get it is not another rule, it is more
instruments: a Donchian breakout has no parameters that know which coin it is looking at, so pointing
it at coins the desk never traded is a real test of whether +0.301R is a property of the rule or of
those fifteen symbols.

`expand_universe.py` runs exactly the reconstruction code (`walk_forward.run`, 20-day high entry,
next-open fill, 10% stop, 10-day low exit, 60-day cap, 9 bps a side, one position per coin) over
**32 coins that were never in the universe**, all listed before 2022, over the same **2022-01-01 to
today** window the headline quotes. None of them was chosen for behaviour; the filter was listing date.

| group | coins | trades | mean R | median R | wins | total R | worst DD |
|---|---|---|---|---|---|---|---|
| never fitted | 32 | 819 | +0.197 | -1.038 | 26% | +161 | -91.1R |
| the fitted fifteen | 15 | 390 | +0.301 | -1.038 | 27% | +117 | -55.4R |

The sign survives, the size does not. +0.197R is 65% of the fitted figure, and it is measured on twice
the sample: 819 trades against 390. The median is identical to three decimals, minus one stop, because
that is what the rule does most of the time on any coin.

By year, on the never-fitted set:

| year | trades | mean R | total R | wins |
|---|---|---|---|---|
| 2022 | 153 | -0.557 | -85.3 | 11% |
| 2023 | 203 | +0.413 | +83.8 | 34% |
| 2024 | 200 | +0.663 | +132.6 | 31% |
| 2025 | 127 | +0.165 | +21.0 | 23% |
| 2026 | 136 | +0.066 | +8.9 | 26% |

Same shape as the fitted fifteen: 2022 is a rout, 2023 and 2024 pay, 2025 and 2026 go roughly flat.
The two groups disagree on 2025 (fitted -0.292R, unseen +0.165R), which is what five to seven dozen
trades a year per group will do. That disagreement is the honest precision of this whole exercise.

## The tail is not a 2021 story, it is the rule

The unwelcome number is the concentration. Sort the 819 trades and the eight best carry **108% of the
total**: take them out and the remaining 811 trades lose about 12R between them. The fitted fifteen are
worse, at 141%. So the earlier finding was not "2021 was lucky". It is that a trend-following rule with
a 26% hit rate earns its living from a handful of trades per several hundred, and the mean is a bad
summary of a typical trade. The median says what a typical trade is: one stop.

That has three consequences worth writing down:

1. **A percentage system is the right one**, because the mean is carried by a few enormous winners and
   any fixed-size scheme that dies before them never sees them. Two percent risk per trade on a virtual
   notional, as set today, survives the sequence at 26% wins.
2. **Drawdown is understated by the headline, and I first got the arithmetic wrong here.** The unseen
   set's worst stretch is -91R. At 1% risk a trade that is -91% of the notional; at a quarter of a
   percent, -23%. An earlier version of this note said 2% risk was "roughly an 18% peak-to-trough", which
   is the figure for 0.2%. The correct reading is in `risk-is-a-unit-not-a-balance`, and the desk's size
   was set from it.
3. **Do not tune on this.** These are new coins on old years. They make the estimate better, they do not
   make the rule forward-tested. 2026 is the only year here that came after the rule was written, and it
   earns +0.066R.

## What changes on the site

The record page keeps its reconstructed table and gains this second universe beside it, with the same
warning: in-sample, not forward evidence. `research_check.py` pins `universe_expansion.json` too, so if
either universe stops reproducing, the weekly check fails rather than the sentence quietly ageing.

## Next, in order

1. Count the signals the live desk takes at six positions for four weeks. If the count does not rise,
   the gate was never the constraint.
2. Test the concentration directly: is the entry-day range a filter on which of the eight big ones you
   catch, or is it luck? That is answerable with the bars already cached.
3. Then, and only then, a new rule.
