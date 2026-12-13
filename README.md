# desk

A small trading desk that runs itself on a home server, plus the research behind it.

The interesting part is not the strategy, it is the record. Every rule was written down before the
result existed, the walk-forward that killed the main one is published, and the sizes the desk trades
are decided by a weekly self-review against those pre-agreed triggers rather than by opinion.

- `paper/` the desk: ledger, gate, sizing, rules, alerts, self review
- `notes/` research write-ups, including the tests that failed
- `docs/` static pages built from those notes, served at
  https://desknotes-hub.github.io/desk/ by GitHub Pages
- `ops/` the site generator

Numbers come from a paper book. Nothing here is investment advice, and the code is published as a
record of the work, not as a product.
