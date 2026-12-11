#!/usr/bin/env python3
"""Build the P41 charts from dist_summary.json (2 charts).

  weekly_revenue_trend.png - weekly revenue bars + 12-week average line
  category_mix.png          - revenue share by category (horizontal bars)

Run: python3 src/build_charts.py   (after src/analysis.py)
Output: outputs/weekly_revenue_trend.png, outputs/category_mix.png
"""
import json
import sys
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

ROOT = Path(__file__).resolve().parents[1]
SUMMARY = ROOT / "outputs" / "dist_summary.json"
OUT = ROOT / "outputs"

NAVY = "#1F4E79"
GREY = "#8A8D93"
RED = "#C0392B"


def main():
    if not SUMMARY.is_file():
        print(f"FAIL: missing {SUMMARY} - run src/analysis.py first",
              file=sys.stderr)
        raise SystemExit(1)
    s = json.loads(SUMMARY.read_text())
    if not s.get("weekly") or not s.get("categories"):
        print("FAIL: summary has no weekly/category rows - re-run "
              "src/analysis.py on a non-empty file", file=sys.stderr)
        raise SystemExit(1)
    weekly = s["weekly"]
    weeks = [w["week"] for w in weekly]
    revenue = [w["revenue"] for w in weekly]
    avg = s["totals"]["avg_weekly_revenue"]

    fig, ax = plt.subplots(figsize=(10, 4.2))
    missed = set(s["distribution"].get("missed_weeks", []))
    colors = [RED if w["week"] in missed else NAVY for w in weekly]
    ax.bar(weeks, revenue, color=colors)
    ax.axhline(avg, color=GREY, linestyle="--", linewidth=1.2,
               label=f"{len(weekly)}-week average PKR {avg:,.0f}")
    ax.set_ylabel("Revenue (PKR millions)")
    ax.yaxis.set_major_formatter(
        plt.FuncFormatter(lambda v, _p: f"{v / 1e6:.1f}M"))
    ax.set_title(f"Weekly revenue, {weeks[0]}-{weeks[-1]} "
                 "(Chenab Wholesale Traders, SAMPLE)")
    ax.legend()
    ax.tick_params(axis="x", rotation=0)
    for label in ax.get_xticklabels():
        label.set_fontsize(9)
    fig.tight_layout()
    fig.savefig(OUT / "weekly_revenue_trend.png", dpi=150)
    plt.close(fig)

    cats = s["categories"]
    names = [c["category"] for c in cats]
    rev = [c["revenue"] for c in cats]
    fig, ax = plt.subplots(figsize=(8, 3.6))
    bars = ax.barh(names[::-1], rev[::-1], color=NAVY)
    total = s["totals"]["revenue"]
    for bar, v in zip(bars, rev[::-1]):
        ax.text(bar.get_width() + total * 0.01, bar.get_y() + bar.get_height() / 2,
                f"PKR {v:,.0f} ({100 * v / total:.1f}%)",
                va="center", fontsize=9)
    ax.set_xlabel("Revenue (PKR millions)")
    ax.xaxis.set_major_formatter(
        plt.FuncFormatter(lambda v, _p: f"{v / 1e6:.1f}M"))
    ax.set_title(f"Revenue by category, {len(weekly)} weeks (SAMPLE)")
    ax.set_xlim(0, max(rev) * 1.35)
    fig.tight_layout()
    fig.savefig(OUT / "category_mix.png", dpi=150)
    plt.close(fig)
    print(f"wrote {OUT / 'weekly_revenue_trend.png'}")
    print(f"wrote {OUT / 'category_mix.png'}")


if __name__ == "__main__":
    main()
