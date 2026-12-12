# 2026-12-05: crypto crash and the week the dip-buy reflex failed

confidence: medium-high (market data sourced; trading conclusions are mine)

## Market

- CONFIRMED: The S&P 500 fell 1.47% to 7,297.07 and the Nasdaq dropped 2.37% on Friday, led by AI and chip names [S1] {ev: "fell 1.47% to end at 7,297.07, while the Nasdaq Composite"}
- CONFIRMED: November payrolls showed a drop of 6,000 against expectations of +86,000 [S1] {ev: "November's jobs report, which showed an unexpected drop of 6,000"}
- CONFIRMED: Fed funds futures price a 94% chance of a 25bp rate HIKE on Wednesday [S1] {ev: "more than 94% likelihood of policymakers raising rates by a quarter percentage point"}
- CONFIRMED: Nvidia fell nearly 8% after a report it will delay its 10-Q filing [S1] {ev: "the chipmaker is expected to delay its 10-Q filing"}
- CONFIRMED: US spot bitcoin ETFs had 715.6 million USD of outflows on Thursday, largest since May [S2] {ev: "outflows of $715.6 million on Thursday, their largest since 27"}
- CONFIRMED: The crypto selloff was triggered by the NSA urging a move to post-quantum systems [S2] {ev: "urged national security systems to accelerate their transition to post-quantum"}
- CONFIRMED: Bitcoin has had eight consecutive weekly declines, November its worst month since June 2022 [S3] {ev: "eight consecutive weekly declines through November 29"}
- OWN RECORD: BTC 59,535 (30 Nov) -> 42,375 (5 Dec), -29%. Equity 648 DKK from 500. C25 +3.59%.

## What it taught us

- A dip caused by a new narrative (post-quantum advisory, ETF outflows) is not the same as a dip caused by a bad headline on an unchanged story. The first keeps going.
- Queueing limit orders far from spot is not a strategy. Both BTC branches sat 19-29% above market and neither was ever live. Cancelled 5 Dec.
- No-stop hold on C25 almost paid (2046 vs target 2100) but would have ridden a hawkish Fed and a global risk-off week. Stop added at 1990.
- The NVDA time stop, applied sloppily and two days late, still turned out to be the right exit: 151.72 vs 138.81.

## Open questions

- What is the actual base case for a Dec rate HIKE with payrolls negative? Stagflation pricing. Need to check what that does to the C25 carry thesis for 2027.
- Whether the quantum narrative persists long enough to make BTC shorts the trend trade rather than the counter-trend one.

## Sources

- S1 https://www.cnbc.com/2026/12/03/stock-market-today-live-updates.html
- S2 https://finance.yahoo.com/markets/crypto/articles/bitcoin-falls-50-000-quantum-123600191.html
- S3 https://coinpaper.com/39915/bitcoin-crashes-below-45-000-as-nearly-half-of-its-2026-value-disappears

## Could we have traded the downtrend? (asked same day)

Tested on daily bars, short 0.002 BTC at 59,225.78, qty as actually traded, 19 bps round trip:

| exit rule | exit | net DKK |
|---|---|---|
| what we actually did (manual, 53,591) | 3 Dec | +76 |
| fixed target 52,000 | 3 Dec | +111 |
| 5% trail | 1 Dec, 60,700 | -23 |
| 8% trail | 3 Dec, 54,848 | +58 |
| 10% trail | 3 Dec, 55,864 | +44 |
| 15% trail | 3 Dec, 58,403 | +9 |
| hold whole move to 43,700, no trail | 5 Dec | +212 |
| hold plus 0.0015 added at 52,000 | 5 Dec | +298 |

The lesson is not "trail tighter", it is that every trail wide enough to survive the 3 Dec reflex high
(59,564 intraday) exited before the move, and a trail tight enough to protect the gain was stopped by
noise. What paid was holding a small position through the whole repricing and adding on the break.
That add needs more margin than our 60% cap allows at 2x on 500 DKK, so the real blocker was position
structure, not the monitor.
