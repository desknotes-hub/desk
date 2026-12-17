# Scrap the account, size in R

The instruction, 2026-12-17: "currently all we need is more price data… we have a 'budget' for the paper trades,
but maybe we should scrap that entirely and focus on a %-based system."

He is right, and the reconstruction in `the edge is eight trades` is why. The desk has spent four weeks
generating roughly one trade a fortnight. At that rate a forward slice needs years to say anything, and
the reason is not the rule. It is the gate.

## What the small account was actually doing

Sizing was already percentage-based: `size_for()` put `risk_pct` of equity at the stop, so a trade was
always one R. But equity was half a thousand kroner, and two config values turned that into a filter on
the signal:

- `min_commission_dkk: 15`. A fixed minimum commission each way on a ticket of a few hundred kroner is a
  fee drag of several percent. `max_fee_drag_pct: 1.0` then rejected the ticket.
- `max_round_trips_per_month: 12` and `max_open_positions: 2` capped the sample regardless.

So the desk refused most of its own signals for reasons that have nothing to do with the edge. Every
rejected signal is a trade that never becomes evidence.

## The change, as of today

The account stops being an account and becomes a **virtual notional**, stated as such in `config.json`:

| setting | was | now | why |
|---|---|---|---|
| `equity_dkk` | 500 | 25 000 | notional, not money; large enough that fixed costs stop selecting trades |
| `max_risk_per_trade_pct` | 10 | 2 | 2% of notional = 500 of risk, one clean R |
| `risk_pct` (both rules) | 5.0 | 2.0 | matches the cap, half-size probation unchanged in spirit |
| `min_commission_dkk` | 15 | 0 | crypto perps charge bps, not a minimum ticket |
| `max_fee_drag_pct` | 1.0 | 0.5 | still a real guard, no longer a rejection machine |
| `max_open_positions` | 2 | 6 | the long rule can hold six coins without lying about diversification |
| `max_round_trips_per_month` | 12 | 40 | the sample rate is the point |

Arithmetic of one trade now: 500 of risk at a 10% stop is 5 000 of notional, 9 bps a side is about 9
of fees, a drag of 0.18% against the 0.5% guard. Margin at 2x is 2 500 against a 15 000 cap. Nothing
in the gate is now deciding which signal is worth taking. That is the whole test.

`rules.py`, `daily_brief.py` and `monthly_report.py` read equity from config instead of a hardcoded 500, so
there is one number to change and no stale literals.

Checked rather than assumed: a synthetic BTC long sized by the new numbers (0.01598 BTC, 5 000 of notional,
2 500 of margin, 10% stop, 9 bps, 2x) run through `paper.check()` returns **executable, zero blockers**, only
the two standing warnings about the venue's unverified legal status and assumed fees. The same ticket under
the old settings was rejected on fee drag. That is the change, stated as a test.

## What does not change

- **Nothing here is forward evidence.** A bigger notional buys throughput, not proof. The reconstruction
  is still an in-sample pass over history and is still labelled that way on the record page.
- **The headline is restated, not raised.** The rule's mean is +0.301R over 390 trades on 2022-2026; the
  pooled +0.860R is 2021 talking. The rules' own thesis text and the site now say the smaller number.
- **R is the only unit published.** Sizes, notional and balances stay out of the published tree; the
  ledger stays redacted to R.

## Next, in order

1. Let the desk run at six positions for four weeks and count signals taken versus refused. If the count
   does not rise, the gate was not the constraint and this change was cosmetic.
2. Restate the walk-forward baseline on the 2022-2026 window so the gate pins the claim that is actually
   being published, not the pooled one.
3. Only after that, new rules. A median trade of -1R means extra rules mostly buy sampling noise.
