#!/usr/bin/env python3
"""Watch the desk mailbox and say so on Discord when something arrives.

The mailbox is the shop's front door: every price and every page points at it. It has been open for
weeks with nobody watching it, which is the same silent-failure shape as a cron job that stopped.

Read only: this never sends a reply. Replies stay a deliberate act until the human says otherwise.

  ./inbox_watch.py            check and ping Discord about anything new
  ./inbox_watch.py --dry      check and print, no Discord, no state written
  ./inbox_watch.py --init     mark everything currently in the inbox as seen, say nothing

One message per run, not per mail, so a burst does not become ten pings. State is a set of already
announced Message-IDs, so a mail that stays unread is not announced twice.
"""
import argparse
import email
import imaplib
import json
import os
import re
import sys
from email.header import decode_header

BASE = os.path.dirname(os.path.abspath(__file__))
CRED = os.path.expanduser("~/.config/goose/mail.json")
STATE = os.path.join(BASE, "inbox_state.json")

NOISE = re.compile(r"no-?reply|do-?not-?reply|service@|noreply|notification|newsletter|"
                   r"mailer-daemon|@.*\.(facebook|twitter|x|linkedin)\.com", re.I)

# the human: do not ping about mail that does not need him. So an automated sender is announced only when
# its mail asks for something: money, documents, a decision, or an account at risk.
ACTION = re.compile(r"brug for|flere oplysninger|handling|begrænset|dokument|verificer|kræver|"
                    r"action required|needs? (your|more)|verify|suspend|limited|confirm your|"
                    r"invoice|faktura|betal|payment (failed|declined)|udløb|expire", re.I)


def clean_header(v):
    return "".join(p.decode(enc or "utf-8", "ignore") if isinstance(p, bytes) else p
                   for p, enc in decode_header(v or ""))


def load_state():
    if os.path.exists(STATE):
        return json.load(open(STATE))
    return {"seen": []}


def connect():
    c = json.load(open(CRED))
    m = imaplib.IMAP4_SSL(c["imap_host"], int(c.get("imap_port", 993)))
    m.login(c["user"], c["password"])
    return m, c


def unseen(m):
    m.select("INBOX")
    typ, data = m.search(None, "UNSEEN")
    ids = data[0].split() if data and data[0] else []
    out = []
    for i in ids[-40:]:
        typ, d = m.fetch(i, "(BODY.PEEK[HEADER.FIELDS (FROM SUBJECT DATE MESSAGE-ID)])")
        if not d or not d[0]:
            continue
        h = email.message_from_bytes(d[0][1])
        out.append({
            "id": (h.get("Message-ID") or f"uid-{i.decode()}").strip(),
            "from": clean_header(h.get("From")),
            "subject": clean_header(h.get("Subject")) or "(no subject)",
            "date": clean_header(h.get("Date")),
        })
    return out


def main():
    a = argparse.ArgumentParser()
    a.add_argument("--dry", action="store_true")
    a.add_argument("--init", action="store_true")
    p = a.parse_args()

    m, cfg = connect()
    got = unseen(m)
    st = load_state()
    seen = set(st.get("seen", []))

    if p.init:
        st["seen"] = sorted(seen | {g["id"] for g in got})
        json.dump(st, open(STATE, "w"), indent=1)
        print(f"marked {len(got)} unread message(s) as seen, nothing announced")
        return

    new = [g for g in got if g["id"] not in seen]
    if not new:
        print("inbox watch: nothing new")
        return

    quiet, loud = [], []
    for g in new:
        automated = bool(NOISE.search(g["from"])) or "paypal" in g["from"].lower()
        if automated and not ACTION.search(g["subject"] + " " + g["from"]):
            quiet.append(g)
        else:
            loud.append(g)

    who = lambda g: re.sub(r"<[^>]+>", "", g["from"]).strip().strip('"')[:40]
    for g in quiet:
        print(f"logged, no ping: {who(g)}: {g['subject'][:80]}")
    if not loud:
        print(f"inbox watch: {len(quiet)} new, none needing an answer, no ping")
        st["seen"] = sorted(seen | {g["id"] for g in new})
        json.dump(st, open(STATE, "w"), indent=1)
        return

    lines = []
    for g in loud:
        tag = "paypal" if "paypal" in g["from"].lower() else "human?"
        lines.append(f"[{tag}] {who(g)}: {g['subject'][:80]}")
    body = f"{len(loud)} mail needing you ({len(quiet)} other new, not sent)\n" + "\n".join(lines)

    print(body)
    if p.dry:
        print("dry: nothing sent, state untouched")
        return

    sys.path.insert(0, BASE)
    try:
        from alert import send
        send(body, key="inbox:" + ",".join(sorted(g["id"] for g in loud))[:60])
    except Exception as e:
        print(f"discord ping failed: {e}", file=sys.stderr)

    st["seen"] = sorted(seen | {g["id"] for g in new})
    json.dump(st, open(STATE, "w"), indent=1)


if __name__ == "__main__":
    main()
