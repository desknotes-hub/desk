# Four rule variants, one pass

A morning on the bench: the filter stack, the exits, cross-sectional momentum, and a retest entry, all on
the same 47 coins and the same fee assumption, so every number here is comparable to the plain 20-day
breakout's **+0.230R** over 1 209 trades on 2022-2026. Thresholds and variants were chosen on 2022-2024
and reported on 2025-2026 untouched. `paper/rule_lab.py` does all four.

Baseline for reference: fit +0.349R over 789 trades, holdout **+0.007R over 420**.

## The filter stack holds up

Expansion (already in the sleeve) plus trend alignment, thresholds chosen on the fit years only: expansion
at 1.806x, alignment at nine percent below the 200-day average.

| on 2025-2026 | trades | mean R | median R | wins | total R |
|---|---|---|---|---|---|
| every breakout | 420 | +0.007 | -1.038 | 25% | +3.0 |
| expansion only | 173 | +0.274 | -1.038 | 27% | +47.5 |
| expansion + alignment | **83** | **+0.864** | -1.038 | 30% | +71.7 |

Eighty-three trades is a fifth of the sample, and it carries 24 times the R of the whole thing. Four of the
eight biggest holdout trades survive the filter, which matters: if the gain had come only from keeping the
tail, this would be a concentration artefact. It kept average trades that got better too.

The caveat is honest and large: 83 trades, one holdout window, two thresholds chosen from a screen that
already looked at five years. This is the strongest candidate on the bench and it still needs the sleeve
treatment before it touches a live rule.

## The exits are not where the money is

Same entries, different exit policies, one pass:

| exit | all 1 209 | holdout 420 |
|---|---|---|
| 10-day low, 60-day cap (current) | +0.232 | -0.066 |
| take profit at +3R | +0.160 | +0.153 |
| take profit at +2R | +0.047 | +0.127 |
| 20-day low exit, 90-day cap | +0.129 | -0.043 |
| trail 20% from the high, 90-day cap | +0.038 | -0.068 |
| 10-day low, 120-day cap | +0.020 | -0.402 |

A +3R cap makes the recent window look better and costs the record a third of its total: +193R against
+280R. That is the trade you are making when you cap a tail-driven rule. A +2R cap is worse on both. The
trailing exit, which sounds like the sensible thing, is the second worst thing tested.

Verdict: keep the 10-day exit. The edge is the tail and every exit that truncates the tail removes the
edge.

## Cross-sectional momentum: real, weak, and worth keeping on the bench

**Correction, later the same day:** the numbers below are wrong. The fill was taken at the signal bar's own
open, which is a price from before the ranking existed, and filling at the next open turns every variant
negative (-0.058R for top three overall, -0.187R on the holdout). There is no momentum sleeve. The reasoning
and the corrected table are in "Five more rule shapes, and one correction".

Every Monday, rank the 47 coins by 60-day return, long the top N, same stop, 20-day exit:

| variant | trades a year | all | holdout |
|---|---|---|---|
| top 2 | 98 | +0.070 | +0.067 |
| top 3 | 140 | +0.101 | +0.107 |
| top 5 | 215 | +0.013 | -0.002 |

Top three is the only version that is positive in both windows, at a third of the breakout's mean and
about half its frequency. That makes it a diversifier rather than a replacement: it does not care which
coin breaks out, only which coins are strongest, and it does not go quiet when nothing breaks out. Worth
its own sleeve for that reason alone.

## Retest entries destroy the edge

The idea: wait for price to come back to the broken level inside five days and buy there with a limit
order. Filled 71% of the time. Result: **-0.216R over 857 trades, -0.439R on the holdout, 14% winners.**

The interpretation is uncomfortable and worth writing down. A pullback to the breakout level is not a
discount, it is usually the failure. The trades the rule takes at the break are the ones that never come
back, and by waiting for the ones that do, the strategy selects exactly the wrong subset.

## What this changes

Nothing live, yet. The queue now reads:

1. Filter stack into the sleeve beside the expansion filter, then live if the sleeve agrees.
2. Cross-sectional momentum as its own sleeve, weekly, top three, because it is the only thing tested here
   that did not go quiet in 2025-2026.
3. Nothing on the exits. That question is closed.
4. Still untested: pairs (long strongest, short weakest) and size by drawdown.
