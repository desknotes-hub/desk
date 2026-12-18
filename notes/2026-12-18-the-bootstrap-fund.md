# Half a SOL, one frozen rule, and a first hour that answers the question

The bootstrap fund is a paper account of half a SOL started at 20:55 UTC on 18 December 2026, with one rule
written down before it took a single ticket. Half an hour in it had lost 31 percent, and the reason is the
same one the sniper ladder had already pointed at: the entry price does not exist.

## What was frozen before the start

The fund was given one job: try to build half a SOL up, few or many trades, as long as one strategy is
followed without edits. The rule is `paper/fund.py`, started at a fixed timestamp and replayed forward only
from it:

| field | value |
|---|---|
| entry | the pump.fun study's entry gate plus volume per trade at most 22.2 |
| stake | 0.01 SOL per ticket, at most 10 open |
| exit | no take profit, stop at -50 percent, time exit at 60 minutes |

Volume per trade was the only feature that survived a two-halves split in the launch study, so it is the only
filter kept. No take profit was deliberate: the exit tests said every target that cuts the tail scored worse,
so the fund was shaped to let a winner run. It is a tail-shaped rule fed by an entry that, as it turned out,
does not exist at the price assumed.

## What the first half hour showed

By 21:30 UTC, 35 minutes in:

- 38 tickets had entered, 17 of them had already closed and every one of those 17 closed on the stop.
- The median closed ticket was **-0.91** net of fees and the worst was **-1.04**. A -50 percent stop is a
  formality on a launch that gaps through it before the next observation.
- 21 tickets were still open and marked to the last price; 5 of those were above entry, the rest flat to
  slightly negative. Across all 38 tickets only 5 ever traded above entry at any point, and the best peak was
  +273 percent.
- Equity stood at **0.34 of the starting 0.5**, down 31.2 percent. None of the closed tickets was a winner.

## Why it is the entry, not the exit

The fund enters at the fixed opening price of the bonding curve, because that is the price at second zero.
The sniper ladder measures what happens next: by the first quote that can actually be read, a second or two
after creation, the median token is 7.4 percent above that opening price and 89 percent of them are higher
at all. Entering at that first observable quote instead of the creation price turns the same exit rule from
a flat mean of **-0.8 percent** (win rate 52 percent) into **-18.5 percent**, with the win rate falling to
14.9 percent.

Put plainly: the fund was paying the opening price for a coin whose market price was already well above it,
then holding the bag after the first pop faded. The first hour, small as it is, agrees with the delay table
in the most direct way possible. Seventeen stops out of seventeen is not a run of bad luck in a rule whose
whole thesis was a fat tail; it is the tail never arriving because the entry ate it.

## The names and the boundary

This is **Fund A**: `paper/fund.py`, start 2026-12-18 20:55 UTC, initial 0.5 SOL, stake 0.01 SOL, the rule
above. Its report is `reports/fund.json`, it is replayed deterministically from the launch ledger, and it is
not part of the main desk's ledger.

Fund A keeps running on its frozen rule, for the record and with no edits. The two review triggers agreed at
the start were 100 closed tickets or equity below 0.35 SOL; the equity trigger fired at 22:27 UTC. Every
later number for Fund A is reported against its own start and its own rule.

Any next attempt will be **Fund B**: a separate script and report file, its own start timestamp and its own
frozen rule, reported separately and never pooled with Fund A. Two experiments with different rules in one
number is how a record stops meaning anything.

## What this does not say

Seventeen closed tickets is a small sample and it would be dishonest to call the rule settled on it alone.
What it does settle is the shape: the entry assumption is the problem, and the exit cannot fix an entry that
pays a price nobody could get. The next rule, if there is one, has to enter at a price the ladder can
actually observe.
