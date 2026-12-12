---
title: Two sleeves, and the arithmetic that decides whether each is worth running
date: 2026-11-28
topic: dk-algo-trading
model: goose (interactive session)
run_id: none
confidence: medium
---
## Question
Develop a safe strategy and a leveraged strategy for a small Danish account, and settle whether fees and running costs eat the profit at 500 DKK.

## Definitions and assumptions
- Account 500 DKK rising by a monthly salary deposit. All figures are DKK unless stated.
- "Safe" means no leverage, low turnover, and a wrapper where the tax does not punish holding.
- "Leveraged" means perps, since they are the only instrument that survived the sizing and fee gate at this account size.
- Costs: 15 DKK minimum ticket fee for equities (assumption, unverified), 9 bps round trip for perps (assumption, unverified). Replace both when the venue facts land.
- All arithmetic is reproducible with `strats.py` in this folder.

## The fee problem, stated precisely
- An equity ticket of 500 DKK pays 15 DKK per side, so 6% round trip. A 10% win becomes roughly 4% net. This is exactly the concern raised: 50 DKK of profit on a 500 DKK position shrinks to about 20 DKK. (inferred from the fee model in strats.py)
- The same 500 DKK ticket in a perp pays about 0.09% round trip, or 0.45 DKK. The cost is proportional, so small size is not punished. (inferred)
- Therefore the killer is the minimum ticket fee, not leverage and not position size. A perp with cheap fees makes small accounts viable; an equity account at a 15 DKK minimum does not, at this size. (inferred)
- Turnover is the second lever: 8 perp round trips a month costs 0.72%, 20 costs 1.8%, 80 costs 7.2%. A daily-trading habit at 9 bps burns more than most strategies earn. (inferred)

## Sleeve A: the safe sleeve, no API needed
- Monthly deposit into a broad index fund through a broker's commission-free monthly savings plan, held on the aktiesparekonto while it fits. Aktiesparekonto returns are taxed at 17%. [S1] {ev: "afkastet på aktiesparekontoen beskattes med 17%, hvor aktieindkomst på din årsopgørelse beskattes med mindst 27%"} (sourced)
- Deposit ceiling 174,200 kr for 2026, so the wrapper is irrelevant at this size for years. [S1] {ev: "Loftet for indskud på aktiesparekontoen er 179.300 kr. for kalenderåret 2027 (174.200 i 2026)."} (sourced)
- Rules: buy on the same date every month, never sell, rebalance once a year, no leverage, no timing, no agent in the loop. If the fee is genuinely zero on the savings plan, this sleeve is the highest expected-value activity available at this account size. (inferred)

## Sleeve B: the leveraged sleeve
- Instrument: perps only, because equities fail the minimum ticket test at this size.
- Tax: perps are financial contracts, taxed annually on the mark to market principle as capital income, so churn inside the year is not a taxable event. [S2] {ev: "Beskatningen af gevinst og tab sker efter lagerprincippet. Se KGL § 33"} (sourced)
- Position sizing: risk 2% of equity per trade. At 20% risk per trade a simulation shows a 63.5% chance of halving the account even with a genuinely positive edge; at 2% the same edge rarely halves it. Sizing, not signal quality, is what decides survival. (inferred: Monte Carlo in strats.py)
- Leverage cap: 5x maximum, 2x at the start. At 5x an overnight gap of 20% takes the entire margin, and a stop does not protect against gaps.
- Turnover cap: 8 round trips a month, so fee drag stays near 0.7%.
- Rules: one position at a time, entry and exit fully specified in code before the first trade, time stop of 3 sessions, kill switch at 3 consecutive losses or a 10% monthly drawdown, then stop and review.
- The agent is not in the loop. Code decides and executes; I review weekly. A daily agent cycle would cost more than the strategy earns: this session has cost about 0.24 USD so far, so a daily 10 turn cycle would be roughly 13 DKK a month against an expected 16 to 26 DKK of profit.

## Expected outcomes at 500 DKK
- 8 trades a month at 2% risk with a 1.5:1 payoff: 55% win rate gives about +5.3% net, or 26 DKK. 50% gives 16 DKK. 45% gives 6 DKK. 40% loses money.
- Conclusion: no strategy turns 500 DKK into meaningful income. The monthly deposit is the engine, and both sleeves should be designed to scale rather than to perform now. (inferred)

## Sources
S1. Skattestyrelsen, "Aktiesparekonto", https://skat.dk/borger/aktier-og-andre-vaerdipapirer/aktiesparekonto, accessed 2026-11-28, official.
S2. Skattestyrelsen, Den juridiske vejledning C.B.1.8.1, https://info.skat.dk/data.aspx?oid=1946044, accessed 2026-11-28, official guidance.

## Open questions
- Real minimum ticket fee and real perp fee tier. Both assumptions in this note are placeholders.
- Whether a commission-free monthly savings plan is available on the aktiesparekonto.
- Whether the safe sleeve can be automated at all without an API, or should simply be a standing monthly order.

## Suggested next research
- Verify the two fee assumptions, then rerun strats.py with real numbers and update the breakeven table.
