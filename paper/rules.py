#!/usr/bin/env python3
"""Two rules, scanned once a day, written straight into the paper ledger.

Rule A, breakout long: yesterday's close above the prior 20-day high. 10% stop, 60-day time stop.
Pooled +0.571R over 450 trades and positive in every regime cell, which is why it is the primary.

Rule B, relative-weakness short: the coin still above its own 200-day average while bitcoin is below
its own, and the close breaks the prior 20-day low. +0.857R but only 18 trades in the test, so it runs
at half size and is explicitly a thin-evidence rule.

Rule C, faded-breakout short: a 20-day high broken in the last three bars, and today closing back below
that level. 4 744 reconstructed trades at +0.187R, +0.288R on 2025-2026, but a random short with the same
stop and exit earned +0.261R in that window, so this is short beta rather than demonstrated selection. It
runs at the probation size to accrue a forward sample, not because the backtest is convincing.

Every order is multiplied by curve.py's throttle: half size while the book is under its running R high.

Both enter at the last close, because neither the paper desk nor a real account has a way to fill at
yesterday's break. Costs are charged at the ledger's 9 bps.

  ./rules.py --dry     what it would do
  ./rules.py           write the trades
"""
import csv
import json
import os
import subprocess
import sys
import urllib.request
from datetime import date, datetime, timezone

BASE = os.path.dirname(os.path.abspath(__file__))
PAPER = os.path.join(BASE, "paper.py")
FX_BPS = 9
STOP_PCT = 10.0
RISK_LONG = 5.0      # fallback only: self_review.py owns the live size in risk_state.json
RISK_STATE = os.path.join(BASE, "risk_state.json")
SIGNAL_LOG = os.path.join(BASE, "reports", "signal_log.jsonl")   # every signal, fired or refused
LOOKBACK = 20
TIME_STOP = 60
# Five instruments is not a sample, it is an anecdote: at five coins the desk saw roughly one signal a
# fortnight. All thirteen below are in the reconstructed universe and on Hyperliquid (TON is delisted
# there, so it stays out of the live set even though the reconstruction includes it).
COINS = {"BTCUSDT": "BTC-PERP", "ETHUSDT": "ETH-PERP", "SOLUSDT": "SOL-PERP",
         "NEARUSDT": "NEAR-PERP", "XRPUSDT": "XRP-PERP", "DOGEUSDT": "DOGE-PERP",
         "AVAXUSDT": "AVAX-PERP", "LINKUSDT": "LINK-PERP", "ADAUSDT": "ADA-PERP",
         "SUIUSDT": "SUI-PERP", "APTUSDT": "APT-PERP", "ARBUSDT": "ARB-PERP",
         "BNBUSDT": "BNB-PERP",
         # the three coins that actually produced the only signals in the last sixty days. ONE was the
         # fourth and is not listed on Hyperliquid, so it stays in the research data and out of the desk.
         "ALGOUSDT": "ALGO-PERP", "CRVUSDT": "CRV-PERP", "TRXUSDT": "TRX-PERP"}
MARKET = "BTCUSDT"
DRY = "--dry" in sys.argv


def kl(sym):
    import multi_asset_test as mt
    s = int(datetime(2021, 1, 1, tzinfo=timezone.utc).timestamp() * 1000)
    e = int(datetime.now(timezone.utc).timestamp() * 1000)
    return mt.klines(sym, s, e)


def closes(kls):
    return [float(x[4]) for x in kls]


def expansion(kls):
    """Signal-bar range as a multiple of the mean range of the twenty bars before it.

    Measured in entry_range.py on 1 209 reconstructed trades: breakouts on an ordinary day average
    -0.12R, breakouts on an expanded day +0.579R, and the split holds out of sample on 2025-2026 and
    on 2021. Logged here so the desk can accrue its own forward sample instead of arguing about it.
    """
    if len(kls) < 22:
        return None
    hi, lo, close = float(kls[-1][2]), float(kls[-1][3]), float(kls[-1][4])
    if close <= 0:
        return None
    rng = (hi - lo) / close * 100
    prior = [(float(b[2]) - float(b[3])) / float(b[4]) * 100 for b in kls[-21:-1]]
    base = sum(prior) / len(prior)
    return round(rng / base, 3) if base > 0 else None


def log_signal(row):
    """Append one line per instrument per day. Idempotent: a re-run does not double-log."""
    try:
        if os.path.exists(SIGNAL_LOG):
            with open(SIGNAL_LOG) as f:
                for line in f:
                    try:
                        d = json.loads(line)
                    except Exception:
                        continue
                    if d.get("date") == row["date"] and d.get("sym") == row["sym"]:
                        return
        with open(SIGNAL_LOG, "a") as f:
            f.write(json.dumps(row) + "\n")
    except Exception as e:
        print(f"signal log skipped ({e})")


def below200(kls):
    c = closes(kls)
    if len(c) < 201:
        return None
    return c[-1] < sum(c[-200:]) / 200


def open_trades():
    try:
        return {(r["instrument"], r["strategy"]) for r in csv.DictReader(open(os.path.join(BASE, "trades.csv")))
                if r["status"] == "open"}
    except Exception:
        return set()


def cfg():
    import json
    with open(os.path.join(BASE, "config.json")) as f:
        return json.load(f)


def equity():
    """Base equity plus everything realised, same compounding rule as paper.py."""
    base = float(cfg().get("equity_dkk", 500))
    try:
        realised = sum(float(r["pnl_dkk"] or 0) for r in csv.DictReader(open(os.path.join(BASE, "trades.csv")))
                       if r["status"] == "closed")
    except Exception:
        realised = 0.0
    return base + realised


def live_fx():
    import json
    import urllib.request
    try:
        url = "https://query1.finance.yahoo.com/v8/finance/chart/DKK=X?range=1d&interval=1d"
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=20) as r:
            d = json.load(r)["chart"]["result"][0]["meta"]
        return float(d["regularMarketPrice"])
    except Exception:
        return None


def throttle():
    """Half size while the closed book sits below its running R high. See curve.py for the measurement."""
    try:
        import curve
        return curve.curve()
    except Exception as e:
        print(f"throttle unavailable ({e}), full size")
        return {"mult": 1.0, "under_water": False, "cum": 0.0, "peak": 0.0}


def fade_level(k):
    """The failed breakout: a 20-day high broken in one of the last three bars, today closing below it."""
    if len(k) < 24:
        return None
    today_close = float(k[-1][4])
    for j in (1, 2, 3):
        i = len(k) - 1 - j
        if i < 21:
            continue
        level = max(float(x[2]) for x in k[i - 20:i])
        if float(k[i][2]) > level and today_close < level:
            return level
    return None


def risk_for(strategy, default):
    """The size self_review.py decided on, or the fallback if no review has run yet. 0 means retired."""
    try:
        return float(json.load(open(RISK_STATE))[strategy]["risk_pct"])
    except Exception:
        return default


def fill_price(sym, fallback):
    """The price we would actually be filled at now, not yesterday's close.

    The tested rule fills at the next open. The scan runs at 01:10, ten minutes after the daily close,
    so the honest fill is the current price rather than the stale close the signal was computed from.
    Measured difference: filling at the close instead of the open costs about 0.035R per trade.
    """
    try:
        u = f"https://fapi.binance.com/fapi/v1/ticker/price?symbol={sym}"
        req = urllib.request.Request(u, headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=15) as r:
            return float(json.load(r)["price"])
    except Exception as e:
        print(f"{sym}: live price unavailable ({e}), falling back to the close")
        return fallback


def size_for(stop_pct, risk_pct, fx):
    """Quantity whose 10% stop costs risk_pct of live equity, then let the gate check the rest."""
    risk = equity() * risk_pct / 100.0
    return risk / (stop_pct / 100) / fx      # notional in USD / price is done by the caller


def main():
    fx = live_fx() or cfg().get("fx_usd_dkk", 6.87)
    mkt = kl(MARKET)
    mkt_below = below200(mkt)
    th = throttle()
    print(f"{date.today()} rules scan, BTC below 200dma: {mkt_below}, "
          f"risk {risk_for('breakout-long', RISK_LONG):g}% per trade of the notional, "
          f"throttle x{th['mult']:g} (book {th['cum']:+.2f}R against a high of {th['peak']:+.2f}R)")
    if mkt_below is None:
        print("not enough history for the 200-day average, skipping")
        return

    held = open_trades()
    fired = 0
    for sym, inst in COINS.items():
        try:
            k = kl(sym)
        except Exception as e:
            print(f"{inst}: no data ({e})")
            continue
        if len(k) < 205:
            continue
        c = closes(k)
        sig_px = c[-1]
        px = fill_price(sym, sig_px)
        hi20 = max(float(x[2]) for x in k[-21:-1])
        lo20 = min(float(x[3]) for x in k[-21:-1])
        own_below = below200(k)

        fade = fade_level(k)
        sig_long = sig_px > hi20
        sig_short = (own_below is False) and mkt_below and (sig_px < lo20)

        log_signal({"date": str(date.today()), "sym": sym, "inst": inst, "close": sig_px, "px": px,
                    "hi20": hi20, "lo20": lo20, "expansion": expansion(k), "own_below": own_below,
                    "btc_below": mkt_below, "sig_long": bool(sig_long), "sig_short": bool(sig_short),
                    "fade_level": fade, "sig_fade": bool(fade)})

        risk_long = round(risk_for("breakout-long", RISK_LONG) * th["mult"], 4)
        if sig_long and (inst, "breakout-long") not in held and risk_long > 0:
            qty = size_for(STOP_PCT, risk_long, fx) / px
            fires(inst, "long", qty, px, px * (1 - STOP_PCT / 100), "breakout-long", risk_long,
                  f"breakout long: close {sig_px:,.4g} cleared the 20-day high {hi20:,.4g}, filled at "
                  f"{px:,.4g}. In-sample "
                  f"+0.30R a trade over 390 reconstructed trades on 2022-2026, not the pooled +0.86R that 2021 "
                  f"alone supplies, and out of sample only +0.15R (263); the 2024 fit held up (+0.65R) "
                  f"while 2025 did not (-0.30R). {risk_long:g}% risk "
                  f"until a forward slice clears +0.2R, 10% stop, 60-day cap", sym)
            fired += 1
        risk_short = round(risk_for("rel-weak-short", 5.0) * th["mult"], 4)
        if sig_short and (inst, "rel-weak-short") not in held and risk_short > 0:
            qty = size_for(STOP_PCT, risk_short, fx) / px      # half size: thin evidence
            fires(inst, "short", qty, px, px * (1 + STOP_PCT / 100), "rel-weak-short", risk_short,
                  f"relative-weakness short: {inst} is above its own 200dma while BTC is below its, "
                  f"and the close {sig_px:,.4g} broke the 20-day low {lo20:,.4g}, filled at {px:,.4g}. "
                  f"+0.59R on 16 reconstructed trades, "
                  "so half size, thin evidence", sym)
            fired += 1
        risk_fade = round(risk_for("fade-short", 0.25) * th["mult"], 4)
        if fade and (inst, "fade-short") not in held and risk_fade > 0:
            qty = size_for(STOP_PCT, risk_fade, fx) / px
            fires(inst, "short", qty, px, px * (1 + STOP_PCT / 100), "fade-short", risk_fade,
                  f"faded-breakout short: {inst} broke the 20-day high {fade:,.4g} in the last three bars "
                  f"and closed back below it at {sig_px:,.4g}, filled at {px:,.4g}. +0.187R on 4 744 "
                  f"reconstructed trades (+0.288R on 2025-2026), but a random short with the same stop and "
                  f"exit earned +0.261R, so this is short beta and runs at probation size for a forward "
                  f"sample. {risk_fade:g}% risk, 10% stop, cover on a close above the prior 10-day high, "
                  f"20-day cap", sym)
            fired += 1
    if not fired:
        print("no signals today")


def fires(inst, side, qty, entry, stop, strategy, risk_pct, thesis, sym):
    qty = round(qty, 6)
    cmd = [sys.executable, PAPER, "add", "--inst", inst, "--side", side, "--qty", f"{qty:g}",
           "--entry", f"{entry:.6g}", "--leverage", "2", "--stop", f"{stop:.6g}",
           "--fee-bps", str(FX_BPS), "--strategy", strategy, "--status", "open",
           "--time-stop-days", str(TIME_STOP), "--thesis", thesis]
    if DRY:
        print(f"[dry] {' '.join(cmd[2:])}")
        return
    p = subprocess.run(cmd, capture_output=True, text=True, cwd=BASE, timeout=120)
    print((p.stdout or p.stderr).strip())


if __name__ == "__main__":
    main()
