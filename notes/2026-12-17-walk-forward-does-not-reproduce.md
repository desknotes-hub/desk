# The walk-forward does not reproduce, on identical code and identical data

2026-12-17. I went to start the 2025 investigation, which begins with re-running the walk-forward
baseline. It does not reproduce. Same data fingerprint, same script, different answer.

## Recorded 2026-12-13 (commit 0642753, and what the state page quotes)

| slice | fitted avgR | default avgR |
|---|---|---|
| 2024 | +0.853 | +0.649 |
| 2025 | -0.345 | -0.302 |
| 2026 | +0.100 | -0.069 |

pooled fitted **+0.334R over 118 trades**, pooled default +0.153R over 263.

## Re-run today, 2026-12-17

| slice | fitted avgR | default avgR |
|---|---|---|
| 2024 | +1.479 | +0.649 |
| 2025 | -0.153 | -0.302 |
| 2026 | +0.804 | -0.069 |

pooled fitted **+0.918R over 157 trades**, pooled default +0.153R over 263.

## Why this is a real problem and not noise

- `research_check.py` passes, including the data fingerprint `27c6ad34f741f7c5`, and the in-sample
  numbers (+0.571R, 450 trades, 28% win) reproduce exactly. So the cache is the same one the earlier
  run used.
- `walk_forward.py` has not been modified since commit 0642753, the one that recorded the old numbers.
- The default column is *identical* in both runs across all three slices, and the pooled default count
  (263) is identical. What moved is the **fitted** column and its trade count (118 -> 157). A script that
  was searching the same grid on the same bars and returning the same default control is not supposed to
  change which cell it picks.
- The verdict still says FAIL, but for a different reason: 2025 improved from -0.345 to -0.153, and 2026
  went from +0.100 to +0.804. The stated cause on the state page, "one unseen slice well below the +0.2R
  bar", is now 2025 at -0.153, still below the bar but half as bad.

## What that implies

Two live rules sit at 5% risk because of this script's output, and the number they were halved on cannot
be regenerated. Either the fit selection depends on something outside the fingerprinted cache (a fetch,
a directory that changed, iteration order), or it is non-deterministic in tie-breaking. Both are the
same class of failure the desk has hit before: a number that looks fine, is quoted in a decision, and
has nothing checking it.

Note also that the walk-forward outputs are **not** in `research_baseline.json`, which is why the weekly
check stayed green while this moved. The in-sample numbers are pinned; the out-of-sample verdict that
actually set the risk is not.

## Next, in order

1. Find the source of the divergence. Run it twice in a row and diff; check whether `load()` reads
   anything outside the fingerprinted cache; check the tie-breaking when two grid cells score equal.
2. Pin the walk-forward outputs in `research_baseline.json` so this cannot drift silently again.
3. Only then touch the 2025 question, because any regime story fitted on a number that will not
   reproduce is worse than no story.
