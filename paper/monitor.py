#!/usr/bin/env python3
"""Price monitor. Deterministic, no model in the loop.

Every run it fetches quotes, closes anything whose stop, target or time stop has
fired, and promotes queued trades whose trigger is fully machine-checkable.
Anything that needs judgement is flagged and left alone.

This is a poller, not an exchange-side stop. A gap through the stop fills at
whatever price exists when the poll runs. On a live venue the real stop order
sits at the exchange; this is the paper equivalent and the backup.

Usage: ./monitor.py [--dry]
"""
import csv
import json
import os
import sys
import urllib.request
from datetime import date, datetime

BASE = os.path.dirname(os.path.abspath(__file__))
EV = os.path.join(BASE, "reports", "events.log")
SYM = {"NVDA": "NVDA", "SPY": "SPY", "C25": "^OMXC25", "GLD": "GLD",
       "BTC-PERP": "BTC-USD", "BTCEUR": "VBTC.DE", "MES": "ES=F", "NQ": "NQ=F"}
DEFAULT_TIME_STOP = {"sprint-dip": 3, "momo-short": 5, "carry": None, "manual": None, "fade-short": 20}
DRY = "--dry" in sys.argv


def load(p, d=None):
    if not os.path.exists(p):
        return d
    with open(p) as f:
        return json.load(f)


def rows():
    with open(os.path.join(BASE, "trades.csv"), newline="") as f:
        return list(csv.DictReader(f))


def save(rs):
    with open(os.path.join(BASE, "trades.csv"), "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=rs[0].keys())
        w.writeheader()
        w.writerows(rs)


HL = {"BTC-PERP": "BTC", "ETH-PERP": "ETH"}


def hl_mark(coin):
    """Mark price on Hyperliquid, which is the thing we would actually be filled against."""
    body = json.dumps({"type": "metaAndAssetCtxs"}).encode()
    req = urllib.request.Request("https://api.hyperliquid.xyz/info", data=body,
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=15) as r:
        d = json.load(r)
    names = [u["name"] for u in d[0]["universe"]]
    return float(d[1][names.index(coin)]["markPx"]) if coin in names else None


def yahoo_sym(inst):
    """Instrument -> Yahoo ticker. Any perp we have not listed by hand is <COIN>-USD, because a missing
    mapping is not a cosmetic problem: on 2026-12-26 three trades opened on ETH, BNB and CRV perps and the
    monitor 404ed every quote, so no stop and no target was being checked on a live position."""
    if inst in SYM:
        return SYM[inst]
    if inst.endswith("-PERP"):
        return inst[:-5] + "-USD"
    return inst


def hl_coin(inst):
    """Hyperliquid's coin name for an instrument, or None."""
    if inst in HL:
        return HL[inst]
    return inst[:-5] if inst.endswith("-PERP") else None


def quote(sym):
    u = f"https://query1.finance.yahoo.com/v8/finance/chart/{sym}?range=2d&interval=1d"
    req = urllib.request.Request(u, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=20) as r:
        d = json.load(r)["chart"]["result"][0]
    q = d["indicators"]["quote"][0]
    closes = [c for c in q["close"] if c]
    highs = [h for h in q["high"] if h]
    lows = [l for l in q["low"] if l]
    px = float(d["meta"]["regularMarketPrice"])
    coin = next((c for i, c in HL.items() if SYM.get(i) == sym), None)
    if coin is None and sym.endswith("-USD"):
        coin = sym[:-4]                       # BTC-USD -> BTC, and the same for every other perp
    if coin:
        try:
            px = hl_mark(coin) or px
        except Exception:
            pass  # coin not on the venue: Yahoo spot is a close enough stand-in
    return dict(px=px,
                close=(float(closes[-1]) if closes else None),
                high=(float(highs[-1]) if highs else None),
                low=(float(lows[-1]) if lows else None))


_DAILY = {}


def daily_range(sym, n=12):
    """Daily lows and highs for the last n completed days, so the rule's own exit can be checked.

    The paper desk exits a trend trade at its stop, its time stop, or when the close breaks back
    through the opposite Donchian level. That third exit was in the tested rule and was missing here,
    which meant the live book was holding trades longer than the rule that justified them.
    """
    if sym in _DAILY:
        return _DAILY[sym]
    u = f"https://query1.finance.yahoo.com/v8/finance/chart/{sym}?range=3mo&interval=1d"
    req = urllib.request.Request(u, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=20) as r:
        d = json.load(r)["chart"]["result"][0]
    q = d["indicators"]["quote"][0]
    t = d["timestamp"]
    lows, highs, closes = [], [], []
    for i, ts in enumerate(t[:-1]):          # drop today, which is still forming
        if q["low"][i] and q["high"][i]:
            lows.append(float(q["low"][i]))
            highs.append(float(q["high"][i]))
            closes.append(float(q["close"][i] or q["low"][i]))
    _DAILY[sym] = (lows[-n:], highs[-n:], closes[-n:])
    return _DAILY[sym]


def log(msg):
    os.makedirs(os.path.dirname(EV), exist_ok=True)
    line = f"{datetime.now().strftime('%Y-%m-%d %H:%M')} | {msg}"
    print(line)
    if not DRY:
        with open(EV, "a") as f:
            f.write(line + "\n")


def inst_ccy(inst):
    """Currency of the instrument, from the whitelist. Guessing USD converted a DKK index
    position by 6.87 and overstated both its PnL and its fees."""
    try:
        for row in csv.DictReader(open(os.path.join(BASE, "whitelist.csv"))):
            if row["instrument"] == inst:
                return (row.get("currency") or "USD").upper()
    except Exception:
        pass
    return "USD"


def close_trade(r, price, reason, c):
    fx = quote("DKK=X")["px"]
    conv = fx if inst_ccy(r["instrument"]) == "USD" else 1.0
    side = 1 if r["side"] == "long" else -1
    qty, entry = float(r["qty"]), float(r["entry"])
    gross = (price - entry) * qty * side * conv
    notional = abs(qty * entry * conv)
    fees = notional * float(r["fee_bps"] or 0) / 10000.0 * 2
    r["status"] = "closed"
    r["closed"] = str(date.today())
    r["exit"] = f"{price:.4f}"
    r["fees_dkk"] = f"{fees:.2f}"
    r["pnl_dkk"] = f"{gross - fees:.2f}"
    r["exit_reason"] = reason
    # the log and the alert speak R, not kroner: there is no account to report a balance of
    r_mult = ((price / entry) - 1) * side / 0.10 - (2 * float(r["fee_bps"] or 0) / 10000.0) / 0.10
    log(f"CLOSE #{r['id']} {r['instrument']} {r['side']} at {price:.2f} by {reason}: net {r_mult:+.2f}R")
    if reason.startswith(("stop", "trail")):
        # a stop is the one event worth waking him for
        try:
            from alert import high
            high(f"STOPPED OUT: {r['instrument']} {r['side']} #{r['id']} at {price:.2f} "
                 f"({reason}), net {r_mult:+.2f}R", key=f"stop:{r['id']}")
        except Exception as e:
            log(f"stop alert failed: {e}")


def rearm(r, rs, c):
    """Clone a closed trend trade back into the queue so the same idea can keep pressing.

    Only runs when the row carries an explicit rearm trigger. The successor inherits size,
    fee assumptions and group, resets its anchor, and waits for its own machine-checkable
    trigger, so a trend can be traded in several legs without a human re-queuing it.
    """
    trig = (r.get("rearm") or "").strip()
    if not trig:
        return False
    nid = max(int(x["id"]) for x in rs) + 1
    clone = dict(r)
    clone.update({"id": str(nid), "status": "queued", "opened": str(date.today()),
                  "closed": "", "exit": "", "fees_dkk": "", "pnl_dkk": "", "exit_reason": "",
                  "anchor": r["entry"], "trigger": trig})
    rs.append(clone)
    log(f"REARM #{nid} {clone['instrument']} {clone['side']} queued on {trig} (successor of #{r['id']})")
    return True


def trigger_met(trig, q, c):
    """None means wait, True means fire, False means the condition is unhappy but present."""
    if not trig or trig == "manual":
        return None
    kind, _, raw = trig.partition(":")
    lvl = float(raw) if raw else None
    if kind == "close_above":
        return None if q["close"] is None else q["close"] > lvl
    if kind == "close_below":
        return None if q["close"] is None else q["close"] < lvl
    # failed retest: price traded through the level intraday but closed back under it
    if kind == "fail_retest":
        if q["high"] is None or q["close"] is None:
            return None
        return q["high"] >= lvl and q["close"] < lvl
    # reclaim: price traded under the level intraday but closed back above it
    if kind == "break_retest":
        if q["low"] is None or q["close"] is None:
            return None
        return q["low"] <= lvl and q["close"] > lvl
    return None


def main():
    c = load(os.path.join(BASE, "config.json"), {})
    rs = rows()
    changed = False
    n_open = n_queued = n_skip = 0
    for r in rs:
        # only a live or queued row needs a price. Quoting the rest is how a cancelled wiring self-test
        # (SUI-PERP, cancelled 2026-12-18) went on logging `NO QUOTE ... 404` every 15 minutes for five days:
        # the ledger keeps its history, so the number of dead rows only ever grows.
        if r["status"] == "open":
            n_open += 1
        elif r["status"] == "queued":
            n_queued += 1
        else:
            n_skip += 1
            continue
        sym = yahoo_sym(r["instrument"])
        try:
            q = quote(sym)
            px = q["px"]
        except Exception as e:
            log(f"NO QUOTE {r['instrument']}: {e}")
            continue
        if r["status"] == "open":
            side = 1 if r["side"] == "long" else -1
            stop, tgt = float(r["stop"] or 0), float(r["target"] or 0)
            trail = float(r.get("trail_pct") or 0)
            trailed = False
            if trail:
                # anchor is the most favourable price seen; the trail ratchets behind it and never loosens
                anchor = float(r.get("anchor") or r["entry"])
                anchor = max(anchor, px) if side == 1 else min(anchor, px)
                r["anchor"] = f"{anchor:.4f}"
                tstop = anchor * (1 - trail / 100.0) if side == 1 else anchor * (1 + trail / 100.0)
                if side == 1:
                    trailed = not stop or tstop > stop
                    stop = max(stop, tstop) if stop else tstop
                else:
                    trailed = not stop or tstop < stop
                    stop = min(stop, tstop) if stop else tstop
                r["stop"] = f"{stop:.4f}"
            if stop and (px - stop) * side <= 0:
                close_trade(r, px, "trail" if trailed else "stop", c)
                changed = True
                changed = rearm(r, rs, c) or changed
                continue
            if tgt and (px - tgt) * side >= 0:
                close_trade(r, px, "target", c)
                changed = True
                changed = rearm(r, rs, c) or changed
                continue
            # the rule's own exit: close back through the opposite 10-day extreme
            if r["strategy"] in ("breakout-long", "rel-weak-short", "fade-short") and q["close"] is not None:
                try:
                    lows, highs, _ = daily_range(sym)
                    if side == 1 and lows and q["close"] < min(lows):
                        close_trade(r, px, "10-day low exit", c)
                        changed = True
                        changed = rearm(r, rs, c) or changed
                        continue
                    if side == -1 and highs and q["close"] > max(highs):
                        close_trade(r, px, "10-day high exit", c)
                        changed = True
                        changed = rearm(r, rs, c) or changed
                        continue
                except Exception as e:
                    log(f"{r['instrument']}: 10-day exit check failed ({e})")
            tsd = r.get("time_stop_days") or DEFAULT_TIME_STOP.get(r["strategy"])
            if tsd:
                held = (date.today() - datetime.strptime(r["opened"], "%Y-%m-%d").date()).days
                if held >= int(tsd):
                    close_trade(r, px, f"time stop {held}d", c); changed = True; continue
            log(f"hold #{r['id']} {r['instrument']} at {px:.2f}")
        elif r["status"] == "queued":
            grp = r.get("group") or ""
            if grp and any(o.get("group") == grp and o["status"] == "open" for o in rs):
                log(f"WAIT #{r['id']} {r['instrument']} group {grp} already has an open position")
                continue
            live = sum(1 for o in rs if o["status"] == "open")
            if live >= c.get("max_open_positions", 99):
                log(f"WAIT #{r['id']} {r['instrument']} at max open positions ({live})")
                continue
            met = trigger_met(r.get("trigger"), q, c)
            if met is True:
                r["status"] = "open"; r["opened"] = str(date.today())
                log(f"OPEN #{r['id']} {r['instrument']} {r['side']} trigger {r['trigger']} met, close {q['close']}")
                changed = True
            elif met is None and r.get("trigger") == "manual":
                log(f"WAIT #{r['id']} {r['instrument']} trigger needs a human call")
            elif not r.get("trigger"):
                log(f"WAIT #{r['id']} {r['instrument']} queued with no trigger")
            elif met is False:
                log(f"WAIT #{r['id']} {r['instrument']} trigger {r['trigger']} not met, close {q['close']}")
    if changed and not DRY:
        save(rs)
    # one line per run, on stdout only: the cron log is the proof the monitor is alive, and after the
    # cancelled-row fix a quiet ledger writes nothing at all. This is not an event, so it does not go to
    # events.log.
    print(f"{datetime.now().strftime('%Y-%m-%d %H:%M')} | monitor: {n_open} open, {n_queued} queued, "
          f"{n_skip} not live")


if __name__ == "__main__":
    main()
