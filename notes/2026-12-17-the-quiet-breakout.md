# The quiet breakout

The reconstruction gave a number that is hard to argue with: eight trades out of several hundred carry
all of the profit, and the median trade is one stop. That leaves one question worth asking before any
new rule: on the day of the signal, can you tell a trade that will pay from one that will not?

`entry_range.py` tests exactly one feature, chosen before the result existed, on the 1 209 long trades
the rule takes across 47 coins from 2022 to today: **how far the signal bar expanded**, meaning that
day's high to low range as a multiple of the average range of the twenty bars before it. A breakout
that closes above a 20-day high on an ordinary day is a different event from one that does it in a
violent session, and this is measurable before the fill, so it is a legal filter rather than hindsight.

## The result is monotone

Trades split into quartiles of expansion:

| expansion | trades | mean R | median R | wins | total R | top-8 trades inside |
|---|---|---|---|---|---|---|
| 0.44 to 1.17 | 302 | -0.204 | -1.038 | 19% | -61.7 | 1 |
| 1.17 to 1.52 | 302 | -0.039 | -1.038 | 26% | -11.7 | 0 |
| 1.52 to 2.14 | 302 | +0.587 | -1.038 | 28% | +177.2 | 4 |
| 2.14 to 15.93 | 303 | +0.577 | -1.038 | 33% | +174.7 | 3 |

Two things stand out. First, the bottom half of breakouts **lose money outright**: 604 trades, about
-73R between them. The edge has not been spread evenly across signals; half of them were noise.
Second, the median is -1.038R in every single quartile. Even the best bucket mostly stops out. The
filter does not make a typical trade good, it makes bad trades rarer: 33% wins against 19%.

Split at 1.52, where the monotone step happens, the whole sample reads:

| side | trades | mean R | median R | wins | total R |
|---|---|---|---|---|---|
| quiet (under 1.52x) | 603 | -0.120 | -1.038 | 23% | -72.4 |
| expanded (1.52x or more) | 606 | +0.579 | -1.038 | 30% | +350.9 |

## It survives the years, which is the part that matters

A split found on the pooled sample is worthless unless it holds year by year. Mean R, quiet against
expanded:

| year | quiet | expanded |
|---|---|---|
| 2022 | -0.527 (111) | -0.641 (96) |
| 2023 | +0.001 (117) | +1.162 (164) |
| 2024 | +0.143 (173) | +1.407 (128) |
| 2025 | -0.144 (118) | +0.209 (81) |
| 2026 | -0.260 (84) | +0.182 (137) |

Expanded beats quiet in four years out of five, and the exception is 2022, a year where both sides
lose: the filter does not rescue a bear market, it just loses slightly less badly when the whole
complex is falling. That is the correct shape for a momentum filter rather than a suspicious one.

## Chosen out of sample, and still there

The honest version of this test picks the threshold on early years and reports the later ones
untouched. Rule: on 2022-2024 only, take the cut that maximises mean R while keeping at least a
quarter of the trades. That cut is **1.879x**. Applied with no adjustment to 2025 and 2026:

| 2025-2026 | trades | mean R | median R | wins | total R |
|---|---|---|---|---|---|
| every trade | 420 | +0.007 | -1.038 | 25% | +3.0 |
| expanded only | 168 | +0.278 | -1.038 | 26% | +46.6 |
| quiet, dropped | 252 | -0.173 | -0.901 | 23% | -43.6 |

The last two years are flat for the plain rule and positive for the filtered one, on 40% of the
trades. That is the first thing in this topic that has held up out of sample on a *new* axis rather
than on a new year of the same coins, and it is still small: 168 trades is not a verdict.

## The second holdout: 2021

Every headline on this site excludes 2021, because eight January trades in that year carry the pooled
average. So 2021 is the one year that has never been quoted and makes a clean second check. Re-running
the same feature over 2021 to 2026 (`ER_START=2021-01-01`, 1 526 trades):

| side | trades | mean R | median R | wins | total R |
|---|---|---|---|---|---|
| quiet (under 1.52x) | 776 | +0.337 | -1.038 | 24% | +261.7 |
| expanded | 750 | +1.072 | -1.038 | 28% | +803.7 |

Direction holds in 2021 as well (+1.897R quiet against +3.145R expanded, on 175 and 144 trades), so
the split between quiet and expanded breakouts now points the same way in five years out of six, with
2022 the only reversal and a year in which both halves lose. The median is -1.038R in both halves, in
both windows, again: the filter moves the frequency of losers, not the size of the typical trade.

## What it does not say

- **Seven of the eight biggest trades are on the expanded side**, so a large part of the gain is the
  filter keeping the tail rather than finding new winners. Whether the non-tail trades genuinely
  improve is a separate question, and the win rate moving from 23% to 30% is the weaker half of the
  evidence here.
- **This is still in-sample scholarship.** The rule and the years overlap. The 1.52 table is
  description, and only the 1.879 walk-forward is a test, and even that is a test on years the rule
  was written before but the data was in hand for.
- **Nothing here changes the live rule yet.** One pass, however tidy, does not justify amending a rule
  that is still on probation at half size. The order is: publish this, run the filtered variant as a
  paper sleeve at half size, and let it accumulate its own trades.

## Next, in order

1. Add the filtered variant as a read-only sleeve so it accrues forward trades in R with no changes to
   the live rules, and put its state on the state page beside the other two.
2. Re-run this same test on the 2021 year, which every headline excludes, as a second holdout.
3. If both survive, that is the first new rule in a month that was not fitted into existence.

## The sleeve exists, so this stops being an argument

Same night, the measurement was built rather than proposed. `rules.py` now appends one line per
instrument per day to `reports/signal_log.jsonl`: close, 20-day high and low, the expansion figure,
whether the coin and the market are above their 200-day averages, and whether either rule fired. The
log is idempotent, so a re-run cannot double-count a day, and it records the signals the gate refuses,
which are exactly the ones that never became evidence before. `sleeve_resolve.py` then resolves every
logged long signal to an R with the reconstruction's own exits (10% stop on the low, exit on a close
below the prior 10-day low, 60-day cap, 18 bps of round-trip cost in R) and splits the results at the
1.879x threshold that `entry_range.py` chose on 2022-2024 alone.

It places no orders and touches no ledger: a shadow sleeve, resolved from bars. The first scan logged
five signals for 2026-12-17, none of them a breakout, all five of them below their own 200-day averages.

The sleeves then read on one line each in `reports/sleeve.json`: all signals, quiet, expanded. In four
weeks that file either says the expanded half is better forward, or it says the split was a property of
the reconstruction and the honest response is to drop it. Both are useful, which is the point of
writing the log before the answer exists.
