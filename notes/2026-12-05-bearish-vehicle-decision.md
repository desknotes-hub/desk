# 2026-12-05: which bearish vehicle we can actually use at 648 DKK

confidence: medium (prices and funding are measured; the trade thesis is a judgement)

## What we can measure

- OWN RECORD (Hyperliquid API pull, 13:28): BTC mark 42,124, previous day 52,323. Funding is +0.0000125 per 8h, essentially flat. ETH 1,331, previous day 1,591.
- OWN RECORD (Yahoo daily bars): BTC daily RSI14 is 11.1, the lowest in the two years I pulled, and price is at the two-year low.
- OWN RECORD: BTC is -29% in four sessions and has eight consecutive down weeks.
- CONFIRMED: the Fed is priced at a 94% chance of a HIKE on Wednesday after payrolls of -6,000 [S1] {ev: "more than 94% likelihood of policymakers raising rates by a quarter percentage point"}

## The vehicle problem

- OWN RECORD (gate arithmetic): an equity CFD short on 1 NVDA share is 958 DKK notional, 30 DKK of round-trip minimum commission, 3.1% fee drag on the ticket. To get under the 1% drag cap the ticket needs about 3,000 DKK notional, which is 600 DKK of margin at 5:1, double the 300 DKK cap. Equity shorts are not reachable at our size.
- OWN RECORD: index futures are far worse. One MES contract is roughly 36,000 USD notional.
- OWN RECORD: Hyperliquid has no SPY/QQQ/NVDA market on the core book, so the only proportional-fee bearish instrument we have is a crypto perp.

## Decision

- Do not short BTC at 42.1k with RSI 11. Chasing a -29% move into a two-year low is the trade that gets stopped out by the bounce.
- OWN RECORD: queued trade 7, BTC-PERP short, armed on a failed retest of 46,000, stop 49,000 (above the 5 Dec high), 8% trail, auto re-arm on the same trigger, 10-day time stop. Margin 236 DKK, risk at stop about 23 DKK. It only fires if a bounce fails, which is the version of this idea that has an edge.
- C25 stays, stop 1990. No adds.

## What would change my mind

- If BTC makes a higher low and reclaims 46,000 on a close, the downtrend is over for now and trade 7 never fires, which is the correct outcome.
- If ETF outflows continue and BTC closes below 40,000, the short is late and the next real entry is the first failed bounce, not the breakdown.

## Sources

- S1 https://www.cnbc.com/2026/12/03/stock-market-today-live-updates.html
