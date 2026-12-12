# Decision: the desk trades breakout long, and shorts only in one corner

2026-12-08, after `2026-12-08-breakout-and-carry.md`. All OWN RECORD.

## What changed

- The paper desk now runs **two rules from `rules.py`**, scanned at the daily close and written into
  the ledger at the last close, 9 bps, leverage 2.
- **breakout-long** is primary: close above the prior 20-day high, 10% stop, 60-day time stop, full
  10% risk. Evidence: +0.571R pooled over 450 trades across 15 coins, positive in all four regime
  cells, including when BTC was below its 200-day average (+0.495R over 128 trades).
- **rel-weak-short** is secondary at half size, 5% risk: coin above its own 200-day average while BTC
  is below its own, close breaks the prior 20-day low, 10% stop, 60-day cap. Evidence: +0.857R but
  only 18 trades. Thin, so it is sized as an experiment rather than a conviction.
- Both stop themselves after 60 days. A signal that stops working should leave the book on its own.

## What was retired

- The **failed-retest short** stays in the ledger history but is no longer armed. It measured +0.02 to
  +0.10R on daily bars and +0.03 to +0.06R on 707 minute-data entries, with a win rate under 50% and
  a negative median trade. Three tests of selling weakness have now all failed.
- **Trailing stops** are gone from new trades. On minute data a 3% trail returned +6 DKK against +21
  for simply holding, because the decline was full of counter-bounces.

## What stays

- The **funding filter** as context, not a gate: positive funding (longs paying) is the half where
  shorts did least badly, 6 coins for 6. It is now a warning on any perp short rather than a blocker.
- The **10-day time stop discipline** for any reversal trade still open, and the 50% kill switch, the
  60% margin cap and the 10% risk cap are untouched.

## What would make me reverse this

- If breakout-long is negative over the first 15 closed paper trades, it was a regime artefact.
- If rel-weak-short fires and loses twice at half size, its 18-trade evidence was noise.
- If the funding warning turns out to be wrong on our own trades, it gets deleted rather than tuned.

Nothing here changes the mandate: compounding over quarters, dips acceptable, 25% of realised gains
swept to the reserve at month end.

## Addendum, 2026-12-12: the walk-forward came back

The first reversal trigger has effectively fired early. Fitting on 2021-2023 and trading 2024, then
refitting through 2024 and trading 2025, then through 2025 and trading 2026, breakout-long's default
parameters earned +0.649R, -0.302R and -0.069R on the unseen slices: pooled +0.153R over 263 trades
against +0.571R in sample. The fitted variant did better (+0.334R pooled, n=118) but also lost in
2025. So the rule stays live at half size (5% risk, down from 10%) and is not retired, because
+0.153R pooled is still positive and the desk needs forward trades either way.

Full write-up: `2026-12-12-walk-forward.md`. Code: `paper/walk_forward.py`.

Re-promotion to full risk needs a forward slice at +0.2R or better, or 15 closed breakout-long
trades with positive net.

_Re-measured 2026-12-12: on the current data cache this script prints +0.860R over 465
trades, not +0.571R over 450. The code is unchanged, the cached bars are not. The
out-of-sample numbers this desk is sized on were produced the same day as the re-measurement,
so the conclusion stands, but the in-sample figure above should be read as +0.86R. See
`2026-12-12-reproducibility.md`._
