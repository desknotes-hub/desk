# Two other families: breakout works long, carry pays, nothing works short

2026-12-08. Everything before this tested a reversal idea. This tests the opposite family (buy
strength) and a directionless one (collect funding), across 15 coins, 2021-01 to 2026-12, daily
bars. All OWN RECORD. Costs 19 bps round trip.

**In one line.** Buying new highs works (+0.57R in sample, +0.15R out of sample), selling new lows
does not (-0.10R), and funding pays longs about 11% a year, which is why shorting is structurally hard.
## Donchian breakout, long: the first rule with a real edge

Enter at the next open when a daily close clears the prior 20-day high, 10% stop, exit when the close
breaks the prior 10-day low or after 60 days. One position at a time.

| coin | trades | win% | avgR | avg days | sumR |
|---|---|---|---|---|---|
| DOGE | 26 | 35% | **+2.166** | 16.9 | +56.3 |
| SOL | 35 | 37% | **+2.078** | 19.9 | +72.7 |
| AVAX | 32 | 28% | **+1.828** | 17.6 | +58.5 |
| SUI | 20 | 30% | +0.904 | 16.6 | +18.1 |
| NEAR | 42 | 19% | +0.747 | 12.2 | +31.4 |
| XRP | 32 | 25% | +0.718 | 18.1 | +23.0 |
| BTC | 33 | 42% | +0.371 | 25.1 | +12.2 |
| ETH | 34 | 41% | +0.188 | 21.0 | +6.4 |
| ENA | 15 | 40% | +0.295 | 13.4 | +4.4 |
| APT | 27 | 15% | +0.138 | 8.9 | +3.7 |
| AAVE | 37 | 24% | +0.040 | 15.2 | +1.5 |
| OP | 30 | 27% | -0.117 | 11.2 | -3.5 |
| LINK | 46 | 24% | -0.235 | 12.0 | -10.8 |
| ARB | 26 | 15% | -0.322 | 10.9 | -8.4 |
| TON | 15 | 20% | -0.563 | 9.5 | -8.5 |
| **pooled** | **450** | **28%** | **+0.571** | | |

That is an order of magnitude better than anything else measured this week (+0.03 to +0.06R for the
short sweeps, -0.136R for the failed-breakdown long). It is the classic trend-following profile: win
barely more than a quarter of the time, make money on the few trades that run.

## Donchian breakout, short: nothing

Same rule inverted, entering on a close below the 20-day low: pooled **-0.103R** over 469 trades, and
only three coins positive. Read alongside the earlier results, selling weakness has now failed in
three independent tests: the fail-retest short, the daily-open short sweep, and the Donchian short.

## Funding carry: the crowd pays about 11% a year

Mean daily funding, annualised, and how often it was positive:

| coin | mean %/day | APR % | % days positive | worst day |
|---|---|---|---|---|
| LINK | +0.0379 | **+13.8** | 91% | -0.46% |
| AAVE | +0.0375 | +13.7 | 86% | -0.70% |
| XRP | +0.0346 | +12.6 | 79% | -0.43% |
| DOGE | +0.0339 | +12.4 | 84% | -1.13% |
| BTC | +0.0311 | +11.4 | 87% | -0.38% |
| ETH | +0.0308 | +11.2 | 86% | -0.53% |
| NEAR | +0.0279 | +10.2 | 79% | -0.70% |
| AVAX | +0.0208 | +7.6 | 70% | -0.73% |
| SUI | +0.0147 | +5.4 | 74% | -0.53% |
| SOL | +0.0026 | +1.0 | 71% | **-17.2%** |

Longs pay, almost every day, in almost every coin. That is the structural reason shorting is hard and
the reason a delta-neutral harvest is the only direction-agnostic idea with a real number attached.

Honest arithmetic on whether we can use it: a harvest needs a spot long plus a perp short, so two
books and two round trips, four legs at 19 bps each, which is 0.76% to enter and leave. LINK at +13.8%
a year nets roughly 13% of the capital committed once that is paid, and the capital has to be counted
on both sides. Real, but the position must survive the worst day (-0.46% for LINK, -17% for SOL). At a
few hundred dollars it is pocket change; at $5,000 to $10,000 it becomes the most reliable line on the
sheet.

## What this changes about the desk

1. **The desk has been short-biased in a market where longs pay and strength persists.** Three tests
   now say the same thing: buying new highs works, selling new lows does not.
2. **The breakout long is the first rule worth wiring into the monitor**, with the caveat that it is
   long-only, needs 10% stops, holds about three weeks, and will lose 7 trades out of 10.
3. **The funding filter stays**, but its role reframes: positive funding is not a reason to short, it
   is evidence that the crowd is long, which is when breakouts continue and reversals fail.
4. **Small caps are where the edge is, and where the risk is.** DOGE, SOL, AVAX and SUI gave the
   biggest numbers and ARB, OP and TON gave the worst. Coin selection matters more than the rule.

## Caveats that could sink this

- 2021-2026 is a rising market, and long-only trend following is exactly what that flatters. The
  out-of-sample defence used earlier does not help here: there is no earlier crypto era with these
  coins. The one honest mitigation is that 7 of 15 coins were negative or flat, so it is not a
  uniform tailwind.
- 10% stops and three-week holds mean few trades per coin per year: 450 trades in five years across
  15 coins is 6 a year per coin. At our size that compounds slowly.
- Daily bars, so intrabar stop fills are optimistic. Minute data exists for BTC only so far.
- Selection risk: I chose 15 coins from Hyperliquid's liquid list, which is a form of hindsight.

## Next, concretely

Test the breakout long on minute data for BTC and SOL (we have SOL to fetch), and check whether the
10% stop can be tightened with an ATR-based stop without losing the edge. If that survives, it goes
into the monitor as a queued rule, paper only, at 10% risk.

## Is there a time to be short? Regime split

Averaging five years answers the wrong question. Every Donchian trade above was tagged with two
regimes at entry: whether the coin itself was below its own 200-day average, and whether bitcoin was.
Same 15 coins, same 10% stop, 2021-2026, daily bars.

**Long, by regime**

| coin below 200dma | market below 200dma | n | avgR | win% |
|---|---|---|---|---|
| yes | yes | 128 | +0.495 | 27% |
| yes | no | 81 | +0.348 | 23% |
| no | yes | 30 | +1.243 | 33% |
| no | no | 157 | +0.363 | 32% |
| **pooled** | | 396 | +0.469 | 29% |

**Short, by regime**

| coin below 200dma | market below 200dma | n | avgR | win% |
|---|---|---|---|---|
| yes | yes | 190 | -0.009 | 33% |
| yes | no | 122 | -0.107 | 31% |
| no | yes | 18 | **+0.857** | 50% |
| no | no | 88 | -0.197 | 24% |
| **pooled** | | 418 | -0.040 | 31% |

## What the regimes actually say

- **Longs were positive in all four cells, including when the whole market was below its 200-day
  average (+0.495R over 128 trades).** That is the uncomfortable finding for the intuition that we
  should stop buying in a falling market: the breakout long did not need a bull market, it needed
  movement. Buying strength in a weak tape still worked because breakouts during a decline are
  often the violent counter-rallies.
- **Shorts were negative in three of four cells, and the one positive cell is narrow**: the coin above
  its own 200-day average while the market is below it, 18 trades, +0.857R. That is "short the last
  thing still standing when the tide is going out". Plausible, thinly evidenced.
- So the fair answer to "there is a time to short" is: **yes, but the data puts it in one specific
  corner rather than a season.** It is a relative-strength collapse setup, not a bear-market switch.

## Operational consequence

The context panel now prints the regime every morning and in `!ctx`: BTC's distance from its 200-day
average plus this exact split, with the sample size attached to the short hint. The desk no longer has
to decide "are we in a bear market" by feel, and it also cannot use "the market is falling" as an
excuse to skip a long signal that the numbers say is fine.

_Re-measured 2026-12-13 on provenance-checked caches: +0.571R over 450 trades, which is the
figure the note above quotes and the one the weekly check now pins.
out-of-sample numbers this desk is sized on were produced the same day as the re-measurement,
so the conclusion stands, but the in-sample figure above should be read as +0.86R. See
`2026-12-12-reproducibility.md`._
