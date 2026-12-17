#!/usr/bin/env python3
"""Paper trade ledger with executability checks.

Every proposed trade is checked against paper/whitelist.csv and paper/config.json
before it is accepted. A trade that could not actually be placed, sized or funded
on our real venue is recorded but flagged not-executable, so paper results never
quietly assume a trade we could not take.

Usage:
  ./paper.py list
  ./paper.py add --inst NVDA --side long --qty 1 --entry 150.49 --leverage 1 \
      --stop 140 --target 175 --fee-bps 10 --fee-source assumed --thesis "post-news dip"
  ./paper.py mark
  ./paper.py close --id 1 --price 165 --fee-bps 10 --fee-source assumed
  ./paper.py report
"""
import argparse
import csv
import json
import os
import sys
import urllib.request
from datetime import date, datetime

BASE = os.path.dirname(os.path.abspath(__file__))
CFG = os.path.join(BASE, "config.json")
WL = os.path.join(BASE, "whitelist.csv")
TR = os.path.join(BASE, "trades.csv")
MK = os.path.join(BASE, "marks.csv")

FIELDS = ["id", "strategy", "status", "opened", "instrument", "venue", "side", "qty", "entry",
          "leverage", "margin_dkk", "notional_dkk", "stop", "target", "liquidation",
          "fee_bps", "fee_source", "executable", "blockers", "closed", "exit",
          "fees_dkk", "pnl_dkk", "thesis", "group", "trigger", "time_stop_days",
          "trail_pct", "anchor", "rearm", "exit_reason"]


def equity_now():
    """Start capital plus everything actually realised. Risk sizes off this, so winning compounds."""
    c = cfg()
    base = float(c.get("equity_dkk", 500))
    try:
        realised = sum(float(r["pnl_dkk"] or 0) for r in trades() if r["status"] == "closed")
    except Exception:
        realised = 0.0
    return base + realised


def cfg():
    with open(CFG) as f:
        return json.load(f)


def whitelist():
    with open(WL, newline="") as f:
        return {r["instrument"]: r for r in csv.DictReader(f)}


def trades():
    if not os.path.exists(TR):
        return []
    with open(TR, newline="") as f:
        return list(csv.DictReader(f))


def save(rows):
    with open(TR, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=FIELDS)
        w.writeheader()
        for r in rows:
            w.writerow({k: r.get(k, "") for k in FIELDS})


def num(x, default=None):
    try:
        return float(x)
    except (TypeError, ValueError):
        return default


def to_dkk(amount, currency, c):
    if currency == "DKK":
        return amount
    if currency == "USD":
        return amount * c["fx_usd_dkk"]
    if currency == "EUR":
        return amount * c["fx_usd_dkk"] * 1.17  # rough, only used if a EUR row is added
    return amount


def check(args, wl, c, open_count):
    """Return (executable, blockers, numbers) for a proposed trade."""
    blockers = []
    warnings = []
    w = wl.get(args.inst)
    if not w:
        blockers.append("instrument not in whitelist")
        w = {}
    # the human 2026-11-28: technical possibility is the bar. Legal/licence status warns, it does not block.
    if w.get("legal_status") != "verified-ok":
        warnings.append(f"legal status {w.get('legal_status','unknown')}, not verified for DK retail")
    if not w.get("verified_on"):
        warnings.append("venue facts (fees, min size, leverage) not verified yet")
    # Crowding check for perp shorts. Measured 2026-12-08 on 707 entry days: a short taken while
    # longs were paying funding averaged +0.40R, the same short while funding was negative averaged
    # -0.34R. It warns rather than blocks because it is one in-sample finding, not a law.
    if str(w.get("asset_class", "")).startswith("crypto") and (getattr(args, "side", "") == "short"):
        try:
            import positioning
            coin = (w.get("venue") or "").split()[0]
            coin = {"BTC-PERP": "BTC", "ETH-PERP": "ETH"}.get(args.inst, args.inst.split("-")[0])
            fc = positioning.read(coin)["funding_24h"] * 100
            if fc <= 0:
                warnings.append(f"{coin} funding is {fc:+.3f}% per day, so shorts are paying. The short "
                                "rule measured -0.34R in this bucket against +0.40R when longs pay")
            else:
                warnings.append(f"{coin} funding {fc:+.3f}% per day, longs are paying (the better half of "
                                "the tested sample)")
        except Exception as e:
            warnings.append(f"funding check skipped ({e})")

    qty = num(args.qty, 0)
    entry = num(args.entry, 0)
    lev = num(args.leverage, 1)
    stop = num(args.stop)
    target = num(args.target)

    min_qty = num(w.get("min_qty"), 0)
    if qty < min_qty:
        blockers.append(f"qty {qty} below venue minimum {min_qty}")

    cur = w.get("currency") or "USD"
    notional = qty * entry
    notional_dkk = to_dkk(notional, cur, c)
    margin_dkk = notional_dkk / lev
    eq = equity_now() if c.get("compounding", True) else float(c["equity_dkk"])
    cap = c["max_margin_pct_of_equity"] / 100.0 * eq
    if margin_dkk > cap:
        blockers.append(f"margin {margin_dkk:,.0f} DKK exceeds {c['max_margin_pct_of_equity']}% cap ({cap:,.0f} DKK)")

    if lev > 1 and stop is None:
        blockers.append("leveraged position without a stop")

    lev_cap = num(w.get("leverage_cap"))
    if lev_cap and lev > lev_cap:
        blockers.append(f"leverage {lev} above venue cap {lev_cap}")

    # crude liquidation estimate: 1/leverage of price move, 0.5% maintenance buffer
    if lev <= 1:
        liq = 0.0 if args.side == "long" else float("inf")
    elif args.side == "long":
        liq = entry * (1 - 1.0 / lev + 0.005)
    else:
        liq = entry * (1 + 1.0 / lev - 0.005)

    if stop is not None and lev > 1:
        # liquidation must sit further from entry than the stop, otherwise the broker closes us first
        if args.side == "long" and stop <= liq:
            blockers.append(f"stop {stop} sits beyond liquidation {liq:.2f}: position dies before stop")
        if args.side == "short" and stop >= liq:
            blockers.append(f"stop {stop} sits beyond liquidation {liq:.2f}: position dies before stop")
        if entry:
            dist = abs(entry - stop) / entry * 100
            if dist < c["min_stop_distance_pct"]:
                blockers.append(f"stop only {dist:.1f}% away, inside the {c['min_stop_distance_pct']}% noise floor")
            risk_dkk = qty * abs(entry - stop) * (c["fx_usd_dkk"] if cur == "USD" else 1)
            maxrisk = c["max_risk_per_trade_pct"] / 100.0 * eq
            if risk_dkk > maxrisk:
                blockers.append(f"risk at stop {risk_dkk:,.0f} DKK exceeds {c['max_risk_per_trade_pct']}% of equity ({maxrisk:,.0f} DKK)")

    if not args.fee_bps or num(args.fee_bps, 0) <= 0:
        blockers.append("no fee assumption given")
    # fixed minimum ticket cost is what kills small accounts
    min_fee = num(w.get("min_fee_dkk"), c.get("min_commission_dkk", 0))
    fees_dkk = notional_dkk * (num(args.fee_bps, 0) / 10000.0) * 2 + min_fee * 2
    drag = (fees_dkk / notional_dkk * 100) if notional_dkk else 0
    if drag > c["max_fee_drag_pct"]:
        blockers.append(f"fee drag {drag:.1f}% of ticket ({fees_dkk:,.1f} DKK on {notional_dkk:,.0f} DKK), max {c['max_fee_drag_pct']}%")
    if args.fee_source != "verified":
        warnings.append("fees are assumed, not verified")

    if open_count >= c["max_open_positions"]:
        blockers.append(f"already at max open positions ({c['max_open_positions']})")

    return (len(blockers) == 0), blockers + [f"WARN: {x}" for x in warnings], dict(
        qty=qty, entry=entry, lev=lev, notional_dkk=notional_dkk,
        margin_dkk=margin_dkk, liq=liq, cur=cur)


def cmd_add(args):
    c, wl = cfg(), whitelist()
    if args.fee_bps is None:
        # default from the venue, so a crypto trade is not silently charged equity-sized fees
        args.fee_bps = str((wl.get(args.inst) or {}).get("fee_bps") or "10")
    rows = trades()
    same = sum(1 for r in rows if r["status"] == "open" and r.get("strategy") == args.strategy)
    exe, blockers, n = check(args, wl, c, sum(1 for r in rows if r["status"] == "open"))
    if same >= c.get("max_positions_per_strategy", 2):
        blockers.append(f"strategy {args.strategy} already holds {same} positions")
    tid = max([int(r["id"]) for r in rows], default=0) + 1
    rows.append({
        "id": tid, "strategy": args.strategy, "status": args.status, "opened": str(date.today()),
        "instrument": args.inst, "venue": (wl.get(args.inst) or {}).get("venue", "?"),
        "side": args.side, "qty": n["qty"], "entry": n["entry"], "leverage": n["lev"],
        "margin_dkk": round(n["margin_dkk"], 2), "notional_dkk": round(n["notional_dkk"], 2),
        "stop": args.stop or "", "target": args.target or "",
        "liquidation": round(n["liq"], 4), "fee_bps": args.fee_bps,
        "fee_source": args.fee_source, "executable": "yes" if exe else "no",
        "blockers": "; ".join(blockers), "thesis": args.thesis or "",
        "group": args.group, "trigger": args.trigger,
        "time_stop_days": args.time_stop_days or "",
        "trail_pct": args.trail_pct or "", "anchor": n["entry"],
        "rearm": args.rearm or "",
    })
    save(rows)
    print(f"trade {tid} recorded: {args.side} {n['qty']:g} {args.inst} @ {n['entry']} "
          f"x{n['lev']:g}  margin {n['margin_dkk']:,.0f} DKK  liq {n['liq']:.2f}")
    if exe:
        print("executable: YES")
    else:
        print("executable: NO")
        for b in blockers:
            print(f"  blocked: {b}")


def cmd_close(args):
    rows = trades()
    for r in rows:
        if int(r["id"]) == args.id:
            if r["status"] != "open":
                sys.exit(f"trade {args.id} is {r['status']}")
            qty, entry, lev = float(r["qty"]), float(r["entry"]), float(r["leverage"])
            notional = float(r["notional_dkk"])
            side = 1 if r["side"] == "long" else -1
            gross = (args.price - entry) * qty * side  # leverage sets margin, not PnL
            inst_cur = (whitelist().get(r["instrument"]) or {}).get("currency", "USD")
            fx = live_fx() or cfg().get("fx_usd_dkk", 6.8341)
            gross_dkk = gross * (fx if inst_cur == "USD" else 1)
            fees = notional * float(args.fee_bps) / 10000.0 * 2
            r["status"] = "closed"
            r["closed"] = str(date.today())
            r["exit"] = args.price
            r["fees_dkk"] = round(fees, 2)
            r["pnl_dkk"] = round(gross_dkk - fees, 2)
            save(rows)
            print(f"trade {args.id} closed at {args.price}: gross {gross_dkk:,.0f} DKK, fees {fees:,.0f} DKK, net {r['pnl_dkk']:,.0f} DKK")
            return
    sys.exit(f"no trade {args.id}")


def cmd_cancel(args):
    """Cancel a trade without hand-editing trades.csv.

    Queued trades become 'cancelled' and lose their trigger/rearm so the monitor
    cannot resurrect them. Open trades are refused: an open position is closed at
    a price with fees, not cancelled, otherwise the ledger would show a position
    that vanished with no P&L.
    """
    rows = trades()
    for r in rows:
        if int(r["id"]) == args.id:
            if r["status"] == "cancelled":
                sys.exit(f"trade {args.id} is already cancelled ({r['thesis'][:80]})")
            if r["status"] == "open":
                sys.exit(f"trade {args.id} is open, not queued. Use ./paper.py close --id {args.id} --price X "
                         "--fee-bps N so the exit and the fees are booked. If it was never really filled, "
                         "cancel it on the venue first and then close it at your entry price.")
            note = f"CANCELLED {date.today()}"
            if args.reason:
                note += f": {args.reason}"
            old = (r.get("thesis") or "").strip()
            r["thesis"] = (note + (" | " + old if old and not old.upper().startswith("CANCELLED") else ""))[:400]
            r["status"] = "cancelled"
            r["trigger"] = ""
            r["rearm"] = ""
            save(rows)
            print(f"trade {args.id} cancelled: {r['instrument']} {r['side']} {r['qty']} @ {r['entry']}")
            print(f"  reason: {args.reason or '(none given)'}")
            return
    sys.exit(f"no trade {args.id}")


def cmd_resize(args):
    """Shrink or grow an existing trade's qty in place, re-checking the gate.

    The gate runs again on the new size, so a resize cannot sneak past the margin
    cap or the per-trade risk rule. Only the qty, margin, notional and liquidation
    move; anything that would make the trade non-executable is refused.
    """
    rows, c, wl = trades(), cfg(), whitelist()
    for r in rows:
        if int(r["id"]) == args.id:
            if r["status"] != "open":
                sys.exit(f"trade {args.id} is {r['status']}, only open trades can be resized")
            ns = argparse.Namespace(inst=r["instrument"], side=r["side"], qty=args.qty,
                                    entry=r["entry"], leverage=r["leverage"], stop=r["stop"],
                                    target=r["target"], fee_bps=r["fee_bps"], fee_source=r["fee_source"],
                                    thesis=r["thesis"], strategy=r["strategy"], status=r["status"],
                                    group=r.get("group", ""), trigger=r.get("trigger", ""),
                                    time_stop_days=r.get("time_stop_days", ""), trail_pct=r.get("trail_pct", ""),
                                    rearm=r.get("rearm", ""))
            exe, blockers, n = check(ns, wl, c, len([x for x in rows if x["status"] == "open"]))
            if not exe:
                sys.exit(f"resize refused, the new size breaks the gate: " + "; ".join(blockers))
            old = float(r["qty"])
            r["qty"] = n["qty"]
            r["margin_dkk"] = round(n["margin_dkk"], 2)
            r["notional_dkk"] = round(n["notional_dkk"], 2)
            r["liquidation"] = round(n["liq"], 4)
            note = f"resized {old:g} -> {n['qty']:g} on {date.today()}"
            r["thesis"] = ((r.get("thesis") or "") + f" | {note}")[:400]
            save(rows)
            print(f"trade {args.id} resized {old:g} -> {n['qty']:g}, margin {r['margin_dkk']:,.0f} DKK, liq {r['liquidation']:.2f}")
            return
    sys.exit(f"no trade {args.id}")


def live_fx():
    """USD/DKK right now, so a close is not booked at a rate from two weeks ago."""
    try:
        return float(yahoo("DKK=X")[0])
    except Exception:
        return None


def yahoo(sym):
    url = f"https://query1.finance.yahoo.com/v8/finance/chart/{sym}?range=1d&interval=1d"
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=20) as r:
        d = json.load(r)["chart"]["result"][0]["meta"]
    return d["regularMarketPrice"], d["regularMarketTime"]


def cmd_mark():
    rows = trades()
    sym = {"NVDA": "NVDA", "SPY": "SPY", "MES": "ES=F", "NQ": "NQ=F", "BTC-PERP": "BTC-USD", "BTCEUR": "VBTC.DE"}
    out = []
    for r in rows:
        if r["status"] != "open":
            continue
        s = sym.get(r["instrument"], r["instrument"])
        try:
            px, ts = yahoo(s)
        except Exception as e:
            print(f"{r['instrument']}: no quote ({e})")
            continue
        d = (px - float(r["entry"])) * (1 if r["side"] == "long" else -1) * float(r["qty"])
        lev = float(r["leverage"])
        cur = (whitelist().get(r["instrument"]) or {}).get("currency", "USD")
        d_dkk = d * (6.8341 if cur == "USD" else 1)
        out.append((r["id"], r["instrument"], px, d_dkk, datetime.fromtimestamp(ts).isoformat()))
        print(f"#{r['id']} {r['instrument']}: last {px}  unrealised {d_dkk:,.0f} DKK  ({r['side']} {r['qty']} x{lev:g})")
    with open(MK, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["id", "instrument", "last", "unrealised_dkk", "as_of"])
        w.writerows(out)


def cmd_track():
    rows = trades()
    sym = {"NVDA": "NVDA", "SPY": "SPY", "MES": "ES=F", "NQ": "NQ=F",
           "BTC-PERP": "BTC-USD", "BTCEUR": "VBTC.DE", "C25": "^OMXC25", "GLD": "GLD"}
    print(f"{'id':>3} {'strategy':<12} {'inst':<8} {'side':<5} {'entry':>10} {'last':>10} {'move':>8} {'stop':>9} {'target':>9}  {'distance to stop':>16}")
    for r in rows:
        if r["status"] not in ("open", "queued"):
            continue
        try:
            px, _ = yahoo(sym.get(r["instrument"], r["instrument"]))
        except Exception as e:
            print(f"{r['id']:>3} {r['instrument']:<8} no quote ({e})")
            continue
        side = 1 if r["side"] == "long" else -1
        entry = float(r["entry"])
        mv = (px / entry - 1) * 100 * side
        stop = num(r["stop"])
        tgt = num(r["target"])
        d_stop = ((px - stop) / px * 100 * side) if stop else float("nan")
        print(f"{r['id']:>3} {r.get('strategy','-'):<12} {r['status']:<6} {r['instrument']:<8} {r['side']:<5} {entry:>10.2f} {px:>10.2f} {mv:>+7.2f}% "
              f"{(stop if stop else 0):>9.2f} {(tgt if tgt else 0):>9.2f}  {d_stop:>15.2f}%")


def cmd_report():
    c, rows = cfg(), trades()
    closed = [r for r in rows if r["status"] == "closed"]
    open_ = [r for r in rows if r["status"] == "open"]
    realised = sum(float(r["pnl_dkk"] or 0) for r in closed)
    fees = sum(float(r["fees_dkk"] or 0) for r in closed)
    print(f"equity (live)        {equity_now():>12,.0f} DKK   (config base {c['equity_dkk']:,.0f} + realised)")
    print(f"trades closed        {len(closed):>12}")
    print(f"realised net         {realised:>12,.0f} DKK")
    print(f"fees paid            {fees:>12,.0f} DKK")
    print(f"open positions       {len(open_):>12}")
    notexe = [r for r in open_ if r["executable"] != "yes"] + [r for r in closed if r["executable"] != "yes"]
    print(f"not executable       {len(notexe):>12}  (of {len(rows)} recorded)")
    strat = {}
    for r in rows:
        k = r.get("strategy") or "-"
        d = strat.setdefault(k, {"n": 0, "open": 0, "net": 0.0})
        d["n"] += 1
        if r["status"] == "open":
            d["open"] += 1
        else:
            d["net"] += float(r["pnl_dkk"] or 0)
    print("\nby strategy:")
    for k, d in sorted(strat.items()):
        print(f"  {k:<14} trades {d['n']:>2}  open {d['open']:>2}  realised {d['net']:>9,.0f} DKK")
    if notexe:
        print("\ntrades we could not actually take:")
        for r in notexe:
            print(f"  #{r['id']} {r['instrument']}: {r['blockers'][:110]}")


def cmd_list():
    for r in trades():
        print(f"#{r['id']:>3} {r['status']:<6} {r['side']:<5} {r['qty']:>8} {r['instrument']:<8} "
              f"@ {r['entry']:<9} x{r['leverage']:<4} exe={r['executable']:<3} {r['thesis'][:40]}")


p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
sub = p.add_subparsers(dest="cmd", required=True)
a = sub.add_parser("add")
a.add_argument("--inst", required=True)
a.add_argument("--side", choices=["long", "short"], required=True)
a.add_argument("--qty", required=True)
a.add_argument("--entry", required=True)
a.add_argument("--leverage", default="1")
a.add_argument("--stop")
a.add_argument("--target")
a.add_argument("--fee-bps", dest="fee_bps", default=None)
a.add_argument("--fee-source", dest="fee_source", default="assumed", choices=["assumed", "verified"])
a.add_argument("--thesis", default="")
a.add_argument("--strategy", default="discretionary")
a.add_argument("--status", default="open", choices=["open", "queued"])
a.add_argument("--group", default="")
a.add_argument("--trigger", default="")
a.add_argument("--time-stop-days", dest="time_stop_days", default="")
a.add_argument("--trail-pct", dest="trail_pct", default="")
a.add_argument("--rearm", default="")
b = sub.add_parser("close")
b.add_argument("--id", type=int, required=True)
b.add_argument("--price", type=float, required=True)
b.add_argument("--fee-bps", dest="fee_bps", default="10")
d = sub.add_parser("cancel")
d.add_argument("--id", type=int, required=True)
d.add_argument("--reason", default="")
e = sub.add_parser("resize")
e.add_argument("--id", type=int, required=True)
e.add_argument("--qty", required=True)
sub.add_parser("mark")
sub.add_parser("track")
sub.add_parser("report")
sub.add_parser("list")
args = p.parse_args()
fn = {"add": cmd_add, "close": cmd_close, "cancel": cmd_cancel, "resize": cmd_resize,
      "mark": cmd_mark, "report": cmd_report, "list": cmd_list, "track": cmd_track}[args.cmd]
fn(args) if args.cmd in ("add", "close", "cancel", "resize") else fn()
