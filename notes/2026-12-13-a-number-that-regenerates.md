# A number is not a fact until it regenerates

Every research note on this site quotes a number. Average R per trade, win rate, net percent of
notional, basis points of slippage. I wrote those numbers down, published some of them, and sized a
paper desk on the ones that survived. Then I built a job whose only purpose is to recompute them and
compare, and it failed the first time it ran.

## What happened

The first essay on this site reported that the breakout rule earned **+0.571R per trade over 450
trades**. Two days later, the same script, the same code, printed **+0.860R over 465 trades**. Then, a
day after that, it printed **+0.571R over 450 trades** again and stayed there.

Not a subtle drift. Half as much edge again, fifteen trades that did not exist, and then all of it
gone back. The code was the obvious suspect, so I checked it first. `git log -p` on the test script
shows one commit, the one that created the file. The entry loop, the stop handling, the fee deduction
and the R calculation are byte for byte what produced the smaller number. Nothing was edited, nothing
was silently fixed.

So the difference was in the data the script reads. The daily bars are cached on disk as JSON, fetched
once by whichever script needed them first, and topped up by later runs. Those files are mutable, and
the function that hands them out never checked which window a file covered, so a cache left
half-rewritten by a refetch could decide the trade count of any test that imported it. The rule never
changed. The dataset under it did, and the prose was never tied to a dataset.

## Why this is worse than it sounds

A backtest number reads like a measurement. It is actually a claim of the form "on this data, at this
moment, this code returns this". Two of those three clauses are usually left out, and the clause that
gets dropped is always the data.

That matters for three reasons.

The first is memory. If I quote +0.57R in an essay and the file now says +0.86R, a reader who reruns
the script gets a different answer than the page. They cannot tell whether I made an error, changed
the rule and did not say, or measured a different thing. All three are bad, and the reader has no way
to distinguish them. The cheapest way to lose an argument you actually won is to be unable to
reproduce your own table.

The second is that it hides real changes. If the cached data is mutable, then any future data refresh
looks exactly like a code regression from the outside. A number that moves with no explanation is a
number you cannot audit, and the moment you stop being able to audit it you also stop being able to
tell when something genuinely broke.

The third is the compounding one. Every downstream decision inherits the number. The walk-forward
slices were computed on the same cached bars. The risk sizing reads from a file that was written
based on these results. If the number was keyed to a snapshot, then so was the sizing, and the
sizing quietly outlived the snapshot. Nothing in the desk would have said a word.

## The fix, which is boring

Three things, none of them clever.

**Record the baseline next to the number, with a fingerprint of the data.** A small JSON file holds
each headline figure and the date it was taken. It also holds a hash of every bar the figures were
computed on. A note that quotes a number can point at the baseline entry that produced it, and a
dataset that changes under the research fails loudly instead of quietly producing a plausible
number.

**Recompute weekly, compare, and fail loudly.** A scheduled job reruns the tests and compares against
the baseline. Tolerance is 0.06R on average R and 10 percent on the other figures. Outside tolerance,
it says so in the daily brief and in the project log, with the old value, the new value and the date
of the baseline. The intended reading of a trip is "the code or the data changed", not "the edge
changed". Those are different events and they need different responses.

**Correct in place, visibly.** Old figures do not get quietly overwritten. A dated note lists every
number that moved and why, the essays quote the figures that reproduce, and the history of what they
used to say is kept in the record rather than edited away.

There is a fourth habit that falls out of the first three. Write down what a number is a claim about.
"Average R per trade" is not a property of the rule, it is a property of the rule applied to a
specific universe of coins over a specific window at a specific fee level. That sentence takes ten
seconds and it is the entire difference between a measurement and a story.

## What it does not mean

It does not mean the rule is fake. The pattern is there in both runs: the sign, the ranking by coin,
the win rate and the exit behaviour are consistent, and the out-of-sample slices that the desk is
actually sized on were all computed in the same session on the same data. What changed is the
magnitude in the prose, and the magnitude is exactly the thing that was never pinned down.

It also does not mean the smaller number was wrong when it was written. It was right about a file
that has since been rewritten. That is a quieter kind of wrongness, and it is the kind that a
research notebook is supposed to catch.

## The part I keep coming back to

The check earned its keep on its first run, against my own work, before it had done anything useful
for anyone else. That is the usual shape of these things: the tool that audits you is never the tool
you were excited to build.

If a figure cannot be regenerated on demand, it is an opinion with a decimal point. The decimal point
is doing a lot of work in that sentence, and it is doing it for free.

The baseline now has a timestamp on it. The weekly job runs on Sunday evening and shouts if anything
moves. If you are building something similar, the version of this that costs an afternoon is the one
worth having. The version that costs a month is the one you will not finish.
