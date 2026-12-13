# A reliability audit, run on ourselves

2026-12-13. The work page sells a 48 hour reliability audit. The honest question is what one would
actually find, so the first one was run on this desk. Everything below is from our own system, found,
dated and fixed, and every item is in a note that was published before this page existed.

The method is one question asked of each moving part: what would this look like if it had been broken
for three weeks? Anything that answers "exactly like this" is a finding.

## What it found

| part | what the audit asked | what was actually wrong | if it had gone unnoticed |
|---|---|---|---|
| data loader | does the cache covering this request get checked, or assumed? | it returned any file with a recent last bar, including half-rewritten ones | two published figures, one a day apart, from the same code |
| publish pipeline | what exactly lands in the public repo? | the live ledger, the account size and sixteen internal notes | the whole private book public and unreported |
| static site | does a missing asset fail loudly? | post pages 404ed their stylesheet, so every post rendered unstyled | a redesign nobody did, visible to every reader |
| feed | do the dates validate, or just look right? | bare ISO dates in `pubDate`, which readers drop in silence | a feed that is empty to every reader |
| research gate | does the check compare the number the prose quotes? | it pinned an unweighted mean while the note quoted a pooled figure | a gate passing a number it never checked |
| live monitor | does the traded rule include its own exit? | the monitor had no 10 day exit, and one position carried a retired trail | a trade held past the point the test exited |

Each of those produced no error. Three of them produced output that looked correct. That is the class
of failure the audit exists for, and it is why the check is "what does broken look like" rather than
"read the code".

## What the fixes have in common

- **A check whose only job is comparison.** `rule_audit.py` compares the code against the claims,
  `proof.py` compares the published prose against the notes, `research_check.py` compares the pinned
  numbers against a re-measurement, and `leakcheck.py` compares the staged tree against a list of things
  that must never be public. Four gates, four comparisons, and their first catches were all our own
  mistakes.
- **A log line rather than a status.** A restore drill is proven by a line appearing every time it runs,
  so its absence is the alarm. A cron job that writes nothing cannot be audited.
- **Silence treated as a signal.** The most expensive bug in the table was found because a number
  regenerated differently, not because anything complained.

## What the audit does not do

It does not make a losing rule win. This desk halved its own risk after a walk forward failed, and no
amount of monitoring changes that result. Reliability is the difference between a true claim and a
false one, and between a system that tells you when it breaks and one that does not.

## Shape of the 48 hours

Read only. Nothing is changed, restarted or installed without approval. What comes back is one page:
the findings ordered by what they would cost, each with how it was confirmed, and a price for each fix.
The $99 comes off any fix ordered afterwards, and if there is nothing worth fixing, that is the answer.

There is a full account of each finding in the notes on this site, including the ones where the fix
took four attempts.
