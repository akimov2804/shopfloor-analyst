"""Draws docs/windows.png from evals/windows.json. Needs matplotlib."""

import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt

INK, MUTED, GRID = "#0b0b0b", "#52514e", "#e1e0d9"
# one hue, darker means less stable operations
SPREADS = {0.15: ("#86b6ef", "stable"), 0.4: ("#2a78d6", "unstable"), 0.8: ("#104281", "very unstable")}
rows = [r for r in json.loads(Path("evals/windows.json").read_text("utf-8")) if r["window"] != "all"]
windows = [r["window"] for r in rows if r["spread"] == 0.15]
x = range(len(windows))
plt.rcParams.update({"font.family": "sans-serif", "font.size": 11, "text.color": INK})
fig, (left, right) = plt.subplots(1, 2, figsize=(10.5, 4), facecolor="white", width_ratios=[1.35, 1])


def line(ax, values, color, label=None):
    ax.plot(x, values, color=color, lw=2, marker="o", ms=8, mec="white", mew=2, clip_on=False, zorder=3, label=label)


for spread, (color, name) in SPREADS.items():
    values = [100 * r["accuracy"] for r in rows if r["spread"] == spread]
    line(left, values, color, f"{name} ({spread})")
    best = max(x, key=lambda i: values[i])
    left.annotate(
        f"{values[best]:.0f}%", (best, values[best]), xytext=(0, -20 if spread == 0.4 else 10), textcoords="offset points", ha="center"
    )
sizes = [r["chars"] / 1000 for r in rows if r["spread"] == 0.15]
line(right, sizes, "#2a78d6")
right.annotate(f"{sizes[0]:.0f}k", (0, sizes[0]), xytext=(12, 2), textcoords="offset points")
right.annotate(f"{sizes[4]:.1f}k", (4, sizes[4]), xytext=(0, 10), textcoords="offset points", ha="center")

left.set_title("Correct cause and station, %", loc="left", fontsize=12, pad=12)
right.set_title("Table size, thousand characters", loc="left", fontsize=12, pad=12)
left.legend(title="Operation times", frameon=False, loc="lower right", alignment="left")
left.set_ylim(0, 100)
right.set_ylim(0, 45)
right.set_yticks(range(0, 41, 10))
for ax in (left, right):
    ax.set_xticks(x, [str(w) for w in windows])
    ax.set_xlabel("Window, minutes", color=MUTED)
    ax.grid(axis="y", color=GRID, lw=1)
    ax.tick_params(length=0, colors=MUTED)
    ax.spines[["top", "right", "left"]].set_visible(False)
    ax.spines["bottom"].set_color("#c3c2b7")
fig.tight_layout(w_pad=3)
fig.savefig("docs/windows.png", dpi=160)
