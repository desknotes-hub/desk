#!/usr/bin/env python3
"""The weekly self-review: score the live rules against their own triggers, and check the plumbing.

the human does not want to babysit this. So the rules move their own size, on evidence, without waiting
for a human to notice. The triggers were written down before the results existed (`../notes/
2026-12-08-rule-switch-decision.md`), which is the only reason this is allowed to act:

  breakout-long   probation at 5% risk. Promote to 10% after 15 closed trades with positive net.
                  Retire after 15 closed trades with negative net.
  rel-weak-short  probation at 5%. Retire after 2 closed losses, because its evidence was 18 trades.
  anything        halt new signals if equity draws down 50% from its peak.

State lives in `risk_state.json` and `rules.py` reads its size from there, so a demotion takes effect
on the next daily scan without editing code. Every change is written into the report with the numbers
that caused it, so a human can audit the machine's own decisions later.

The second half is plumbing, because a desk that silently stops backing up looks identical to a desk
that works. It checks freshness of audit, backup, restore drill, bot, monitor, alerts and the rules
scan, and shouts in Discord if something has gone quiet.

  ./self_review.py            review and act
  ./self_review.py --dry      review only, no state changes, no Discord
"""
import csv
import json
import os
import subprocess
import sys
from datetime import date, datetime, timezone

BASE = os.path.dirname(os.path.abspath(__file__))
REPORTS = os.path.join(BASE, "reports")
STATE = os.path.join(BASE, "risk_state.json")
BACKUPS = os.path.expanduser("~/backups")
DRILL_LOG = "/srv/library/_runs/restore.log"
DRY = "--dry" in sys.argv

# trigger thresholds, written down in advance so the review cannot invent a reason to change size
PROMOTE_AFTER = 15
RETIRE_AFTER = 15
THIN_LOSS_LIMIT = 2
# 2026-12-17: sizing is a percentage of a virtual notional, and config.json caps a trade at 2% of it.
# These two numbers are the state machine's ends: probation runs at half the cap, full size is the cap.
# Before this the machine wanted 10%, which the gate then refused, so every promotion ended in a blocked
# order -- the rules looked risk-hungry and in fact could not trade at all.
FULL_RISK = 0.5
HALF_RISK = 0.25
HALT_DRAWDOWN = 50.0

FRESH = {
    "audit": (os.path.join(REPORTS, "audit.log"), 26 * 3600),
    "monitor": (os.path.join(REPORTS, "monitor.log"), 3600),
    "alerts": (os.path.join(REPORTS, "alerts.log"), 3600),
    "rules": (os.path.join(REPORTS, "rules.log"), 26 * 3600),
    "backup": (None, 26 * 3600),          # newest file in ~/backups
    "drill": (DRILL_LOG, 8 * 86400),      # weekly, so allow a week plus slack
}


def trades():
    with open(os.path.join(BASE, "trades.csv")) as f:
        return list(csv.DictReader(f))


def by_strategy(rows):
    out = {}
    for r in rows:
        st = r.get("strategy", "")
        d = out.setdefault(st, {"open": 0, "closed": 0, "net": 0.0, "net_r": 0.0, "wins": 0,
                                "losses": 0, "gross": 0.0, "fees": 0.0})
        if r.get("status") == "open":
            d["open"] += 1
        elif r.get("status") == "closed":
            d["closed"] += 1
            try:
                pnl = float(r.get("pnl_dkk") or 0)
                fee = float(r.get("fees_dkk") or 0)
            except ValueError:
                continue
            try:
                import units
                d["net_r"] += (units.trade_r(r) or 0.0)
            except Exception:
                pass
            d["net"] += pnl
            d["gross"] += pnl + fee
            d["fees"] += fee
            d["wins" if pnl > 0 else "losses"] += 1
    return out


def equity(rows):
    base = 500.0
    try:
        cfg = json.load(open(os.path.join(BASE, "config.json")))
        base = float(cfg.get("equity_dkk", base))
    except Exception:
        pass
    return base + sum(float(r.get("pnl_dkk") or 0) for r in rows if r.get("status") == "closed")


def load_state():
    if os.path.exists(STATE):
        try:
            return json.load(open(STATE))
        except Exception:
            pass
    return {}


def decide(stats, eq, hi):
    """(risk_pct, new_state, reason) per live strategy. Pure function of the numbers."""
    out = {}

    s = stats.get("breakout-long", {"closed": 0, "open": 0, "net": 0.0, "losses": 0})
    if eq < hi * (1 - HALT_DRAWDOWN / 100):
        out["breakout-long"] = (0.0, "halted", f"equity {eq:.0f} is more than {HALT_DRAWDOWN:g}% "
                                              f"below its peak {hi:.0f}")
    elif s["closed"] >= RETIRE_AFTER and s["net"] < 0:
        out["breakout-long"] = (0.0, "retired", f"{s['closed']} closed trades, net {s.get('net_r', 0.0):+.2f}R")
    elif s["closed"] >= PROMOTE_AFTER and s["net"] > 0:
        out["breakout-long"] = (FULL_RISK, "full", f"{s['closed']} closed trades, net {s.get('net_r', 0.0):+.2f}R")
    else:
        out["breakout-long"] = (HALF_RISK, "probation",
                                f"{s['closed']} closed of {PROMOTE_AFTER} needed, net {s.get('net_r', 0.0):+.2f}R")

    s = stats.get("rel-weak-short", {"closed": 0, "losses": 0, "net": 0.0})
    if s["losses"] >= THIN_LOSS_LIMIT:
        out["rel-weak-short"] = (0.0, "retired", f"{s['losses']} closed losses on an 18-trade edge")
    else:
        out["rel-weak-short"] = (HALF_RISK, "probation",
                                 f"{s['losses']} losses of {THIN_LOSS_LIMIT}, net {s.get('net_r', 0.0):+.2f}R")
    return out


def freshness():
    out = []
    for name, (path, limit) in FRESH.items():
        if name == "backup":
            files = [os.path.join(BACKUPS, f) for f in os.listdir(BACKUPS)] if os.path.isdir(BACKUPS) else []
            if not files:
                out.append((name, None, "no backups found"))
                continue
            path = max(files, key=os.path.getmtime)
        if not os.path.exists(path):
            note = f"missing {os.path.basename(path)}"
            if name == "drill" and os.path.exists("/srv/library/_runs/restore_drill.sh"):
                age = datetime.now().timestamp() - os.path.getmtime("/srv/library/_runs/restore_drill.sh")
                if age < FRESH["drill"][1]:
                    note = "not run yet, installed under 8 days ago"     # not a problem, just young
                    out.append((name, 0, note))
                    continue
            out.append((name, None, note))
            continue
        age = datetime.now().timestamp() - os.path.getmtime(path)
        out.append((name, age, f"{age / 3600:.1f}h old" + ("" if age <= limit else f", limit {limit / 3600:.0f}h")))
    return out


def bot_running():
    try:
        r = subprocess.run(["pgrep", "-f", "discord_bot.py"], capture_output=True, text=True)
        return bool(r.stdout.strip())
    except Exception:
        return False


def main():
    rows = trades()
    stats = by_strategy(rows)
    eq = equity(rows)
    hist = []
    for ln in open(os.path.join(REPORTS, "history.csv")):
        parts = ln.strip().split(",")
        if len(parts) >= 2:
            try:
                hist.append(float(parts[1]))
            except ValueError:
                pass
    hi = max([eq] + hist)

    state = load_state()
    decisions = decide(stats, eq, hi)
    changes = []
    for k, (risk, st, why) in decisions.items():
        old = state.get(k, {})
        if old.get("risk_pct") != risk or old.get("state") != st:
            was = (f"{old['risk_pct']:g}% {old['state']}" if old else "no previous state")
            changes.append(f"{k}: {was} -> {risk:g}% {st} ({why})")
        state[k] = {"risk_pct": risk, "state": st, "since": str(date.today()), "why": why}

    fresh = freshness()
    stale = [f"{n} {d}" for n, age, d in fresh if age is None or age > FRESH[n][1]]
    bot = bot_running()

    try:
        import units
        _b = units.book_r(rows)
    except Exception:
        _b = {"n": 0, "total": 0.0, "mean": 0.0, "win_pct": 0.0, "best": 0.0, "worst": 0.0}
    lines = [f"# Self review, {date.today()}", "",
             f"Closed {_b['n']} trades, {_b['total']:+.2f}R in total, {_b['mean']:+.2f}R a trade, "
             f"{_b['win_pct']:.0f}% winners, best {_b['best']:+.2f}R, worst {_b['worst']:+.2f}R", "",
             "## Rules", "",
             "| strategy | state | risk | closed | net R | why |", "|---|---|---|---|---|---|"]
    for k in ("breakout-long", "rel-weak-short"):
        s = stats.get(k, {"closed": 0, "net": 0.0})
        lines.append(f"| {k} | {state[k]['state']} | {state[k]['risk_pct']:g}% | {s['closed']} | "
                     f"{s.get('net_r', 0.0):+.2f} | {state[k]['why']} |")
    lines += ["", "## Changes this run", ""]
    lines += [f"- {c}" for c in changes] or ["- none"]
    lines += ["", "## Plumbing", "", "| check | age | note |", "|---|---|---|"]
    for n, age, d in fresh:
        lines.append(f"| {n} | {'n/a' if age is None else f'{age / 3600:.1f}h'} | {d} |")
    lines.append(f"| bot process | n/a | {'running' if bot else 'NOT RUNNING'} |")
    problems = list(stale) + ([] if bot else ["bot process is not running"])

    text = "\n".join(lines) + "\n"
    out = os.path.join(REPORTS, f"self_review-{date.today()}.md")
    if not DRY:
        open(out, "w").write(text)
        json.dump(state, open(STATE, "w"), indent=1)
    print(text)

    summary = (f"self review {date.today()}: {_b['n']} closed, {_b['total']:+.2f}R, "
               + ", ".join(f"{k} {risk:g}% {st}" for k, (risk, st, _) in decisions.items())
               + (f"; {len(changes)} size change(s)" if changes else "")
               + (f"; STALE: {', '.join(problems)}" if problems else "; plumbing ok"))
    print(summary)

    if not DRY:
        with open(os.path.join(REPORTS, "self_review.log"), "a") as f:
            f.write(summary + "\n")
        if problems or changes:
            try:
                import alert
                msg = summary if not problems else summary + "\nneeds a look: " + "; ".join(problems)
                alert.send(msg, key=f"selfreview:{date.today().isocalendar()[1]}")
            except Exception as e:
                print(f"could not send to discord: {e}")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
