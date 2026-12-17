Pinned numbers and their data fingerprint are in `research_baseline.json`; the weekly `research_check.py` fails if they move. Current live state, open threads and machine quirks are tracked in the private Library, not in this file.

# Paper trading desk

A ledger plus a gate. You can propose any trade, but the gate decides whether we could actually have placed it, at a size we could actually fund, with a stop that does not sit past the liquidation price.

## Trailing stops and re-arming

`--trail-pct 10` gives the row a ratcheting stop: monitor.py keeps `anchor` at the most favourable
price seen and moves the stop to `anchor x (1 -/+ trail)` every poll. The stop never loosens.
`--rearm <trigger>` makes monitor.py clone the trade back into the queue when it exits, so a trend
can be traded in legs without a human re-queuing it.

```
./paper.py add --inst BTC-PERP --side short --qty 0.0015 --entry 43700 --leverage 2 \
    --trail-pct 10 --rearm "fail_retest:45000" --group btc-short --fee-bps 19
```

## Files
- `config.json` equity, FX, and the risk caps the gate enforces
- `whitelist.csv` the only instruments we may trade, with venue, min size and leverage cap. `legal_status` must be `verified-ok` before anything counts as real
- `trades.csv` the ledger, written by the script, do not hand edit
- `marks.csv` last marks for open positions
- `paper.py` the gate and the arithmetic

## Daily use
```
./paper.py add --inst NVDA --side long --qty 1 --entry 150.49 --leverage 1 \
    --stop 140 --target 175 --fee-bps 10 --thesis "post-news dip"
./paper.py mark
./paper.py list
./paper.py close --id 1 --price 165 --fee-bps 10
./paper.py cancel --id 4 --reason "thesis no longer holds"
./paper.py resize --id 7 --qty 0.0005
./paper.py report
```

`cancel` only works on queued trades, and it clears their trigger and rearm so the monitor cannot
resurrect them. An open trade must be `close`d so the exit and the fees are actually booked; if it
was never really filled, cancel it on the venue first and close it at your entry price. `resize`
re-runs the whole gate on the new size, so a resize cannot sneak past the margin cap or the per-trade
risk rule.

## What the gate blocks
- instrument missing from the whitelist
- legal status not verified for Danish retail
- quantity under the venue minimum
- margin above the configured share of equity
- leverage above the venue cap, or leveraged with no stop
- a stop beyond the liquidation price, where the position dies before the stop can work
- a stop inside the noise floor, or a stop that risks more than the per-trade cap
- no fee assumption, or fees that are assumed rather than verified

## The rule that makes this worth anything
A trade only counts as evidence when `executable = yes`. A profitable run of trades we could not have placed teaches us nothing, and the report keeps that count separate so it cannot be quietly forgotten.

## Status
The whitelist is deliberately unverified. The research job is establishing real fees, minimum sizes, leverage caps and legal status for Danish retail. Until those land, every trade will be flagged not executable. That is the system working, not failing.

## Daily report
`daily_report.py` runs from cron at 23:30 server time, after the US close, every day including weekends because crypto trades through them.

It is strictly read only. It cannot place, size, close or modify anything, so a bug in it costs a wrong number, never money.

Output:
- `reports/YYYY-MM-DD.md` one report per day
- `reports/latest.md` always the newest
- `reports/history.csv` one row per day, the equity curve
- `reports/cron.err` should stay empty, check it if a report is missing

Quick look: `cat reports/latest.md`

The report gives equity, unrealised and realised PnL, fees, drawdown against the kill switch, round trips used against the monthly cap, per position move in percent and in R, distance to stop, days held, and a flags section that calls out breached stops, expired time stops, positions within 1% of a stop, and the kill switch.

Cron entry:
```
30 23 * * * cd /srv/library/10-topics/dk-algo-trading/paper && ./daily_report.py >/dev/null 2>>reports/cron.err
```

## Backtest

`./backtest.py BTC-USD ETH-USD` runs the fail-retest rule on daily bars, with and without a
200-day average regime filter, and reports win rate, average R and compounded equity at a
fixed risk per trade. Daily bars cannot order intraday highs and lows, so it assumes the
adverse move first. Find it pessimistic rather than flattering.

## Daily brief and phone alerts

`./daily_brief.py` writes a one-screen brief of eight instruments (1d/5d/20d change, RSI,
50-day location) plus the paper book line, to `reports/brief-YYYY-MM-DD.md`. Numbers only, no
narrative, so it cannot tell us a story the prices do not support. Cron: 07:30 daily.

`./alert.py --check` evaluates `alerts.json` and posts only when something changes state, not
every time a price sits near a line. Four rule types, each with its own memory:

- `levels` fire once on the crossing, then disarm until price moves `rearm_pct` back through it.
- `extremes` fire on a new N-day low or high, at most once a day. This is the "it broke the prior
  low" rule, and it is the one that actually means something on a bouncing day.
- `moves` fire at each whole multiple of the daily threshold (7%, then 14%), once per day.
- open positions fire once a day when within 1% of a stop, and re-arm only after moving 2% away.

A rule seen for the first time records a baseline and stays silent, so adding a rule never
produces a burst of stale alerts. Cron: every 15 minutes at :05 :20 :35 :50.

Both send through a Discord webhook read from `DISCORD_WEBHOOK` or
`~/.config/goose/notify.json` (`{"discord_webhook": "https://discord.com/api/webhooks/..."}`).
No webhook, no alerts: the scripts say so and carry on rather than failing.

## Chart and morning news

`chart.py` draws one PNG (`reports/latest.png`): 3-month rebased paths for S&P 500, Nasdaq 100,
C25, BTC and ETH, plus a bar panel of 1-day and 5-day moves. It needs matplotlib, which lives in
`/home/agent/.venv-chart`. `daily_brief.py` runs it and uploads the PNG to Discord with the text.

`news_scan.py` runs four searches, keeps only headlines containing a term that has actually moved
markets (Fed, CPI, tariffs, liquidations, 10-Q, and so on), one item per domain, and posts a short
list with links. It remembers what it has already sent so the same story does not repeat.
Headlines are unverified quotes from the open web: fetch and check the page before acting.

Cron: `25 7` news sweep, `30 7` brief plus chart.

## Money radar

`radar.py` (cron daily 06:40) hunts for work we could actually do, for close to zero cost: plain HTTP
against GitHub's issue search for open, bounty-labelled issues, filtered by a keyword score for
python, automation, scrapers, data pipelines, monitoring and bots, and by repo size, because the
bounty label is heavily used by content farms. It hard-skips categories we cannot deliver (CUDA,
FPGA, Solidity, Unity) however well they pay. New finds go to `reports/radar-<date>.md`, a short
Discord line and `reports/radar.log`, with `radar_seen.json` stopping repeats. No model calls, so a
run costs bandwidth only, and it is expected to be quiet most days. HN freelancer threads were tried
and dropped: the comments are mostly people offering themselves rather than hiring.

## Self review, the machine's own decisions

`self_review.py` (cron Sunday 22:55) is the part that runs without the human. It scores each live rule
against the triggers written down before the results existed, and moves the rule's own size:

- **breakout-long**: probation at 5% risk. Promotes itself to 10% after 15 closed trades with positive
  net; retires itself at 0% after 15 closed trades with negative net.
- **rel-weak-short**: probation at 5%. Retires at 0% after 2 closed losses, because its evidence was
  18 trades.
- **any rule**: new signals halt if equity is more than 50% below its peak.

Sizes live in `risk_state.json`, which `rules.py` reads at every daily scan, so a demotion takes
effect the next morning without touching code. Every change and the number that caused it goes into
`reports/self_review-<date>.md` and `reports/self_review.log`, so the machine's decisions stay
auditable. The same run checks freshness of audit, monitor, alerts, rules, backups, the restore drill
and the bot process, and posts to Discord if something has gone quiet or a size changed.

  ~/.venv-chart/bin/python self_review.py --dry

## Weekly review

`./weekly_review.py` runs Friday 23:15, after the US close. Kept deliberately short: one
sentence on the market, two on the book, one line watching. No internal rules, no configuration,
no essays. It builds a fixed pack (five instruments, the ledger, equity history, monitor events
and a precomputed `facts` list), sends it to a small model, and saves the result to
`/srv/library/30-analysis/weekly/YYYY-Www.md` with the pack underneath so every claim is
checkable. It also posts to Discord.

The model sees no web pages and computes nothing: `facts()` does all the arithmetic in Python
so the review cannot invent a stop distance or a fee total. Preferred model is
`mistralai/mistral-nemo` with `openai/gpt-oss-120b` as fallback, about $0.0005 a run.
It refuses to run if credit is under $0.75. `--no-model` writes the pack only.

## Pinging people

Discord only notifies on a real mention, which needs the numeric user ID in `<@...>` form. Text
like `@reyn` posts as plain text and pings nobody.

```
./alert.py "<@208587656924364801> whatever you want to say"
```

Known IDs are stored in `~/.config/goose/notify.json` under `users` (the human, reyn), outside the
Library so they never land in git.

## Which alerts ping the human

Only three things tag his user ID, because a ping that fires often stops meaning anything:

- a kill-switch breach (equity this far off its peak)
- a position closed by a stop or a trail
- anything sent by mistake through `alert.high()`

Daily briefs, weekly reviews, price levels, new extremes and the within-1%-of-stop warning post to
the channel without a ping. Change the threshold set in `alerts.json`, not in code.

## The NAS and its certificate

The NAS is a Synology DS218+ at nas.local, DSM 7.1.1-42962 update 9, one 1.8 TB volume with
about 700 GB free. I reach it two ways: SSH as `goose` with a key (passwordless, admin group, because
DSM 7.1 only lets administrators use SSH) and DSM's FileStation API over HTTPS as a fallback.

HTTPS used to be broken: the default certificate was a Let's Encrypt one for `swagjka.synology.me`
that expired 15 April 2025, which is why every browser warned. It is now replaced by a certificate
signed by our own CA in `~/ca` on this server: CA valid ten years, leaf valid 825 days, SANs for the
IP, `nas.local`, `swagjka.synology.me` and localhost. The leaf is installed as DSM's default
certificate (archive id `G00SE1`) and covers the six services the old one did. Proof it works:
`openssl s_client -connect nas.local:5001 -CAfile ~/ca/goose-ca.crt -verify_ip nas.local`
returns `Verify return code: 0 (ok)`, and `nas_backup.py` now does full TLS verification with no
`-k` anywhere.

Trusting it without warnings means installing `~/ca/goose-ca.der` as a trusted root on each device,
which is optional: nothing here needs a browser, and the scripts verify the chain explicitly.
Nothing renews, because nothing public is involved. A tar of the old certificate directory sits in
the goose home on the NAS as `cert-archive-backup-*.tgz` in case this ever needs undoing.

## Backups

`/srv/library/_runs/backup.sh` runs from cron at 23:40 and writes a git bundle plus a tarball of
`reports/`, `trades.csv`, `marks.csv` to `/home/agent/backups`, keeping 8 dailies and never rotating
away a first-of-month file. Every bundle is verified before it is kept, and one has been restored to
prove it clones. Restore with `git clone /home/agent/backups/library-YYYY-MM-DD.bundle lib`. Secrets
are excluded on purpose: `notify.json` lives outside the Library, so no backup carries the bot token
or the webhook. The copy is still on the same machine, so it protects against a bad edit or a lost
repo, not against the disk dying. Offsite is a separate item, pending the NAS.

## Minute data and the trailing-stop question

`intraday.py` fetches 1-minute bars from Binance's public klines endpoint, one gzipped CSV per symbol

Minute data now covers BTC, SOL and NEAR, 24 months each (`intraday.py`), all mirrored to
`nas:/volume1/Bibbity Server/intraday/`: BTC 1,017,680 bars / 18.4 MB, SOL 1,023,073 / 14.1 MB,
NEAR 1,023,081 / 10.9 MB, zero gaps in every month checked. SOL and NEAR were fetched on 2026-12-12
because both live rules can trade them and the breakout edge was strongest on small caps.
per month, cached in `~/scratch/intraday` and mirrored to `Bibbity Server/intraday` on the NAS. A
month of one symbol is about 1 MB, so 700 GB of NAS is a lot of history. No key, no account.

`trail_test.py` runs an exit-rule comparison on that minute data, adverse move first inside every
minute so results are pessimistic: a fixed entry test (`--at`, `--entry-price`) or a sweep of one
entry per day (`--sweep`) with stop, target, trail and hold side by side.

`entry_test.py` tests entry filters against the same days with the exit rule held fixed: distance
below the 20-day high, prior day range, 5-day return, prior day funding, the 200-day average, and two
feature combinations. Results in `../notes/2026-12-08-entry-filters.md`. `multi_asset_test.py` repeats the rule on six liquid Binance perps, both directions, 2021-2026 daily
bars, results in R: the funding split replicated 6 for 6 on shorts, shorting itself was negative in
all six, and longs were positive in all six with the smaller caps strongest. Written up in
`../notes/2026-12-08-six-coins.md`. `funding_oos.py` reruns the
funding split on 2019-2024 daily bars, which is the out-of-sample check that keeps the finding honest.

`strat_test.py` is the grid version: stop distance against time stop, 707 entry days, results in R,
optionally filtered to days below the 200-day average. It needs numpy, so run it with
`~/.venv-chart/bin/python strat_test.py`.

The 2026-12-08 run is written up in `../notes/2026-12-08-intraday-trail-test.md`. Short version:
on 37 entry days through the November-December decline, a 3% trail earned about +0.6% average against
+2.1% for holding five days, because the decline was full of counter-bounces. Trails convert trend
capture into whipsaw exits in this regime. The 6.5% stop plus a time stop beat every trail variant.

## Breakout and carry

`breakout_test.py` tests the two families that are not reversals: Donchian breakout (20-day entry,
10-day exit, 10% stop, 60-day cap) and funding carry, across 15 coins. Result: breakout **long** is
the first rule with a real edge, pooled +0.860R over 465 trades at a 28% win rate when re-measured on 2026-12-12 (originally published as +0.571R over 450); breakout **short**
is -0.103R; funding pays roughly +11% a year annualised in most coins. Written up in
`../notes/2026-12-08-breakout-and-carry.md`.

`regime_test.py` splits both sides by whether the coin and the market are below their 200-day
averages. Longs were positive in all four cells; shorts only in the cell where the coin is above its
own average while the market is below (18 trades, +0.86R). The split lives in `../notes/2026-12-08-breakout-and-carry.md`.

## Live rules in the paper book

`rules.py` scans the daily closes once a day (cron 01:10) and writes signals straight into the ledger
at the last close, 9 bps, leverage 2:

- **breakout-long**, half size (5% risk since 2026-12-12, was 10%): close above the prior 20-day high,
  10% stop, 60-day cap. In-sample +0.571R over 450 trades; walk-forward says +0.153R pooled on 263
  unseen trades, negative in 2 of 3 slices, so it runs at half size until it earns the rest.
- **rel-weak-short**, half size (5% risk), thin evidence: coin above its own 200-day average while BTC
  is below its own, and the close breaks the prior 20-day low. +0.857R on 18 trades only.

Both fill at the live price at scan time rather than the stale daily close, with the stop measured
from that fill, because that is the closest thing to the next open the backtest uses.

Both are paper only, both skip an instrument already holding that strategy, and both stop themselves
after 60 days because a signal that stops working should leave. `monitor.py` enforces all three exits
the tested rule has: the 10% stop, the 60-day cap, and the close breaking back through the opposite
10-day extreme, which was missing until 2026-12-12 (see `../notes/2026-12-12-monitor-exit.md`). Whitelist now carries SOL-PERP,
NEAR-PERP and XRP-PERP at 9 bps with leverage capped at 5, minimum sizes taken from Hyperliquid's own
`meta` endpoint.

## Walk-forward

`walk_forward.py` is the test that decides whether the breakout long is real. Anchored, expanding
training window, one slice tested at a time: fit 2021-2023 and test 2024, refit through 2024 and test
2025, refit through 2025 and test 2026. Parameters come from a small grid chosen on the training
window only, with a 40-trade minimum.

Two selection rules are supported. `--select r` picks by average R, which mechanically favours tight
stops because R divides by the stop distance (it picked a 5% stop and reported training avgR of
+3.3). `--select pct` picks by net percent per trade and picked a 15% stop consistently; that is the
honest run.

Result, `--select pct`, fitted 55-day entry / 20-day exit / 15% stop / 60-day cap:

| test slice | fitted avgR | default avgR | fitted n | default n |
|---|---|---|---|---|
| 2024 | +0.853 | +0.649 | 55 | 105 |
| 2025 | -0.345 | -0.302 | 31 | 73 |
| 2026 | +0.100 | -0.069 | 32 | 85 |

Pooled out of sample: fitted +0.334R (n=118, 30% wins), default +0.153R (n=263, 27% wins). The bar
was +0.2R on every unseen slice, so the verdict printed by the script is FAIL, driven by 2025. The
in-sample +0.571R was mostly the 2024 trend regime rather than a durable property of the pattern.
Written up in `../notes/2026-12-12-walk-forward.md`; the consequence is that breakout-long now runs
at 5% risk instead of 10%.

  ~/.venv-chart/bin/python walk_forward.py --select pct

## Volatility stops

`atr_test.py` asks whether the flat 10% stop should scale with volatility (k x ATR(14) at entry)
instead. It does not help: 1.5x ATR gives +0.878R against +0.860R for the flat stop at an average stop
size of 9.0% vs 10.0%, i.e. the same rule with extra arithmetic. Wider ATR stops stop out less but earn
less per trade in R. The flat 10% stays. Per trade the average is +8.60% of notional with a median of -10.38%, so the
edge is a few big winners against many full stops, and unmodelled entry slippage is the next thing
worth measuring. Written up in
`../notes/2026-12-12-atr-stop.md`.

## Slippage

`stop_slip.py` plus a live `l2Book` read answer what a fill actually costs on Hyperliquid at our size.
Book walk on 2026-12-12: half-spread cost is 0.09-0.34 bps for BTC/ETH/SOL/NEAR at a $40 position,
0.65-2.06 bps for NEAR only at a $7,215 position. Stop exits: 13 observed over 24 months, none
gapped through at one-minute resolution, so fills sit where the stop is in normal conditions and the
unmeasured risk is a cascade. Fees at 18 bps round trip are 25-90x the spread, and against a
+1.5% of notional out-of-sample edge, spread is 0.3% and fees 12%. The cost model stands as is.
Written up in `../notes/2026-12-12-slippage.md`.

## Context panel

`./context.py` puts the statistics and the news in one place before anything is proposed: price,
RSI, distance from the 20-day high, funding, today's hot headlines, the book, and a posture line for
each. Every verdict names the evidence it stands on and says when there is none, so it cannot turn
into a guru. It appears in the 07:30 brief as one Context line and on Discord as `!ctx`. Deterministic,
zero tokens.

`long_rule_test.py` tests the long trigger properly (failed breakdown, lookback 10, 6.5% stop, 10-day
time stop) instead of buying every open: pooled -0.136R over 938 signals, win 29%. So the positive
long rows in the six-coin screen were the asset's drift, not our rule.

## Crowding, funding and open interest

`./positioning.py` reads Hyperliquid's public `metaAndAssetCtxs` and `fundingHistory` endpoints and
answers the one question fees do not: is the side we are on being paid to wait, or bled while it
waits? Positive funding means longs pay shorts, so our short earns and a long bleeds. It prints mark
price, hourly and 24h funding, the 7-day average annualised, open interest in USD, 24h volume,
premium to index, and what funding does to each open leg in kroner per day. `--line` gives one line
for the brief, `--snapshot` appends to `reports/positioning.csv` (the daily brief does this itself),
and the bot exposes the same numbers as `!fund`. No key, no tokens, arithmetic only.

Two alert rules use it (`"funding"` in `alerts.json`): BTC fires above 0.15% paid in 24 hours,
ETH above 0.20%, once a day, and re-arms when funding falls back under half the threshold. Deep
positive funding means longs are crowded and paying, which is where long squeezes start; deep
negative funding means the short side is crowded and paying, which is where short squeezes start.
Deploying a funding rule is silent, like every other rule.

## Rule audit, the code against the claims

`rule_audit.py` (cron 23:22) exists because of three bugs on 2026-12-12 that were all the same thing:
code drifting from the claim without anything complaining. It checks mechanically that both trend
strategies have all three exits in `monitor.py`, that sizing comes from `risk_state.json` rather than a
constant, that no open trade carries a retired trail, that stop direction is right, that risk and margin
stay inside the config caps, that open instruments are whitelisted and executable, that time stops do not
exceed the tested cap, and that every strategy in the ledger is one we run. Exit code 1 on any problem,
and it was self-tested by injecting the exact faults from today before being trusted.

## Audit and sleeve attribution

`./audit.py` does two things. It checks the ledger for the mistakes actually made so far (a refused
trade tracked as real, an FX rate applied to the wrong currency, a close without a reason, a
leveraged position without a stop), and it splits results by sleeve so crypto and equity can be
compared on net, after fees.

It exits non-zero on any integrity problem, and cron runs it at 23:20 before the report. The
`Sleeves` table in the daily report comes from the same code.

## Discord bot (needs a token to run)

`discord_bot.py` answers ten commands: `!book`, `!brief`, `!chart`, `!audit`, `!px <sym>`,
`!spark` (equity curve in text), `!levels` (armed alerts), `!news` (today's sweep), `!fund`
(funding, open interest, which side is paying), `!help`, and
`!queue <instrument> <long|short> <qty> <entry> [stop=X] [target=Y]`.
Lists go inside a code block so they stay narrow, footlines use Discord subtext so they render
smaller. Keepalive: `run_bot.sh` from cron every 5 minutes and at boot. It only answers the user
IDs listed in `notify.json`, and every answer is arithmetic or a file read, never a model.

`--selftest` exercises every handler without connecting, so the code can be checked before a token
exists. To go live: create an application at discord.com/developers, add a bot, enable the Message
Content intent, invite it to the server, then put the token in `notify.json` as `discord_token`.
Run it with `/home/agent/.venv-bot/bin/python discord_bot.py`.

## Monthly report

`./monthly_report.py` runs on the 1st at 07:05. Money first (gross, fees, net, fee drag, hit rate,
drawdown), then the sleeve split, then whether the book beat holding C25, the S&P or bitcoin, then
every closed trade with its exit reason. Writes `30-analysis/monthly/YYYY-MM.md` and posts a short
version. Deterministic, no model.
