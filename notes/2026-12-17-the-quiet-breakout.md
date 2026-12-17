# The quiet breakout

Half of all breakouts are noise. That is the finding, and it is measurable the day before you trade
one.

Start with what the record actually says. Run the desk's long rule over 1 209 trades on 47 coins since
2022: buy a close above the prior 20-day high, 10% stop, leave on a close below the prior 10-day low or
after 60 days. The median trade loses one R, exactly one stop, and it loses one R whatever you do. The
average is positive, and eight trades out of those 1 209 carry more than the entire total. A rule whose
typical outcome is a loss, and whose average depends on a handful of enormous winners, is a rule where
the interesting question is not "does it work" but "which signals are worth taking at all".

So: is there anything you can see on the signal day that separates the ones that pay from the ones that
do not? One feature was tested, chosen before the result existed, because testing twenty features and
reporting the best one is how people fake an edge. The feature is **how far the signal bar expanded**,
meaning that day's high-to-low range as a multiple of the average range of the twenty bars before it. A
breakout that closes above a 20-day high on an ordinary day is a different event from one that does it in
a violent session. And unlike almost everything else you might measure on a chart, it is known before the
fill.

## Split into quarters, it is monotone

| expansion | trades | mean R | median R | wins | total R |
|---|---|---|---|---|---|
| 0.44 to 1.17 | 302 | -0.204 | -1.038 | 19% | -61.7 |
| 1.17 to 1.52 | 302 | -0.039 | -1.038 | 26% | -11.7 |
| 1.52 to 2.14 | 302 | +0.587 | -1.038 | 28% | +177.2 |
| 2.14 to 15.93 | 303 | +0.577 | -1.038 | 33% | +174.7 |

The bottom half of breakouts loses money outright: 604 trades, about seventy-three R between them. This
was never an edge spread evenly across signals. Half of the desk's signals were the market clearing its
throat.

The second thing in that table is the honest one. The median is minus 1.038R in all four quarters. Even
the best quarter mostly stops out. What changes as expansion rises is not how much a typical trade loses,
it is how often the rule loses at all: 19% winners in the quietest quarter against 33% in the loudest.
That is a filter on frequency, not on size, and it is worth being clear about the difference before
getting excited.

Split at 1.52, where the step happens:

| side | trades | mean R | median R | wins | total R |
|---|---|---|---|---|---|
| quiet, under 1.52x | 603 | -0.120 | -1.038 | 23% | -72.4 |
| expanded, 1.52x or more | 606 | +0.579 | -1.038 | 30% | +350.9 |

## The part that makes it credible is the years

Any split found on a pooled sample is worthless. Mean R, quiet against expanded:

| year | quiet | expanded |
|---|---|---|
| 2022 | -0.527 (111) | -0.641 (96) |
| 2023 | +0.001 (117) | +1.162 (164) |
| 2024 | +0.143 (173) | +1.407 (128) |
| 2025 | -0.144 (118) | +0.209 (81) |
| 2026 | -0.260 (84) | +0.182 (137) |

Expanded beats quiet in four years out of five, and the exception is 2022, a year in which both halves
lose: the filter does not rescue a bear market, it loses slightly less badly while everything falls. That
is the shape you want from a momentum filter. A filter that saved you in 2022 would be a filter to be
suspicious of.

## Then do it properly, on data the choice never saw

The real test picks the threshold on early years and reports the later ones untouched. On 2022-2024 only,
take the cut that maximises mean R while keeping at least a quarter of the trades. That cut is **1.879x**.
Apply it, with no adjustment at all, to 2025 and 2026:

| 2025-2026 | trades | mean R | median R | wins | total R |
|---|---|---|---|---|---|
| every trade | 420 | +0.007 | -1.038 | 25% | +3.0 |
| expanded only | 168 | +0.278 | -1.038 | 26% | +46.6 |
| quiet, dropped | 252 | -0.173 | -0.901 | 23% | -43.6 |

The last two years are flat for the plain rule and positive for the filtered one, on 40% of the trades.
And because every headline on this site excludes 2021, that year makes a clean second check: over 2021 to
2026 the same split gives +0.337R on the quiet 776 trades against +1.072R on the 750 expanded ones. The
direction now points the same way in five years out of six.

## What this does not say

The eight biggest trades are almost all on the expanded side, seven of the eight, so a large part of the
gain is the filter keeping the tail rather than discovering new winners. Whether the ordinary trades
genuinely improve is a separate question, and the movement from 23% to 30% winners is the weaker half of
the evidence.

It is also still in-sample scholarship: the years overlap the rule. Only the 1.879x walk-forward is a
test rather than a description, and even that used data that was in hand when the rule was chosen.

And it is 168 trades. That is a reason to write the result down and go and get more, not a reason to
change a live rule on a Thursday night.

## So the next move is to stop arguing

The desk now logs every signal it sees, including the ones its own gate refuses, along with the expansion
figure at the moment of the signal. Those signals get resolved to R afterwards by the same exits used
above. In four weeks the file either says the expanded half is better forward, or it says this split was
a property of the reconstruction and the honest thing is to drop it in public. Both outcomes are useful,
which is the point of writing the log before the answer exists.
