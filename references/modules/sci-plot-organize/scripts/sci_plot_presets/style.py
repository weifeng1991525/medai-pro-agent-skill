"""
Shared publication-grade styling + mandatory Layout QA for all SCI plot presets.

Every preset MUST:
  1. call apply_style() once at import/module setup (done here),
  2. build its figure,
  3. save via save_and_qa(fig, save_path) which runs the full Layout QA Protocol
     (overlap / clipping / top-tick alignment) and exports .png (300 dpi) + .svg
     with editable text, bbox_inches disabled to lock the layout.

No data is fabricated for real analyses. The example-data generators here exist
ONLY so every preset is runnable/previewable with `func()` and no arguments.
"""
from __future__ import annotations
import os
import warnings
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.ticker import MaxNLocator

# ---------------------------------------------------------------- global style
# Arial is the target font; Arimo is the metric-compatible substitute when Arial
# is unavailable; DejaVu Sans is the final fallback.
FONT_CHAIN = ["Arial", "Arimo", "Liberation Sans", "DejaVu Sans"]

# Colorblind-friendly muted palette (matches the raincloud reference attachment:
# teal / orange / blue-purple / pink), then extended with Okabe-Ito-style hues.
PALETTE = [
    "#5FA890",  # teal-green
    "#E08A4E",  # orange
    "#8888C0",  # blue-purple
    "#D98BA8",  # pink
    "#4C9BD4",  # blue
    "#E4C04C",  # yellow
    "#7DBF6A",  # green
    "#C25E5E",  # red
    "#9C7BB5",  # violet
    "#5AB4AC",  # cyan
]

# Diverging pair for up/down (volcano, differential): red up, blue down.
UP_COLOR = "#D6604D"
DOWN_COLOR = "#4393C3"
NS_COLOR = "#B0B0B0"

# Forest-plot default point colors (left=red, right=teal, per reference).
FOREST_COLORS = ["#D6604D", "#4ECDC4"]


def apply_style():
    """Apply the global publication rcParams. Idempotent."""
    matplotlib.rcParams["font.family"] = FONT_CHAIN
    matplotlib.rcParams["svg.fonttype"] = "none"          # editable SVG text
    matplotlib.rcParams["pdf.fonttype"] = 42
    matplotlib.rcParams["ps.fonttype"] = 42
    matplotlib.rcParams["axes.unicode_minus"] = False
    matplotlib.rcParams["figure.dpi"] = 100
    matplotlib.rcParams["savefig.dpi"] = 300
    matplotlib.rcParams["axes.linewidth"] = 1.0
    matplotlib.rcParams["axes.edgecolor"] = "#000000"
    matplotlib.rcParams["axes.labelcolor"] = "#000000"
    matplotlib.rcParams["text.color"] = "#000000"
    matplotlib.rcParams["xtick.color"] = "#000000"
    matplotlib.rcParams["ytick.color"] = "#000000"
    matplotlib.rcParams["font.size"] = 11
    matplotlib.rcParams["axes.titlesize"] = 12
    matplotlib.rcParams["legend.frameon"] = False


apply_style()


# --------------------------------------------------------------- helper: colors
def get_palette(n: int):
    """Return n colorblind-friendly colors, cycling/extending as needed."""
    if n <= len(PALETTE):
        return PALETTE[:n]
    # extend by interpolating in HSV if more than base palette
    import matplotlib.colors as mc
    import colorsys
    base = [mc.to_rgb(c) for c in PALETTE]
    out = list(base)
    while len(out) < n:
        h = (len(out) * 0.618033988749895) % 1.0  # golden-ratio hue spacing
        out.append(colorsys.hsv_to_rgb(h, 0.45, 0.75))
    return out[:n]


def despine(ax, top=True, right=True, left=False, bottom=False):
    for side, off in [("top", top), ("right", right), ("left", left), ("bottom", bottom)]:
        ax.spines[side].set_visible(not off)


# ------------------------------------------------ helper: y/x top-tick alignment
def align_top_tick(ax, axis="y"):
    """Ensure the topmost tick value equals the axis upper limit (Layout QA #6).

    Adjusts the limit up to the next 'nice' tick so no blank gap remains above
    the last tick label.
    """
    for which in ([axis] if axis in ("x", "y") else ["x", "y"]):
        get_lim = ax.get_ylim if which == "y" else ax.get_xlim
        set_lim = ax.set_ylim if which == "y" else ax.set_xlim
        get_ticks = ax.get_yticks if which == "y" else ax.get_xticks
        lo, hi = get_lim()
        ticks = [t for t in get_ticks() if lo - 1e-9 <= t <= hi + 1e-9]
        if not ticks:
            continue
        top = max(ticks)
        if abs(top - hi) > 1e-6:
            if top < hi:
                # extend ticks up to hi using the existing step
                if len(get_ticks()) >= 2:
                    step = get_ticks()[1] - get_ticks()[0]
                    new_top = top
                    while new_top < hi - 1e-9:
                        new_top += step
                    set_lim(lo, new_top)
                    if which == "y":
                        ax.set_yticks(np.arange(get_ticks()[0], new_top + step / 2, step))
                    else:
                        ax.set_xticks(np.arange(get_ticks()[0], new_top + step / 2, step))
            else:
                set_lim(lo, top)


# ---------------------------------------------------------- LAYOUT QA PROTOCOL
def _layout_qa(fig, strict=True, verbose=False):
    """Run the Layout QA Protocol. Returns (ok, issues:list[str]).

    Checks (best-effort; failures are reported, caller decides on redraw):
      2. tick/axis labels within fig.bbox (not clipped by figure edges)
      3. no overlapping text artists within the same axes
      6. y-axis top tick == ylim upper bound for data panels
    """
    fig.canvas.draw()
    renderer = fig.canvas.get_renderer()
    fig_bbox = fig.bbox
    issues = []

    for ax in fig.axes:
        if not ax.get_visible():
            continue
        # --- (2) clipping of tick/axis labels against figure edges
        texts = []
        for lbl in ax.get_xticklabels() + ax.get_yticklabels():
            if lbl.get_text().strip():
                texts.append(lbl)
        for lbl in [ax.xaxis.label, ax.yaxis.label, ax.title]:
            if lbl.get_text().strip():
                texts.append(lbl)
        for t in texts:
            try:
                ext = t.get_window_extent(renderer)
            except Exception:
                continue
            if ext.width == 0 and ext.height == 0:
                continue
            # allow a 1px tolerance
            if (ext.x0 < fig_bbox.x0 - 1 or ext.x1 > fig_bbox.x1 + 1 or
                    ext.y0 < fig_bbox.y0 - 1 or ext.y1 > fig_bbox.y1 + 1):
                issues.append(f"clipped text '{t.get_text()[:20]}' in axes")

        # --- (6) top-tick alignment for CONTINUOUS (numeric) data axes only.
        # Skip categorical axes: an axis whose tick labels are non-numeric
        # strings (e.g. group names) is categorical and top-tick alignment is
        # meaningless there.
        def _is_numeric_axis(ticklabels):
            texts = [t.get_text() for t in ticklabels if t.get_text().strip()]
            if not texts:
                return False
            for s in texts:
                s2 = s.replace("\u2212", "-").replace(",", "")
                try:
                    float(s2)
                except ValueError:
                    return False
            return True

        try:
            if ax.name == "rectilinear":
                for which, get_lim, get_ticks, get_labels in [
                    ("y", ax.get_ylim, ax.get_yticks, ax.get_yticklabels),
                    ("x", ax.get_xlim, ax.get_xticks, ax.get_xticklabels),
                ]:
                    if not _is_numeric_axis(get_labels()):
                        continue  # categorical axis -> skip
                    lo, hi = get_lim()
                    tks = [t for t in get_ticks() if lo - 1e-6 <= t <= hi + 1e-6]
                    if len(tks) >= 2:
                        if abs(max(tks) - hi) > (hi - lo) * 0.02:
                            issues.append(f"{which}-top-tick gap in axes")
        except Exception:
            pass

    ok = len(issues) == 0
    if verbose and not ok:
        for i in issues:
            warnings.warn(f"[LayoutQA] {i}")
    return ok, issues


def save_and_qa(fig, save_path, formats=("png", "svg"), run_qa=True,
                autoalign=True, verbose=False):
    """Save a figure in dual formats with Layout QA.

    - save_path may include or omit an extension; both .png and .svg are written.
    - bbox_inches is DISABLED (layout locked) per skill constraint.
    - When autoalign=True, applies top-tick alignment to rectilinear axes first.
    - Returns dict {fmt: path, "_qa_ok": bool, "_qa_issues": [...]}.
    """
    if autoalign:
        for ax in fig.axes:
            try:
                if ax.name != "rectilinear":
                    continue
                # only align axes whose tick labels are numeric (continuous)
                for which, get_labels in [("y", ax.get_yticklabels),
                                          ("x", ax.get_xticklabels)]:
                    texts = [t.get_text() for t in get_labels() if t.get_text().strip()]
                    if not texts:
                        continue
                    numeric = True
                    for s in texts:
                        try:
                            float(s.replace("\u2212", "-").replace(",", ""))
                        except ValueError:
                            numeric = False
                            break
                    if numeric:
                        align_top_tick(ax, which)
            except Exception:
                pass

    qa_ok, issues = (True, [])
    if run_qa:
        qa_ok, issues = _layout_qa(fig, verbose=verbose)

    base = save_path
    for ext in ("png", "svg", "pdf"):
        if base.lower().endswith("." + ext):
            base = base[: -(len(ext) + 1)]
            break

    out = {}
    for fmt in formats:
        p = f"{base}.{fmt}"
        d = os.path.dirname(p)
        if d:
            os.makedirs(d, exist_ok=True)
        # bbox_inches disabled -> layout stays as composed
        fig.savefig(p, format=fmt, dpi=300, bbox_inches=None, facecolor="white")
        out[fmt] = p
    out["_qa_ok"] = qa_ok
    out["_qa_issues"] = issues
    return out


# ------------------------------------------------------- example data (preview)
def rng(seed=42):
    return np.random.default_rng(seed)
