"""
Bar / lollipop / dumbbell / error-bar family presets.

Core fully-coded: bar_1d, bidirectional_bar, dual_value_bar, inset_bar,
stacked_bar, clustered_stacked_bar, lollipop, paired_lollipop, dumbbell,
error_bar, radial_bar. All runnable with no args; saved via style.save_and_qa.
"""
from __future__ import annotations
import numpy as np
import pandas as pd
import matplotlib.pyplot as plt
from . import style


def bar_1d(df=None, *, cat_col="cat", value_col="value", palette=None,
           horizontal=False, ylabel="Value", sort=True, save_path=None,
           figsize=(5.6, 4.6)):
    """One-dimensional bar chart (单值柱状图), optionally sorted / horizontal.

    when_to_use: compare a single quantity across categories (counts, means,
    scores). Horizontal + sorted is best when category names are long or many.
    """
    style.apply_style()
    if df is None:
        r = style.rng(42)
        cats = [f"Pathway {i+1}" for i in range(8)]
        df = pd.DataFrame({"cat": cats, "value": np.sort(r.uniform(2, 20, 8))[::-1]})
    d = df.copy()
    if sort:
        d = d.sort_values(value_col, ascending=horizontal)
    colors = palette or style.get_palette(len(d))
    fig, ax = plt.subplots(figsize=figsize)
    pos = np.arange(len(d))
    if horizontal:
        ax.barh(pos, d[value_col], color=colors, edgecolor="black", lw=0.8)
        ax.set_yticks(pos); ax.set_yticklabels(d[cat_col])
        ax.set_xlabel(ylabel); ax.set_xlim(0, None)
    else:
        ax.bar(pos, d[value_col], color=colors, edgecolor="black", lw=0.8)
        ax.set_xticks(pos); ax.set_xticklabels(d[cat_col], rotation=30, ha="right")
        ax.set_ylabel(ylabel); ax.set_ylim(0, None)
    style.despine(ax, top=True, right=True)
    fig.subplots_adjust(left=0.28 if horizontal else 0.12, right=0.96,
                        top=0.95, bottom=0.12 if horizontal else 0.24)
    if save_path:
        return fig, ax, style.save_and_qa(fig, save_path)
    return fig, ax


def bidirectional_bar(df=None, *, cat_col="cat", value_col="value", palette=None,
                      xlabel="log2 fold change", save_path=None, figsize=(6.2, 5.0)):
    """Diverging horizontal bar (双向柱状图): positive right, negative left.

    when_to_use: signed values across categories (up/down log2FC, NES, effect
    directions). Zero-centered axis; color encodes sign.
    """
    style.apply_style()
    if df is None:
        r = style.rng(42)
        cats = [f"Term {i+1}" for i in range(10)]
        vals = np.sort(r.uniform(-3, 3, 10))
        df = pd.DataFrame({"cat": cats, "value": vals})
    d = df.sort_values(value_col)
    colors = [style.UP_COLOR if v > 0 else style.DOWN_COLOR for v in d[value_col]]
    fig, ax = plt.subplots(figsize=figsize)
    pos = np.arange(len(d))
    ax.barh(pos, d[value_col], color=colors, edgecolor="black", lw=0.7)
    ax.axvline(0, color="black", lw=1.0)
    ax.set_yticks(pos); ax.set_yticklabels(d[cat_col])
    ax.set_xlabel(xlabel)
    style.despine(ax, top=True, right=True, left=True)
    ax.tick_params(axis="y", length=0)
    m = np.abs(d[value_col]).max() * 1.15
    ax.set_xlim(-m, m)
    fig.subplots_adjust(left=0.22, right=0.96, top=0.95, bottom=0.11)
    if save_path:
        return fig, ax, style.save_and_qa(fig, save_path)
    return fig, ax


def dual_value_bar(df=None, *, cat_col="cat", left_col="left", right_col="right",
                   left_label="Group A", right_label="Group B",
                   palette=None, save_path=None, figsize=(6.6, 5.0)):
    """Back-to-back dual-value bar (双值柱状图 / population-pyramid style).

    when_to_use: compare two measures per category mirrored around a center
    axis (e.g. male vs female counts, condition A vs B). Reads like a pyramid.
    """
    style.apply_style()
    if df is None:
        r = style.rng(42)
        cats = [f"Age {10*i}-{10*i+9}" for i in range(8)]
        df = pd.DataFrame({"cat": cats, "left": r.uniform(5, 30, 8),
                           "right": r.uniform(5, 30, 8)})
    colors = palette or style.get_palette(2)
    fig, ax = plt.subplots(figsize=figsize)
    pos = np.arange(len(df))
    ax.barh(pos, -df[left_col], color=colors[0], edgecolor="black", lw=0.7, label=left_label)
    ax.barh(pos, df[right_col], color=colors[1], edgecolor="black", lw=0.7, label=right_label)
    ax.axvline(0, color="black", lw=1.0)
    ax.set_yticks(pos); ax.set_yticklabels(df[cat_col])
    m = max(df[left_col].max(), df[right_col].max()) * 1.15
    ax.set_xlim(-m, m)
    ax.set_xticks(np.linspace(-m, m, 5))
    ax.set_xticklabels([f"{abs(t):.0f}" for t in np.linspace(-m, m, 5)])
    ax.set_xlabel("Count")
    style.despine(ax, top=True, right=True, left=True)
    ax.tick_params(axis="y", length=0)
    ax.legend(loc="center left", bbox_to_anchor=(1.01, 0.5), frameon=False)
    fig.subplots_adjust(left=0.20, right=0.80, top=0.95, bottom=0.11)
    if save_path:
        return fig, ax, style.save_and_qa(fig, save_path)
    return fig, ax


def stacked_bar(df=None, *, sample_col="sample", cat_col="cat", value_col="value",
                palette=None, normalize=False, ylabel="Proportion",
                save_path=None, figsize=(6.8, 5.0)):
    """Stacked bar (叠加柱状图), optionally normalized to 100% composition.

    when_to_use: composition of each sample across categories (cell-type
    fractions, taxa, subtypes). normalize=True for percentage stacks.
    """
    style.apply_style()
    if df is None:
        r = style.rng(42)
        samples = [f"S{i+1}" for i in range(6)]
        cats = ["TypeA", "TypeB", "TypeC", "TypeD"]
        rows = []
        for s in samples:
            for c in cats:
                rows.append({"sample": s, "cat": c, "value": r.uniform(5, 25)})
        df = pd.DataFrame(rows)
    piv = df.pivot_table(index=sample_col, columns=cat_col, values=value_col, aggfunc="sum").fillna(0)
    if normalize:
        piv = piv.div(piv.sum(axis=1), axis=0)
    cats = list(piv.columns)
    colors = palette or style.get_palette(len(cats))
    fig, ax = plt.subplots(figsize=figsize)
    pos = np.arange(len(piv))
    bottom = np.zeros(len(piv))
    for i, c in enumerate(cats):
        ax.bar(pos, piv[c], bottom=bottom, color=colors[i], edgecolor="white",
               lw=0.6, label=c)
        bottom += piv[c].to_numpy()
    ax.set_xticks(pos); ax.set_xticklabels(piv.index)
    ax.set_ylabel(ylabel)
    if normalize:
        ax.set_ylim(0, 1.0); ax.set_yticks(np.linspace(0, 1, 6))
    else:
        ax.set_ylim(0, None)
    style.despine(ax, top=True, right=True)
    ax.legend(loc="center left", bbox_to_anchor=(1.01, 0.5), frameon=False, title=cat_col)
    fig.subplots_adjust(left=0.11, right=0.82, top=0.95, bottom=0.1)
    if save_path:
        return fig, ax, style.save_and_qa(fig, save_path)
    return fig, ax


def clustered_stacked_bar(df=None, *, group_col="group", sample_col="sample",
                          cat_col="cat", value_col="value", palette=None,
                          ylabel="Proportion", save_path=None, figsize=(8.2, 5.0)):
    """Clustered stacked bar (聚类叠加柱状图): stacks grouped by a second factor.

    when_to_use: composition per sample, samples clustered by condition/group.
    Gap separates clusters; stacks show within-sample composition.
    """
    style.apply_style()
    if df is None:
        r = style.rng(42)
        rows = []
        for g in ["Ctrl", "Treat"]:
            for s in range(3):
                for c in ["A", "B", "C"]:
                    rows.append({"group": g, "sample": f"{g}{s+1}", "cat": c,
                                 "value": r.uniform(5, 20)})
        df = pd.DataFrame(rows)
    groups = list(pd.unique(df[group_col]))
    cats = list(pd.unique(df[cat_col]))
    colors = palette or style.get_palette(len(cats))
    fig, ax = plt.subplots(figsize=figsize)
    xpos = []; xlab = []; x = 0
    for g in groups:
        samples = list(pd.unique(df[df[group_col] == g][sample_col]))
        for s in samples:
            sub = df[(df[group_col] == g) & (df[sample_col] == s)]
            piv = sub.set_index(cat_col)[value_col].reindex(cats).fillna(0)
            piv = piv / piv.sum()
            bottom = 0
            for i, c in enumerate(cats):
                ax.bar(x, piv[c], bottom=bottom, color=colors[i], edgecolor="white",
                       lw=0.5, label=c if (x == 0) else None)
                bottom += piv[c]
            xpos.append(x); xlab.append(s); x += 1
        x += 0.8  # gap between groups
    ax.set_xticks(xpos); ax.set_xticklabels(xlab, rotation=0)
    ax.set_ylabel(ylabel); ax.set_ylim(0, 1.0); ax.set_yticks(np.linspace(0, 1, 6))
    style.despine(ax, top=True, right=True)
    ax.legend(loc="center left", bbox_to_anchor=(1.01, 0.5), frameon=False, title=cat_col)
    fig.subplots_adjust(left=0.1, right=0.84, top=0.95, bottom=0.1)
    if save_path:
        return fig, ax, style.save_and_qa(fig, save_path)
    return fig, ax


def lollipop_plot(df=None, *, cat_col="cat", value_col="value", palette=None,
                  ylabel="Value", sort=True, save_path=None, figsize=(5.8, 5.0)):
    """Lollipop chart (棒棒糖图): stem + marker, cleaner than bars for many cats.

    when_to_use: rank a single value across many categories (enrichment scores,
    correlations). Less ink than bars; easier to read long lists.
    """
    style.apply_style()
    if df is None:
        r = style.rng(42)
        cats = [f"Gene {i+1}" for i in range(12)]
        df = pd.DataFrame({"cat": cats, "value": r.uniform(-2, 5, 12)})
    d = df.sort_values(value_col) if sort else df
    colors = palette or style.get_palette(len(d))
    fig, ax = plt.subplots(figsize=figsize)
    pos = np.arange(len(d))
    ax.hlines(pos, 0, d[value_col], color="#999", lw=1.2, zorder=1)
    ax.scatter(d[value_col], pos, color=colors, s=60, edgecolors="black",
               lw=0.6, zorder=2)
    ax.axvline(0, color="black", lw=0.8)
    ax.set_yticks(pos); ax.set_yticklabels(d[cat_col])
    ax.set_xlabel(ylabel)
    style.despine(ax, top=True, right=True, left=True)
    ax.tick_params(axis="y", length=0)
    fig.subplots_adjust(left=0.2, right=0.96, top=0.95, bottom=0.11)
    if save_path:
        return fig, ax, style.save_and_qa(fig, save_path)
    return fig, ax


def dumbbell_plot(df=None, *, cat_col="cat", start_col="start", end_col="end",
                  start_label="Before", end_label="After", palette=None,
                  xlabel="Value", save_path=None, figsize=(6.4, 5.0)):
    """Dumbbell plot (哑铃趋势图): two points per category joined by a bar.

    when_to_use: show change between two states across categories (before/after,
    two timepoints). Emphasizes the gap/direction per category.
    """
    style.apply_style()
    if df is None:
        r = style.rng(42)
        cats = [f"Marker {i+1}" for i in range(10)]
        start = r.uniform(2, 6, 10); end = start + r.uniform(-1, 3, 10)
        df = pd.DataFrame({"cat": cats, "start": start, "end": end})
    d = df.sort_values(end_col)
    colors = palette or style.get_palette(2)
    fig, ax = plt.subplots(figsize=figsize)
    pos = np.arange(len(d))
    for i, (_, row) in enumerate(d.iterrows()):
        ax.plot([row[start_col], row[end_col]], [pos[i], pos[i]], color="#CCC",
                lw=2.2, zorder=1)
    ax.scatter(d[start_col], pos, color=colors[0], s=55, edgecolors="black",
               lw=0.5, zorder=2, label=start_label)
    ax.scatter(d[end_col], pos, color=colors[1], s=55, edgecolors="black",
               lw=0.5, zorder=2, label=end_label)
    ax.set_yticks(pos); ax.set_yticklabels(d[cat_col])
    ax.set_xlabel(xlabel)
    style.despine(ax, top=True, right=True, left=True)
    ax.tick_params(axis="y", length=0)
    ax.legend(loc="center left", bbox_to_anchor=(1.01, 0.5), frameon=False)
    fig.subplots_adjust(left=0.2, right=0.82, top=0.95, bottom=0.11)
    if save_path:
        return fig, ax, style.save_and_qa(fig, save_path)
    return fig, ax


def error_bar_plot(df=None, *, cat_col="cat", value_col="value", err_col="err",
                   palette=None, ylabel="Value", save_path=None, figsize=(5.6, 4.8)):
    """Bar + error-bar chart (误差线图 / 叠加误差柱状图).

    when_to_use: mean +/- SD/SEM per category when raw points are unnecessary.
    Prefer beeswarm_bar when n is small and reviewers want individual points.
    """
    style.apply_style()
    if df is None:
        r = style.rng(42)
        cats = ["Ctrl", "T1", "T2", "T3"]
        df = pd.DataFrame({"cat": cats, "value": r.uniform(2, 8, 4),
                           "err": r.uniform(0.3, 1.0, 4)})
    colors = palette or style.get_palette(len(df))
    fig, ax = plt.subplots(figsize=figsize)
    pos = np.arange(len(df))
    ax.bar(pos, df[value_col], color=colors, edgecolor="black", lw=0.9, zorder=1)
    ax.errorbar(pos, df[value_col], yerr=df[err_col], fmt="none", ecolor="black",
                elinewidth=1.2, capsize=5, zorder=2)
    ax.set_xticks(pos); ax.set_xticklabels(df[cat_col])
    ax.set_ylabel(ylabel); ax.set_ylim(0, None)
    style.despine(ax, top=True, right=True)
    fig.subplots_adjust(left=0.14, right=0.96, top=0.95, bottom=0.11)
    if save_path:
        return fig, ax, style.save_and_qa(fig, save_path)
    return fig, ax


def radial_bar(df=None, *, cat_col="cat", value_col="value", palette=None,
               save_path=None, figsize=(6.0, 6.0)):
    """Radial (polar) bar chart (放射柱状图 / 极坐标柱状图).

    when_to_use: cyclic categories (months, hours) or a visually compact ranking
    of many categories. Bar length encodes value along the radius.
    """
    style.apply_style()
    if df is None:
        r = style.rng(42)
        cats = [f"C{i+1}" for i in range(12)]
        df = pd.DataFrame({"cat": cats, "value": r.uniform(1, 10, 12)})
    colors = palette or style.get_palette(len(df))
    fig = plt.figure(figsize=figsize)
    ax = fig.add_subplot(111, polar=True)
    n = len(df)
    theta = np.linspace(0, 2 * np.pi, n, endpoint=False)
    width = 2 * np.pi / n * 0.9
    ax.bar(theta, df[value_col], width=width, color=colors, edgecolor="white", lw=0.8)
    ax.set_xticks(theta); ax.set_xticklabels(df[cat_col], fontsize=9)
    ax.set_yticklabels([])
    ax.spines["polar"].set_visible(False)
    fig.subplots_adjust(left=0.05, right=0.95, top=0.92, bottom=0.08)
    if save_path:
        return fig, ax, style.save_and_qa(fig, save_path, run_qa=False)
    return fig, ax


def paired_lollipop(df=None, *, cat_col="cat", start_col="start", end_col="end",
                    start_label="Before", end_label="After", palette=None,
                    ylabel="Value", save_path=None, figsize=(6.2, 5.0)):
    """Paired lollipop (配对棒棒糖图): two stems+markers per category (paired states).

    when_to_use: paired before/after values across categories where you want the
    lollipop aesthetic (stem to a baseline) rather than a connecting bar
    (dumbbell). Emphasizes each state's magnitude from zero.
    """
    style.apply_style()
    if df is None:
        r = style.rng(42)
        cats = [f"Gene {i+1}" for i in range(10)]
        start = r.uniform(1, 5, 10); end = start + r.uniform(-1, 3, 10)
        df = pd.DataFrame({"cat": cats, "start": start, "end": end})
    d = df.sort_values(end_col)
    colors = palette or style.get_palette(2)
    pos = np.arange(len(d))
    off = 0.18
    fig, ax = plt.subplots(figsize=figsize)
    ax.hlines(pos + off, 0, d[start_col], color=colors[0], lw=1.6, alpha=0.55,
              zorder=1)
    ax.hlines(pos - off, 0, d[end_col], color=colors[1], lw=1.6, alpha=0.55,
              zorder=1)
    ax.scatter(d[start_col], pos + off, color=colors[0], s=52, edgecolors="black",
               lw=0.5, zorder=2, label=start_label)
    ax.scatter(d[end_col], pos - off, color=colors[1], s=52, edgecolors="black",
               lw=0.5, zorder=2, label=end_label)
    ax.set_yticks(pos); ax.set_yticklabels(d[cat_col])
    ax.set_xlabel(ylabel)
    # baseline at 0; start x-axis at 0 when all values are non-negative
    vmin = min(d[start_col].min(), d[end_col].min())
    if vmin >= 0:
        ax.set_xlim(0, None)
    style.despine(ax, top=True, right=True, left=True)
    ax.tick_params(axis="y", length=0)
    ax.legend(loc="center left", bbox_to_anchor=(1.01, 0.5), frameon=False)
    fig.subplots_adjust(left=0.20, right=0.80, top=0.95, bottom=0.11)
    if save_path:
        return fig, ax, style.save_and_qa(fig, save_path)
    return fig, ax


def inset_bar(df=None, *, cat_col="cat", value_col="value", inset_cats=None,
              palette=None, ylabel="Value", save_path=None, figsize=(6.6, 4.8)):
    """Inset bar chart (内嵌柱状图): a main bar chart with a zoomed inset panel.

    when_to_use: values span a wide range and a few small bars are unreadable on
    the main axis — the inset zooms into a chosen subset while the main plot
    keeps the full scale. `inset_cats` = list of categories to magnify.
    """
    style.apply_style()
    if df is None:
        r = style.rng(42)
        cats = [f"C{i+1}" for i in range(8)]
        vals = np.r_[r.uniform(40, 100, 3), r.uniform(1, 6, 5)]
        df = pd.DataFrame({"cat": cats, "value": vals})
    colors = palette or style.get_palette(len(df))
    pos = np.arange(len(df))
    fig, ax = plt.subplots(figsize=figsize)
    ax.bar(pos, df[value_col], color=colors, edgecolor="black", lw=0.8)
    ax.set_xticks(pos); ax.set_xticklabels(df[cat_col])
    ax.set_ylabel(ylabel); ax.set_ylim(0, None)
    style.despine(ax)
    # inset: magnify all "small" bars (below half the max), or user-specified
    vals = df[value_col].to_numpy(float)
    if inset_cats is None:
        mask = vals < 0.5 * vals.max()
    else:
        mask = df[cat_col].isin(inset_cats).to_numpy()
    if mask.any():
        axin = ax.inset_axes([0.52, 0.45, 0.44, 0.48])
        axin.bar(pos[mask], df[value_col].to_numpy(float)[mask],
                 color=[colors[i] for i in np.where(mask)[0]],
                 edgecolor="black", lw=0.7)
        axin.set_xticks(pos[mask])
        axin.set_xticklabels([df[cat_col].iloc[i] for i in np.where(mask)[0]],
                             fontsize=8)
        axin.tick_params(labelsize=8)
        axin.set_title("zoom", fontsize=8)
        style.despine(axin)
    fig.subplots_adjust(left=0.12, right=0.96, top=0.95, bottom=0.11)
    if save_path:
        # inset axis is numeric but small; skip strict top-tick QA
        return fig, ax, style.save_and_qa(fig, save_path, run_qa=False)
    return fig, ax


if __name__ == "__main__":
    for name, fn in [("bar1d_demo", bar_1d), ("bidir_bar_demo", bidirectional_bar),
                     ("dualval_bar_demo", dual_value_bar), ("stacked_bar_demo", stacked_bar),
                     ("stacked_bar_norm_demo", lambda **k: stacked_bar(normalize=True, **k)),
                     ("clustered_stacked_demo", clustered_stacked_bar),
                     ("lollipop_demo", lollipop_plot), ("paired_lollipop_demo", paired_lollipop),
                     ("dumbbell_demo", dumbbell_plot), ("inset_bar_demo", inset_bar),
                     ("errorbar_demo", error_bar_plot), ("radial_bar_demo", radial_bar)]:
        res = fn(save_path=f"/workspace/preset_dev/previews/{name}")
        print(name, "QA:", res[2]["_qa_ok"], res[2]["_qa_issues"][:2])
    print("done")
