# The sleeve sits and waits

A note about plumbing, not an essay: what was built tonight so that a claim can be tested forward
instead of argued about.

`paper/entry_range.py` is the study. It runs the long rule over 47 coins from 2022, measures the signal
bar's range against the mean range of the twenty bars before it, writes `reports/entry_range.json`, and
takes `ER_START=2021-01-01` for the second holdout year, which it writes to `entry_range_2021.json`. Both
files are pinned in `research_check.py`, so the Sunday check fails if either result stops reproducing.

`paper/rules.py` now appends one line per instrument per day to `reports/signal_log.jsonl`: the date, the
symbol, the close, the fill price it would get, the 20-day high and low, the expansion figure, whether
the coin and the market are above their 200-day averages, and whether either rule fired. It is idempotent
per (date, symbol), so a re-run cannot double-count a day, and it records the signals the gate refuses.
Those used to disappear entirely, which is how a desk can run for four weeks and never notice it is
refusing most of its own signals.

`paper/sleeve_resolve.py` (cron 01:12, after the 01:10 scan) resolves every logged long signal to an R
using the reconstruction's own exits, then splits the results at 1.879x, the threshold
`entry_range.py` chose on 2022-2024 alone, writing `reports/sleeve.json`. It places no orders and touches
no ledger: a shadow sleeve resolved from bars, so the filtered variant accrues a forward record without
the live rules being touched on the strength of one study.

The first scan logged five signals for 2026-12-17. None of them was a breakout; all five instruments sit
below their own 200-day averages.

Two things to read in four weeks: how many signals were seen against how many were taken, and whether the
expanded half still leads the quiet half. If the first number does not move once the universe is thirteen
instruments at a percentage size, the gate was never the constraint and the honest conclusion is that the
market has been quiet.
