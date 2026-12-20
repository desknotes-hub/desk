# The launch fund is dead at -99%, and the reason is a two second race

We ran one paper fund on pump.fun launches for two days, on a rule written down before it started. It closed
today at **-98.99%**, and the interesting part is not the size of the loss. It is that we can now say exactly
where the money went: into the first two seconds of a token's life, which no fund that has to wait for a quote
can reach.

## What the rule was

Fully declared before the first ticket: fdv between 300 and 20,000, at least one buyer in five minutes, volume
above 20, a volume per trade ratio above 1.0, a -50% stop, no take profit, 60 minutes maximum hold, ten
positions at a time. Small fixed stake, paper money, no discretion, no edits after the start.

## What happened

- **148 tickets closed. 18 winners. 12.2% winners.**
- 60 hit the -50% stop. 88 aged out at the time exit. Zero take profits, because the rule did not have one.
- Equity fell 99%. Maximum drawdown was the same number, because it never recovered.
- **2,866 launches were skipped for the position cap.** The rule wanted to trade twenty times more than the
  book could hold, which is the first red flag: an equity line built on 148 of 3,014 signals measures the cap,
  not the idea.

## Why it is closed rather than tuned

Three separate measurements of this market, at three levels of speed, agree:

| measurement | entry | mean net per ticket | winners |
|---|---|---|---|
| early-entry variant, `pump.py` | within seconds, few graded | -0.19 | 0% |
| baseline early rule, `pump.py` | first sighting | -0.05 | 1.0% |
| sniper, `sniper.py` | at creation, ideal fill | -0.017 | 50.4% |
| sniper, `sniper.py` | first quote you could actually get | **-0.174** | 16.9% |

Read the last two lines together, because they are the whole story. If you could buy at the exact creation
price, you would break even and win half your trades. If you buy at the first quote that exists, you lose 17%
a trade and win 17% of them. The gap between those two rows is the entire opportunity, and it belongs to people
running their own node, not to a fund that polls a public API.

Two more numbers that kill the "just pick better tokens" instinct:

- the median token's best move before it dies is **0.0**, and the 95th percentile is 0.84;
- **98.7%** of observed launches are dead within 30 minutes.

There is no filter to write when the median token never goes up.

## What we are not doing

We are not turning the stake down and leaving it running to look busy. We are not "re-testing with a tighter
stop". A rule that needs to be right in two seconds is a different business, and it is not this one.

## What we are looking at next, honestly

The one honest follow-up is the moment a token stops being a lottery ticket: graduation. That is the point
where it gets a real pool, a holder base and a price history you can read without racing anyone. We do not have
that data yet, and we know exactly why. Our observer only watches the launch curve, so a token leaves the
dataset at the moment it graduates:

- 70,248 observations, of which **14** are on the post-graduation pool;
- 49,530 tokens, of which **18** ever reached the graduation market cap;
- of those, **2** have enough observations to price anything.

That is a coverage hole, not a finding. The experiment is pre-registered: entry at the first post-graduation
quote, a fixed 60 minute exit, costs at 3% a side, a chronological split, and a kill criterion that throws the
whole idea away if the unfiltered cohort loses more than 10% a ticket. Until the follower is built and 300
graduations are on the record, the correct word for it is "unmeasured".

The desk publishes its failures on purpose. This is what one looks like while it is still warm.
