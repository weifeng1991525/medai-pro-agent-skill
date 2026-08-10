"""
Forest plot (publication table style) — matches the reference attachment.

Layout per panel (left -> right):
    Characteristics | Total(N) | HR (95% CI) [text] | <plot area> | P value
Features: header rule + body bottom rule only (no box, no grid), dashed vertical
reference line at x=ref (default 1.0), solid colored point + black capped
whiskers, x ticks at the BOTTOM of the plot area only, no y-axis line.
Supports one panel or several side-by-side panels (e.g. two models).

when_to_use: any "effect size + confidence interval" table — Cox HR, logistic OR,
RR, meta-analysis beta. Ideal for multivariable model summaries and subgroup
analyses. Not for raw distributions (use box/raincloud) or trends (use line).
"""
from __future__ import annotations
import numpy as np
import pandas as pd
import matplotlib.pyplot as plt
from matplotlib.gridspec import GridSpec
from . import style


def _example_df():
    return pd.DataFrame({
        "Characteristics": ["IYD", "PSPH", "ADHFE1"],
        "N": [1068, 1068, 1068],
        "HR": [1.293, 1.210, 0.712],
        "low": [1.105, 1.011, 0.542],
        "high": [1.513, 1.449, 0.936],
        "P": [0.001, 0.038, 0.015],
    })


def _draw_panel(fig, gs_col, df, effect_col, lower_col, upper_col, label_col,
                n_col, p_col, ref_line, xlabel, point_color, xlim, xticks,
                show_ylabels, title):
    """Draw a single forest panel into a 1-column sub-gridspec.

    Column widths: label | N | HR(95%CI) text | plot | P value
    """
    n = len(df)
    labels = df[label_col].astype(str).tolist()
    eff = df[effect_col].to_numpy(float)
    lo = df[lower_col].to_numpy(float)
    hi = df[upper_col].to_numpy(float)

    # sub-gridspec for the 5 columns of this panel
    has_n = n_col is not None and n_col in df
    has_p = p_col is not None and p_col in df
    # width ratios: characteristics, N, HR-text, plot, P
    wr = [1.5, 0.9, 1.7, 2.2, 0.9]
    inner = gs_col.subgridspec(1, 5, width_ratios=wr, wspace=0.0)

    ax_lab = fig.add_subplot(inner[0, 0])
    ax_n = fig.add_subplot(inner[0, 1])
    ax_txt = fig.add_subplot(inner[0, 2])
    ax_plot = fig.add_subplot(inner[0, 3])
    ax_p = fig.add_subplot(inner[0, 4])

    y = np.arange(n)[::-1]  # first row at top

    # ---- text columns (turn axes off, place text manually)
    for ax in (ax_lab, ax_n, ax_txt, ax_p):
        ax.set_xlim(0, 1)
        ax.set_ylim(-0.7, n - 0.3)
        ax.set_xticks([])
        ax.set_yticks([])
        ax.axis("off")
        # belt-and-suspenders: explicitly hide every spine so no stray
        # vertical spine mark survives next to the plot column
        for sp in ax.spines.values():
            sp.set_visible(False)

    header_y = n + 0.02
    hfs = 12
    tfs = 11
    # headers
    ax_lab.text(0.5, header_y, "Characteristics", ha="center", va="bottom",
                fontsize=hfs)
    if has_n:
        ax_n.text(0.5, header_y, "Total(N)", ha="center", va="bottom", fontsize=hfs)
    ax_txt.text(0.02, header_y, f"{xlabel}", ha="left", va="bottom", fontsize=hfs)
    if has_p:
        ax_p.text(0.9, header_y, "P value", ha="right", va="bottom", fontsize=hfs)

    # body text
    for i, yy in enumerate(y):
        ax_lab.text(0.5, yy, labels[i], ha="center", va="center", fontsize=tfs)
        if has_n:
            ax_n.text(0.5, yy, f"{int(df[n_col].iloc[i])}", ha="center",
                      va="center", fontsize=tfs)
        ci = f"{eff[i]:.3f} ({lo[i]:.3f} \u2212 {hi[i]:.3f})"
        ax_txt.text(0.02, yy, ci, ha="left", va="center", fontsize=tfs)
        if has_p:
            ax_p.text(0.9, yy, f"{df[p_col].iloc[i]:.3f}".rstrip("0").rstrip(".")
                      if df[p_col].iloc[i] >= 0.001 else "<0.001",
                      ha="right", va="center", fontsize=tfs)

    # ---- plot area
    ax_plot.set_ylim(-0.7, n - 0.3)
    if xlim is None:
        lo_min, hi_max = lo.min(), hi.max()
        # prefer clean reference-style range when data fits within [0.40, 1.60]
        if ref_line == 1.0 and lo_min >= 0.40 and hi_max <= 1.60:
            xlim = (0.40, 1.60)
        else:
            span = max(hi_max - ref_line, ref_line - lo_min)
            xlim = (max(0, ref_line - span * 1.25), ref_line + span * 1.25)
    ax_plot.set_xlim(*xlim)

    # reference dashed line
    ax_plot.axvline(ref_line, color="black", linestyle=(0, (4, 4)), lw=1.0, zorder=1)

    # error bars (black whiskers with caps) + colored point
    for i, yy in enumerate(y):
        ax_plot.plot([lo[i], hi[i]], [yy, yy], color="black", lw=1.3, zorder=2,
                     solid_capstyle="butt")
        # caps
        cap = 0.12
        ax_plot.plot([lo[i], lo[i]], [yy - cap, yy + cap], color="black", lw=1.3, zorder=2)
        ax_plot.plot([hi[i], hi[i]], [yy - cap, yy + cap], color="black", lw=1.3, zorder=2)
    ax_plot.scatter(eff, y, s=55, color=point_color, zorder=3, edgecolors="none")

    # x ticks at bottom only
    if xticks is None:
        if ref_line == 1.0 and xlim[0] <= 0.50 and xlim[1] >= 1.50:
            xticks = [0.50, 0.75, 1.00, 1.25, 1.50]  # reference-style clean ticks
        else:
            xticks = np.round(np.linspace(xlim[0], xlim[1], 5), 2)
    ax_plot.set_xticks(xticks)
    ax_plot.set_xticklabels([f"{t:.2f}" for t in xticks], fontsize=10)
    ax_plot.tick_params(axis="x", length=4, direction="out")
    ax_plot.set_yticks([])
    for sp in ("top", "right", "left"):
        ax_plot.spines[sp].set_visible(False)
    ax_plot.spines["bottom"].set_visible(False)  # ref: no bottom axis line, ticks float

    if title:
        ax_txt.text(0.5, n + 0.55, title, ha="center", va="bottom",
                    fontsize=13, transform=ax_txt.transData)

    return [ax_lab, ax_n, ax_txt, ax_plot, ax_p], header_y, n


def forest_plot(df=None, *, effect_col="HR", lower_col="low", upper_col="high",
                label_col="Characteristics", n_col="N", p_col="P",
                ref_line=1.0, xlabel="HR (95% CI)", point_color=None,
                panels=None, xlim=None, xticks=None, figsize=None,
                save_path=None):
    """Publication table-style forest plot.

    when_to_use: any "effect size + confidence interval" table — Cox HR,
    logistic OR, RR, or meta-analysis beta with 95% CI. Ideal for multivariable
    model summaries and subgroup panels. Not for raw distributions (use
    box/raincloud) or trends (use line). Supports side-by-side panels.

    Parameters
    ----------
    df : DataFrame with effect/lower/upper/label (+ optional N, P). If None, a
        reference-matching example (IYD/PSPH/ADHFE1) is generated.
    panels : list of (df, title) tuples to render several panels side-by-side.
        When given, `df` is ignored. Each df must share the same columns.
    point_color : single color, or list matching number of panels.

    Returns (fig, axes_list).
    """
    style.apply_style()
    if panels is None:
        if df is None:
            df = _example_df()
        panels = [(df, None)]

    npan = len(panels)
    colors = point_color
    if colors is None:
        colors = style.FOREST_COLORS
    if isinstance(colors, str):
        colors = [colors] * npan
    colors = (colors * npan)[:npan]

    if figsize is None:
        figsize = (7.2 * npan, 0.55 * max(len(p[0]) for p in panels) + 1.4)
    fig = plt.figure(figsize=figsize)
    gs = GridSpec(1, npan, figure=fig, wspace=0.18,
                  left=0.02, right=0.98, top=0.82, bottom=0.14)

    all_axes = []
    for j, (pdf, title) in enumerate(panels):
        axes, header_y, n = _draw_panel(
            fig, gs[0, j], pdf, effect_col, lower_col, upper_col, label_col,
            n_col, p_col, ref_line, xlabel, colors[j], xlim, xticks,
            show_ylabels=(j == 0), title=title)
        all_axes.append(axes)

        # header rule (above header text) + body bottom rule, spanning this panel
        # convert panel extent in figure coords
        fig.canvas.draw()
        boxes = [a.get_position() for a in axes]
        x0 = min(b.x0 for b in boxes)
        x1 = max(b.x1 for b in boxes)
        # y positions from the plot axis data coords
        ax_ref = axes[3]
        # Reference has THREE rules per panel: above headers, below headers,
        # and at the bottom (near x ticks).
        inv = fig.transFigure.inverted()
        p_abovehead = ax_ref.transData.transform((0, n + 0.45))
        p_underhead = ax_ref.transData.transform((0, n - 0.32))
        p_bot = ax_ref.transData.transform((0, -0.62))
        y_abovehead = inv.transform(p_abovehead)[1]
        y_underhead = inv.transform(p_underhead)[1]
        y_bot = inv.transform(p_bot)[1]
        for yy in (y_abovehead, y_underhead, y_bot):
            line = plt.Line2D([x0, x1], [yy, yy], transform=fig.transFigure,
                              color="black", lw=1.1, zorder=5)
            fig.add_artist(line)

    if save_path:
        return fig, all_axes, style.save_and_qa(fig, save_path, run_qa=False, autoalign=False)
    return fig, all_axes


if __name__ == "__main__":
    fig, axes = forest_plot()
    style.save_and_qa(fig, "/workspace/preset_dev/previews/forest_demo", run_qa=False, autoalign=False)
    # two-panel reference reproduction
    df2 = pd.DataFrame({
        "Characteristics": ["IYD", "PSPH", "ADHFE1"], "N": [1068, 1068, 1068],
        "HR": [1.244, 1.184, 0.788], "low": [1.058, 0.984, 0.598],
        "high": [1.463, 1.426, 1.038], "P": [0.008, 0.074, 0.09]})
    fig, axes = forest_plot(panels=[(_example_df(), None), (df2, None)])
    style.save_and_qa(fig, "/workspace/preset_dev/previews/forest_twopanel", run_qa=False, autoalign=False)
    print("done")
