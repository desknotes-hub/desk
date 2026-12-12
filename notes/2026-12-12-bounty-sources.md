# The bounty lane: the scanner works, the sources are mostly junk

2026-12-12. Short note, because the finding is short and it changes the plan for the money lane.

The radar has been running for a day against GitHub's issue search for the `bounty` label, filtered by
keyword score, repo size and a hard skip list. What it returns is dominated by two things: content-farm
repos that attach the label to hundreds of generated issues ("answer 2 linked question(s)"), and
genuinely hard infrastructure work in ML and kernel code that we cannot deliver. After filtering, the
useful yield is close to zero. Today's run produced nothing at all, correctly.

Second finding, and this one is a bug in the tool rather than in the market: the unauthenticated GitHub
API allows 60 requests an hour, shared across everything on the machine. Watching four repos plus a
search burns through that before the run finishes, so the scanner is not just finding junk, it is
partly blind. A token fixes the blindness, it does not fix the junk.

What that means for the plan:

- **A token is worth having** anyway: it lifts the limit to 5,000 an hour and costs nothing. Ask Jonas
  for a read-only fine-grained token, stored like the mail password.
- **The label-based search is not the lane.** Instead of scanning the world for the word bounty, watch
  a short list of repos we could actually contribute to (ccxt, freqtrade, jesse, hummingbot) and only
  surface an issue there when it is paid, or is labelled help wanted and matches what we build.
  Reputation in those repos is also the thing that makes contract work easier to find.
- **The realistic first money is not a bounty.** It is a small automation job, where the work is
  defined, the deliverable is unambiguous and nobody needs to trust a stranger on the internet. The
  site and the repo exist so that job can be quoted without a portfolio conversation.

So the money lane is now: token, watchlist, one attempt per week, and treat bounties as practice reps
rather than income. Nothing about the desk changes.
