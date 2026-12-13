#!/usr/bin/env python3
"""One PNG of the picture that matters, for the daily brief.

Two panels: rebased 3-month paths (equities and crypto on separate scales, because BTC moving
-35% otherwise flattens everything else into a straight line), and a bar chart of 1d/5d moves.

Run with the venv interpreter that has matplotlib:
  /home/agent/.venv-chart/bin/python chart.py [--out reports/latest.png]
"""
import json
import os
import sys
import urllib.request
from datetime import datetime

import matplotlib
matplotlib.use("Agg")
import matplotlib.dates as mdates
import matplotlib.pyplot as plt  # noqa: E402

BASE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(BASE, "reports", "latest.png")
EQUITY = {"S&P 500": "^GSPC", "Nasdaq 100": "^NDX", "C25": "^OMXC25"}
CRYPTO = {"BTC": "BTC-USD", "ETH": "ETH-USD"}
BG, FG, GRID = "#16161a", "#e8e8ea", "#33333a"
COLS = ["#7fd1ae", "#8ab4f8", "#f2c14e", "#e06c75", "#b48ead"]


def series(sym, rng="3mo"):
    u = f"https://query1.finance.yahoo.com/v8/finance/chart/{sym}?range={rng}&interval=1d"
    req = urllib.request.Request(u, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=20) as r:
        d = json.load(r)["chart"]["result"][0]
    q = d["indicators"]["quote"][0]
    return [(datetime.utcfromtimestamp(t), c) for t, c in zip(d["timestamp"], q["close"]) if c]


def draw(out=OUT):
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(11, 4.6), gridspec_kw={"width_ratios": [1.55, 1]})
    fig.patch.set_facecolor(BG)
    moves = {}
    for ax, group in ((ax1, EQUITY), (ax1, CRYPTO)):
        pass
    for ax in (ax1, ax2):
        ax.set_facecolor(BG)
        ax.tick_params(colors=FG, labelsize=8)
        for s in ax.spines.values():
            s.set_color(GRID)
        ax.grid(True, color=GRID, linewidth=0.5, alpha=0.7)

    i = 0
    for grp in (EQUITY, CRYPTO):
        for name, sym in grp.items():
            try:
                cl = series(sym)
            except Exception:
                continue
            if len(cl) < 10:
                continue
            xs = [p[0] for p in cl]
            ys = [p[1] for p in cl]
            base = ys[0]
            ax1.plot(xs, [y / base * 100 for y in ys], label=name, linewidth=1.6,
                     color=COLS[i % len(COLS)])
            moves[name] = ((ys[-1] / ys[-2] - 1) * 100, (ys[-1] / ys[-6] - 1) * 100)
            i += 1
    ax1.axhline(100, color=GRID, linewidth=1)
    ax1.set_title("3 months, rebased to 100", color=FG, fontsize=10, loc="left", pad=6)
    ax1.legend(facecolor=BG, edgecolor=GRID, labelcolor=FG, fontsize=8, ncol=3,
               loc="upper left", framealpha=0.85)
    ax1.xaxis.set_major_formatter(mdates.DateFormatter("%d %b"))
    ax1.xaxis.set_major_locator(mdates.MonthLocator(interval=1))

    names = list(moves)
    d1 = [moves[n][0] for n in names]
    d5 = [moves[n][1] for n in names]
    y = range(len(names))
    ax2.barh([v - 0.2 for v in y], d1, height=0.38, color="#8ab4f8", label="1 day")
    ax2.barh([v + 0.2 for v in y], d5, height=0.38, color="#7fd1ae", label="5 days")
    ax2.set_yticks(list(y))
    ax2.set_yticklabels(names, color=FG, fontsize=8)
    ax2.axvline(0, color=FG, linewidth=0.8)
    ax2.set_title("move, %", color=FG, fontsize=10, loc="left")
    ax2.legend(facecolor=BG, edgecolor=GRID, labelcolor=FG, fontsize=8, loc="upper right")
    ax2.invert_yaxis()

    fig.suptitle(f"Market, {datetime.now():%Y-%m-%d %H:%M}", color=FG, fontsize=11, x=0.01, ha="left")
    fig.tight_layout()
    os.makedirs(os.path.dirname(out), exist_ok=True)
    fig.savefig(out, dpi=130, facecolor=BG)
    plt.close(fig)
    return out


if __name__ == "__main__":
    p = sys.argv[sys.argv.index("--out") + 1] if "--out" in sys.argv else OUT
    print(draw(p))
