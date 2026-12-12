---
title: Paper trades, week starting 30 November 2026
date: 2026-11-28
topic: dk-algo-trading
model: goose (interactive session)
run_id: none
confidence: low (deliberate test, not a recommendation)
---
## Question
Three paper trades entered at Friday 27 November closes, held a few days, scored on percentage move. Does the reasoning hold up, and would the trades have been placeable at all.

## Definitions and assumptions
- Entry is the Friday close from the Yahoo chart API, since markets were closed when the trades were written.
- Percentage move is measured on the instrument, not on the account, so leverage only changes margin and loss size, not the percentage shown.
- Equity placeholder 10,000 DKK, risk per trade about 0.7 to 1.9 percent at the stop.
- All three are flagged not executable until the whitelist facts are verified. The percentage test runs anyway.

## Trades
1. Long C25 index, entry 1974.73, stop 1908 (-3.4%), target 2046 (+3.6%). Thesis: relative strength, index within 2.6% of its 6 month high while the S&P 500 sits 6.5% below its own, Novo Nordisk leading with +7.8% over a month. (inferred)
2. Long NVDA, entry 150.49, stop 141.50 (-6.0%), target 165 (+9.6%). Thesis: -30% over a month, price reclaimed 150 on Friday, AI-linked names led Friday's rebound. The specific risk is the China data centre chip story that followed the stock all week. (inferred)
3. Short BTC perp, 2x, entry 59,225.78, stop 62,000 (+4.7%), target 52,000 (-12.2%). Thesis: -22% over a month, price failed to join Friday's equity rally (-1.1% while Nasdaq rose 2.3%), spot ETF outflows. The risk is a short squeeze off a multi-month low. (inferred)

## Market context as of 27 November close
- CONFIRMED: the week's equity rebound followed Jensen Huang being reinstated as Nvidia CEO. [S1] {ev: "Jensen Huang getting reinstated as CEO at Nvidia"} (sourced)
- CONFIRMED: next Friday's labour market report is the last big data point before the Fed's December 8-9 meeting. [S2] {ev: "Next Friday's labor market report headlines economic data ahead of the Fed's"} (sourced)
- Data pull, not independently verified: NVDA 150.49 with a 6 month high of 239.24; S&P 500 ETF 728.32, 6.5% below its high; C25 1974.73, 2.6% below its high; VIX 23.81, down 33.7% in a week and up 38.4% in a month; BTC 59,225.78, down 21.8% in a month; gold ETF 334.40, down 21.9% from its 6 month high; dollar index 104.01, near a 6 month high. Source: Yahoo Finance chart API, daily closes through 2026-11-27.
- Reading: the market has bounced hard from a violent month while volatility has collapsed in a week. That combination usually means the easy reversal money has been made, so these positions are short-horizon and have stops rather than being held on conviction. (inferred)

## What would make these wrong
- C25: Friday's +2.45% in the index looks larger than the +1.0% reported intraday by a Danish aggregator, so the entry level itself may be a bad print. (inferred)
- NVDA: buying a name that is down 37% from its high is catching a falling knife if the AI capex story keeps degrading.
- BTC short: after a 22% month, shorts are crowded and a squeeze off 58,500 would take the stop.

## Sources
S1. CNBC, "Stock market today: live updates", https://www.cnbc.com/2026/11/26/stock-market-today-live-updates.html, published 2026-11-27, news.
S2. Reuters via Yahoo Finance, "Volatile stock market confronts jobs data, rate view as next tests", https://finance.yahoo.com/markets/stocks/articles/sliding-stock-market-confronts-jobs-110203054.html, published 2026-11-27, news.

## Open questions
- Whether the C25 Friday print is reliable.
- Whether any of the three could actually be placed at these sizes once venue facts are verified.

## Suggested next research
- Score the three after 2 and 5 sessions, and again net of assumed fees.
