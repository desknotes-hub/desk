# The live book was not trading the tested rule

2026-12-12. Small but real bug, found while auditing what the desk actually enforces.

The breakout rule that justified the paper trades has three exits: the 10% stop, the 60-day time cap,
and the close breaking back through the opposite 10-day extreme. `monitor.py` implemented the first
two. The third was missing, so any trade the rules wrote into the ledger would have been held longer
than the rule that earned it, and every exit statistic we publish would have described a rule the book
was not running.

Fixed in `monitor.py`: trend trades now check the daily close against the previous ten completed days
and close at market when it breaks the opposite extreme, with the reason recorded as `10-day low exit`
or `10-day high exit`. Daily bars come from Yahoo with a three-month window, cached per instrument per
run, and today's still-forming bar is dropped so a half-finished day cannot trigger an exit.

Checked in dry mode immediately after: it holds the open BTC short, and the levels are far from
binding. The current 12-day high is 61,417 against a stop at 49,000, so the stop will always act first
on this trade. The exit exists for the case where a trend quietly dies rather than reversing hard,
which is exactly the case a stop is blind to.

Worth stating plainly: this is the kind of error that never shows up as a crash. It shows up six months
later as a track record that does not replicate, with no obvious cause.

## Second deviation, same family

The open short (#8) still carried an 8% trailing stop from the older design. Trails were retired on
2026-12-08 after the minute-bar test showed they convert winners into smaller winners, and the tested
breakout rule has no trail at all. So the live book was running a rule with an exit the evidence had
already rejected, which is the same mistake as the missing 10-day exit: code diverging from the claim.

Removed from trade 8 today, stop unchanged at 49,000, 60-day cap unchanged. The ledger is backed up at
`~/backups/trades-before-retrail-2026-12-12.csv` and the change is recorded in `reports/events.log`.
