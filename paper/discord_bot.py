#!/usr/bin/env python3
"""Read-mostly Discord bot for the paper desk.

Formatting rules: everything that is a list or a table goes inside a ``` block so it stays
narrow and monospaced, and every footline uses Discord subtext (-# ) which renders smaller.
Discord has no font-size control, so those two tricks are the whole toolkit.

Safety rules: every answer is arithmetic or a file read, never a model. Write commands only touch
the paper ledger. Only the user IDs in notify.json get a reply.

  --selftest exercises every handler without a gateway connection.

Run with /home/agent/.venv-bot/bin/python discord_bot.py
"""
import csv
import json
import re
import os
import subprocess
import sys
import urllib.request
from datetime import date, datetime, timezone

BASE = os.path.dirname(os.path.abspath(__file__))
PAPER = os.path.join(BASE, "paper.py")
REPORTS = os.path.join(BASE, "reports")
CONF = os.path.expanduser("~/.config/goose/notify.json")
SELFTEST = "--selftest" in sys.argv
SPARK = "▁▂▃▄▅▆▇█"
SYMS = {"btc": "BTC-USD", "eth": "ETH-USD", "spx": "^GSPC", "ndx": " ^NDX".strip(),
        "c25": "^OMXC25", "vix": "^VIX", "nvda": "NVDA", "10y": "^TNX", "usd": "DKK=X"}


def conf():
    return json.load(open(CONF)) if os.path.exists(CONF) else {}


def allowed_ids():
    return {str(v) for v in (conf().get("users") or {}).values()}


def table(rows, width=None, limit=1800):
    """Monospaced block, trimmed to fit one Discord message."""
    body = "\n".join(rows)[:limit]
    return f"```\n{body}\n```"


def small(text):
    return "\n".join(f"-# {ln}" for ln in text.splitlines())


def rows(path, **kw):
    p = path if os.path.isabs(path) else os.path.join(BASE, path)
    if not os.path.exists(p):
        return []
    return list(csv.DictReader(open(p)))


def num(x):
    try:
        return float(x)
    except (TypeError, ValueError):
        return 0.0


def money(x, unit="kr"):
    return f"{x:+,.0f} {unit}" if x else "0"


# ---------------------------------------------------------------- commands

def cmd_book(_=None):
    rs = rows("trades.csv")
    live = [r for r in rs if r["status"] in ("open", "queued")]
    closed = [r for r in rs if r["status"] == "closed"]
    realised = sum(num(r["pnl_dkk"]) for r in closed)
    lines = []
    for r in live:
        tag = "OPEN" if r["status"] == "open" else "WAIT"
        stop = f"stop {num(r['stop']):,.0f}" if r["stop"] else "no stop"
        lines.append(f"{tag:<4} #{r['id']:<2} {r['side'].upper():<5} {r['instrument']:<9} "
                     f"{num(r['entry']):>9,.0f}  {stop:<14} {r['strategy']}")
    if not lines:
        lines.append("nothing open or queued")
    out = table(lines)
    foot = f"{len(live)} live · {len(closed)} closed · realised {money(realised)} · " \
           f"fees {sum(num(r['fees_dkk']) for r in closed):.0f} kr"
    return out + "\n" + small(foot)


def cmd_brief(_=None):
    hist = rows("reports/history.csv")
    rs = rows("trades.csv")
    closed = [r for r in rs if r["status"] == "closed"]
    realised = sum(num(r["pnl_dkk"]) for r in closed)
    if hist:
        eq = num(hist[-1]["equity_dkk"])
        unreal = num(hist[-1].get("unrealised_dkk"))
        peak = max(num(h["equity_dkk"]) for h in hist)
        dd = (eq / peak - 1) * 100
    else:
        eq, unreal, dd = 500 + realised, 0, 0
    out = [f"**Equity {eq:,.0f} kr** from 500"]
    out.append(table([f"realised    {money(realised):>10}",
                      f"unrealised  {money(unreal):>10}",
                      f"drawdown    {dd:>9.1f}%",
                      f"open        {sum(1 for r in rs if r['status'] == 'open'):>10}"]))
    return "\n".join(out) + "\n" + small("!chart for the picture, !book for the positions")


def cmd_audit(_=None):
    p = subprocess.run([sys.executable, os.path.join(BASE, "audit.py")],
                       capture_output=True, text=True, cwd=BASE)
    out = (p.stdout or "").strip()
    if not out:
        return "audit produced nothing"
    att = []
    problems = []
    grab = False
    for ln in out.splitlines():
        if ln.startswith("| sleeve"):
            grab = True
            continue
        if grab and ln.startswith("|---"):
            continue
        if grab and ln.startswith("|"):
            parts = [x.strip() for x in ln.strip("|").split("|")]
            if len(parts) < 7:
                continue
            att.append(f"{parts[0]:<13} {parts[2]:>2} closed  {parts[3]:>4} won  "
                       f"{parts[6]:>7} net  {parts[5]:>3} fees")
            continue
        if ln.startswith("|"):
            grab = False
        if ln.startswith("- "):
            problems.append(ln[2:])
    out_txt = table(att or ["no closed trades yet"])
    if problems:
        out_txt += "\n" + small("problems: " + "; ".join(problems)[:400])
    else:
        out_txt += "\n" + small("integrity clean")
    return out_txt


def cmd_chart(_=None):
    venv = os.path.expanduser("~/.venv-chart/bin/python")
    out = os.path.join(REPORTS, "latest.png")
    try:
        subprocess.run([venv, os.path.join(BASE, "chart.py"), "--out", out],
                       capture_output=True, timeout=120, cwd=BASE)
    except Exception as e:
        return None, f"chart failed: {e}"
    return (out if os.path.exists(out) else None), ""


def quote(sym):
    u = f"https://query1.finance.yahoo.com/v8/finance/chart/{sym}?range=1mo&interval=1d"
    req = urllib.request.Request(u, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=15) as r:
        d = json.load(r)["chart"]["result"][0]
    cl = [c for c in d["indicators"]["quote"][0]["close"] if c]
    return d["meta"]["regularMarketPrice"], (cl[-2] if len(cl) > 1 else None)


def cmd_px(text):
    key = (text or "btc").strip().lower()
    sym = SYMS.get(key, key.upper())
    try:
        px, prev = quote(sym)
    except Exception as e:
        return f"could not price {key}: {e}"
    chg = f"{(px / prev - 1) * 100:+.2f}%" if prev else "n/a"
    return table([f"{key.upper():<6} {px:>12,.2f}   today {chg:>8}"]) + "\n" + small(f"{sym}")


def cmd_spark(_=None):
    hist = rows("reports/history.csv")
    eq = [num(h["equity_dkk"]) for h in hist if h.get("equity_dkk")]
    if len(eq) < 3:
        return "not enough history yet"
    lo, hi = min(eq), max(eq)
    rng = (hi - lo) or 1
    line = "".join(SPARK[min(7, int((v - lo) / rng * 7))] for v in eq[-60:])
    return (table([line]) +
            "\n" + small(f"equity, last {min(60, len(eq))} days · low {lo:,.0f} kr · "
                         f"high {hi:,.0f} kr · now {eq[-1]:,.0f} kr"))


def cmd_levels(_=None):
    try:
        a = json.load(open(os.path.join(BASE, "alerts.json")))
    except Exception as e:
        return f"no alert config: {e}"
    lines = ["LEVELS"] + [f"  {lv['label']:<10} {lv['direction']:<5} {lv['level']:>10,.0f}"
                          for lv in a.get("levels", [])]
    lines.append("DAILY MOVES")
    lines += [f"  {m['label']:<10} {m['pct']:>4}% or more" for m in a.get("moves", [])]
    lines.append("EXTREMES")
    lines += [f"  {e['label']:<10} new {e['lookback']}-day {e['direction'].replace('new_', '')}"
              for e in a.get("extremes", [])]
    return table(lines) + "\n" + small("anything that pings you is a stop or the kill switch")


def cmd_ctx(_=None):
    """The context panel: funding, distance from the 20-day high, news, book."""
    p = subprocess.run([sys.executable, os.path.join(BASE, "context.py")],
                       capture_output=True, text=True, cwd=BASE, timeout=120)
    out = (p.stdout or "").strip() or (p.stderr or "").strip()[:400]
    return out.replace("**", "")[:1900]


def cmd_fund(_=None):
    """Funding, open interest and who is paying whom. Public data, arithmetic only."""
    import positioning
    lines = []
    for coin in positioning.COINS:
        try:
            s = positioning.read(coin)
        except Exception as e:
            lines.append(f"{coin}  no read ({e})")
            continue
        who, tag = positioning.verdict(s)
        lines.append(f"{coin} {s['mark']:>8,.0f} usd  {tag}")
        lines.append(f"  {who}")
        lines.append(f"  oi {positioning.usd(s['oi_usd']):>10}   vol 24h {positioning.usd(s['vol_24h_usd'])}")
        lines.append(f"  7d avg {positioning.pct(s['funding_7d'], 4)}/hr = {s['funding_apr']:+.0f}%/yr")
        for leg in positioning.own_legs(s):
            lines.append(f"  {leg}")
    return table(lines) + "\n" + small("hyperliquid public data · positive funding = longs pay shorts")


def cmd_news(_=None):
    d = os.path.join(REPORTS, f"news-{date.today()}.md")
    if not os.path.exists(d):
        return "no sweep saved for today"
    txt = open(d).read().strip()
    return txt[:1500] + "\n" + small("headlines as published, unverified")


def cmd_queue(text):
    parts = (text or "").split()
    if len(parts) < 4:
        return "usage: `!queue <instrument> <long|short> <qty> <entry> [stop=X] [target=Y]`"
    inst, side, qty, entry = parts[0], parts[1].lower(), parts[2], parts[3]
    if side not in ("long", "short"):
        return "side must be long or short"
    args = ["python3", PAPER, "add", "--inst", inst, "--side", side, "--qty", qty,
            "--entry", entry, "--status", "queued", "--trigger", "manual",
            "--thesis", "queued from discord by the human, needs a trigger review"]
    for p in parts[4:]:
        if "=" in p:
            k, v = p.split("=", 1)
            if k.lower() in ("stop", "target", "leverage"):
                args += [f"--{k.lower()}", v]
    p = subprocess.run(args, capture_output=True, text=True, cwd=BASE, timeout=60)
    return table([ln for ln in ((p.stdout or "") + (p.stderr or "")).strip().splitlines()[:8]])


def cmd_help(_=None):
    cmds = [("!book", "open, queued and closed trades"),
            ("!brief", "equity, realised, drawdown"),
            ("!chart", "the picture as a PNG"),
            ("!audit", "sleeve split and integrity"),
            ("!px btc", "price and daily move"),
            ("!spark", "equity curve in text"),
            ("!levels", "what alerts are armed"),
            ("!news", "today's headline sweep"),
            ("!fund", "funding, open interest, who pays"),
            ("!ctx", "funding, 20d high, news, book in one"),
            ("!queue", "add a paper trade, does not open it")]
    return table([f"{c:<9} {d}" for c, d in cmds]) + "\n" + small("paper only, nothing here touches a venue")


COMMANDS = {"!book": cmd_book, "!brief": cmd_brief, "!audit": cmd_audit,
            "!help": cmd_help, "!spark": cmd_spark, "!levels": cmd_levels,
            "!news": cmd_news, "!fund": cmd_fund, "!ctx": cmd_ctx}


def dispatch(text):
    text = (text or "").strip()
    cmd, _, rest = text.partition(" ")
    if cmd == "!queue":
        return cmd_queue(rest)
    if cmd == "!px":
        return cmd_px(rest)
    fn = COMMANDS.get(cmd)
    return fn() if fn else cmd_help()


def selftest():
    ok = True
    for c in ("!book", "!brief", "!audit", "!help", "!spark", "!levels", "!news", "!fund", "!ctx",
              "!px btc", "!queue", "!bogus"):
        try:
            out = str(dispatch(c))
        except Exception as e:
            out = f"EXC {e}"
        bad = out.startswith("EXC")
        ok = ok and not bad
        print(f"{c:<10} {'FAIL' if bad else 'ok':<5} {len(out):>5} chars  "
              f"{out.splitlines()[0][:56] if out.splitlines() else ''}")
    path, _ = cmd_chart()
    print(f"{'!chart':<10} {'ok' if path else 'FAIL':<5}       {path}")
    return ok and bool(path)


INBOX = "/srv/library/_inbox"
CHAT = os.path.join(INBOX, "chat.jsonl")
ATTACH = os.path.join(INBOX, "attachments")


def _safe(name):
    keep = re.sub(r"[^A-Za-z0-9._-]+", "-", os.path.basename(name or "file"))
    return keep.strip("-.")[:80] or "file"


async def intake(msg):
    """Store an attachment, or queue a plain message. Returns the paths saved, empty if only text was queued."""
    os.makedirs(ATTACH, exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H%M%S")
    saved = []
    for a in msg.attachments:
        path = os.path.join(ATTACH, f"{stamp}-{_safe(a.filename)}")
        await a.save(path)
        saved.append(path)
    row = {"at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
           "author": str(msg.author), "channel": str(getattr(msg.channel, "name", msg.channel)),
           "dm": msg.guild is None, "text": (msg.content or "")[:4000], "files": saved}
    with open(CHAT, "a") as f:
        f.write(json.dumps(row) + "\n")
    print(f"inbox: {len(saved)} file(s), {len(row['text'])} chars", flush=True)
    return saved


def main():
    token = conf().get("discord_token")
    if not token:
        print("no discord_token in ~/.config/goose/notify.json")
        return 1
    import discord
    intents = discord.Intents.default()
    intents.message_content = True
    client = discord.Client(intents=intents)

    @client.event
    async def on_ready():
        print(f"bot up as {client.user}", flush=True)

    @client.event
    async def on_message(msg):
        if msg.author.bot:
            return
        if str(msg.author.id) not in allowed_ids():
            return
        # Anything that is not a command is kept: files land on disk, words land in the inbox queue.
        # A webhook can only write to Discord; the bot can read, which is why uploads work here.
        if msg.attachments or not (msg.content or "").startswith("!"):
            try:
                saved = await intake(msg)
                if saved:
                    await msg.channel.send(small("saved: " + ", ".join(saved)))
                # no check mark on quiet messages: the human asked for the reaction to stop, and a silent
                # bot that still records everything is the same intake without the noise
            except Exception as e:
                await msg.channel.send(small(f"intake error: {e}")[:400])
            return
        try:
            if msg.content.startswith("!chart"):
                path, note = cmd_chart()
                if path:
                    await msg.channel.send(note or None, file=discord.File(path))
                else:
                    await msg.channel.send(note)
                return
            await msg.channel.send(dispatch(msg.content)[:1900])
        except Exception as e:
            await msg.channel.send(small(f"error: {e}")[:400])

    client.run(token)
    return 0


if __name__ == "__main__":
    sys.exit(0 if selftest() else 1) if SELFTEST else sys.exit(main())
