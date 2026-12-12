---
title: Market refresh, 3 December 2026, and what it does to the trade list
date: 2026-12-03
topic: dk-algo-trading
model: goose (job 20261203-111732 plus own price pull)
run_id: 20261203-111732
confidence: medium
---
## Question
What is actually moving markets this week, and does it change the queued trades or add new ones.

## What the research says
- CONFIRMED: the market is fully pricing a quarter point hike at the 8-9 December FOMC. [S1] {ev: "the market fully pricing in a quarter percentage point interest rate hike when the Fed"}

- CONFIRMED: next Friday's labour market report is the last big data point before that meeting. [S2] {ev: "Next Friday's labor market report headlines economic data ahead of the Fed's"}

- CONFIRMED: October PCE was 3.8% headline and 3.3% core, with Q3 GDP revised to 4.3%. [S1] {ev: "The personal consumption expenditures price index rose by a seasonally adjusted 3.8% annual rate"}

- Data pull, not independently verified: BTC 53,651 (-8.86% day, -24.8% month), NVDA 151.72 (-3.16%), SPY 738.86 (flat), C25 2,038.97 (+0.18%, reported as a record), Novo 293.30 (+3.48%), VIX 20.41 (+11.04%), GLD 335.41 (+1.45%), USO 145.46 (+1.33%), MSTR 83.97 (-1.66%), dollar index 104.87. Source: Yahoo chart API, 3 December about 11:00 UTC.

- LIKELY, from the job note rather than re-sourced here: 24h crypto liquidations were 1.15bn USD with 93% longs, perpetual funding is -0.0077% (about -8.4% annualised), open interest fell 4.28% to 41.17bn, VIX closed 19.26 which is its lowest since 12 November and about 12 points under 20-day realised volatility of 31.42, SKEW is 152.58, one-month implied correlation fell to 14.42, and S&P options price 0.66% for Wednesday and 1.21% into Friday. [L1]

- LIKELY: payrolls forecasts are about 90,000 to 92,000 against October's 165,000, services ISM consensus is 54.6 against 54.5, the FOMC is 9 December at 19:00 UTC, and November CPI lands 10 December, the day after the decision. [L1]

## Decisions taken
1. Keep the queued BTC dip-buy, case strengthened. Negative funding means shorts pay longs, the flush was longs, and open interest fell instead of shorts building. That is squeeze fuel above the price, which is what a reversal trade needs. Entry still gated on a Friday close above 52,000 and payrolls not hot. (inferred from the three positioning bullets above)
2. Cancel the queued momentum short at the 56,000 retest. Shorting when funding is negative means paying carry for the privilege, and with 93% of liquidations already longs the crowd is the wrong way round for a fresh short. The branch was killed by positioning data, not by a stop. (inferred)
3. Do not add an oil or equity trade. Oil is +7.4% on the week and the geopolitical premium is real, but one USO share is about 1,000 DKK, which fails the margin gate at this size. A fourth correlated equity long into payrolls was already rejected and nothing in this research changes that. (inferred)

## The trade the research actually points at
- Cheap optionality into a binary event: realised volatility 31.42 against VIX 19.26, SKEW elevated, and options pricing only a 1.21% move into payrolls. On those numbers payrolls is priced as a small event, which is the most asymmetric thing on the board this week. (inferred)
- I am not entering it. Our fee model charges a minimum per ticket as a share of notional, which is meaningless for options where cost is premium per contract, and no options permission is verified. Recording it as a proposal keeps the ledger honest about what we can actually do.
- If we want it, the shape is a one-week index put, premium capped at 30 DKK or 5% of equity, closed by Friday's close if payrolls is a non-event. Expiry is the risk, not the direction. (inferred)

## Open questions
- Whether a Danish retail account can get options permission at this size, and what the per-contract minimum is.
- Whether the quantum-cryptography story is a one-day flush or the start of a crypto repricing.
- Which way services ISM lands today, and whether a hot print shifts the payrolls consensus.

## Sources
L1. Collection note, 10-topics/dec3-setups/notes/dec3-setups-2026-12-03-1117.md, job 20261203-111732, 2026-12-03, 51 evidence checks passed.
S1. CNBC, "Fed's preferred inflation gauge accelerated to 3.8% in October", https://www.cnbc.com/2026/11/25/pce-inflation-report-october-2026.html, published 2026-11-25, news.
S2. Reuters via Yahoo Finance, "Volatile stock market confronts jobs data, rate view as next tests", https://finance.yahoo.com/markets/stocks/articles/sliding-stock-market-confronts-jobs-110203054.html, published 2026-11-27, news.
S5. Yahoo Finance chart API, daily closes through 2026-12-03 11:00 UTC, data pull, unverified beyond the pull itself.
