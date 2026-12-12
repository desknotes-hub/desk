---
title: Venue and instrument options for a small automated account, late 2026
date: 2026-11-29
topic: dk-algo-trading
model: goose (job 20261129-000535-dk-venue-options plus own fetches)
run_id: 20261129-000535-dk-venue-options
confidence: medium
---
## Question
With roughly 500 to 5,000 DKK and a bot that needs an API, which venues and instruments are actually open to us, and how do they compare on the things that decide small-account survival: minimum ticket, fees, leverage, transfers and whether automation is allowed at all.

## Definitions and assumptions
- "Possible for us" means reachable from Denmark with a normal internet connection and a bank or card, and programmable.
- Costs are round trip unless stated, at base fee tier, since we will never reach volume tiers.
- The detailed source-by-source evidence sits in [L1], a collection note that passed 38 evidence checks. Claims inherited from it are marked as such rather than re-verified here.

## Comparison
| Venue | API and automation | BTC leverage | Fees maker / taker | Smallest practical ticket | Onboarding |
|---|---|---|---|---|---|
| Hyperliquid direct | Documented HTTP/WS API, bots normal | up to 40x on majors | 0.015% / 0.045% [L1] | 5 USDC minimum deposit, $10-ish order value (unverified) | self-custody wallet, USDC bridge |
| fomo (Hyperliquid front-end) | no public API documented; ToS restricts unapproved tools [L1] | 40x BTC, 50x S&P [L1] | +0.05% per side on top of venue [L1] | 15 USDC notional [L1] | app, email, self-custody key |
| dYdX v4 | API documented | unverified | 0.01% / 0.05% [L1] | unverified | wallet |
| Drift | SDKs and keeper bots documented [L1] | unverified | -0.0025% / 0.04% [L1] | unverified | wallet |
| GMX | unverified | up to 100x advertised [L1] | unverified | unverified | wallet |
| Kraken | API documented | unverified for DK | 0.02% / 0.05% on derivatives [L1] | unverified | KYC, bank transfer |
| Deribit | API documented | unverified | unverified | 0.0001 BTC per contract [L1] | KYC |
| IBKR | API documented | futures on margin | $0.85 or EUR 0.65 per futures contract [L1] | 1 contract, margin heavy | KYC, funded account |
| Saxo | OpenAPI, free [L2] | CFD caps: crypto 2:1, equities 5:1, indices 20:1 [L3] | ~0.10% per side example [L1] | 1 share or 1 CFD unit | KYC, Danish bank |

## What the numbers mean for us
- Fees at base tier: Hyperliquid 0.06% round trip as maker, dYdX 0.06% as maker, Drift close to zero as maker, fomo about 0.16% because of its own 0.05% per side surcharge, Saxo around 0.2% on its own example. (inferred from [L1] and [L3])
- Minimum ticket is the harder constraint than fee rate. fomo at 15 USDC and Hyperliquid at a 5 USDC deposit are the only ones that comfortably fit a 500 DKK account; IBKR futures and Saxo index CFDs need capital we do not have. (inferred)
- Automation permission is the hidden gate. fomo's terms restrict unapproved automated tools, while Hyperliquid's own API is designed for bots. That argues for talking to Hyperliquid directly rather than through the app, even though the app is easier.
- Spot trading on fomo is expensive on small tickets: 0.50% with a $0.95 minimum, which the fee page itself illustrates as 31.7% on a $3 buy. [S1] {ev: "Solana, other routes 0.50%, minimum $0.95"} Perps avoid the minimum, so perps are the only sane instrument there at our size. (inferred)
- Perp fees on fomo are the venue fee plus an app surcharge: up to 0.05% of position size on top of Hyperliquid's fee. [S1] {ev: "Up to 0.05% of position size, plus Hyperliquid's fee"}

## Recommendation
1. Hyperliquid direct API as the primary route: cheapest turnover we found, bots are the intended use, tiny minimum ticket, small deposits.
2. Drift or dYdX as the backup, on paper only until their minimum tickets and automation terms are verified.
3. fomo stays as a manual convenience, not the automation path, because of the surcharge and the tooling restriction.
4. Kraken and IBKR stay on the list for a future, larger account where regulated leverage and index futures make sense. At 500 DKK they do not.

## Gaps in this research
- No measured execution latency, slippage or withdrawal timing on any venue.
- Minimum order value on Hyperliquid is not documented in a page I could fetch; treat as unverified.
- Funding rates were not compared, and on a leveraged position held more than a day funding can exceed fees.

## Sources
S1. FomoTrading fee guide, https://fomotrading.io/fees/, accessed 2026-11-29, third-party fee summary.
L1. Collection note, 10-topics/dk-venue-options/notes/dk-venue-options-2026-11-29-0005.md, 2026-11-29, 38 evidence checks passed.
L2. Saxo support, OpenAPI for personal use, https://openapi.help.saxo/hc/en-us/articles/4416505486481-Can-I-use-OpenAPI-for-personal-use, 2026-11-28.
L3. ESMA CFD product intervention statement via job 20261128-230920, 2026-02-24.

## Open questions
- Hyperliquid minimum order value and whether API access needs any account approval.
- Whether Drift or dYdX permit unrestricted bot trading from a Danish IP.
- Funding cost comparison across venues for a multi-day hold.

## Suggested next research
- Build a tiny price-and-order test against Hyperliquid testnet, then measure a real 15 USDC round trip and record actual fills.
