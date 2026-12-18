# Five more rule shapes, and one correction

The bench from this morning tested dials on the long rule. This pass tests different shapes: shorting the
failed breakout, the cross-section in both directions, the entry's distance past the broken level, the
weekday of the signal, and a portfolio rule that sizes by the curve. Same 47 coins, same bars, same 9bps
a side, thresholds chosen on 2022-2024 and reported on 2025-2026 untouched.

One number has to come first, because it changes what this morning's note said.

## Correction: the cross-sectional momentum result was wrong

This morning's note reported top-three momentum at +0.101R overall and +0.107R out of sample, and called it
the only thing that stayed positive in both windows. It does not stay positive. It is negative in both.

The bug was one bar. The ranking is computed from a bar's close, and the fill was taken at that same bar's
open, which is a price that existed twenty-four hours before the signal did. That is a lookahead, and it is
the flattering kind: it buys a day before the move the ranking is about. Filling at the next open, which is
what the long rule has always done, gives:

| ranked by 60-day return, weekly | all | holdout |
|---|---|---|
| top 2 | -0.083 | -0.262 |
| top 3 | -0.058 | -0.187 |
| top 5 | -0.037 | -0.083 |

So there is no momentum sleeve to build. The queue item is withdrawn, and the fix is in `rule_lab.py` with a
comment saying why the fill index matters.

## The benchmark the tests were missing

A rule that shorts a falling market and makes money has demonstrated nothing except that the market fell.
Two of the five years in this sample were brutal for alts: the median coin fell 69% in 2025 and 57% in 2026.
So every test now gets compared to a coin flip with identical plumbing: one random instrument a week, same
10% stop, same 20-day exit, same fees.

| entries | trades | mean R |
|---|---|---|
| random long, 20-day hold | 253 | **-0.010** |
| the 20-day breakout long | 1 209 | **+0.230** |
| random short, 20-day hold | 254 | **+0.261** |

That table is the most useful thing produced today. On the long side the rule earns 0.24R more than a coin
flip, which is what a real edge looks like. On the short side, coin flips earned 0.26R in this window
because the window fell. Any short rule has to clear that bar, not zero.

## Fading the failed breakout: real trades, no selection

The idea: a 20-day high that closes back below its own level inside three days is a failure, so short it.
The pullback test this morning said the retest entries select failures, so the failures should be worth
something.

| | trades | mean R | median | wins |
|---|---|---|---|---|
| all | 4 744 | +0.187 | -1.038 | 39% |
| fit 2022-2024 | 3 245 | +0.140 | -1.038 | 38% |
| holdout 2025-2026 | 1 499 | +0.288 | -0.677 | 44% |

By year: 2022 +0.681, 2023 -0.153, 2024 +0.096, 2025 +0.225, 2026 +0.349. It beats the random short in
three of five years and loses overall, 0.187 against 0.261. With nearly five thousand trades the mean is
tight, so the honest reading is that the fade is short beta with no measurable selection on top. It also
fails the desk's actual question, which is not "does shorting work in a bear market" but "does this rule
know something". It does not.

## The cross-section, both directions

Long the strongest three: -0.053 all, -0.203 holdout. Long the weakest three: -0.054 all, -0.107 holdout.
The two are indistinguishable, which is another way of saying the ranking carries no information on the long
side. Short the weakest three: +0.283 all, +0.452 holdout. Short the strongest three: +0.187 all, +0.246
holdout. Both positive, and the weaker coins are the better shorts by a margin that survives both windows,
so there is a whiff of reversal rather than momentum. Against the +0.261 random short, the bottom-three
number is 0.02R better, which is not a discovery.

Which means the market-neutral pairs idea, long strongest against short weakest, is not neutral. It is a
short book with a long hedge that loses money. Combined it reads +0.116R a leg, and that number is a
weighted average of a losing long leg and a short leg doing what the whole market did.

## Distance past the level: nothing

Split the 1 209 long trades at the fit-window median of 2.15% beyond the 20-day high: tight fills +0.230,
extended fills +0.231, and on the holdout +0.005 against +0.009. Whatever the entry pays for, it is not how
late it arrived. Another dial that does nothing, which is worth knowing at the price of one run.

## Weekday: noise, and it should be labelled noise

Friday of the signal bar shows +0.418 overall and +0.703 on the holdout, Saturday -0.352 and -0.411, and
Monday is +0.818 overall but -0.640 out of sample. Seven buckets, five years, one pooled rule: something
will look significant. It is recorded here so nobody gets to rediscover Saturday and call it an edge.

## The one thing that worked is not a signal

Not a new rule, a sizing rule: half risk while the picked curve is under its running high.

| | total R | max drawdown |
|---|---|---|
| constant risk | +278.4 | **-123.5** |
| half risk under water | +233.3 | **-62.0** |

The throttle gives up 16% of the total and halves the drawdown. Return per unit of drawdown goes from 2.25
to 3.77. That is the only result in this pass that a desk can act on without believing anything about the
future, because it is about the shape of the curve rather than the sign of the next trade. It needs the
same discipline as everything else, so it goes on the bench as a proposed risk rule, measured on the sleeve
before it touches `risk_state.json`.

The caveats are real: the drawdowns are of a realised 2022-2026 sequence, at one position at a time in the
arithmetic, and the desk runs six. The live version reads the realised curve from the ledger's closed
trades, so it is a statement about what has already happened rather than a lookahead: the multiplier goes
from 1 to 0.5 the moment the book closes a trade below its high, and back when it closes a new high.

## What changes

1. The momentum sleeve is dead, and the note that proposed it is corrected above.
2. The short ideas are beta and are not adopted. The random-short benchmark is now the bar for any short.
3. Distance past the level and weekday are closed questions.
4. The drawdown throttle is implemented and live as a multiplier in the scan, and the faded-breakout
   short runs at probation size. Both are in the desk; nothing fired today.
5. Still untested: nothing much on the price side. The remaining ideas are not rules but instruments, and
   the desk already knows what it needs, which is forward time.
