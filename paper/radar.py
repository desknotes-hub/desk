#!/usr/bin/env python3
"""A money radar: find work we could actually do, cheaply, without a model call per item.

Jonas has no coding background, so any plan that depends on him finding bugs by hand is not a plan.
His part is the account, the identity and the payout. The finding and the doing are ours. This script
therefore only hunts for work that matches what we can already build: Python, small automations,
scrapers, data pipelines, monitoring, CLIs.

Two sources, both public and free, both fetched with plain HTTP so a run costs nothing but bandwidth:

  GitHub   open issues carrying a bounty label, filtered by keyword score and repo size. Repo stars are
           checked with a second call because the bounty label is also used by spam repos.
  HN       the monthly "Freelancer? Seeking freelancer?" threads, where small paid jobs get posted as
           comments. Filtered by the same keyword set.

Everything new since the last run goes into reports/radar-<date>.md and a short Discord line. Seen
items are remembered in radar_seen.json so the same bounty does not get announced twice.

  ./radar.py             scan and report
  ./radar.py --dry       scan, print, do not touch state or Discord
"""
import json
import os
import re
import sys
import urllib.error
import urllib.request
from datetime import date, datetime, timedelta, timezone

BASE = os.path.dirname(os.path.abspath(__file__))
REPORTS = os.path.join(BASE, "reports")
SEEN = os.path.join(BASE, "radar_seen.json")
DRY = "--dry" in sys.argv

UA = {"User-Agent": "Mozilla/5.0 (goose radar)", "Accept": "application/vnd.github+json"}
TOKEN_FILE = os.path.expanduser("~/.config/goose/github.json")
# repos whose issues we would actually be able to contribute to, so a paid or mergeable task there is
# worth more than a random bounty label on a repo we have never heard of
WATCH = ["ccxt/ccxt", "freqtrade/freqtrade", "jesse-ai/jesse", "hummingbot/hummingbot"]


def token():
    try:
        return json.load(open(TOKEN_FILE)).get("token", "")
    except Exception:
        return ""


if token():
    UA["Authorization"] = f"Bearer {token()}"
KEYWORDS = {"python": 3, "automation": 3, "script": 2, "scraper": 3, "scraping": 3, "api": 1,
            "data pipeline": 3, "monitor": 2, "docker": 2, "csv": 2, "excel": 2, "bot": 2,
            "cli": 2, "backend": 1, "cron": 2, "discord": 2, "telegram": 2, "alert": 1}
NEGATIVE = {"cuda": -3, "kernel": -2, "fpga": -3, "verilog": -3, "tt-metal": -5,
            "linked question": -10, "bounty-watch": -10, "solidity": -4, "smart contract": -3, "rust": -2, "c++": -2, "unity": -2,
            "ios": -2, "android": -2, "figma": -2, "logo": -2, "video": -1}
HARD_SKIP = ("tt-metal", "cuda", "fpga", "verilog", "solidity", "smart contract", "unity")
MIN_SCORE = 5
MIN_STARS = 100
TOP = 8
GITHUB_Q = ("https://api.github.com/search/issues?q=label:bounty+state:open+type:issue"
            "&sort=created&order=desc&per_page=30")


def get(url, headers=UA):
    req = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(req, timeout=25) as r:
        return json.load(r)


def score(text):
    t = text.lower()
    s = sum(w for k, w in KEYWORDS.items() if k in t)
    s += sum(w for k, w in NEGATIVE.items() if k in t)
    return s


def bounty_money(text):
    """An amount only counts if it sits in the title, or in a line that actually mentions a reward.

    The first version matched any dollar figure anywhere, and cheerfully reported a $96,483 "bounty"
    that was a portfolio balance in an issue body. So: title, or a line with bounty/reward/paid.
    """
    pay = money(text.split("\n")[0]) if text else ""
    if pay:
        return pay
    for line in text.split("\n"):
        low = line.lower()
        if any(w in low for w in ("bounty", "reward", "paid", "payment", "prize")):
            got = money(line)
            if got:
                return got
    return ""


def money(text):
    m = re.search(r"(?:US)?\$\s?([0-9][0-9,]*(?:\.[0-9]+)?)\s?([kK])?", text)
    if not m:
        return ""
    return f"${m.group(1)}{m.group(2) or ''}"


def github(seen):
    out = []
    try:
        items = get(GITHUB_Q).get("items", [])
    except Exception as e:
        print(f"github: fetch failed ({e})")
        return out
    for it in items:
        key = f"gh:{it['id']}"
        if key in seen:
            continue
        text = (it.get("title", "") + " " + (it.get("body") or ""))[:1500]
        low = text.lower()
        if "linked question" in low or "bounty-watch" in low:
            continue                      # the bounty label is heavily used by content farms
        repo = it["repository_url"].split("/repos/")[-1]
        if any(h in (low + " " + repo.lower()) for h in HARD_SKIP):
            continue                      # work we cannot do, however well it pays
        s, pay = score(text), bounty_money(text)
        try:
            stars = int(get(f"https://api.github.com/repos/{repo}").get("stargazers_count", 0))
        except Exception:
            stars = 0
        if stars < MIN_STARS:
            continue
        if not pay and s < MIN_SCORE:
            continue
        out.append({"key": key, "score": s, "stars": stars, "money": pay,
                    "title": it.get("title", "")[:120], "repo": repo,
                    "url": it.get("html_url", ""), "src": "github"})
    return out


def watchlist(seen):
    """Recent open issues in the repos we could actually work in, whatever the label says."""
    out = []
    for repo in WATCH:
        try:
            items = get(f"https://api.github.com/repos/{repo}/issues?state=open&per_page=20")
        except Exception as e:
            print(f"watchlist {repo}: {e}")
            continue
        for it in items:
            if "pull_request" in it:
                continue
            key = f"ghw:{it['id']}"
            if key in seen:
                continue
            text = (it.get("title", "") + " " + (it.get("body") or ""))[:1200]
            low = text.lower()
            paid = bool(bounty_money(text)) or "bounty" in low
            wanted = "help wanted" in low or any(l.get("name", "").lower() in
                                                 ("help wanted", "good first issue") for l in it.get("labels", []))
            s = score(text)
            if not (paid or (wanted and s >= 4)):
                continue
            out.append({"key": key, "score": s, "stars": 0, "money": bounty_money(text),
                        "title": it.get("title", "")[:110], "repo": repo,
                        "url": it.get("html_url", ""), "src": "watch"})
    return out


def hackernews(seen):
    out = []
    since = int((datetime.now(timezone.utc) - timedelta(days=30)).timestamp())
    q = ("https://hn.algolia.com/api/v1/search_by_date?query=%22SEEKING%20FREELANCER%22"
         f"&tags=comment&numericFilters=created_at_i>{since}&hitsPerPage=50")
    try:
        hits = get(q, {"User-Agent": UA["User-Agent"]}).get("hits", [])
    except Exception as e:
        print(f"hn: fetch failed ({e})")
        return out
    for h in hits:
        key = f"hn:{h.get('objectID')}"
        if key in seen:
            continue
        text = re.sub("<[^>]+>", " ", h.get("comment_text") or "")[:1500]
        s = score(text)
        if s < MIN_SCORE:
            continue
        out.append({"key": key, "score": s, "stars": 0, "money": money(text),
                    "title": text.strip().replace("\n", " ")[:160], "repo": "HN freelancer thread",
                    "url": f"https://news.ycombinator.com/item?id={h.get('objectID')}",
                    "src": "hn"})
    return out


def main():
    seen = {}
    if os.path.exists(SEEN):
        try:
            seen = json.load(open(SEEN))
        except Exception:
            seen = {}
    found = github(seen) + watchlist(seen)   # HN freelancer threads are mostly people offering themselves, so not a
                           # lead source until we filter for intent, which costs tokens. Left out.
    found.sort(key=lambda x: (bool(x["money"]), x["score"], x["stars"]), reverse=True)
    found = found[:TOP]

    if not found:
        print("radar: nothing new worth a look")
        if not DRY:
            json.dump(seen, open(SEEN, "w"), indent=0)
        return 0

    lines = [f"# Money radar, {date.today()}", ""]
    for f in found:
        pay = f" {f['money']}" if f["money"] else ""
        stars = f" {f['stars']}★" if f["stars"] else ""
        lines.append(f"- **{f['title']}**{pay}{stars}  score {f['score']}  "
                     f"[{f['repo']}]({f['url']})")
    lines += ["", "Ranked by pay mentioned, keyword score, repo size. Nothing here has been verified;",
              "the point of the list is that a human can glance at it in ten seconds."]
    text = "\n".join(lines)
    print(text)

    if not DRY:
        for f in found:
            seen[f["key"]] = str(date.today())
        json.dump(seen, open(SEEN, "w"), indent=0)
        open(os.path.join(REPORTS, f"radar-{date.today()}.md"), "w").write(text + "\n")
        with open(os.path.join(REPORTS, "radar.log"), "a") as lf:
            lf.write(f"{datetime.now():%Y-%m-%d %H:%M} {len(found)} new, top: "
                     f"{found[0]['title'][:70]}\n")
        try:
            import alert
            top = found[0]
            alert.send(f"money radar: {len(found)} new\n{top['title'][:150]}\n{top['url']}",
                       key=f"radar:{date.today()}")
        except Exception as e:
            print(f"discord failed: {e}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
