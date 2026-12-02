"""One chart look for every Precedent chart (agent-made and quick charts).

Dark surface matching the UI. Categorical order is fixed and was checked with the
dataviz palette validator against the chart surface #120f1f (dark mode): lightness
band, chroma, colour-blind separation, normal-vision floor and contrast all pass.
One pair (pink/cyan) sits near the colour-blind floor, so lines also get direct
end labels (secondary encoding) in label_line_ends().
"""
from __future__ import annotations

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from cycler import cycler  # noqa: E402

SURFACE = "#0f1729"  # navy panel colour (palette re-validated on it)
TEXT = "#e2e8f0"
MUTED = "#94a3b8"
GRID = "#1e2a45"
SERIES = ["#8b5cf6", "#0ea5c6", "#ec4899", "#d97706"]  # violet, cyan, pink, amber, in this order
REFERENCE = "#64748b"  # t=0 / reference lines


def _fonts() -> list[str]:
    from matplotlib import font_manager
    have = {f.name for f in font_manager.fontManager.ttflist}
    return [f for f in ("Aptos", "Segoe UI Variable Text", "Segoe UI Variable", "Segoe UI", "Inter", "Helvetica Neue",
                        "Arial") if f in have] + ["DejaVu Sans"]


def apply_style():
    plt.rcParams.update({
        "figure.facecolor": SURFACE,
        "axes.facecolor": SURFACE,
        "savefig.facecolor": SURFACE,
        "figure.figsize": (9, 5),
        "figure.dpi": 110,
        "font.family": _fonts(),
        "font.size": 12,
        "text.color": TEXT,
        "axes.labelcolor": MUTED,
        "axes.titlecolor": TEXT,
        "axes.titlesize": 14.5,
        "axes.titleweight": "bold",
        "axes.titlelocation": "left",
        "axes.edgecolor": GRID,
        "axes.linewidth": 0.8,
        "axes.spines.top": False,
        "axes.spines.right": False,
        "axes.grid": True,
        "axes.grid.axis": "y",
        "grid.color": GRID,
        "grid.linewidth": 0.7,
        "xtick.color": MUTED,
        "ytick.color": MUTED,
        "xtick.labelsize": 11,
        "ytick.labelsize": 11,
        "axes.prop_cycle": cycler(color=SERIES),
        "lines.linewidth": 2.0,
        "lines.solid_capstyle": "round",
        "legend.frameon": False,
        "legend.labelcolor": TEXT,
        "legend.fontsize": 11,
        "figure.titlesize": 15.5,
        "figure.titleweight": "bold",
    })


def label_line_ends(ax, max_lines: int = 4):
    """Direct labels at the right end of each labelled line (text in text ink, not series colour),
    with a small marker in the series colour carrying identity. Skipped above max_lines."""
    lines = [ln for ln in ax.get_lines() if not ln.get_label().startswith("_") and len(ln.get_xdata())]
    if not lines or len(lines) > max_lines:
        return
    ends = []
    for ln in lines:
        xs, ys = ln.get_xdata(), ln.get_ydata()
        idx = [i for i in range(len(ys)) if ys[i] == ys[i]]  # skip NaN
        if idx:
            i = idx[-1]
            ends.append({"x": xs[i], "y": float(ys[i]), "label_y": float(ys[i]), "line": ln})
    # nudge labels apart so they do not collide
    lo, hi = ax.get_ylim()
    min_gap = (hi - lo) * 0.05
    ends.sort(key=lambda e: e["y"])
    for k in range(1, len(ends)):
        ends[k]["label_y"] = max(ends[k]["label_y"], ends[k - 1]["label_y"] + min_gap)
    for e in ends:
        ln = e["line"]
        ax.plot([e["x"]], [e["y"]], "o", color=ln.get_color(), markersize=5, markeredgecolor=SURFACE,
                markeredgewidth=1.5, label="_end")
        ax.annotate(f" {ln.get_label()}", xy=(e["x"], e["label_y"]), xytext=(6, 0), textcoords="offset points",
                    va="center", ha="left", fontsize=10.5, color=TEXT, annotation_clip=False)


def shade_history(ax, history: dict, start, end, recessions=True, hikes=True):
    """Shade knowledge-base windows that overlap the chart's x-range; returns legend handles."""
    import pandas as pd
    from matplotlib.patches import Patch
    handles = []
    if recessions and any(pd.Timestamp(b) >= start and pd.Timestamp(a) <= end for a, b in history.get("recessions", [])):
        for a, b in history["recessions"]:
            if pd.Timestamp(b) >= start and pd.Timestamp(a) <= end:
                ax.axvspan(pd.Timestamp(a), pd.Timestamp(b), color="#ffffff", alpha=0.07, linewidth=0, zorder=0)
        handles.append(Patch(facecolor="#ffffff", alpha=0.18, label="NBER recession"))
    if hikes and any(pd.Timestamp(b) >= start and pd.Timestamp(a) <= end for a, b, _ in history.get("hikes", [])):
        for a, b, _ in history["hikes"]:
            if pd.Timestamp(b) >= start and pd.Timestamp(a) <= end:
                ax.axvspan(pd.Timestamp(a), pd.Timestamp(b), color="#a855f7", alpha=0.10, linewidth=0, zorder=0)
        handles.append(Patch(facecolor="#a855f7", alpha=0.35, label="Fed hiking cycle"))
    return handles
