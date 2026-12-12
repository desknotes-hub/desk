# 2026-12-08: pivoting the desk to crypto only

Jonas: "we can always pivot fully into crypto even though the market occasionally feels a bit
swingy". The evidence agrees with him, for reasons that have nothing to do with preference.

## Why crypto is the only choice at this size

- OWN RECORD: a Danish index or equity ticket pays a 15 DKK minimum per side. On a 1,975 DKK
  position that is 1.5% round trip, more than the 0.73% move the C25 trade produced. The gate
  refused that trade on 28 November for exactly this reason.
- OWN RECORD: perp fees are proportional. At Hyperliquid's verified base tier the round trip is
  9 bps on any size, so a 238 DKK position pays 2 DKK rather than 30.
- OWN RECORD: the only rules with a measurable edge in the whole backtest set were crypto rules
  (short +0.02 to +0.25 avgR, long +0.34 to +0.44). On SPY, C25 and NVDA the fail-retest short was
  negative in every variant.

## What changes

- Whitelist now carries a `fee_bps` per instrument and `paper.py add` defaults to it, so a crypto
  trade is no longer silently charged equity-sized fees.
- Crypto default is 9 bps: Hyperliquid taker both sides, traded through the API rather than the
  fomo app, whose 0.05% per side surcharge is unverified.
- Index and equity rows stay in the whitelist as reference, marked with the reason they do not work
  at our size, so the analysis is not lost.

## What we give up, honestly

- INFERRED: no way to hedge or express a view on equities, rates or the dollar. Everything we own
  becomes one correlated bet, and in a week like this one crypto and tech fall together.
- INFERRED: 24/7 trading means stops can fire at 3am on a weekend, which the monitor handles but
  a real venue would need exchange-side stops for.
- INFERRED: crypto's realised volatility is several times equity indices, so the same 10% risk per
  trade produces much larger swings in equity. That is the edge and the danger in one number.
- INFERRED: a single narrative, quantum computing in this case, can move the whole book by 30% in
  two days. Position sizing is the only defence that survives that.

## What still needs proving

- Whether the +0.10 to +0.15 avgR short rule survives contact with a live venue.
- Whether the deposit and withdrawal route actually works from Denmark, which is untested.
