---
title: Strategy hypotheses for a leveraged dip-buying rules set
date: 2026-11-28
topic: dk-algo-trading
model: goose (interactive session)
run_id: none
confidence: low (design draft, no sourced claims)
---
## Question
Can "buy the obvious dips" be turned into a rules-based, testable strategy that survives leverage, or is it a discretionary story.

## Definitions and assumptions
- The trigger is an event-driven drawdown, not a valuation call. Example given: the November 2026 Nvidia episode, where a single session moved the stock 31%.
- Strategy must be fully specified before any capital is committed: entry, exit, size, stop, and how it behaves when the dip keeps dipping.
- Small account, so fees and minimum position sizes are a first-order problem, not a footnote.

## What has to be specified to make it testable
- Universe: which instruments, and whether single names or index. Single names give bigger dips and bigger ruin risk.
- Trigger: drop of X% over N sessions, or drop of X sigma versus its own recent volatility, or a news-event flag.
- Entry: at the close the day after the trigger, or at the first print below a level. Decide before seeing data.
- Exit: time stop (N days), target (M%), or trailing stop. A dip strategy without a time stop becomes a buy-and-hold with extra steps.
- Size: fixed fraction of equity, plus a cap on simultaneous positions so one bad week cannot take the pot.
- Leverage and stop distance are the same decision. If the stop sits inside normal noise, leverage guarantees it triggers.

## Design principles I would hold to
- No leverage in the first live version. Prove the signal on paper first, then add leverage only once the win rate and drawdown are measured rather than hoped for.
- Every position gets a pre-committed maximum loss. With leverage the broker's liquidation price is a real feature of the trade, not a tail event.
- Compare every candidate against the boring alternative of just holding the index. If the rules cannot beat that after costs and tax, they do not exist.
- Log every decision, so the result can be attributed to the rule rather than to luck or to me improvising.

## Open questions
- Does the evidence support event-dip buying net of costs, and in which regimes.
- Which instrument gives lawful, cheap leverage to a Danish retail client (question delegated to job 20261128-230920-dk-leverage-event-dips).
- What data is needed and where it comes from without a paid feed.

## Suggested next research
- Backtest the trigger definition against daily bars on a small universe before any venue work.
