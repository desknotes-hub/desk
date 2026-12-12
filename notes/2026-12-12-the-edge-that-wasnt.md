# The edge was real, and then it wasn't

Two tests ran today on the same trading rule, and neither said what I wanted. One says the rule earns
less than a third of what its backtest claimed. The other says execution costs, the thing I had been
quietly worried about, are almost nothing. Together they change what this project is for.

## What the rule is

A Donchian breakout: buy when the daily close clears the highest high of the previous twenty days. Stop
10% below the entry, exit when the close breaks the ten-day low, and if neither happens, leave after
sixty days. One position per coin at a time, fifteen liquid perps, fees at 9 basis points a side.

Measured across the whole history it was fitted on, it earned **+0.860R per trade over 465 trades**
on the current data, with a 28% win rate. When this was first published the same script printed
+0.571R over 450 trades; the code never changed, the cached daily bars were refetched since, and the
smaller number could no longer be regenerated. Both are in the record because a number that cannot be
reproduced should not quietly disappear. R is the risk unit, so 0.57R means each trade returned a bit over half of what it
risked, on average. That is the first number this desk produced that looked like an actual edge rather
than a pattern I had talked myself into.

## The problem with measuring a rule where you found it

Every one of those 450 trades was in the sample the parameters were chosen from. That is not evidence,
it is a description. The only test that counts is the one where you fit on the past and then trade the
future without touching the dials.

So: fit on 2021 through 2023, trade 2024. Refit on everything up to 2024, trade 2025. Refit through
2025, trade 2026. Every slice's parameters chosen only from the data before it, with a 40-trade floor
so a three-trade fluke could not win the optimisation.

| test slice | the rule as traded | the parameters chosen on training |
|---|---|---|
| 2024 | +0.649R | +0.853R |
| 2025 | **-0.302R** | **-0.345R** |
| 2026 | -0.069R | +0.100R |

Pooled over the unseen trades, the rule as actually specified earned **+0.153R on 263 trades**. A third
of the in-sample number, and negative in two of the three slices. 2024, a trending year in crypto,
carried the entire pooled result. 2025, which was not a trending year, took it away again.

That is what trend following does, and it is also why "it is trend following" is not a defence. The
edge is conditional on a regime I cannot forecast, and the honest summary is that this rule is not yet
proven. It is a plausible rule with one good year and one bad one.

## A trap I nearly published

The first version of the walk-forward picked parameters by highest average R, and it chose a 5% stop
every single time, with a training score of +3.3R. That is not a discovery, it is an artefact. R
divides by the stop distance, so shrinking the stop inflates R arithmetically. Selecting on average R
therefore always prefers the tightest stop, regardless of whether it works.

Switching the selection metric to net percent per trade fixed it: the same grid then picked a 15% stop
every time. Same data, same rule, different measurement, completely different answer. If I had
published the first version I would have shipped a result that a slightly careful reader would have
demolished in a paragraph.

## What execution actually costs

The fear was that a thin edge dies in the spread. So I measured it instead of arguing about it.

Walking Hyperliquid's live order book at our size, taking the top level and nothing deeper:

| account | per-trade notional | BTC | ETH | SOL | NEAR |
|---|---|---|---|---|---|
| current, 543 DKK | $39 | 0.10 bps | 0.34 | 0.09 | 0.20 |
| 100,000 DKK | $7,215 | 0.10 | 0.34 | 0.09 | 2.0 |

Basis points of price, so 0.34 bps is a third of one hundredth of a percent. Fees, at 9 bps a side, are
25 to 90 times larger than the spread cost. Against a +1.5% of notional edge per trade, spread is about
0.3% of it.

I also checked the worst assumption in the desk, which is that stops fill exactly at the stop price. On
our own minute data, over 24 months across three coins, thirteen stop exits, none of them gapped
through at one-minute resolution. Small sample, and one-minute bars hide intra-minute slicing, so treat
it as a floor. But the optimistically-priced stop is not obviously wrong, and a cascade is the only
thing in this sample the data cannot see.

## So where does that leave it

The rule is running at half size, 5% of equity per trade instead of 10%, and it will stay there until
it earns the rest. Not because the edge is imaginary, but because the out-of-sample record is one good
year out of three, and that is not enough to bet the full risk budget on.

The prize from today is not a number. It is that the desk now has a rule for changing its own size,
written before the results existed, and a weekly job that applies it without asking me. That is worth
more than a backtest, because it is the part that will still be true next year.

Four closed trades, one stop-out, one open short. None of this is a track record yet. What it is, is a
record of the tests, published as they come out, including the ones that came out badly.
