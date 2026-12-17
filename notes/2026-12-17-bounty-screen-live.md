# The bounty screen finally ran on live data, and it returns zero

2026-12-17. The December shortlist recommended a five-part filter and then never applied it: the code
in `paper/radar.py` searched GitHub for the `bounty` label and ignored the jobbi feed the filter was
built on. Today the feed is wired in and the screen ran for real. The verdict is unchanged, but for
the first time it rests on live numbers rather than a third-party audit.

## What the feed actually is

`https://jobbi.org/gigs.json?min_reward=100&limit=200` returns a JSON Feed of aggregated bounties. It
ignores `page` and `offset`, so one call returns 100 items and that is the whole current window, not a
page of a larger set. Per item it carries source board, reward amount and currency, `payment_state`,
`payout_grade`, comment count, repo and issue number, first-seen and last-modified dates.

Today's 100 items, by board and escrow state: issuehunt 41 escrowed, algora 19 escrowed, rentahuman 13
escrowed plus 3 unknown, bountyhub 3 escrowed and 5 promised, openwork 10 promised, opire 3 promised,
opentask 3 promised. Median reward $150, maximum $25,000.

## The screen, as code

Implemented in `radar.py` as `jobbi()`: escrowed only, reward at least $100, repo present, fewer than
ten comments, payout grade not D, issue touched within 120 days, repo at least 50 stars, repo pushed
within 90 days, a test directory in the repo, and the issue text naming a real file.

Funnel today, out of 100:

| stage | dropped |
|---|---|
| not escrowed | 24 |
| no repo attached (rentahuman, openwork, opentask) | 13 |
| ten or more comments | 19 |
| untouched more than 120 days | 31 |
| repo not pushed in 90 days | 9 |
| repo has no test directory | 4 |
| **passed everything** | **0** |

## Three things the live data taught that the notes did not know

- **Comment counts are not comparable across boards.** issuehunt reports 0 comments for every listing,
  including 2016-era issues, so "fewer than ten comments" is meaningless there and would have surfaced
  41 zombie listings. The filter now treats an unreported count as unknown instead of as zero. This was
  the single biggest source of false positives in the prose version of the screen.
- **The high-reward end is a flood, not a market.** All ten $25,000 listings are `openwork`, grade D,
  from one requester, publishing near-identical "[v72]" titles about a product called Delx. Grade D
  now drops them before anything else has to reason about them.
- **Reward and title disagree.** `microg/GmsCore` RCS Support shows $5,000 in the feed and "[14999$]"
  in its own title. The feed's number is the one to quote, and even that is a promise about a merge
  nobody has made.

## What came close

Everything that survived to the last two stages was a dead repo or an issuehunt relic: `code-settings-sync`
and `vetur` have test suites but no commits since 2024, `typesafe-actions` and `effector` have no test
directory, and the two `microg/GmsCore` bounties are Java work on a 15,786-star project with no test
directory in the screened paths. The one live Python repository in the whole feed is `onyx-dot-app/onyx`,
pushed today with 33,847 stars, and its bounty has 221 comments.

## What this changes

Nothing about the money lane, and the direction of the earlier notes stands. What changes is that the
zero is now measured, repeatable and visible: the radar writes `reports/radar-<date>.md` and a funnel
line to `reports/radar.log` even when it finds nothing, because a silent zero and a broken tool look
identical from the outside. Radar runs from cron at 13:40 daily and has been running all along.

Standing conclusion, unchanged and now supported: bounties are not income at this supply, and the
realistic first money is a small automation job. The lane is cheap to keep watched, so it stays watched.
