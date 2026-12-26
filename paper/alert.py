#!/usr/bin/env python3
"""Phone alerts over a Discord webhook, plus the check that decides when to shout.

Two things live here:
  send(text, key)   posts to the webhook in notify.json / DISCORD_WEBHOOK, with suppression so
                    the same alert does not repeat for REPEAT_HOURS.
  --check           evaluates alerts.json rules against live prices and the paper book, and only
                    sends the ones that actually tripped.

Nothing here needs a model or a token. It either trips a stated threshold or stays quiet.

Usage: ./alert.py --check [--dry]      ./alert.py "message"
"""
import hashlib
import json
import os
import sys
import time
import urllib.error
import urllib.request
from datetime import date, datetime

BASE = os.path.dirname(os.path.abspath(__file__))
CFG = os.path.join(BASE, "alerts.json")
STATE = os.path.join(BASE, "reports", "alerts_state.json")
DEFAULT_WEBHOOK = os.path.expanduser("~/.config/goose/notify.json")
REPEAT_HOURS = 4
# keys whose messages are about the book and go quiet while it is paper
BOOK_KEYS = {"move", "level", "ext", "nearstop", "funding", "killswitch", "weekly", "brief",
             "selfreview", "fund", "chart"}
DRY = "--dry" in sys.argv


def book_enabled():
    """False puts the book notices to sleep while everything is paper. Only the messages *about the book*
    consult this: news and job alerts use their own senders."""
    try:
        return bool(json.load(open(os.path.join(BASE, "config.json"))).get("notify_book", True))
    except Exception:
        return True


BOUNTY_KEYS = {"radar", "bounty"}
# keys that are about work-for-hire go to their own channel. Everything else stays in the main one.


def webhook(channel="main"):
    """Resolve a webhook by channel name. 'main' keeps the old single-channel behaviour; any other
    name reads <channel>_webhook from the config, so a caller never has to hard-code a URL."""
    if channel == "main":
        env = os.environ.get("DISCORD_WEBHOOK")
        if env:
            return env
    name = "discord_webhook" if channel == "main" else f"{channel}_webhook"
    for p in (DEFAULT_WEBHOOK, os.path.join(BASE, "notify.json")):
        if not os.path.exists(p):
            continue
        try:
            d = json.load(open(p))
        except Exception:
            continue
        url = d.get(name)
        if url:
            return url
        if channel == "main":
            url = d.get("webhook")
            if url:
                return url
    return None


def channel_for(key, channel=None):
    """Explicit channel wins; otherwise the key prefix decides, so radar keeps its routing even when
    an older caller does not know the channel exists."""
    if channel:
        return channel
    return "bounties" if str(key).split(":")[0] in BOUNTY_KEYS else "main"


def send(text, key="manual", channel=None):
    """Post to Discord. Returns True if it went out, False if suppressed or unconfigured."""
    if str(key).split(":")[0] in BOOK_KEYS and not book_enabled():
        print(f"book notices are off (paper): {key}")
        return False
    channel = channel_for(key, channel)
    url = webhook(channel)
    if not url:
        print(f"alert not sent: no {channel} discord webhook configured")
        return False
    state = json.load(open(STATE)) if os.path.exists(STATE) else {}
    h = hashlib.sha1(f"{key}:{text}".encode()).hexdigest()[:16]
    last = state.get(h, 0)
    if time.time() - last < REPEAT_HOURS * 3600:
        print(f"alert suppressed (repeat within {REPEAT_HOURS}h): {key}")
        return False
    if DRY:
        print(f"[dry] would post: {text[:200]}")
        return True
    body = json.dumps({"content": text[:1900]}).encode()
    # Discord sits behind Cloudflare, which returns 1010 to the default python-urllib agent
    req = urllib.request.Request(url, data=body,
                                 headers={"Content-Type": "application/json",
                                          "User-Agent": "curl/8.5.0"})
    try:
        with urllib.request.urlopen(req, timeout=15) as r:
            ok = r.status in (200, 204)
    except urllib.error.HTTPError as e:
        print(f"discord refused ({e.code}): {e.read()[:200]}")
        return False
    except Exception as e:
        print(f"discord unreachable: {e}")
        return False
    if ok:
        state[h] = time.time()
        os.makedirs(os.path.dirname(STATE), exist_ok=True)
        json.dump(state, open(STATE, "w"))
    return ok


def send_file(path, text="", key=None, url=None):
    """Post a PNG to Discord with an optional caption. Same suppression rules as send()."""
    if str(key).split(":")[0] in BOOK_KEYS and not book_enabled():
        print(f"book notices are off (paper): {key}")
        return False
    url = url or webhook()
    if not url:
        print("file not sent: no discord webhook configured")
        return False
    key = key or os.path.basename(path)
    state = json.load(open(STATE)) if os.path.exists(STATE) else {}
    if time.time() - state.get("file:" + key, 0) < REPEAT_HOURS * 3600:
        print(f"file suppressed (repeat within {REPEAT_HOURS}h): {key}")
        return False
    if DRY:
        print(f"[dry] would upload {path}")
        return True
    boundary = "----goose" + os.urandom(8).hex()
    body = b""
    if text:
        body += (f"--{boundary}\r\nContent-Disposition: form-data; name=\"content\"\r\n\r\n"
                 f"{text[:1900]}\r\n").encode()
    with open(path, "rb") as f:
        blob = f.read()
    body += (f"--{boundary}\r\nContent-Disposition: form-data; name=\"file\"; "
             f"filename=\"{os.path.basename(path)}\"\r\nContent-Type: image/png\r\n\r\n").encode()
    body += blob + f"\r\n--{boundary}--\r\n".encode()
    req = urllib.request.Request(url, data=body, headers={
        "Content-Type": f"multipart/form-data; boundary={boundary}",
        "User-Agent": "curl/8.5.0"})
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            ok = r.status in (200, 204)
    except urllib.error.HTTPError as e:
        print(f"discord refused upload ({e.code}): {e.read()[:200]}")
        return False
    except Exception as e:
        print(f"upload failed: {e}")
        return False
    if ok:
        state["file:" + key] = time.time()
        os.makedirs(os.path.dirname(STATE), exist_ok=True)
        json.dump(state, open(STATE, "w"))
    return ok


def closes(sym, n):
    u = f"https://query1.finance.yahoo.com/v8/finance/chart/{sym}?range=3mo&interval=1d"
    req = urllib.request.Request(u, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=20) as r:
        d = json.load(r)["chart"]["result"][0]
    return [c for c in d["indicators"]["quote"][0]["close"] if c][-n:]


def user_id(name):
    for p in (DEFAULT_WEBHOOK, os.path.join(BASE, "notify.json")):
        if os.path.exists(p):
            try:
                return (json.load(open(p)).get("users") or {}).get(name)
            except Exception:
                continue
    return None


def high(text, key=None):
    """High severity: pings the human directly. Use only for things that need him now."""
    uid = user_id("the human")
    return send((f"<@{uid}> " if uid else "") + text, key=key or "high")


def quote(sym):
    u = f"https://query1.finance.yahoo.com/v8/finance/chart/{sym}?range=1mo&interval=1d"
    req = urllib.request.Request(u, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=20) as r:
        d = json.load(r)["chart"]["result"][0]
    q = d["indicators"]["quote"][0]
    cl = [c for c in q["close"] if c]
    return dict(px=float(d["meta"]["regularMarketPrice"]), prev=float(cl[-2]) if len(cl) > 1 else None)


def load_state():
    return json.load(open(STATE)) if os.path.exists(STATE) else {}


def save_state(st):
    os.makedirs(os.path.dirname(STATE), exist_ok=True)
    json.dump(st, open(STATE, "w"))


def check():
    """Only shout when something changes state, not every time a price sits near a line.

    Rules keep their own memory:
      levels   fire on the crossing, then disarm until price moves REARM_PCT back through it
      moves    fire at each whole multiple of the threshold, once per day
      extremes fire on a new N-day low or high, once per day
      stops    fire when a position comes within 1%, once per day
    """
    c = json.load(open(CFG))
    st = load_state()
    rules = st.setdefault("rules", {})
    today = date.today().isoformat()
    fired = 0

    def fire(rid, text, existed):
        """First sighting of a rule is recorded, not announced, so deploying a rule is quiet."""
        r = rules.setdefault(rid, {})
        r["last"] = time.time()
        if not existed:
            print(f"baseline recorded for {rid}, no alert sent")
            return 0
        return send(text, key=rid)

    for w in c.get("moves", []):
        try:
            q = quote(w["symbol"])
        except Exception as e:
            print(f"skip {w['label']}: {e}")
            continue
        if not q["prev"]:
            continue
        chg = (q["px"] / q["prev"] - 1) * 100
        step = int(abs(chg) // w["pct"])
        rid = f"move:{w['symbol']}"
        existed = rid in rules
        r = rules.setdefault(rid, {"step": 0, "date": ""})
        if r.get("date") != today:
            r["step"], r["date"] = 0, today
        if step > r["step"]:
            r["step"] = step
            fired += fire(rid,
                          f"**{w['label']}** {q['px']:,.2f} ({chg:+.1f}% today), "
                          f"{step * w['pct']}% band or worse", existed)

    for lv in c.get("levels", []):
        try:
            q = quote(lv["symbol"])
        except Exception:
            continue
        below = lv["direction"] == "below"
        crossed = q["px"] <= lv["level"] if below else q["px"] >= lv["level"]
        band = lv.get("rearm_pct", 1.5) / 100.0
        rid = f"level:{lv['label']}:{lv['level']}"
        existed = rid in rules
        r = rules.setdefault(rid, {"armed": True})
        if crossed and r.get("armed", True):
            r["armed"] = False
            fired += fire(rid,
                          f"**{lv['label']}** {q['px']:,.2f} crossed {lv['direction']} "
                          f"{lv['level']:,}. Will stay quiet until it comes back "
                          f"{lv.get('rearm_pct', 1.5)}% the other side", existed)
        elif not crossed:
            back = q["px"] > lv["level"] * (1 + band) if below else q["px"] < lv["level"] * (1 - band)
            if back:
                r["armed"] = True

    for ex in c.get("extremes", []):
        try:
            cl = closes(ex["symbol"], ex["lookback"] + 5)
            q = quote(ex["symbol"])
        except Exception:
            continue
        n = ex["lookback"]
        if len(cl) < n + 1:
            continue
        window = cl[-n - 1:-1]  # exclude the current print
        rid = f"ext:{ex['symbol']}:{ex['direction']}:{n}"
        existed = rid in rules
        r = rules.setdefault(rid, {"date": ""})
        new_low = q["px"] < min(window)
        new_high = q["px"] > max(window)
        hit = new_low if ex["direction"] == "new_low" else new_high
        if hit and r.get("date") != today:
            r["date"] = today
            word = "low" if ex["direction"] == "new_low" else "high"
            fired += fire(rid,
                          f"**{ex['label']}** {q['px']:,.2f} is a new {n}-day {word}", existed)

    import csv
    stopmap = {"C25": "^OMXC25", "BTC-PERP": "BTC-USD", "ETH-PERP": "ETH-USD"}

    def stop_sym(inst):
        if inst in stopmap:
            return stopmap[inst]
        return inst[:-5] + "-USD" if inst.endswith("-PERP") else inst
    for r in csv.DictReader(open(os.path.join(BASE, "trades.csv"))):
        if r["status"] != "open" or not r["stop"]:
            continue
        try:
            q = quote(stop_sym(r["instrument"]))
        except Exception:
            continue
        dist = abs(q["px"] - float(r["stop"])) / q["px"] * 100
        rid = f"nearstop:{r['id']}"
        existed = rid in rules
        st_r = rules.setdefault(rid, {"date": "", "armed": True})
        if dist < 1 and st_r.get("armed", True) and st_r.get("date") != today:
            st_r["date"], st_r["armed"] = today, False
            fired += fire(rid,
                          f"**{r['instrument']} {r['side']}** {dist:.2f}% from its stop at "
                          f"{r['stop']} (last {q['px']:,.2f}, trade #{r['id']})", existed)
        elif dist > 2:
            st_r["armed"] = True

    # funding extremes: the crowded side pays, and a crowded side is where squeezes start
    for f in c.get("funding", []):
        rid = f"funding:{f['coin']}"
        try:
            import positioning
            s = positioning.read(f["coin"])
        except Exception as e:
            print(f"skip funding {f['coin']}: {e}")
            continue
        f24 = s["funding_24h"] * 100          # per cent paid over the last 24 hours
        lim = float(f.get("threshold_24h_pct", 0.15))
        existed = rid in rules
        st_f = rules.setdefault(rid, {"armed": True, "date": ""})
        if abs(f24) >= lim and st_f.get("armed", True) and st_f.get("date") != today:
            st_f["date"], st_f["armed"] = today, False
            side = "longs are crowded and paying" if f24 > 0 else "shorts are crowded and paying"
            fired += fire(rid,
                          f"**{f['coin']} funding {f24:+.2f}% in 24h**, {side}. "
                          f"Most crowded {f['coin']} rate since the rule armed; squeezes start here.",
                          existed)
        elif abs(f24) < lim / 2:
            st_f["armed"] = True

    # kill switch: equity against its peak, straight from the daily history
    try:
        import csv as _csv
        hist = list(_csv.DictReader(open(os.path.join(BASE, "reports", "history.csv"))))
        cfg = json.load(open(os.path.join(BASE, "config.json")))
        eq = [float(h["equity_dkk"]) for h in hist if h.get("equity_dkk")]
        if len(eq) > 1:
            peak = max(eq)
            dd = (eq[-1] / peak - 1) * 100
            kill = cfg.get("kill_switch_drawdown_pct", 50)
            rid = "killswitch"
            existed = rid in rules
            r = rules.setdefault(rid, {"armed": True})
            if dd <= -kill and r.get("armed", True):
                r["armed"] = False
                if existed:
                    fired += high(f"KILL SWITCH: the book is {dd:.1f}% off its peak, "
                                  f"past the {kill}% limit. Nothing new opens until you look.", key=rid)
                else:
                    print("baseline recorded for killswitch, no alert sent")
            elif dd > -kill * 0.5:
                r["armed"] = True
    except Exception as e:
        print(f"kill switch check skipped: {e}")

    save_state(st)
    print(f"{datetime.now():%Y-%m-%d %H:%M} | alert check: {fired} sent")
    return fired


if __name__ == "__main__":
    if "--check" in sys.argv:
        check()
    elif len(sys.argv) > 1:
        send(" ".join(sys.argv[1:]))
    else:
        print(__doc__)
