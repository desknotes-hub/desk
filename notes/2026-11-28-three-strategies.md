---
title: Three paper strategies, rules fixed before the trades
date: 2026-11-28
topic: dk-algo-trading
model: goose (interactive session)
run_id: none
confidence: low (design, all theses unproven)
---
## Question
Three strategies to run side by side on paper, so that in a couple of weeks there is evidence rather than opinion about which one deserves real money.

## Definitions and assumptions
- 500 DKK account, sprint mode: 10% risk per trade, leverage cap 5x, max 2 positions per strategy, kill switch at a 50% drawdown.
- Scored on percentage move per trade, not kroner, so position size cannot flatter a bad idea.
- All three are entered at Friday 27 November closes. All are flagged not executable until venue facts are verified, which does not affect the percentage test.

## Strategy 1: carry
- Idea: hold the strongest major index and let the trend do the work. Lowest turnover, so fees are nearly irrelevant.
- Entry: the index closest to its recent high, bought at the close.
- Exit: trend break, defined as two consecutive closes below the 50 day average, or a target.
- Current position: long C25 at 1974.73, target 2100, no hard stop, exit reviewed weekly.
- What would falsify it: C25 falls more than the S&P over the next month while the AI rebound fades, which would mean the relative strength signal was noise.

## Strategy 2: sprint-dip
- Idea: buy a violent, sentiment-driven drop in a name with intact long term demand, when price reclaims a round level. Fixed 10% risk, hard stop, 3 session time stop.
- Entry: the close after a reclaim of a psychological level, only if the name is down more than 20% in a month.
- Exit: stop, target, or 3 sessions, whichever comes first.
- Current position: long NVDA at 150.49, stop 143, target 165.
- What would falsify it: NVDA breaks 143 decisively. That means the AI capex de-rating is still in control and dip buying is the wrong reflex.

## Strategy 3: momo-short
- Idea: short the weakest major asset, specifically one that failed to join a broad risk-on day. 5x leverage, hard stop, defined target.
- Entry: relative weakness on a day the equity market rallies hard.
- Exit: stop, target, or 5 sessions.
- Current position: short BTC at 59,225.78, 5x, stop 62,000, target 52,000.
- What would falsify it: a squeeze through 62,000, which would say the failing-rally signal is unreliable after capitulation.

## How this gets scored
- Track percentage move daily with `paper.py track`, log exits, and compute at review: win rate, average win in R, average loss in R, fee drag as a share of gross.
- A strategy needs at least 15 closed trades before its win rate means anything. Until then no conclusion, no resizing, no extra deposit.
- Review points: Wednesday 2 December and Sunday 6 December.

## Open questions
- Whether the C25 entry print is reliable.
- Whether any of the three is placeable at this size once venue facts are verified.

## Suggested next research
- Run the same three rule sets against 2024 and 2025 daily data to see whether they were ever profitable, before trusting two weeks of live paper results.
