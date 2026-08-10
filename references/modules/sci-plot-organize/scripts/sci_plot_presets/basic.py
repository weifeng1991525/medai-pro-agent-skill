"""
Basic / general presets not covered elsewhere.

Fully coded:
  - radar / spider chart (single or multiple series)
  - funnel chart (stage-to-stage drop-off)
  - stacked area chart (composition over a continuous axis)
  - step plot (piecewise-constant series)
  - waveform plot (quantified signal / trace)

Templates: flowchart / process diagram, Gantt chart, sunburst.

Runnable with no args; each fully-coded preset saves through style.save_and_qa
(run_qa=False for polar/степ axes where appropriate).
"""
from __future__ import annotations
import numpy as np
import pandas as pd
import matplotlib.pyplot as plt
from . import style


# ------------------------------------------------------------------------ radar
def radar_plot(df=None, *, metric_col="metric", value_col="value", group_col=None,
               palette=None, fill=True, save_path=None, figsize=(6.0, 5.6)):
    """Radar / spider chart of several metrics on a common (normalized) scale.

    when_to_use: compare a few entities across 3-8 metrics (e.g. model scores,
    cell-property profiles). Keep metrics <=8 and series <=4 for legibility.
    Values should be pre-normalized to a comparable scale.
    """
    style.apply_style()
    if df is None:
        r = style.rng(42)
        metrics = ["Sensitivity", "Specificity", "Precision", "Recall", "F1", "AUC"]
        rows = []
        for g in ["Model A", "Model B"]:
            rows.append(pd.DataFrame({"metric": metrics, "group": g,
                                      "value": r.uniform(0.55, 0.95, len(metrics))}))
        df = pd.concat(rows, ignore_index=True)
        group_col = "group"
    metrics = list(pd.unique(df[metric_col]))
    n = len(metrics)
    angles = np.linspace(0, 2 * np.pi, n, endpoint=False).tolist()
    angles += angles[:1]
    fig, ax = plt.subplots(figsize=figsize, subplot_kw=dict(projection="polar"))
    groups = list(pd.unique(df[group_col])) if group_col else [None]
    cols = palette or style.get_palette(len(groups))
    for gi, g in enumerate(groups):
        sub = df if g is None else df[df[group_col] == g]
        sub = sub.set_index(metric_col).loc[metrics]
        vals = sub[value_col].tolist()
        vals += vals[:1]
        ax.plot(angles, vals, color=cols[gi], lw=1.8,
                label=(str(g) if g is not None else None))
        if fill:
            ax.fill(angles, vals, color=cols[gi], alpha=0.18)
    ax.set_xticks(angles[:-1])
    ax.set_xticklabels(metrics, fontsize=10)
    ax.set_yticklabels([])
    ax.grid(True, color="#DDDDDD", lw=0.6)
    ax.spines["polar"].set_color("#CCCCCC")
    if group_col:
        ax.legend(loc="upper left", bbox_to_anchor=(1.04, 1.08), frameon=False)
    fig.subplots_adjust(left=0.14, right=0.76, top=0.90, bottom=0.08)
    if save_path:
        return fig, ax, style.save_and_qa(fig, save_path, run_qa=False)
    return fig, ax


# ----------------------------------------------------------------------- funnel
def funnel_plot(df=None, *, stage_col="stage", value_col="value", palette=None,
               pct=True, save_path=None, figsize=(6.2, 4.8)):
    """Funnel chart: sequential stages with decreasing quantity (drop-off).

    when_to_use: pipeline/screening cascades (e.g. screened -> eligible ->
    enrolled -> completed). Each bar centered; width = count. Shows retention.
    """
    style.apply_style()
    if df is None:
        df = pd.DataFrame({"stage": ["Screened", "Eligible", "Enrolled",
                                     "Completed", "Analyzed"],
                           "value": [1000, 720, 540, 430, 400]})
    stages = df[stage_col].astype(str).tolist()
    vals = df[value_col].to_numpy(float)
    cols = palette or style.get_palette(len(vals))
    vmax = vals.max()
    fig, ax = plt.subplots(figsize=figsize)
    y = np.arange(len(vals))[::-1]
    for i, (yi, v) in enumerate(zip(y, vals)):
        w = v / vmax
        ax.barh(yi, w, left=(1 - w) / 2, color=cols[i], height=0.72,
                edgecolor="white", linewidth=1.0)
        lbl = f"{stages[i]}: {int(v)}"
        if pct:
            lbl += f" ({v/vmax*100:.0f}%)"
        ax.text(0.5, yi, lbl, ha="center", va="center", fontsize=10,
                color="#111111")
    ax.set_xlim(0, 1)
    ax.set_ylim(-0.6, len(vals) - 0.4)
    ax.axis("off")
    fig.subplots_adjust(left=0.03, right=0.97, top=0.96, bottom=0.04)
    if save_path:
        return fig, ax, style.save_and_qa(fig, save_path, run_qa=False)
    return fig, ax


# ------------------------------------------------------------------ stacked area
def stacked_area(df=None, *, x_col="x", palette=None, xlabel="Time",
                ylabel="Value", normalize=False, save_path=None, figsize=(6.6, 4.8)):
    """Stacked area chart: cumulative composition across a continuous x axis.

    when_to_use: how a few components evolve and sum over time. Set normalize=
    True for a 100% stacked area (share over time). Keep components few (<=6).
    Wide-format df: one column per component + an x column.
    """
    style.apply_style()
    if df is None:
        r = style.rng(42)
        x = np.arange(0, 20)
        data = {"x": x}
        for c in ["Type A", "Type B", "Type C", "Type D"]:
            data[c] = np.cumsum(r.uniform(0.2, 1.2, len(x))) + r.uniform(1, 4)
        df = pd.DataFrame(data)
    comps = [c for c in df.columns if c != x_col]
    cols = palette or style.get_palette(len(comps))
    Y = df[comps].to_numpy(float).T
    if normalize:
        Y = Y / Y.sum(axis=0, keepdims=True) * 100
        ylabel = "Proportion (%)"
    fig, ax = plt.subplots(figsize=figsize)
    xarr = df[x_col].to_numpy(float)
    ax.stackplot(xarr, *Y, labels=comps, colors=cols,
                 alpha=0.9, edgecolor="white", linewidth=0.5)
    ax.set_xlabel(xlabel)
    ax.set_ylabel(ylabel)
    xpad = (xarr.max() - xarr.min()) * 0.01
    ax.set_xlim(xarr.min(), xarr.max() + xpad)
    if normalize:
        ax.set_ylim(0, 100)
    style.despine(ax)
    ax.legend(loc="center left", bbox_to_anchor=(1.02, 0.5), frameon=False)
    fig.subplots_adjust(left=0.12, right=0.80, top=0.95, bottom=0.13)
    if save_path:
        return fig, ax, style.save_and_qa(fig, save_path, run_qa=(not normalize))
    return fig, ax


# -------------------------------------------------------------------- step plot
def step_plot(df=None, *, x_col="x", y_col="y", group_col=None, palette=None,
             xlabel="X", ylabel="Y", save_path=None, figsize=(6.4, 4.6)):
    """Step plot: piecewise-constant line (value holds until the next x).

    when_to_use: quantities that change in discrete jumps — survival-style step
    curves, cumulative counts, state over time. Not for smoothly varying data.
    """
    style.apply_style()
    if df is None:
        r = style.rng(42)
        x = np.arange(0, 12)
        rows = []
        for g in ["Group 1", "Group 2"]:
            rows.append(pd.DataFrame({"x": x, "group": g,
                                      "y": np.cumsum(r.integers(0, 4, len(x)))}))
        df = pd.concat(rows, ignore_index=True)
        group_col = "group"
    fig, ax = plt.subplots(figsize=figsize)
    groups = list(pd.unique(df[group_col])) if group_col else [None]
    cols = palette or style.get_palette(len(groups))
    for gi, g in enumerate(groups):
        sub = df if g is None else df[df[group_col] == g]
        ax.step(sub[x_col], sub[y_col], where="post", color=cols[gi], lw=1.8,
                label=(str(g) if g is not None else None))
    ax.set_xlabel(xlabel)
    ax.set_ylabel(ylabel)
    style.despine(ax)
    if group_col:
        ax.legend(loc="center left", bbox_to_anchor=(1.02, 0.5), frameon=False)
        fig.subplots_adjust(left=0.12, right=0.80, top=0.95, bottom=0.13)
    else:
        fig.subplots_adjust(left=0.12, right=0.96, top=0.95, bottom=0.13)
    if save_path:
        return fig, ax, style.save_and_qa(fig, save_path)
    return fig, ax


# --------------------------------------------------------------------- waveform
def waveform_plot(df=None, *, x_col="t", y_col="signal", palette=None,
                 xlabel="Time (s)", ylabel="Amplitude", save_path=None,
                 figsize=(7.2, 3.4)):
    """Waveform / signal trace: a dense 1-D signal over time.

    when_to_use: continuous instrument traces — electrophysiology, chromatograms,
    audio-like signals. Thin line, wide aspect. For multiple channels stack them
    vertically with offsets (see group handling in step_plot for a pattern).
    """
    style.apply_style()
    if df is None:
        r = style.rng(42)
        t = np.linspace(0, 4, 2000)
        sig = (np.sin(2 * np.pi * 3 * t) * np.exp(-0.3 * t)
               + 0.15 * r.normal(0, 1, t.size))
        df = pd.DataFrame({"t": t, "signal": sig})
    col = (palette or style.PALETTE)[4]
    fig, ax = plt.subplots(figsize=figsize)
    ax.plot(df[x_col], df[y_col], color=col, lw=0.8)
    ax.set_xlabel(xlabel)
    ax.set_ylabel(ylabel)
    ax.set_xlim(df[x_col].min(), df[x_col].max())
    style.despine(ax)
    fig.subplots_adjust(left=0.10, right=0.97, top=0.95, bottom=0.17)
    if save_path:
        return fig, ax, style.save_and_qa(fig, save_path)
    return fig, ax


# --------------------------------------------------------------------- TEMPLATES
def flowchart(df=None, *, save_path=None, **kwargs):
    """TEMPLATE — flowchart / process diagram (boxes + directional arrows).

    when_to_use: study design, analysis pipeline, CONSORT-style participant flow.
    recommended_lib: `graphviz` (best auto-layout) or matplotlib FancyBboxPatch +
    FancyArrowPatch for full style control. data_shape: node list + edge list
    (from, to[, label]). NOTE: for schematic/MOA-style diagrams prefer the
    platform image generator over hand-drawn matplotlib.
    """
    raise NotImplementedError(
        "flowchart is a template — use graphviz or FancyBboxPatch+arrows; for "
        "polished schematics prefer the image-generation tool. See docstring.")


def gantt_chart(df=None, *, save_path=None, **kwargs):
    """TEMPLATE — Gantt chart: task bars along a time axis (project schedule).

    when_to_use: project timelines, experiment scheduling, sample-collection
    windows. recommended_lib: matplotlib broken_barh / Rectangle per task row +
    date x-axis. data_shape: DataFrame(task, start, end[, category]).
    """
    raise NotImplementedError(
        "gantt_chart is a template — draw broken_barh task bars on a date axis; "
        "see docstring.")


def sunburst(df=None, *, save_path=None, **kwargs):
    """TEMPLATE — sunburst: multi-level hierarchical composition as nested rings.

    when_to_use: hierarchy with 3+ levels where a nested donut is too shallow.
    recommended_lib: plotly.express.sunburst (interactive) or matplotlib Wedge
    rings computed recursively. data_shape: DataFrame(level1, level2, ..., value).
    """
    raise NotImplementedError(
        "sunburst is a template — compute nested Wedge rings per hierarchy level "
        "or use plotly sunburst; see docstring.")


# --------------------------------------------------------------------- __main__
if __name__ == "__main__":
    import os
    outdir = "/workspace/preset_dev/previews"
    os.makedirs(outdir, exist_ok=True)
    demos = [
        ("radar_demo", lambda p: radar_plot(save_path=p)),
        ("funnel_demo", lambda p: funnel_plot(save_path=p)),
        ("stacked_area_demo", lambda p: stacked_area(save_path=p)),
        ("stacked_area_norm_demo", lambda p: stacked_area(normalize=True, save_path=p)),
        ("step_demo", lambda p: step_plot(save_path=p)),
        ("waveform_demo", lambda p: waveform_plot(save_path=p)),
    ]
    for name, fn in demos:
        r = fn(os.path.join(outdir, name))
        qa = r[2]
        print(f"{name} QA: {qa['_qa_ok']} {qa['_qa_issues']}")
        plt.close("all")
    print("done")
