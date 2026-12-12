# Walk-forward: the breakout long mostly does not survive unseen data

2026-12-12. Question: the Donchian breakout long measured +0.571R over 450 trades, but every one
of those trades was in the sample it was chosen from. Fit on part of the history, trade the next
part untouched, and see what is left.

Code: `paper/walk_forward.py`. Anchored schedule, expanding training window, one slice tested at a
time: fit 2021-2023 and test 2024, refit through 2024 and test 2025, refit through 2025 and test
2026. On each slice the parameters come from a small grid chosen on the training window only, with
a 40-trade minimum so a lucky cell cannot win on three trades. 15 coins, 19 bps a side, one
position per coin at a time.

## Two ways to choose, and why it mattered

The first run selected parameters by average R and picked a 5% stop every time, training avgR of
+3.3. That is an artefact: R divides by the stop distance, so a 5% stop mechanically scores about
three times higher than a 15% stop on the same percentage move. Selecting on net percent per trade
instead removed the distortion and picked the 15% stop consistently. Both selections are reported
below; the pct one is the honest one.

## Results

Selection on net percent per trade (the sane one), fitted parameters 55-day entry / 20-day exit /
15% stop / 60-day cap in all three slices:

| test slice | fitted avgR | default avgR (20/10/10/60) | fitted n | default n |
|---|---|---|---|---|
| 2024 | +0.853 | +0.649 | 55 | 105 |
| 2025 | -0.345 | -0.302 | 31 | 73 |
| 2026 | +0.100 | -0.069 | 32 | 85 |

Pooled out of sample: fitted n=118 avgR +0.334 (30% wins), default n=263 avgR +0.153 (27% wins).

Selection on average R, fitted parameters 55/20/5/60 in all three slices, for comparison:
2024 +1.479, 2025 -0.153, 2026 +0.804. The same 2025 failure appears, and the picture does not
change with the selection rule, only the magnitude.

## What it means

- The rule the desk is actually trading (the default 20/10/10/60) earns +0.153R pooled on unseen
  data, which is a third of the in-sample number, and it was negative in two of three slices
  (-0.302R in 2025, -0.069R in 2026).
- The fitted variant is better on unseen data (+0.334R) but the edge is not stable: one good slice
  (2024, +0.853R) carries the pooled number, and 2025 defeats it. A rule whose out-of-sample record
  is one good year out of three is not yet a rule.
- 2024 was a strong trend year; 2025 was not. This looks like trend-following that pays when there
  is a trend and bleeds when there is not, which is what trend-following does, but it also means the
  measured +0.571R was mostly the 2024 regime, not a durable property of the pattern.
- Verdict per the pre-agreed bar (+0.2R or better on every unseen slice): FAIL, because 2025 is
  -0.345R. The code prints that verdict itself.
- Sample sizes are small (118 fitted trades over three years) and the 15 coins are highly
  correlated, so the honest read is a range, not a measurement.

## Decision taken

- `rules.py`: breakout-long risk halved from 10% to 5% of equity (RISK_LONG = 5.0), matching
  rel-weak-short. Both live rules now run at half size until a forward slice clears +0.2R.
- The rule stays live at half size rather than being retired: the paper desk needs forward trades,
  and +0.153R pooled is positive, but it has not earned full risk.
- Re-promotion trigger: a forward test slice (2027 or a fresh out-of-sample stretch) at +0.2R or
  better, or 15 closed breakout-long trades with positive net, whichever comes first.

## Caveats worth stating

- The universe changes between slices because ARB/SUI/TON/ENA listed late, so early and late slices
  are not strictly comparable.
- Fees are flat 19 bps a side; entry slippage at the next open is not modelled. Breakout entries
  are the ones most likely to slip.
- 2026 is a partial year (through 11 Dec).
- The grid itself was chosen by eye. That is a degree of freedom the walk-forward cannot remove, and
  it flatters the training numbers.

_Re-measured 2026-12-12: on the current data cache this script prints +0.860R over 465
trades, not +0.571R over 450. The code is unchanged, the cached bars are not. The
out-of-sample numbers this desk is sized on were produced the same day as the re-measurement,
so the conclusion stands, but the in-sample figure above should be read as +0.86R. See
`2026-12-12-reproducibility.md`._
