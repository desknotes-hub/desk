# What we have found, and what is worth testing next

An inventory, because the pile of half-tested ideas was getting large enough that it was not obvious any
more what had been settled and what had not.

## Already tested, with the verdict

| idea | verdict | where it stands |
|---|---|---|
| Donchian breakout long, 20-day entry, 10-day exit, 10% stop, 60-day cap | the rule the desk trades | +0.301R over 390 trades on 2022-2026, +0.197R on 32 unseen coins, fails its walk-forward |
| Relative-weakness short | live at half of the probation size | thin evidence, 16 reconstructed trades at +0.587R |
| Funding as a filter | ordering holds, level does not | +0.231R between funding buckets, every bucket still loses out of sample |
| Regime split of the short side | answered, unfavourable | the long side pays in all four cells, the short side in one |
| Volatility (ATR) stops | no | +0.878R against +0.860R for the flat stop, at more complexity |
| Trailing exits | no | measured on the same trades, no gain over the 10-day low exit |
| Filling at the next open rather than the close | already in the rule | the gap costs 0.035R a trade, so the rule pays it |
| Equities and indices alongside crypto | parked | a fixed minimum commission per side makes an equity ticket untradeable at this size |
| A 10-day entry instead of 20 | tested tonight, no | 1 811 trades against 1 209, but +0.097R against +0.230R. Half the edge for half again the trades |
| Signal-bar range expansion | the best finding so far | quiet breakouts -0.120R, expanded +0.579R, holds in 5 years of 6 and out of sample on 2025-2026 |

## Tonight's screen: six features, one pass

`feature_screen.py` measures six things on the signal bar, none of them using data after the fill, and
splits each at its own median across 1 195 trades on 47 coins.

| feature | low side | high side | years the high side wins |
|---|---|---|---|
| range expansion | -0.111R | **+0.556R** | 4 of 5 |
| volume vs its 20-day average | -0.100R | **+0.545R** | 4 of 5 |
| distance above the 200-day average | -0.034R | **+0.479R** | 3 of 5 |
| five-day run-up before the signal | +0.110R | +0.335R | 4 of 5 |
| overnight gap | +0.217R | +0.234R | 3 of 5 |
| volatility contraction before the breakout | +0.242R | +0.202R | 1 of 5 |

Read carefully, because six features on five years will produce one or two wins by chance:

- **Expansion is the real one.** It is the only feature that already has a forward check behind it.
- **Volume is probably the same feature wearing a hat.** A wide bar is usually a heavy one. Within the
  expanded half alone, volume still separates (+0.753R against +0.357R), which is interesting but not yet a
  second filter, because the two are measured on the same bar.
- **Trend alignment is the one worth testing next.** Within the expanded trades, being further above the
  200-day average is worth +0.951R against +0.158R. That is a large split on 299 trades a side, and it
  survives in three years of five. The catch is that in a market where almost everything is under its own
  200-day average, this is partly a regime proxy rather than a property of the trade.
- **Volatility contraction is dead.** The squeeze was the hypothesis I most expected to work, and it
  points the wrong way, once, in one year of five.
- **The overnight gap is noise.**

## The queue, in the order I would spend the time

1. **Trend alignment as a second filter**, tested the same way the expansion filter was: threshold picked
   on 2022-2024, reported on 2025-2026, and then only allowed to touch a paper sleeve.
2. **Cross-sectional momentum.** A different family: rank the coins by 60-day return, hold the top few,
   rebalance weekly. It answers a question the desk cannot currently answer, which is whether picking the
   strongest coin beats taking every breakout on every coin.
3. **Exits, done properly.** Take profit at +3R, or a trailing exit on the 20-day low, against the current
   10-day exit. The exits have been touched twice and never swept as a grid on the same trade set.
4. **A retest entry.** Buy the pullback to the broken level instead of the breakout bar. This would cut the
   number of trades, which is the opposite of what the desk needs for sample size, but it might cut the
   number of quiet breakouts at the same time.
5. **Market-neutral pairs.** Long the strongest coin, short the weakest, sized to equal R. The relative
   weakness short is the single-coin version of this and it is the only rule here with a positive
   reconstruction and almost no sample.
6. **Position size by drawdown.** Cut the size when the desk's own curve is in drawdown, restore it after a
   new high. It changes nothing about the rule and everything about the path, and the data to test it
   already exists.

## What I will not do

Add a seventh feature to the screen and keep the best six. The screen exists to generate candidates, and
each candidate has to be tested the way the expansion filter was, on years the choice never saw, or it is
just a story with a number attached.
