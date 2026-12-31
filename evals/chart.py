"""Draws docs/windows.png from evals/windows.json. Needs matplotlib."""

import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt

INK, MUTED, GRID, LINE = "#0b0b0b", "#52514e", "#e1e0d9", "#2a78d6"
rows = [r for r in json.loads(Path("evals/windows.json").read_text("utf-8")) if r["window"] != "all"]
x, labels = range(len(rows)), [f"{r['window']}" for r in rows]
plt.rcParams.update({"font.family": "sans-serif", "font.size": 11, "text.color": INK})
fig, axes = plt.subplots(1, 2, figsize=(10, 3.8), facecolor="white")
best = max(x, key=lambda i: rows[i]["accuracy"])

for ax, values, title, fmt, marked in (
    (axes[0], [100 * r["accuracy"] for r in rows], "Correct cause and station, %", "{:.0f}%", (0, best, len(rows) - 1)),
    (axes[1], [r["chars"] / 1000 for r in rows], "Table size, thousand characters", "{:.1f}k", (0, best, len(rows) - 1)),
):
    ax.plot(x, values, color=LINE, lw=2, marker="o", ms=8, mec="white", mew=2, clip_on=False, zorder=3)
    for i in marked:
        ax.annotate(
            fmt.format(values[i]),
            (i, values[i]),
            xytext=(12, 2) if ax is axes[1] and i == 0 else (0, 11),
            textcoords="offset points",
            ha="left" if ax is axes[1] and i == 0 else "center",
            color=INK,
        )
    ax.set_title(title, loc="left", fontsize=12, color=INK, pad=14)
    ax.set_xticks(x, labels)
    ax.set_xlabel("Window, minutes", color=MUTED)
    ax.set_ylim(0, 100 if ax is axes[0] else 45)
    ax.grid(axis="y", color=GRID, lw=1)
    ax.tick_params(length=0, colors=MUTED)
    ax.spines[["top", "right", "left"]].set_visible(False)
    ax.spines["bottom"].set_color("#c3c2b7")
fig.tight_layout(w_pad=4)
fig.savefig("docs/windows.png", dpi=160)
