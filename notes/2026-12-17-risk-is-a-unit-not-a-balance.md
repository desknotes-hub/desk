# R is a unit of risk, not a unit of money

The desk's median trade is a full stop. Out of 1 209 breakouts since 2022, more than half ended at minus
one R, and eight of them carried more than the entire profit. So the interesting question about a rule
like this is never "how much does it make on average". It is: when the stop is hit, how much of the
account is that? Everything else is a rounding error by comparison.

For four weeks the answer was "an amount decided by the size of the account", and that turned out to be
the wrong unit entirely.

## What account-thinking actually did

The paper desk started with a five hundred kroner balance, because that was the honest amount of money
involved. Then come the fixed costs. A minimum commission of fifteen kroner each way on a ticket of a few
hundred kroner is a fee drag of several percent, and the desk's own gate refused any ticket whose fees
exceeded one percent of its value. Which meant: the smaller the account, the fewer signals it could take.
The desk ran for four weeks and produced eight trades, having refused most of what its rules found.

That is not a cost problem, it is an evidence problem. A refused signal is a trade that never becomes
data, and the trades it refused were refused for a reason that has nothing to do with whether the rule
works. Then you evaluate the rule on the survivors and wonder why the sample is thin.

## R, and what it buys

One R is the distance to the stop, expressed as a fraction of the account rather than as a currency. If a
trade risks one percent, then one R is one percent, whether the instrument is bitcoin at forty-six
thousand or a dollar altcoin at eleven cents. A stop-out is -1R. A trade that runs for sixty days and
triples is +20R. Costs are charged the same way: nine basis points a side is 0.18% of notional, which
against a ten percent stop is 0.018R. Fees become small enough to ignore, and more importantly they become
*constant*, so they stop selecting which signals get taken.

That is the entire argument for the change made tonight. The account is a virtual notional now, sized so
that a commission is noise, and the published record is in R. Not because a percentage is more flattering,
but because a percentage is the only unit in which the rule's own statistics are legible.

## R does not make risk small. It makes risk visible

Here is the part I got wrong earlier tonight, on this site, and it is worth leaving the mistake in rather
than quietly editing it.

The reconstruction over thirty-two coins the rule was never fitted on has a worst drawdown of **-91R**,
and the fitted fifteen, over a shorter window, has **-55R**. Those are aggregate figures: all the coins
run at once, one position each, every trade risking the same one R.

To turn R into a share of the account you multiply. A ninety-one R drawdown at two percent a trade is a
hundred and eighty-two percent of the notional, which is not a drawdown, it is an ending. At one percent
it is ninety-one percent. At a quarter of a percent it is twenty-three percent, which is a bad year and
not a funeral.

My earlier sentence on this site said that -91R at two percent risk was "roughly an 18% peak-to-trough".
That is the arithmetic for a fifth of a percent. I had the right drawdown and the wrong multiplier, which
is exactly the sort of error this site is supposed to catch, so: corrected, and the desk's own size has
been set from the arithmetic rather than from the sentence.

At a quarter of a percent per trade with six positions open at once, the desk has one and a half percent
of the notional at risk at any moment, and the worst stretch its rules have ever produced costs about a
fifth of the account. That is survivable. Two percent, which is what I set a few hours ago and called
prudent, is not.

## Why percentage sizing is the honest scheme, and not just the tidy one

The alternative, a fixed amount per trade, has a fatal shape: the amount that is meaningful when the
account is small is ruinous when it grows, and the amount that is safe when it grows is meaningless when
it is small. A percentage keeps the rule's statistics invariant as the account changes size, which is what
you want if the goal is to learn what the rule does rather than to flatter a particular balance.

And there is a structural reason it belongs with a rule like this one. Eight trades out of 819 carry more
than the whole profit. You cannot know in advance which eight, so you must be holding the same normal size
when they arrive, and you must still be solvent when they do. Sizing at a quarter of a percent is not
timidity. It is the only setting under which the ordinary trades are affordable and the extraordinary ones
are still there to be caught.

R is a ruler, not a wallet. The notional behind it is not money anybody has. That is exactly why the
desk can report every trade in R and never publish a balance: the unit that matters is the one that says
how much was at risk, and a running balance answers a question nobody asked.
