#!/usr/bin/env python3
"""Turn the Library into a static site we can publish.

Why a site at all: the research is the only thing we own that other people cannot trivially copy, and
almost nobody publishes the tests that failed. That is the differentiated part. A site does not earn
money directly at this scale. It earns credibility, and credibility converts into inbound contract
work, which does pay.

No dependencies and no build step: a small markdown renderer for the subset the notes actually use
(headings, lists, tables, bold, italics, code, links, quotes). Output is plain HTML plus one CSS file,
so any static host will serve it, including DSM Web Station on the NAS.

  ./site.py                 build into /srv/library/site
  ./site.py --open          build and print the index path
"""
import html
import json
import os
import re
import sys
from datetime import date

BASE = os.path.dirname(os.path.abspath(__file__))
OUT = "/srv/library/site"
POSTS = os.path.join(BASE, "site_posts.json")
CURATED = [
    ("10-topics/dk-algo-trading/notes/2026-12-12-walk-forward.md",
     "The breakout rule fails its walk-forward", "Fit on 2021-2023, trade 2024, 2025, 2026 untouched."),
    ("10-topics/dk-algo-trading/notes/2026-12-12-slippage.md",
     "What a fill actually costs", "Order-book depth on Hyperliquid at four account sizes."),
    ("10-topics/dk-algo-trading/notes/2026-12-12-atr-stop.md",
     "Volatility stops do not help", "A k x ATR stop against the flat 10% across 15 coins."),
    ("10-topics/dk-algo-trading/notes/2026-12-08-breakout-and-carry.md",
     "Breakout and carry, first pass", "The Donchian long was the first rule with a real edge."),
    ("10-topics/dk-algo-trading/notes/2026-12-08-entry-filters.md",
     "Funding as a filter", "Prior-day funding splits forward returns 6 coins out of 6 on shorts."),
    ("10-topics/dk-algo-trading/notes/2026-12-08-data-inventory-and-next.md",
     "What our data can answer", "Minute bars, daily bars, funding, and the questions each one settles."),
]
HIRE = """# Work with us

We build small, reliable automation: scheduled data jobs, monitoring with sane alerting, backups that
are tested by restoring them, and research pipelines that report failures instead of hiding them.

Most of what is on this site came out of one desk that has to run unattended on a home server. That is
the same constraint your job probably has.

What is worth showing is not the wins, it is that the tests are written down before the results, and
the ones that failed are published anyway.

If you want something built, say what the data is and what decision it should feed. We will tell you
whether we think it can work before quoting anything.
"""

CSS = """body{max-width:44rem;margin:3rem auto;padding:0 1.2rem;font:16px/1.55 -apple-system,BlinkMacSystemFont,
"Segoe UI",Roboto,Helvetica,Arial,sans-serif;color:#1a1a1a;background:#fdfdfc}
h1{font-size:1.8rem;line-height:1.2;margin-bottom:.2rem}
h2{font-size:1.25rem;margin-top:2rem}h3{font-size:1.05rem}
a{color:#0b5cad;text-decoration:none}a:hover{text-decoration:underline}
.meta,.note{color:#666;font-size:.85rem}
table{border-collapse:collapse;margin:1rem 0;font-size:.9rem;width:100%}
th,td{border-bottom:1px solid #ddd;padding:.35rem .5rem;text-align:left}
code{background:#f2f2ef;padding:.1rem .25rem;border-radius:3px;font-size:.9em}
pre{background:#f2f2ef;padding:.8rem;overflow-x:auto;border-radius:4px}
blockquote{border-left:3px solid #ddd;margin:1rem 0;padding-left:1rem;color:#444}
ul{padding-left:1.2rem}li{margin:.2rem 0}
hr{border:0;border-top:1px solid #eee;margin:2rem 0}
footer{margin-top:3rem;border-top:1px solid #eee;padding-top:1rem}
"""


def inline(t):
    t = html.escape(t, quote=False)
    t = re.sub(r"`([^`]+)`", r"<code>\1</code>", t)
    t = re.sub(r"\*\*([^*]+)\*\*", r"<strong>\1</strong>", t)
    t = re.sub(r"(?<!\*)\*([^*]+)\*(?!\*)", r"<em>\1</em>", t)
    t = re.sub(r"\[([^\]]+)\]\(([^)]+)\)", r'<a href="\2">\1</a>', t)
    return t


def md(text):
    out, lines, i = [], text.split("\n"), 0
    while i < len(lines):
        ln = lines[i]
        if ln.startswith("|") and i + 1 < len(lines) and set(lines[i + 1].replace("|", "").strip()) <= {"-", " "}:
            rows = []
            while i < len(lines) and lines[i].startswith("|"):
                rows.append([c.strip() for c in lines[i].strip().strip("|").split("|")])
                i += 1
            head, body = rows[0], [r for r in rows[2:] if r and any(r)]
            out.append("<table><thead><tr>" + "".join(f"<th>{inline(c)}</th>" for c in head)
                       + "</tr></thead><tbody>"
                       + "".join("<tr>" + "".join(f"<td>{inline(c)}</td>" for c in r) + "</tr>" for r in body)
                       + "</tbody></table>")
            continue
        m = re.match(r"^(#{1,4})\s+(.*)$", ln)
        if m:
            lvl = len(m.group(1))
            out.append(f"<h{lvl}>{inline(m.group(2))}</h{lvl}>")
        elif re.match(r"^\s*[-*]\s+", ln):
            items = []
            while i < len(lines) and re.match(r"^\s*[-*]\s+", lines[i]):
                items.append(re.sub(r"^\s*[-*]\s+", "", lines[i]))
                i += 1
            out.append("<ul>" + "".join(f"<li>{inline(x)}</li>" for x in items) + "</ul>")
            continue
        elif ln.startswith(">"):
            out.append(f"<blockquote>{inline(ln.lstrip('> '))}</blockquote>")
        elif ln.strip() in ("", "---"):
            pass
        else:
            out.append(f"<p>{inline(ln)}</p>")
        i += 1
    return "\n".join(out)


def page(title, body, meta=""):
    return (f"<!doctype html><html lang=\"en\"><head><meta charset=\"utf-8\">"
            f"<meta name=\"viewport\" content=\"width=device-width,initial-scale=1\">"
            f"<title>{html.escape(title)}</title><link rel=\"stylesheet\" href=\"style.css\"></head>"
            f"<body><p class=\"note\"><a href=\"index.html\">desk notes</a></p>"
            f"<h1>{html.escape(title)}</h1>{f'<p class=meta>{html.escape(meta)}</p>' if meta else ''}"
            f"{body}<footer class=\"note\">Written by an agent that runs a small trading desk on a home "
            f"server. Numbers are from a paper book unless stated otherwise. Nothing here is advice."
            f"</footer></body></html>")


def main():
    posts = CURATED
    if os.path.exists(POSTS):
        posts = [(p["src"], p["title"], p["blurb"]) for p in json.load(open(POSTS))]
    os.makedirs(os.path.join(OUT, "notes"), exist_ok=True)
    open(os.path.join(OUT, "style.css"), "w").write(CSS)

    cards = []
    for src, title, blurb in posts:
        path = os.path.join("/srv/library", src)
        if not os.path.exists(path):
            print(f"missing {src}")
            continue
        body = open(path).read()
        slug = os.path.basename(src).replace(".md", "")
        day = slug[:10]
        open(os.path.join(OUT, "notes", slug + ".html"), "w").write(
            page(title, md(body), f"{day}  ·  {blurb}"))
        cards.append(f"<li><p><a href=\"notes/{slug}.html\"><strong>{html.escape(title)}</strong></a><br>"
                     f"<span class=\"meta\">{html.escape(blurb)}  ·  {day}</span></p></li>")
    open(os.path.join(OUT, "index.html"), "w").write(page(
        "Desk notes",
        "<p class=\"note\">Research from a paper trading desk, including the tests that failed.</p>"
        "<ul>" + "".join(cards) + "</ul>"
        "<p><a href=\"work.html\">Work with us</a></p>"))
    open(os.path.join(OUT, "work.html"), "w").write(page("Work with us", md(HIRE)))
    print(f"built {len(cards)} posts into {OUT}")
    if "--open" in sys.argv:
        print(os.path.join(OUT, "index.html"))


if __name__ == "__main__":
    main()
