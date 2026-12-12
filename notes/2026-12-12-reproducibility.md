# The first thing the reproducibility check found was one of our own numbers

2026-12-12. Wrote `paper/research_check.py`, a regression test that recomputes the headline numbers in
the notes and compares them to a recorded baseline. Ran it, and it immediately failed in a way I did
not expect: on today's code and today's cached data, `breakout_test.py --side long` prints **+0.860R
pooled over 465 trades**, while the note published on 2026-12-08 says **+0.571R over 450 trades**.

The code has not changed. `git log -p` on `breakout_test.py` shows exactly one commit, the one that
created it, and the loop, fee and R calculation are byte-identical to what produced the published
number. So the difference lives in the data the script reads, not in the logic: the cached daily
klines are mutable files on disk, refetched by other scripts, and the published number is keyed to a
snapshot of them that no longer exists in that form.

Two consequences, and both are uncomfortable:

- The in-sample figure in the breakout note, the walk-forward note and the first essay should be read
  as **0.86R over 465 trades** on current data, or as unreproducible, not as 0.571R. The out-of-sample
  conclusion does not change, because the walk-forward was reproduced on the same session and its
  slices are what actually decide the question. But a published number that cannot be regenerated is
  exactly the thing this project is supposed to be against.
- Any research note that quotes a number without the data it was computed on is a claim about a file
  that can change under it. The fix is to record the data snapshot next to the number, which the
  baseline file now does as of today, with a timestamp.

What this does not mean: it is not evidence of fraud or of a bug in the rule. The pattern is real in
both runs, the sign and the ranking by coin are the same, and the out-of-sample numbers that the desk
is sized on were produced today. It means the precise magnitude in the prose was never pinned to a
dataset, and now it can be.

Baseline recorded 2026-12-12: breakout long +0.860R over 465 trades at 27.7% wins, flat 10% stop +8.60%
of notional per trade, entry-timing gap -0.033R. `research_check.py` runs weekly and shouts if any of
those move by more than 0.06R or 10%, which now means "the code or the data changed", not "the edge
changed".
