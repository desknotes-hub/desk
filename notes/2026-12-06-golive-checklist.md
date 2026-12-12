# 2026-12-06: go-live checklist

So that the day money arrives is a checklist, not a scramble. Ordered by what blocks what.

## Blockers before the first real trade

1. Wallet. A self-custody wallet for the venue, funded with the deposit. I cannot create this and
   should not hold the keys. You create it, I only ever need the address book entry for withdrawals.
2. Real fee schedule. Hyperliquid's base tier is taker 0.045%, maker 0.015% (verified 5 Dec). fomo's
   0.05% per side surcharge is still unconfirmed, so the honest choice is to trade the API directly
   and skip fomo entirely. That halves the round trip to about 9 bps.
3. Venue minimums. Hyperliquid's minimum order value is undocumented in what I have read. One test
   order at 5 USDC settles it before we risk a real size.
4. Deposit route. Moving DKK to USDC has a spread and a fee, usually 0.5-1.5% depending on route.
   That is paid once, so it matters at small size but not at large.

## Sizing once funded

Risk per trade is 10% of equity, stop distances come from the instrument. The margin cap of 60%
binds before the risk limit does at typical crypto stop distances:

| equity | risk per trade | BTC notional at 6.5% stop | margin at 2x | effective risk |
|---|---|---|---|---|
| 1,000 DKK | 100 DKK | 1,540 DKK | 770 DKK (capped to 600) | ~78 DKK |
| 2,500 DKK | 250 DKK | 3,850 DKK | 1,925 DKK (capped to 1,500) | ~195 DKK |
| 5,000 DKK | 500 DKK | 7,700 DKK | 3,850 DKK (capped to 3,000) | ~390 DKK |

Read that as: the cap, not the 10% rule, sets the size until the account is large enough for the
stop distance to be the binding constraint.

## What the evidence actually supports right now

- Two closed trades, +78 DKK. That is not a track record, it is a sample of two. The 15-trade bar
  for drawing conclusions still stands.
- The fail-retest short measures +0.10 to +0.15 average R on ten years of BTC daily bars, with a
  -33% max drawdown at 10% risk. Real but thin.
- The inverted rule, buying a failed breakdown in an uptrend, measures +0.34 to +0.44 R. It is the
  better idea and it is not tradeable in this regime.
- Maker orders cut the round trip from 19 bps to 3 bps, which is a larger and more certain gain
  than any entry rule found so far.

## What I will do on day one of funding

1. One minimum-size test trade, execute and withdraw, to prove the plumbing.
2. Place real stop orders at the venue rather than relying on the 15-minute poll.
3. Keep the paper desk running in parallel for a month, so live results have a control.
