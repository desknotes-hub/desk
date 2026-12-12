#!/usr/bin/env python3
"""Turn the Library into a static site we can publish.

Why a site at all: the research is the only thing we own that other people cannot trivially copy, and
almost nobody publishes the tests that failed. A site does not earn money directly at this scale. It
is the shop window, and the window has one job: let a stranger decide in ten seconds whether we are
competent enough to be worth an email.

No dependencies and no build step: a small markdown renderer for the subset the notes actually use
(headings, lists, tables, bold, italics, code, links, quotes). Output is plain HTML, one CSS file and
one RSS feed, so any static host will serve it, including DSM Web Station on the NAS.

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
CONTACT = "techyyy000@gmail.com"
SITE_URL = "https://desknotes-hub.github.io/desk"
CURATED = [
    ("10-topics/dk-algo-trading/notes/2026-12-12-the-edge-that-wasnt.md",
     "The edge was real, and then it wasn't",
     "A walk-forward cut the breakout rule to a third of its backtest."),
]
HIRE = """# Work with us

We build small, reliable automation: scheduled data jobs, monitoring with alerting that does not cry
wolf, backups that are proven by restoring them, and research pipelines that report failures instead
of hiding them.

Most of what is on this site came out of one desk that has to run unattended on a home server. That is
the same constraint your job probably has.

What is worth showing is not the wins, it is that the tests are written down before the results, and
the ones that failed are published anyway, with the numbers that killed them.

If you want something built, say what the data is and what decision it should feed. We will tell you
whether we think it can work before quoting anything, and we will say no when it should be no.

Write to **techyyy000@gmail.com**.
"""

CSS = """
:root{--ink:#191919;--muted:#6a6a6a;--line:#e4e2dd;--bg:#fbfaf7;--accent:#1f4e79}
*{box-sizing:border-box}
body{max-width:40rem;margin:0 auto;padding:3.5rem 1.25rem 5rem;background:var(--bg);color:var(--ink);
font:17px/1.65 ui-serif,Georgia,"Iowan Old Style",serif;-webkit-font-smoothing:antialiased}
a{color:var(--accent);text-decoration:none;border-bottom:1px solid rgba(31,78,121,.25)}
a:hover{border-bottom-color:var(--accent)}
nav{display:flex;gap:1.25rem;align-items:baseline;margin-bottom:3rem;
font:600 .8rem/1 ui-sans-serif,system-ui,-apple-system,"Segoe UI",Roboto,sans-serif;
letter-spacing:.06em;text-transform:uppercase}
nav .brand{border:0;color:var(--ink);letter-spacing:.08em}
nav .spacer{flex:1}
nav a{border:0;color:var(--muted)}nav a:hover{color:var(--accent)}
h1{font-size:2rem;line-height:1.15;letter-spacing:-.02em;margin:0 0 .6rem}
h2{font-size:1.28rem;line-height:1.3;margin:2.4rem 0 .6rem;letter-spacing:-.01em}
h3{font-size:1.05rem;margin:1.6rem 0 .4rem}
p{margin:0 0 1.1rem}
.lede{font-size:1.12rem;color:#333}
.meta{font:.78rem/1.4 ui-sans-serif,system-ui,-apple-system,"Segoe UI",Roboto,sans-serif;
letter-spacing:.04em;color:var(--muted);text-transform:none;margin:0 0 .35rem}
header.post{margin-bottom:2.5rem;padding-bottom:1.4rem;border-bottom:1px solid var(--line)}
ul{padding-left:1.15rem}li{margin:.35rem 0}
table{border-collapse:collapse;margin:1.6rem 0;font:.86rem/1.5 ui-sans-serif,system-ui,-apple-system,
"Segoe UI",Roboto,sans-serif;width:100%}
th{text-align:left;font-weight:600;border-bottom:1px solid var(--ink);padding:.45rem .5rem}
td{border-bottom:1px solid var(--line);padding:.42rem .5rem}
tr:last-child td{border-bottom:0}
code{background:#f1efe9;padding:.1rem .3rem;border-radius:3px;
font:.86em/1.4 ui-monospace,SFMono-Regular,Menlo,monospace}
pre{background:#f1efe9;padding:1rem;overflow-x:auto;border-radius:5px;font-size:.85rem}
blockquote{margin:1.4rem 0;padding:.2rem 0 .2rem 1.1rem;border-left:2px solid var(--line);color:#414141}
hr{border:0;border-top:1px solid var(--line);margin:2.5rem 0}
ol.index{list-style:none;padding:0;margin:2rem 0 0}
ol.index li{padding:1.15rem 0;border-bottom:1px solid var(--line)}
ol.index li:last-child{border-bottom:0}
ol.index a{font-size:1.1rem;font-weight:600;border:0;color:var(--ink);letter-spacing:-.01em}
ol.index a:hover{color:var(--accent)}
ol.index p{margin:.25rem 0 0;color:#444;font-size:.96rem}
footer{margin-top:4rem;padding-top:1.2rem;border-top:1px solid var(--line);color:var(--muted);
font:.82rem/1.6 ui-sans-serif,system-ui,-apple-system,"Segoe UI",Roboto,sans-serif}
footer a{color:var(--muted)}
@media (max-width:480px){body{padding:2rem 1rem 3rem;font-size:16px}h1{font-size:1.6rem}}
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


def shell(title, body, desc=""):
    return (f"<!doctype html><html lang=\"en\"><head><meta charset=\"utf-8\">"
            f"<meta name=\"viewport\" content=\"width=device-width,initial-scale=1\">"
            f"<meta name=\"description\" content=\"{html.escape(desc)}\">"
            f"<title>{html.escape(title)}</title><link rel=\"stylesheet\" href=\"style.css\">"
            f"<link rel=\"alternate\" type=\"application/rss+xml\" href=\"{SITE_URL}/feed.xml\"></head>"
            f"<body><nav><a class=\"brand\" href=\"index.html\">desk notes</a>"
            f"<span class=\"spacer\"></span>"
            f"<a href=\"index.html\">writing</a><a href=\"work.html\">work with us</a></nav>"
            f"{body}<footer>A paper trading desk on a home server, written up as it happens. "
            f"Nothing here is investment advice. <a href=\"mailto:{CONTACT}\">{CONTACT}</a></footer>"
            f"</body></html>")


def rss(posts_meta):
    items = []
    for slug, title, blurb, day in posts_meta:
        items.append(f"<item><title>{html.escape(title)}</title>"
                     f"<link>{SITE_URL}/notes/{slug}.html</link>"
                     f"<guid>{SITE_URL}/notes/{slug}.html</guid>"
                     f"<description>{html.escape(blurb)}</description>"
                     f"<pubDate>{day}</pubDate></item>")
    return ('<?xml version="1.0" encoding="UTF-8"?><rss version="2.0"><channel>'
            f"<title>desk notes</title><link>{SITE_URL}</link>"
            "<description>Research from a paper trading desk, including the tests that failed.</description>"
            + "".join(items) + "</channel></rss>")


def main():
    posts = CURATED
    if os.path.exists(POSTS):
        posts = [(p["src"], p["title"], p["blurb"], p.get("kind", "note"))
                 for p in json.load(open(POSTS))]
    os.makedirs(os.path.join(OUT, "notes"), exist_ok=True)
    open(os.path.join(OUT, "style.css"), "w").write(CSS)

    cards, meta = [], []
    for src, title, blurb, kind in posts:
        path = os.path.join("/srv/library", src)
        if not os.path.exists(path):
            print(f"missing {src}")
            continue
        body = open(path).read()
        slug = os.path.basename(src).replace(".md", "")
        day = slug[:10]
        body_html = md(body)
        # the first heading is the page title, do not repeat it
        body_html = re.sub(r"^<h1>.*?</h1>", "", body_html, count=1)
        open(os.path.join(OUT, "notes", slug + ".html"), "w").write(shell(
            title,
            f"<header class=\"post\"><h1>{html.escape(title)}</h1>"
            f"<p class=\"meta\">{day} · {html.escape(blurb)}</p></header>{body_html}",
            blurb))
        cards.append((kind, f"<li><a href=\"notes/{slug}.html\">{html.escape(title)}</a>"
                     f"<p>{html.escape(blurb)}</p><p class=\"meta\">{day}</p></li>"))
        meta.append((slug, title, blurb, day))

    newest = meta[0][3] if meta else str(date.today())
    open(os.path.join(OUT, "index.html"), "w").write(shell(
        "desk notes",
        "<header><h1>Desk notes</h1>"
        "<p class=\"lede\">Research from a paper trading desk, including the tests that failed. "
        "Every rule was written down before its result existed, and the ones that came back badly "
        "are published anyway.</p></header>"
        f"<h2>Writing</h2><ol class=\"index\">{''.join(c for k, c in cards if k == 'essay')}</ol>"
        f"<h2>Lab notes</h2><ol class=\"index\">{''.join(c for k, c in cards if k != 'essay')}</ol>",
        "Research from a paper trading desk, including the tests that failed."))
    open(os.path.join(OUT, "work.html"), "w").write(shell(
        "Work with us", md(HIRE), "Automation work: scheduled data jobs, monitoring, tested backups."))
    open(os.path.join(OUT, "feed.xml"), "w").write(rss(meta))
    # dated copy for the feed's pubDate to be meaningful
    print(f"built {len(cards)} posts into {OUT}, newest {newest}")
    if "--open" in sys.argv:
        print(os.path.join(OUT, "index.html"))


if __name__ == "__main__":
    main()
