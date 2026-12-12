---
title: Danish algo trading setup: broker, tax wrapper, market state, and perps constraints
date: 2026-11-28
topic: dk-algo-trading
model: goose (interactive session, no research job)
run_id: none
confidence: medium
---
## Question
Can an AI agent trade stocks for Jonas, who is resident in Denmark, and how should an "allowance" be structured? Follow-up: what broker, which tax wrapper, what is the market doing now, and what changes if the instrument is perpetual futures rather than shares.

## Definitions and assumptions
- Danish tax resident, retail (not professional), personal account, no company.
- "Allowance" means a funded pot with hard limits, not money owned by the agent.
- Small starting capital is assumed. Leverage is therefore the tempting substitute for capital.

## Key findings

### Broker and API access
- Saxo Bank lets direct retail clients use OpenAPI for personal use, including automated trading on their own account. [S1] {ev: "Direct retail clients of Saxo Bank may use the OpenAPI for personal use."} (sourced)
- OpenAPI carries no extra charge, and market data subscriptions bought in the trading platform also cover the API. [S1] {ev: "OpenAPI is available free of additional charges."} (sourced)
- The simulation environment is free and mirrors live with a simulated $100,000 account; live requires your own app key and OAuth flow, and keys are not shared between environments. [S2] {ev: "The Simulation environment, or demo environment, is a copy of our live environment with a simulated $100,000.-"} (sourced)
- Nordnet has no clean official trading API that I could find. What exists is an unofficial, read-only integration requiring a browser session token. [S3] {ev: "Read-only MCP server for Nordnet portfolio data. Requires a manually extracted Nordnet browser session token"} (sourced, single source)
- That Nordnet token is short-lived and typically expires after a couple of hours. [S3] {ev: "The token is short-lived and typically expires after a couple of hours."} (sourced, single source)
- Saxo is the only Danish retail broker I found with a documented, free path from simulation to live orders. (inferred: from S1 and S2, plus absence of a comparable official API at Nordnet)

### Tax wrapper for shares
- Aktiesparekonto returns are taxed at 17%, against at least 27% for ordinary share income. [S4] {ev: "afkastet på aktiesparekontoen beskattes med 17%, hvor aktieindkomst på din årsopgørelse beskattes med mindst 27%"} (sourced, Skattestyrelsen)
- Deposit ceiling: 174,200 kr for 2026, 179,300 kr for 2027. [S4] {ev: "Loftet for indskud på aktiesparekontoen er 179.300 kr. for kalenderåret 2027 (174.200 i 2026)."} (sourced, Skattestyrelsen)
- Ordinary share income: 27% up to 79,400 kr, 42% above. [S5] {ev: "27 % i skat af de første 79.400 kr., du har i aktieindkomst"} (sourced, Skattestyrelsen)
- Tax reform agreed 12 Nov 2026 would lift the aktiesparekonto ceiling to 514,600 kr at 2027 level over three years. [S6] {ev: "Indskudsloftet på aktiesparekontoen skal over en treårig periode hæves til 514.600 kr. (2027-niveau)"} (sourced, adviser summary of political agreement)
- Same agreement gradually lifts the 27% threshold from 89,600 to 113,300 kr at 2027 level. [S6] {ev: "progressionsgrænsen for aktieindkomst gradvist fra 89.600 kr. til 113.300 kr. (2027-niveau)"} (sourced)
- Not law yet: the implementing bills have not been introduced. [S6] {ev: "De lovforslag, der skal udmønte reformen, er endnu ikke fremsat"} (sourced)
- Design implication: a normal depot is taxed on every realised gain, so a high-turnover strategy can be profitable before tax and lose after it. The aktiesparekonto settles once a year on the change in value, so turnover is tax-neutral and losses inside it reduce the tax base. High turnover belongs on the aktiesparekonto, or nowhere. (inferred: from S4, S5)

### Tax treatment of crypto
- Crypto gains are reported as other personal income, rubrik 20. [S7] {ev: "Du betaler skat ved at skrive gevinst på din årsopgørelse i rubrik 20 (Anden personlig indkomst)."} (sourced, Skattestyrelsen)
- Losses must be calculated trade by trade and cannot be offset against gains on other trades; they go in rubrik 58. [S7] {ev: "Et tab fra en handel med en kryptovaluta kan ikke modregnes i en gevinst fra en anden handel."} (sourced)
- FIFO applies to crypto disposals. [S7] {ev: "Du skal opgøre gevinst og tab efter FIFO-princippet (FIFO = First In First Out)."} (sourced)
- Practical effect: a strategy that wins on some trades and loses on others is taxed on the winners at marginal income tax rates while the losers are boxed off. That is close to the worst possible tax profile for an active strategy. (inferred: from S7)

### Market state, 28 Nov 2026
- Friday close: S&P 500 7,297.49 (+1.6%), Nasdaq Composite 24,129.50 (+2.31%), Dow 50,774.94 (+1.18%). [S8] {ev: "1.6% at 7,297.49, while the Nasdaq Composite gained 2.31% to settle at 24,129.50."} (sourced)
- The Dow posted its biggest weekly advance since October 2022, the S&P 500 its best week since April 2025. [S8] {ev: "former notched its biggest weekly advance since October 2022, while the latter posted its best week since April"} (sourced)
- The rebound followed Jensen Huang being reinstated as Nvidia CEO. [S8] {ev: "Jensen Huang getting reinstated as CEO at Nvidia"} (sourced)
- Earlier drag: AI debt financing worries, signs of capex moderation, and Democratic midterm wins. [S8] {ev: "investors growing concerned about debt financing, signs of moderation in capital expenditures and Democratic"} (sourced)
- October PCE inflation 3.8% headline, roughly double target. [S9] {ev: "The personal consumption expenditures price index rose by a seasonally adjusted 3.8% annual rate"} (sourced)
- Core PCE 3.3%, above consensus. [S9] {ev: "Excluding food and energy, so-called core PCE was 3.3%, the Commerce Department said."} (sourced)
- Market fully prices a quarter-point hike at the 8-9 December FOMC. [S9] {ev: "the market fully pricing in a quarter percentage point interest rate hike when the Fed"} (sourced)
- Q3 GDP revised to 4.3% annualised. [S9] {ev: "rising at a 4.3% annualized rate, according to a revised Commerce Department estimate"} (sourced)
- Denmark and Europe Friday: C25 +1.0%, DAX +0.9%, OMXS30 +1.4%. [S10] {ev: "Aktierne steg fredag: C25 +1,0 %, S&P 500 +1,6 %, DAX +0,9 % og OMXS30 +1,4 %."} (sourced)
- Bitcoin fell below $60,000 on 20 November for the first time since early July, trading at $59,676. [S11] {ev: "Bitcoin price today slipped below $60,000 on Friday, 20 November 2026, for the first time since early July."} (sourced, single source)

### Perpetual futures
- ESMA has stated that derivatives marketed as perpetual futures or perpetual contracts, including leveraged exposure to crypto-assets, fall within the scope of existing CFD product intervention measures. [S12] {ev: "The statement responds to the increased offering of derivatives, often marketed as perpetual futures or"} (sourced, regulator)
- Where they meet the CFD definition, retail access carries leverage limits, a mandatory risk warning, margin close-out and negative balance protection. [S12] {ev: "requirements, including leverage limits, a mandatory risk warning, a margin close-out and negative balance"} (sourced)
- Hyperliquid exposes a documented HTTP API whose exchange endpoint is used to place and manage orders, with a testnet variant. [S13] {ev: "The exchange endpoint is used to interact with and trade on the Hyperliquid chain."} (sourced, official developer docs)
- Unresolved: whether an offshore perp venue is lawfully available to a Danish retail client, and how SKAT classifies perp PnL (crypto asset under S8 or a financial contract). Both decide the real cost of the strategy. (inferred: gap in research)

## Conflicts between sources
- The reform's 2027 progression threshold of 89,600 kr in S7 sits well above the 2026 figure of 79,400 kr in S6. S7 is a 2027 level in an unadopted bill; treat the exact number as provisional.

## Sources
S1. Saxo Bank Support, "Can I use OpenAPI for personal use?", https://openapi.help.saxo/hc/en-us/articles/4416505486481-Can-I-use-OpenAPI-for-personal-use, accessed 2026-11-28, updated 2026-11-09, official.
S2. Saxo Developer Portal, "OpenAPI Environments", https://www.developer.saxo/openapi/learn/environments, accessed 2026-11-28, official.
S3. LobeHub listing, "nordnet-mcp", https://lobehub.com/mcp/hpasic-nordnet-mcp, accessed 2026-11-28, third-party project page.
S4. Skattestyrelsen, "Aktiesparekonto" (17% rate and deposit ceiling sections), https://skat.dk/borger/aktier-og-andre-vaerdipapirer/aktiesparekonto, accessed 2026-11-28, official.
S5. Skattestyrelsen, "Skat skole: Skat på investering i aktier", https://skat.dk/skole/investering/aktiehandel, accessed 2026-11-28, official.
S6. EY Danmark, "Regeringens aftale om ny skattereform", https://www.ey.com/da_dk/insights/tax/regeringens-aftale-om-ny-skattereform, published 2026-11-13, adviser summary of the 2026-11-12 agreement.
S7. Skattestyrelsen, "FAQ: 8 spørgsmål og svar om kryptovaluta", https://skat.dk/borger/aktier-og-andre-vaerdipapirer/skat-paa-krypto-kend-reglerne-saa-du-undgaar-et-skattesmaek/spoergsmaal-og-svar-om-kryptovaluta, accessed 2026-11-28, official.
S8. CNBC, "Stock market today: live updates" (Friday close, weekly performance, Nvidia CEO change, AI sentiment), https://www.cnbc.com/2026/11/26/stock-market-today-live-updates.html, published 2026-11-27, news.
S9. CNBC, "Fed's preferred inflation gauge accelerated to 3.8% in October", https://www.cnbc.com/2026/11/25/pce-inflation-report-october-2026.html, published 2026-11-25, news.
S10. TradeDesk, "Aktiemarkedet i dag", https://tradedesk.dk/marked, updated 2026-11-28 22.35, aggregator.
S11. Invezz via TradingView News, "Bitcoin price today: BTC falls below $60,000", https://www.tradingview.com/news/invezz:3d670cc23094b:0-bitcoin-price-today-btc-falls-below-60-000-for-first-time-since-july/, published 2026-11-20, news.
S12. ESMA, "ESMA reminds firms of their obligations under CFD product intervention measures", https://www.esma.europa.eu/press-news/esma-news/esma-reminds-firms-their-obligations-under-cfd-product-intervention-measures, published 2026-02-24, regulator.
S13. Hyperliquid Docs, "Exchange endpoint" (markdown mirror), https://hyperliquid.gitbook.io/hyperliquid-docs/for-developers/api/exchange-endpoint.md, accessed 2026-11-28, official developer docs.

## Open questions
- Is a perp venue lawfully available to a Danish retail client, and under which licence? What do the large EU-licensed venues offer instead?
- How does SKAT classify perpetual futures PnL: crypto asset (trade-by-trade, no offset, S8) or financial contract? This changes the after-tax expectation completely.
- Does Saxo's OpenAPI permit trading an aktiesparekonto, or only a normal depot?
- What are Saxo's actual commissions, FX spread and minimums for Danish and US shares on a small account?
- What leverage caps apply to crypto perps under the Danish CFD intervention measures specifically?
- What is a realistic minimum viable capital for an end-of-day rules strategy after fees?

## Suggested next research
- Deep job: "Perps for a Danish retail client with small capital in 2026: legal access, venue choice, SKAT treatment, and leverage rules" (5-8 sources, 2 regulator pages, 2 tax pages, 2 venue docs).
- Then: fee and minimum-size comparison on the actual instruments intended, since fees dominate a small account.
