#!/usr/bin/env python3
"""A money radar: find work we could actually do, cheaply, without a model call per item.

the human has no coding background, so any plan that depends on him finding bugs by hand is not a plan.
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
# jobbi aggregates every public bounty board into one JSON feed and carries the fields the screen
# needs: reward, escrow state, comment count, payout grade, repo and claimed/open. It is the source
# the December shortlist was built on, and until now nothing in this file read it.
JOBI = "https://jobbi.org/gigs.json?min_reward=100&limit=200"
REPO_CACHE = os.path.join(BASE, "radar_repos.json")
STALE_DAYS = 120          # an issue untouched this long is not work, it is archaeology
MIN_REPO_STARS = 50
FILE_RE = re.compile(r"[\w./-]+\.(py|js|ts|go|rs|rb|sh|yml|yaml|json|md)\b")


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


# The bounty label is also used for two things that are not offers of work: people asking the repo to
# pay *them* (README translation "proposals" naming an amount), and vendors advertising their own paid
# API in the body ("$0.01 per check via x402"). Both mention a dollar figure and both were announced
# as bounties on 28 and 29 December 2026. A bounty is money offered for the work, not money mentioned.
NOT_AN_OFFER = ("proposal:", "[bounty proposal]", "bounty proposal", "please confirm", "confirm in writing",
                "assignment to me", "paid after the pr merges", "i will not start work",
                "disclosure:", "i'm with ", "we're with ", "pricing, stated plainly", "our pricing",
                "free scan", "pip install", "mcp server", "per check", "via x402", "pay $")


def not_an_offer(text):
    low = (text or "").lower()
    return any(sign in low for sign in NOT_AN_OFFER)


def money(text):
    m = re.search(r"(?:US)?\$\s?([0-9][0-9,]*(?:\.[0-9]+)?)\s?([kK])?", text)
    if not m:
        return ""
    return f"${m.group(1)}{m.group(2) or ''}"


def github(seen, funnel=None):
    out = []
    try:
        items = get(GITHUB_Q).get("items", [])
    except Exception as e:
        print(f"github: fetch failed ({e})")
        return out
    stages = {"not an offer": 0, "small repo": 0, "low score": 0}
    for it in items:
        key = f"gh:{it['id']}"
        if key in seen:
            continue
        text = (it.get("title", "") + " " + (it.get("body") or ""))[:1500]
        low = text.lower()
        if "linked question" in low or "bounty-watch" in low:
            continue                      # the bounty label is heavily used by content farms
        if not_an_offer(low):
            stages["not an offer"] += 1
            continue
        repo = it["repository_url"].split("/repos/")[-1]
        if any(h in (low + " " + repo.lower()) for h in HARD_SKIP):
            continue                      # work we cannot do, however well it pays
        s, pay = score(text), bounty_money(text)
        try:
            stars = int(get(f"https://api.github.com/repos/{repo}").get("stargazers_count", 0))
        except Exception:
            stars = 0
        if stars < MIN_STARS:
            stages["small repo"] += 1
            continue
        if not pay and s < MIN_SCORE:
            stages["low score"] += 1
            continue
        out.append({"key": key, "score": s, "stars": stars, "money": pay,
                    "title": it.get("title", "")[:120], "repo": repo,
                    "url": it.get("html_url", ""), "src": "github"})
    if funnel is not None:
        funnel["github stages"] = {k: v for k, v in stages.items() if v}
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
            if not_an_offer(low):
                continue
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


def repo_facts(repo, cache):
    """Stars, last push and whether the repo carries a test suite. Cached on disk, one call per repo per day."""
    key = f"{repo}:{date.today()}"
    if key in cache:
        return cache[key]
    facts = {"stars": 0, "pushed": "", "tests": False}
    try:
        d = get(f"https://api.github.com/repos/{repo}")
        facts["stars"] = int(d.get("stargazers_count") or 0)
        facts["pushed"] = str(d.get("pushed_at") or "")[:10]
        for path in ("tests", "test", "spec", "test_data"):
            try:
                got = get(f"https://api.github.com/repos/{repo}/contents/{path}")
                if isinstance(got, list) and got:
                    facts["tests"] = True
                    break
            except Exception:
                pass
    except Exception as e:
        facts["error"] = str(e)[:60]
    cache[key] = facts
    return facts


def jobbi(seen, funnel):
    """The five-part screen from the December shortlist, as code.

    Funnel counts every item and why it dropped, so a zero result is legible in the report instead of
    looking like the tool never ran.
    """
    out = []
    try:
        items = get(JOBI, {"User-Agent": UA["User-Agent"], "Accept": "application/json"}).get("items", [])
    except Exception as e:
        print(f"jobbi: fetch failed ({e})")
        funnel["jobbi fetched"] = f"failed: {e}"
        return out
    funnel["jobbi fetched"] = len(items)
    cache = {}
    if os.path.exists(REPO_CACHE):
        try:
            cache = json.load(open(REPO_CACHE))
        except Exception:
            cache = {}
    stages = {"not escrowed": 0, "under $100": 0, "no repo": 0, "crowded": 0,
              "poster untrusted": 0, "stale": 0, "small repo": 0, "dead repo": 0,
              "no tests": 0, "no file named": 0}
    for it in items:
        j = it.get("_jobbi") or {}
        ex = j.get("extra") or {}
        repo = ex.get("repo") or ""
        key = f"jb:{it.get('id')}"
        if j.get("payment_state") != "escrowed":
            stages["not escrowed"] += 1
            continue
        pay = (j.get("reward") or {}).get("amount") or 0
        if pay < 100:
            stages["under $100"] += 1
            continue
        if not repo:
            stages["no repo"] += 1
            continue
        # comment counts are only real where the board publishes them; issuehunt reports 0 for every
        # listing, including year-old ones, so a "fewer than 10 comments" test there measures nothing
        comments = ex.get("comments")
        comments_known = j.get("source") not in ("issuehunt",) and comments is not None
        if comments_known and comments is not None and comments >= 10:
            stages["crowded"] += 1
            continue
        if str(j.get("payout_grade") or "").upper() == "D":
            stages["poster untrusted"] += 1
            continue
        mod = str(it.get("date_modified") or "")[:10]
        if mod:
            try:
                age = (date.today() - date.fromisoformat(mod)).days
            except Exception:
                age = 0
            if age > STALE_DAYS:
                stages["stale"] += 1
                continue
        facts = repo_facts(repo, cache)
        if facts["stars"] < MIN_REPO_STARS:
            stages["small repo"] += 1
            continue
        pushed = facts["pushed"]
        if pushed:
            try:
                if (date.today() - date.fromisoformat(pushed)).days > 90:
                    stages["dead repo"] += 1
                    continue
            except Exception:
                pass
        if not facts["tests"]:
            stages["no tests"] += 1
            continue
        body = (it.get("content_text") or "") + " " + (it.get("title") or "")
        named = FILE_RE.findall(body)
        if not named:
            stages["no file named"] += 1
            continue
        if key in seen:
            continue
        out.append({"key": key, "score": 20, "stars": facts["stars"], "money": f"${pay}",
                    "title": (it.get("title") or "")[:120], "repo": repo,
                    "url": it.get("url", ""), "src": "jobbi",
                    "lang": str(ex.get("language") or ""),
                    "note": f"{j.get('source')} {str(j.get('payout_grade') or '?')} "
                            f"comments {'unknown' if not comments_known else comments}"})
    json.dump(cache, open(REPO_CACHE, "w"), indent=0)
    funnel["jobbi stages"] = {k: v for k, v in stages.items() if v}
    return out


def main():
    seen = {}
    if os.path.exists(SEEN):
        try:
            seen = json.load(open(SEEN))
        except Exception:
            seen = {}
    funnel = {}
    found = jobbi(seen, funnel) + github(seen, funnel) + watchlist(seen)
                           # lead source until we filter for intent, which costs tokens. Left out.
    found = [f for f in found if f["money"] != "$0"]   # an explicitly unpaid bounty is not work
    found.sort(key=lambda x: (bool(x["money"]), x["score"], x["stars"]), reverse=True)
    found = found[:TOP]

    if not found:
        print("radar: nothing new worth a look")
        print(f"funnel: {json.dumps(funnel)}")
        if not DRY:
            json.dump(seen, open(SEEN, "w"), indent=0)
            # a silent zero is indistinguishable from a broken tool, so every run leaves a trace
            open(os.path.join(REPORTS, f"radar-{date.today()}.md"), "w").write(
                f"# Money radar, {date.today()}\n\nNothing passed the screen.\n\n"
                f"```\n{json.dumps(funnel, indent=1)}\n```\n")
            with open(os.path.join(REPORTS, "radar.log"), "a") as lf:
                lf.write(f"{datetime.now():%Y-%m-%d %H:%M} 0 new, funnel {json.dumps(funnel)}\n")
        return 0

    lines = [f"# Money radar, {date.today()}", "", f"Funnel: `{json.dumps(funnel)}`", ""]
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
            alert.send(f"bounties: {len(found)} new\n{top['title'][:150]}\n{top['url']}",
                       key=f"radar:{date.today()}")   # radar: keys route to the bounties channel
        except Exception as e:
            print(f"discord failed: {e}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
