# First upstream contribution, opened 2026-12-17: ccxt parseToInt exactness

The credential lane started here, not with a bounty. ccxt PR
[#31630](https://github.com/ccxt/ccxt/pull/31630), open, 3 files, all in `ts/`.

## Why this bug

Issue #31126, reported 2026-11-07 by someone working on Passivbot, reproduced by a ccxt contributor
the same hour. `parseToInt` stringifies its input and then converts through `parseFloat`, so an integer
above 2^53 comes back rounded: `parseToInt('30000000000000002')` returned `30000000000000000`. Lighter
passes order indices through it in `cancelOrder` and `editOrder`, so the signed index could point at a
different order than the one intended.

Chosen because it is small, precisely specified, testable, and in a codebase we have been living in for
weeks. Not a bounty: no reward, but no crowd either, and the merge is the artifact.

## The change

Integer input (no '.', no exponent) goes straight to `parseInt`; everything else keeps the old float
path. Nothing below 2^53 changes. Nine lines in `ts/src/base/Exchange.ts`, plus a new
`ts/src/test/base/test.parseToInt.ts` registered in `tests.init.ts`.

## Verification actually run

- `npx tsx --test ts/src/test/base/test.parseToInt.ts` passes; eslint clean on both changed files.
- Full `build/transpile.ts --python`, then the generated module directly:
  `parse_to_int('9007199254740993')` returns `9007199254740993` after the change and `9007199254740992`
  before. Decimals still truncate, negatives still truncate toward zero.
- Node was not on the machine. It ran from a portable `node-v22.14.0-linux-x64` tarball in `/tmp`.
  Nothing was installed system-wide.

## The finding worth keeping

**The transpiler rounds large literals.** An assertion written as `=== 9007199254740993` in the TS test
came out of `build/transpile.ts --python` as `== 9007199254740992`, because the literal is already
rounded when it passes through a JS number. So no shared cross-language test can assert an exact value
above 2^53, which is why this bug survived and also why the fix cannot be guarded by the shared suite.
The PR says so explicitly and offers a language-specific assertion if the maintainers want one.

Trap for next time: the repo tracks generated `js/`, `php/` and `python/` files, and a transpile run
deletes/rewrites them. The first commit accidentally included 5,785 lines of kalshi deletions. Caught and
rebuilt before pushing. Always stage only `ts/` paths.

## State and next step

Open, no review yet. If it merges, this is the first public artifact that says the desk can deliver code
someone else accepted, which is the thing the $99 audit offer cannot show on its own. If it is rejected,
the reason will be more informative than another bounty screen.
