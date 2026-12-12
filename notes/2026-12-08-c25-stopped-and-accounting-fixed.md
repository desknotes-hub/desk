# 2026-12-08: C25 stopped out, and the accounting around it was wrong

## What fired

- OWN RECORD: trade 1, C25 long, closed 2026-12-08 16:45 by its stop at 1,989.16. That is the ping
  Jonas saw. The position had a stop at 1,990 placed on 5 December, and it was hit.
- OWN RECORD: trade 7, BTC-PERP short, still open at 46,392.96 against a 46,000 entry, -2 DKK, stop
  49,000, held 2 days.

## The bug

- OWN RECORD: monitor.close_trade defaulted the currency to USD when the row had no `cur` field, so
  a DKK-denominated C25 position had its notional multiplied by 6.8756. The close was booked as
  +47.71 DKK with 51.67 DKK of fees. Both numbers were fantasy.
- OWN RECORD: true arithmetic is gross (1,989.16 - 1,974.73) = +14.43 DKK. At the 15 DKK per side
  minimum in the whitelist, fees are 30 DKK, so the trade **lost 15.57 DKK**.
- OWN RECORD: fixed in monitor.py by reading the currency from whitelist.csv. history.csv rows for
  7 and 8 December were corrected by hand.

## Why this was inevitable and not bad luck

- OWN RECORD: trade 1 was recorded as `executable: no` by the gate on 28 November, with the fee
  drag listed as the blocker. The 30 DKK round trip on a 1,975 DKK ticket is 1.5%, against a price
  move of 0.73%. The gate said the trade could not work, and the gate was right.
- INFERRED: the ledger then kept it as a live position for ten days and counted its PnL in equity,
  which is how a rejected trade became evidence. That is the process failure, separate from the
  currency bug.

## Corrected book

- OWN RECORD: equity 560 DKK from 500, realised +62 (NVDA +4, BTC short +73, C25 -16), fees 38,
  drawdown -14%, 1 open, 3 closed, 3/12 round trips.

## What changes

- No position with `executable: no` may be tracked as an open trade again. If the gate says it
  cannot work at this size, it stays out of the book entirely.
- Danish index and equity tickets need about 3,000 DKK of notional before the 15 DKK minimum stops
  dominating the PnL. We do not have that, so C25-style holds are not available to us yet.
- Crypto perps remain the only instrument at our size where fees are proportional rather than a
  flat tax.
