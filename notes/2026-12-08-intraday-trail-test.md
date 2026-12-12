# Minute-data test: would a trailing short have ridden the crash?

2026-12-08. All numbers below are OWN RECORD, computed on Binance BTCUSDT 1-minute bars fetched
today: 2026-11 has 43,200 bars and zero gaps, 2026-12 has 11,120 bars to 17:19 UTC, also no gaps.
Stored gzipped in `~/scratch/intraday/BTCUSDT/` and mirrored to the NAS under
`Bibbity Server/intraday/BTCUSDT/`. Fees 19 bps round trip on 0.00075 BTC, adverse move first inside
every minute, so every exit is the pessimistic one.

## The trade we actually hold

Entry short 0.00075 BTC at 46,000, first touch of the level at 2026-12-06 12:31 UTC.

| | |
|---|---|
| lowest print after entry | 45,552 on 2026-12-06 22:51 |
| highest print after entry | 48,767 |
| now (17:19 UTC 8 Dec) | 46,490 |
| distance from our 49,000 stop at the worst point | about 0.5% |

So the position came within half a percent of being stopped before the bounce faded. That is worth
knowing: the stop was not generous, it was barely enough.

| exit rule | exit | when | net |
|---|---|---|---|
| 5% trail | 47,830 | 2026-12-07 05:18 | -10 DKK |
| 8% trail | still open | | -3 DKK |
| 10% trail | still open | | -3 DKK |
| 15% trail | still open | | -3 DKK |
| fixed 6.5% stop | still open | | -3 DKK |
| hold | 46,490 | now | -3 DKK |

A 5% trail would have been clipped on the bounce to 48,767, inside the trail and outside the stop.

## The real question: 37 entry days through the downtrend

Short entered at 00:00 UTC on each day from 1 Nov to 7 Dec, held at most 5 days:

| exit rule | avg net DKK | median | win% | best | worst |
|---|---|---|---|---|---|
| stop 6.5% only | +20 | +12 | 84% | +83 | -21 |
| target 43,700 | +22 | +12 | 86% | +83 | -21 |
| trail 3% | +6 | +1 | 57% | +30 | -9 |
| trail 5% | +11 | +4 | 62% | +56 | -15 |
| trail 8% | +15 | +12 | 81% | +56 | -18 |
| trail 10% | +21 | +12 | 86% | +75 | -22 |
| trail 15% | +19 | +12 | 78% | +83 | -24 |
| hold 5 days | +21 | +12 | 84% | +83 | -18 |

## What this says

- Trailing stops did **not** add money in this regime. Tight trails are strictly worse than holding:
  3% earns +6 against hold's +21, because the path down was full of counter-bounces.
- The only trail that matches holding is 10%, and it matches rather than beats.
- The mechanism is visible in the numbers: win rate falls from 84% to 57% at 3%, so the tight trail
  is converting winners into small losers, not protecting capital.
- The best rule in the sweep is the dumbest one: enter, keep a 6.5% stop, hold five days.
- Consistent with the daily-bar backtest in `2026-12-05-backtest-fail-retest.md`, which found the
  fail-retest short barely positive while the long side was the real edge. Two independent
  resolutions of the same data now agree.

## Caveats, stated plainly

- Binance BTCUSDT spot, not our Hyperliquid perp. Same market, different venue, so minute-level
  path is evidence, not a fill simulation.
- One regime: a 46% decline from 81k to 43.7k. A trail may behave differently in a chop or a grind.
- Adverse-move-first inside each minute. Real fills could be worse on gaps, better on wicks.
- Sample of 37 entries, one asset. Not enough to generalise a rule from.

## What I would do with it

Keep the 6.5% stop, keep the time stop, drop the trail from the short rule. Spend the research effort
on position structure instead: the binding constraints this month were size, the 60% margin cap and
the entry timing, not the exit mechanism.

## Follow-up: stop distance and time stop, 707 entry days

Two years of minute data (2025-01-01 to 2026-12-08, 1,017,680 bars, zero gaps) makes the stop and
time-stop grid testable. Same conventions, short entered at 00:00 UTC every day, R is net profit over
the DKK at risk at that stop distance.

| stop | 2 days | 3 days | 5 days | 10 days |
|---|---|---|---|---|
| 2% | -0.15R | -0.13R | -0.14R | -0.01R |
| 3% | -0.10R | -0.10R | -0.09R | +0.00R |
| 4% | -0.08R | -0.08R | -0.06R | +0.01R |
| 5% | -0.06R | -0.05R | -0.02R | **+0.05R** |
| 6.5% | -0.05R | -0.04R | -0.02R | +0.03R |

Adding the 200-day regime filter barely moves it: best becomes 5% stop / 10 days at +0.06R, and the
number of qualifying days drops from 707 to 586.

### What this changes

1. **The 10-day time stop is right, and shortening it is clearly wrong.** Every 2, 3 and 5-day column
   is negative at every stop distance. Cutting a stuck trade early is the single most expensive habit
   available in this rule. That is now measured on 697 entries rather than assumed.
2. **Our 6.5% stop is not the problem either.** It is within noise of 5% (+0.03R against +0.05R), and
   the wider stop keeps the position smaller in absolute loss. Switching to 5% is defensible, not
   urgent, and should be tested forward rather than adopted on two in-sample years.
3. **The short rule itself is close to zero edge.** Twenty combinations, none above +0.06R, win rates
   of 26 to 48%, negative medians. The positive sums come from a handful of large winners, not from a
   repeatable majority. That is the actual finding: for this rule expectancy is real but small, and it
   arrives in rare lumps.
4. **Implication for sizing and for patience.** A rule that wins 46% of the time needs many trades
   before the average shows, and the median trade losing is not evidence of a bug. It is also the
   reason not to raise risk per trade after a lucky run.
5. Trailing stops: already answered above, they convert this lumpy profile into whipsaw losses. There
   is now no case for a trail anywhere in the short rule.

### What I would change in the desk, concretely

- keep `time_stop_days 10` and stop treating it as a soft guideline
- keep the 6.5% stop; if we want to test 5%, do it on the next live paper trade, one at a time
- no trail on new shorts
- expect roughly 2 losing trades in 3 in R terms, and judge the rule over at least 15 closed trades
- the binding constraint this month was entry selectivity and position structure, not exit mechanics
