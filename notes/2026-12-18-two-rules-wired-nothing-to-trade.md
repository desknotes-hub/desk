# Two rules wired, nothing to trade

The second bench left one candidate and one dead short idea. Both are now in the desk, and the market has
nothing to say about either today.

## What went in

**The throttle.** `curve.py` reads the closed book's R straight from the ledger, in the order the trades
closed, and returns a multiplier: half size while the cumulative R sits below its running high, full size
once a trade closes a new high. `rules.py` applies it to every strategy's own `risk_pct` before sizing, and
the scan line now prints the multiplier with both numbers in R. Today that line reads +0.21R against a high
of +0.99R, so every order would go in at half of an already small size.

That is a real cut and it is the point. The measured version of this rule halves the reconstructed
drawdown (-123.5R to -62.0R) for 16% of the total R, and the honest way to run it is to actually be smaller
while the book is behind, not to say you would have been.

**Rule C, the faded-breakout short.** A 20-day high broken in one of the last three bars, and a close back
below that level. 10% stop, cover on a close above the prior 10-day high, 20-day cap. It enters at the live
price after the close, which is the fill the rest of the desk uses.

It runs at probation size, a quarter of a percent, and its own thesis text says why: 4 744 reconstructed
trades at +0.187R is a positive number attached to a rule that a random short beat in the same window
(+0.261R). This is short beta with a mechanical trigger, and it goes in to accrue a forward sample rather
than because the backtest settled anything. If a reader disagrees with running it at all, the disagreement
is with the label, not with the number.

The gate rated a real fade order executable: 62.5 units of SUI-PERP at 2x, margin 145 of the virtual
notional, no blockers. The row was then cancelled with the reason recorded, because a wiring test is not a
signal and the ledger should not contain a position that nothing asked for.

## What did not go in

The mirror. If shorting the failed breakout works, buying the failed breakdown should work too, so it got
the same treatment: a 20-day low taken out and then a close back above it. Result: **+0.008R over 5 264
trades, +0.224R on the fit years, -0.222R on the holdout.** Nothing, twice over.

That result is the useful one. The fade's positive number comes from a window in which the median altcoin
fell 69% and then 57%, and the moment the pattern is pointed the other way it stops paying. The short ideas
on this bench are the weather, not a forecast.

## Why there are no trades today

Sixteen instruments, one scan, zero signals. Every one of them closed below its 20-day high by a wide
margin, from ARB at 13% under to NEAR at 34% under, and not one broke a high or a low in the last three
bars. A breakout rule with nothing breaking out is doing its job by waiting; the fade rule needs a breakout
to fail before it has anything to short, and in a market that is already down there is nothing left to fail.

The desk will take the trade when the pattern appears. What it will not do is widen the definition until
something qualifies, because that is how a record stops meaning anything.
