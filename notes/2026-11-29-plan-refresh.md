---
title: Plan refresh after the week-ahead research
date: 2026-11-29
topic: dk-algo-trading
model: goose (interactive session)
run_id: none
confidence: medium
---
## Question
Given the week-ahead research, what changes in the three open paper positions, and what does not.

## Changes made
1. NVDA stop widened from 143 to 138. The name moved 31% in one session this month, so a 5% stop was inside normal noise and would have been hit by volatility rather than by being wrong. The thesis is unchanged, the invalidation is now priced in the name's own terms. (inferred)
2. BTC short thesis updated to include the MSCI event: the deletion of Strategy takes effect at Monday's close, which is a scheduled seller. Added a rule to close early on two consecutive daily closes above 60,000 rather than waiting for the 62,000 stop. (inferred)
3. C25 unchanged. It has no stop by design, its exit is a trend break, and adding a stop now would be curve fitting to one week of calendar risk. (inferred)
4. No new positions this week. The two longs are already the same bet on a soft payrolls print, and adding a fourth correlated position before a data-heavy week is how a small account turns one bad morning into a bad month. (inferred)

## A trade I considered and rejected
- Short MSTR into the MSCI deletion. It is a dated, mechanical flow, which is exactly the kind of edge a bot can exploit.
- Rejected because the reported size of the forced selling is small relative to normal volume: the deletion is real but the flow is not large enough to overwhelm a day of trading. [S1] {ev: "MSCI deleted Strategy Inc. (MSTR) from its indexes effective November 30, but the forced selling looks"}
- Expressed the same idea through the BTC short instead, which already benefits from crypto weakness without taking single-name rebalance risk. (inferred)

## Rules for the week
- No new entries until one of the three closes.
- Thursday evening: refresh consensus for payrolls, re-score all three, and cut risk if the print looks likely to beat.
- Friday 13:30 UTC: no discretionary intervention during the first 30 minutes, that is where the spread widens and the stops get taken.
- Any position that hits its stop or time stop is closed by the rule, not by a discussion.

## Open questions
- Whether Huang's congressional testimony is actually scheduled, and when.
- Whether the payrolls consensus is materially above the 165k prior.

## Sources
S1. Yahoo Finance, "It's Official: Michael Saylor's Strategy Is Out of the MSCI Indexes", https://finance.yahoo.com/markets/stocks/articles/official-michael-saylor-strategy-msci-155722098.html, published 2026-11-12, news.
