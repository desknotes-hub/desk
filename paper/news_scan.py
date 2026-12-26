#!/usr/bin/env python3
"""Morning news sweep: what could hit the market today, filtered hard.

Runs a handful of searches, keeps only headlines containing a term that has actually moved
markets, drops anything already seen, and posts a short list with links. Headlines are
untrusted text from the open web: they are quoted, never obeyed, and never treated as
evidence until a page is fetched and checked.

Usage: ./news_scan.py [--dry]
"""
import json
import os
import re
import subprocess
import sys
from datetime import date, datetime

BASE = os.path.dirname(os.path.abspath(__file__))
REP = os.path.join(BASE, "reports")
SEEN = os.path.join(REP, "news_seen.json")
SEARCH = "/home/agent/bin/search"
DRY = "--dry" in sys.argv

QUERIES = [
    "stocks fall news",
    "bitcoin price news",
    "federal reserve rate decision",
    "economic data inflation jobs this week",
]

# terms that have moved markets this year. anything else is noise for our purposes.
HOT = ["fed", "fomc", "rate cut", "rate hike", "interest rate", "inflation", "cpi", "ppi",
       "payroll", "jobs report", "unemployment", "tariff", "sanction", "war", "opec", "oil",
       "default", "downgrade", "crash", "halt", "circuit breaker", "liquidation", "bankrupt",
       "sec ", "lawsuit", "investigation", "etf", "quantum", "hack", "exploit", "earnings",
       "guidance", "10-q", "resign", "shutdown", "treasury", "yield", "bond"]


VERB = ("says", " as ", "after", "falls", "fall", "rises", "jumps", "slides", "slips",
        "warns", "cuts", "raises", "hike", "beats", "misses", "plans", "unveils", "posts",
        "surges", "plunges", "drops", "tumbles", "soars", "halts", "probes", "delays",
        "resign", "slashes", "boosts", "extends", "hits", "tops", "cools", "accelerat")


def parse(out):
    """search prints '- Title' then an indented url."""
    items, title = [], None
    for ln in out.splitlines():
        s = ln.strip()
        if s.startswith("- "):
            title = s[2:].strip()
        elif title and s.startswith("http"):
            items.append((title, s))
            title = None
    return items


def scan():
    seen = json.load(open(SEEN)) if os.path.exists(SEEN) else {}
    fresh, new_seen = [], dict(seen)
    used_dom, used_key = set(), set()
    for q in QUERIES:
        try:
            out = subprocess.run([SEARCH, q], capture_output=True, text=True, timeout=90).stdout
        except Exception as e:
            fresh.append((q, f"search failed: {e}", ""))
            continue
        for title, url in parse(out):
            key = re.sub(r"\W+", "", title.lower())[:80]
            if key in seen:
                continue
            if not any(t in title.lower() for t in HOT):
                continue
            if any(k in url for k in ("/go/v1/",)):
                continue  # redirector, no readable link
            if url.rstrip("/").count("/") <= 2:
                continue  # site root, not a story
            if not any(v in title.lower() for v in VERB):
                continue  # calendar or index page dressed as a headline
            dom = re.sub(r"^https?://(www\.)?", "", url).split("/")[0]
            if dom in used_dom or re.sub(r"\W+", "", title.lower())[:40] in used_key:
                continue
            new_seen[key] = date.today().isoformat()
            used_dom.add(dom); used_key.add(re.sub(r"\W+", "", title.lower())[:40])
            fresh.append((q, title, url))
            if len(fresh) >= 6:
                break
    if not DRY:
        os.makedirs(REP, exist_ok=True)
        json.dump(new_seen, open(SEEN, "w"))
    return fresh


def main():
    items = scan()
    if not items:
        body = "Nothing new that clears the impact filter this morning."
    else:
        lines = ["**Morning sweep, things that could move it today**", ""]
        for q, title, url in items:
            lines.append(f"- {title}")
            if url:
                lines.append(f"  <{url}>")
        lines += ["", "_Headlines as published, unverified. I fetch and check before acting on any of them._"]
        body = "\n".join(lines)
    os.makedirs(REP, exist_ok=True)
    if not DRY:
        open(os.path.join(REP, f"news-{date.today()}.md"), "w").write(body)
    print(body)
    if not items and not DRY:
        # an empty sweep is not news. The report file and the log still record that the scan ran.
        with open(os.path.join(REP, "news.log"), "a") as lf:
            lf.write(f"{datetime.now():%Y-%m-%d %H:%M} 0 items, nothing posted\n")
        return
    # Nothing is posted from here any more: this script writes the report, and outlook.py reads it
    # and posts one combined message (news + where the market sits) to the main channel.
    with open(os.path.join(REP, "news.log"), "a") as lf:
        lf.write(f"{datetime.now():%Y-%m-%d %H:%M} {len(items)} items, report written\n")


if __name__ == "__main__":
    main()
