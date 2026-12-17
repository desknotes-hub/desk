# Thirteen instruments, not five

Two changes tonight, both aimed at the same thing: the desk has eight live trades on record after four
weeks, and no amount of careful statistics fixes a sample that small.

**The account is now a virtual notional** (25 000 at 2% risk a trade, six concurrent positions, forty
round trips a month, no minimum-commission penalty), so the gate stops refusing signals for reasons that
have nothing to do with the edge. That is written up in `scrap-the-account-size-in-r`.

**The live universe goes from five instruments to thirteen.** The five were BTC, ETH, SOL, NEAR and XRP.
Added: DOGE, AVAX, LINK, ADA, SUI, APT, ARB and BNB, every one of them a Hyperliquid perpetual whose
`szDecimals` and `maxLeverage` were read off the venue's own `meta` endpoint today rather than guessed,
and every one of them already inside the reconstructed universe, so there is history behind the choice
rather than a hunch that a coin looks lively. Our own leverage cap of 5 applies to all of them whatever
the venue allows.

One thing the venue check caught: **TON is listed as delisted on Hyperliquid.** It is in the
reconstruction (via Binance bars) and it is not tradable on the venue the desk would use, so it stays out
of the live set. A universe assembled from a backtest alone would have quietly included it.

## What this should change, and what it should not

Expected: the breakout rule fires roughly two and a half times more often, because it is the same rule on
two and a half times as many coins. If the signal rate does not rise over the next four weeks, then the
gate was never the constraint and the honest conclusion is that the market has simply been quiet, which
the new `reports/signal_log.jsonl` will show day by day.

Not expected: any improvement in the numbers. More instruments is more sample, not more edge. The
reconstruction says the per-trade mean on 32 coins the rule was never fitted on is +0.197R against
+0.301R on the fitted fifteen, so a wider universe should if anything pull the average toward the lower
figure. That is the right direction for an estimate even when it is the wrong direction for a headline.

## The mismatch this exposes

The front page's "the sheet, today" is a five-instrument watchlist built from Yahoo bars (BTC, ETH, NVDA,
SPY, OMXC25), not the trading universe. The desk now trades thirteen perps and shows five mixed
instruments, two of which (NVDA, SPY) it cannot trade at this size at all. That page is honest about each
row's state and it is the first thing a reader sees, so aligning it with the live set is the next piece
of work rather than a nice-to-have.

## Next, in order

1. Point the state page's sheet at the thirteen instruments the rules actually scan, keeping the index
   levels (SPY, OMXC25, NVDA) as a separate market strip if they are worth keeping at all.
2. Read `reports/sleeve.json` and `reports/signal_log.jsonl` after four weeks: signals seen, signals
   taken, signals refused, and whether the expanded half of the breakouts still leads.
3. Nothing else new until those two are answered.
