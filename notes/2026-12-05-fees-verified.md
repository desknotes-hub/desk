# 2026-12-05: what the perp fee actually is

confidence: high on the Hyperliquid base rate, medium on the fomo surcharge stacking on top

Our whitelist has carried "19 bps round trip" as an assumption since 29 November. Part of that is
now checkable against the venue's own docs rather than my arithmetic.

- CONFIRMED: Hyperliquid perps charge a base taker fee of 0.045% and a maker fee of 0.015% at the lowest volume tier [S1] {ev: "0 0.045% 0.015% 0.0270% 0.0090% 0.0315% 0.0105%"}
- CONFIRMED: fees are set by rolling 14 day volume and assessed daily in UTC, so the tier is not fixed for life [S1] {ev: "Fees are based on your rolling 14 day volume and are assessed at the end of each day in UTC"}

## What that means for the ledger

- OWN RECORD: 19 bps round trip = 0.045% taker twice (9 bps) plus the 0.05% per side fomo
  surcharge (10 bps). The Hyperliquid half is now verified; the fomo half is not, and if we trade
  the API directly instead of the app the ticket cost halves to about 9 bps.
- OWN RECORD: maker orders at 0.015% would cut a round trip to about 3 bps, which is the single
  cheapest change available to us. It also means our limit-order discipline is worth more than
  any entry signal we have found so far.
- OWN RECORD: this does not change any open or queued trade. It changes what a strategy has to
  earn to be worth running.

## Sources

- S1 https://hyperliquid.gitbook.io/hyperliquid-docs/trading/fees
