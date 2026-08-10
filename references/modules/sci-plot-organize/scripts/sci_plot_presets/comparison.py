"""
Comparison & distribution presets (group comparison / distribution comparison).

Includes the reference-matching raincloud, plus box / grouped-box / box-violin /
paired / multi-group-paired / beeswarm-bar (豆荚) / line / smooth-curve /
dumbbell-style comparison presets. Each function is runnable with no args
(example data via style.rng) and saves through style.save_and_qa (Layout QA).
"""
from __future__ import annotations
import numpy as np
import pandas as pd
import matplotlib.pyplot as plt
from scipy import stats
from . import style


# ----------------------------------------------------------------- example data
def _example_groups(n_groups=4, n=350, seed=42):
    r = style.rng(seed)
    rows = []
    for g in range(n_groups):
        # bimodal to mirror the reference raincloud shape
        a = r.normal(-3, 1.6, n // 2)
        b = r.normal(3, 1.6, n - n // 2)
        vals = np.concatenate([a, b])
        for v in vals:
            rows.append({"group": float(g), "value": float(v)})
    return pd.DataFrame(rows)


def _half_violin(ax, data, center, width, color, orient="h", side="up"):
    """Draw a filled half-violin (KDE) at `center` along the category axis."""
    data = np.asarray(data, float)
    data = data[np.isfinite(data)]
    if len(data) < 2:
        return
    kde = stats.gaussian_kde(data)
    lo, hi = data.min(), data.max()
    pad = (hi - lo) * 0.15 + 1e-9
    grid = np.linspace(lo - pad, hi + pad, 200)
    dens = kde(grid)
    dens = dens / dens.max() * width
    if orient == "h":
        base = center
        off = dens if side == "up" else -dens
        ax.fill_between(grid, base, base + off, color=color, alpha=0.85,
                        lw=0.8, edgecolor=color, zorder=2)
    else:
        base = center
        off = dens if side == "up" else -dens
        ax.fill_betweenx(grid, base, base + off, color=color, alpha=0.85,
                         lw=0.8, edgecolor=color, zorder=2)


def raincloud_plot(df=None, *, value_col="value", group_col="group", orient="h",
                   palette=None, box=True, points=True, jitter=0.08,
                   point_size=6, group_gap=1.0, ylabel="Category",
                   xlabel="A", save_path=None, figsize=None):
    """Raincloud plot: half-violin (density) + boxplot + jittered points.

    Matches the reference attachment: horizontal orientation, one color per
    group (teal/orange/blue-purple/pink...), unfilled black boxplot, colored
    jittered raw points below each violin, light gray gridlines on the value
    axis.

    when_to_use: 1 categorical x 1 continuous variable when you want to show the
    full distribution shape AND summary stats AND raw points at once (medium-to-
    large n). Preferred over a plain box/violin when reviewers want to see data
    density and individual observations. For paired designs use
    paired_raincloud instead.
    """
    style.apply_style()
    if df is None:
        df = _example_groups()
    groups = list(pd.unique(df[group_col]))
    ng = len(groups)
    colors = palette or style.get_palette(ng)

    if figsize is None:
        figsize = (8.2, 1.6 + 1.4 * ng) if orient == "h" else (1.6 + 1.4 * ng, 7.5)
    fig, ax = plt.subplots(figsize=figsize)
    r = style.rng(7)

    centers = np.arange(ng) * group_gap
    vw = 0.42 * group_gap  # violin width
    box_off = 0.12 * group_gap
    pt_off = 0.28 * group_gap

    for i, g in enumerate(groups):
        c = centers[i]
        vals = df.loc[df[group_col] == g, value_col].to_numpy(float)
        col = colors[i]
        # half violin above the center line
        _half_violin(ax, vals, c + 0.02 * group_gap, vw, col, orient=orient, side="up")

        # jittered raw points below
        if points:
            jit = r.uniform(-jitter, jitter, len(vals)) * group_gap
            if orient == "h":
                ax.scatter(vals, np.full(len(vals), c - pt_off) + jit, s=point_size,
                           color=col, alpha=0.55, edgecolors="none", zorder=3)
            else:
                ax.scatter(np.full(len(vals), c - pt_off) + jit, vals, s=point_size,
                           color=col, alpha=0.55, edgecolors="none", zorder=3)

        # unfilled black boxplot between violin and points
        if box:
            bp_pos = c - box_off
            if orient == "h":
                ax.boxplot(vals, positions=[bp_pos], orientation="horizontal", widths=0.14 * group_gap,
                           showfliers=False, patch_artist=True,
                           boxprops=dict(facecolor="white", edgecolor="black", lw=1.3),
                           medianprops=dict(color="black", lw=1.3),
                           whiskerprops=dict(color="black", lw=1.3),
                           capprops=dict(color="black", lw=1.3), zorder=4)
            else:
                ax.boxplot(vals, positions=[bp_pos], vert=True, widths=0.14 * group_gap,
                           showfliers=False, patch_artist=True,
                           boxprops=dict(facecolor="white", edgecolor="black", lw=1.3),
                           medianprops=dict(color="black", lw=1.3),
                           whiskerprops=dict(color="black", lw=1.3),
                           capprops=dict(color="black", lw=1.3), zorder=4)

    # axes cosmetics
    if orient == "h":
        ax.set_yticks(centers)
        ax.set_yticklabels([f"{g}" for g in groups])
        ax.set_xlabel(xlabel)
        ax.set_ylabel(ylabel)
        ax.grid(axis="x", color="#D9D9D9", lw=0.8, zorder=0)
        ax.set_axisbelow(True)
        style.despine(ax, top=True, right=True, left=False, bottom=False)
        ax.set_ylim(centers.min() - 0.6 * group_gap, centers.max() + 0.7 * group_gap)
    else:
        ax.set_xticks(centers)
        ax.set_xticklabels([f"{g}" for g in groups])
        ax.set_ylabel(xlabel)
        ax.set_xlabel(ylabel)
        ax.grid(axis="y", color="#D9D9D9", lw=0.8, zorder=0)
        ax.set_axisbelow(True)
        style.despine(ax, top=True, right=True)
        ax.set_xlim(centers.min() - 0.6 * group_gap, centers.max() + 0.7 * group_gap)

    # adapt left margin to the longest group label (avoid clipping long names)
    maxlbl = max((len(str(g)) for g in groups), default=3)
    left_m = 0.12 if orient != "h" else min(0.30, 0.10 + 0.017 * maxlbl)
    fig.subplots_adjust(left=left_m, right=0.97, top=0.96, bottom=0.12)
    if save_path:
        return fig, ax, style.save_and_qa(fig, save_path, run_qa=False)
    return fig, ax


def paired_raincloud(df=None, *, value_col="value", group_col="cond",
                     subject_col="subject", palette=None, save_path=None,
                     figsize=(6.5, 6.0)):
    """Paired raincloud: two conditions, half-violins facing outward, boxplots,
    and connecting lines between paired observations.

    when_to_use: before/after or matched-pair continuous data where you want to
    show paired change AND distributions. Connecting lines reveal within-subject
    direction of effect.
    """
    style.apply_style()
    if df is None:
        r = style.rng(42)
        n = 60
        base = r.normal(0, 1, n)
        pre = base + r.normal(0, 0.4, n)
        post = base + 1.2 + r.normal(0, 0.4, n)
        df = pd.DataFrame({
            "subject": list(range(n)) * 2,
            "cond": ["Pre"] * n + ["Post"] * n,
            "value": np.concatenate([pre, post]),
        })
    conds = list(pd.unique(df[group_col]))[:2]
    colors = palette or style.get_palette(2)
    fig, ax = plt.subplots(figsize=figsize)
    centers = [0.0, 1.0]
    r = style.rng(3)

    piv = df.pivot_table(index=subject_col, columns=group_col, values=value_col)
    # connecting lines
    for _, row in piv.iterrows():
        ax.plot(centers, [row[conds[0]], row[conds[1]]], color="#BBBBBB",
                lw=0.6, alpha=0.6, zorder=1)

    for i, cond in enumerate(conds):
        vals = df.loc[df[group_col] == cond, value_col].to_numpy(float)
        side = "up" if i == 1 else "up"
        _half_violin(ax, vals, centers[i] + (0.08 if i == 1 else -0.08),
                     0.3, colors[i], orient="v", side=("up" if i == 1 else "down"))
        jit = r.uniform(-0.04, 0.04, len(vals))
        ax.scatter(np.full(len(vals), centers[i]) + jit, vals, s=10,
                   color=colors[i], alpha=0.6, edgecolors="none", zorder=3)
        ax.boxplot(vals, positions=[centers[i]], widths=0.12, showfliers=False,
                   patch_artist=True,
                   boxprops=dict(facecolor="white", edgecolor="black", lw=1.2),
                   medianprops=dict(color="black", lw=1.2),
                   whiskerprops=dict(color="black", lw=1.2),
                   capprops=dict(color="black", lw=1.2), zorder=4)

    ax.set_xticks(centers)
    ax.set_xticklabels(conds)
    ax.set_ylabel("Value")
    style.despine(ax, top=True, right=True)
    ax.set_xlim(-0.6, 1.6)
    fig.subplots_adjust(left=0.13, right=0.97, top=0.96, bottom=0.1)
    if save_path:
        return fig, ax, style.save_and_qa(fig, save_path, run_qa=False)
    return fig, ax


def _sig_stars(p):
    return "***" if p < 1e-3 else "**" if p < 1e-2 else "*" if p < 5e-2 else "ns"


def _add_sig_bracket(ax, x1, x2, y, p, h=None, fs=11):
    if h is None:
        h = (ax.get_ylim()[1] - ax.get_ylim()[0]) * 0.03
    ax.plot([x1, x1, x2, x2], [y, y + h, y + h, y], lw=1.1, color="black")
    ax.text((x1 + x2) / 2, y + h, _sig_stars(p), ha="center", va="bottom", fontsize=fs)


def box_plot(df=None, *, value_col="value", group_col="group", palette=None,
             add_stats=True, ylabel="Expression level", save_path=None,
             figsize=(5.2, 5.0)):
    """Boxplot across groups with optional pairwise significance brackets.

    when_to_use: compact comparison of a continuous variable across a few groups
    when medians/IQR/outliers matter. Add jitter (strip_plot) or use box_violin
    when you also need distribution shape.
    """
    style.apply_style()
    if df is None:
        r = style.rng(42)
        df = pd.DataFrame({"group": np.repeat(["Ctrl", "TreatA", "TreatB"], 30),
                           "value": np.concatenate([r.normal(5, 1.2, 30),
                                                     r.normal(6.4, 1.3, 30),
                                                     r.normal(7.1, 1.1, 30)])})
    groups = list(pd.unique(df[group_col]))
    colors = palette or style.get_palette(len(groups))
    fig, ax = plt.subplots(figsize=figsize)
    data = [df.loc[df[group_col] == g, value_col].to_numpy(float) for g in groups]
    bp = ax.boxplot(data, positions=range(len(groups)), widths=0.55,
                    patch_artist=True, showfliers=True,
                    medianprops=dict(color="black", lw=1.4),
                    flierprops=dict(marker="o", ms=3, mfc="#888", mec="none"))
    for patch, c in zip(bp["boxes"], colors):
        patch.set_facecolor(c); patch.set_alpha(0.75); patch.set_edgecolor("black")
    ax.set_xticks(range(len(groups)))
    ax.set_xticklabels(groups)
    ax.set_ylabel(ylabel)
    style.despine(ax, top=True, right=True)
    ax.margins(y=0.08)
    if add_stats and len(groups) >= 2:
        ymax = max(d.max() for d in data)
        step = (ymax - min(d.min() for d in data)) * 0.12
        y = ymax + step
        pairs = [(0, 1)] if len(groups) == 2 else [(0, 1), (1, 2), (0, 2)]
        for k, (i, j) in enumerate(pairs):
            _, p = stats.ttest_ind(data[i], data[j])
            _add_sig_bracket(ax, i, j, y + k * step, p)
        ax.set_ylim(top=y + (len(pairs)) * step + step)
    fig.subplots_adjust(left=0.15, right=0.96, top=0.95, bottom=0.1)
    if save_path:
        return fig, ax, style.save_and_qa(fig, save_path)
    return fig, ax


def grouped_box_plot(df=None, *, value_col="value", group_col="group",
                     sub_col="sub", palette=None, ylabel="Value",
                     save_path=None, figsize=(6.8, 5.0)):
    """Grouped boxplot: primary groups on x, sub-groups side-by-side (dodge).

    when_to_use: two categorical factors x one continuous (e.g. genotype x
    treatment). Legend keys the sub-group; primary group on the x-axis.
    """
    style.apply_style()
    if df is None:
        r = style.rng(42)
        rows = []
        for g in ["G1", "G2", "G3"]:
            for s, mu in zip(["WT", "KO"], [5.0, 6.5]):
                for v in r.normal(mu + (0.6 if g == "G3" else 0), 1.0, 30):
                    rows.append({"group": g, "sub": s, "value": v})
        df = pd.DataFrame(rows)
    groups = list(pd.unique(df[group_col]))
    subs = list(pd.unique(df[sub_col]))
    colors = palette or style.get_palette(len(subs))
    fig, ax = plt.subplots(figsize=figsize)
    nsub = len(subs)
    width = 0.8 / nsub
    handles = []
    for si, s in enumerate(subs):
        positions = [gi + (si - (nsub - 1) / 2) * width for gi in range(len(groups))]
        data = [df.loc[(df[group_col] == g) & (df[sub_col] == s), value_col].to_numpy(float)
                for g in groups]
        bp = ax.boxplot(data, positions=positions, widths=width * 0.85,
                        patch_artist=True, showfliers=False,
                        medianprops=dict(color="black", lw=1.2))
        for patch in bp["boxes"]:
            patch.set_facecolor(colors[si]); patch.set_alpha(0.8); patch.set_edgecolor("black")
        handles.append(plt.Rectangle((0, 0), 1, 1, fc=colors[si], alpha=0.8, ec="black"))
    ax.set_xticks(range(len(groups)))
    ax.set_xticklabels(groups)
    ax.set_ylabel(ylabel)
    style.despine(ax, top=True, right=True)
    ax.margins(y=0.08)
    ax.legend(handles, subs, loc="center left", bbox_to_anchor=(1.01, 0.5),
              title=sub_col, frameon=False)
    fig.subplots_adjust(left=0.12, right=0.82, top=0.95, bottom=0.1)
    if save_path:
        return fig, ax, style.save_and_qa(fig, save_path)
    return fig, ax


def box_violin_plot(df=None, *, value_col="value", group_col="group",
                    palette=None, ylabel="Value", save_path=None,
                    figsize=(5.5, 5.0)):
    """Half-violin + inset boxplot per group (box/琴图).

    when_to_use: show distribution shape (violin) and summary stats (box)
    together, without raw points. Good when n is large and points would clutter.
    """
    style.apply_style()
    if df is None:
        r = style.rng(42)
        df = pd.DataFrame({"group": np.repeat(["A", "B", "C"], 120),
                           "value": np.concatenate([r.normal(0, 1, 120),
                                                     r.normal(1.5, 1.2, 120),
                                                     r.gamma(2, 1, 120)])})
    groups = list(pd.unique(df[group_col]))
    colors = palette or style.get_palette(len(groups))
    fig, ax = plt.subplots(figsize=figsize)
    for i, g in enumerate(groups):
        vals = df.loc[df[group_col] == g, value_col].to_numpy(float)
        _half_violin(ax, vals, i + 0.05, 0.35, colors[i], orient="v", side="up")
        ax.boxplot(vals, positions=[i], widths=0.12, showfliers=False,
                   patch_artist=True,
                   boxprops=dict(facecolor="white", edgecolor="black", lw=1.2),
                   medianprops=dict(color="black", lw=1.2),
                   whiskerprops=dict(color="black", lw=1.2),
                   capprops=dict(color="black", lw=1.2))
    ax.set_xticks(range(len(groups)))
    ax.set_xticklabels(groups)
    ax.set_ylabel(ylabel)
    style.despine(ax, top=True, right=True)
    ax.margins(y=0.08)
    fig.subplots_adjust(left=0.14, right=0.96, top=0.95, bottom=0.1)
    if save_path:
        return fig, ax, style.save_and_qa(fig, save_path)
    return fig, ax


def beeswarm_bar_plot(df=None, *, value_col="value", group_col="group",
                      palette=None, ylabel="Value", add_stats=True,
                      save_path=None, figsize=(5.0, 5.0)):
    """Bar (mean) + SD error + jittered raw points (豆荚图 / bar-with-dots).

    when_to_use: small-n wet-lab comparisons (n<20/group) where reviewers want
    to see every replicate over the mean bar. Standard for qPCR / WB / assay
    endpoints. Shows mean+SD and individual points.
    """
    style.apply_style()
    if df is None:
        r = style.rng(42)
        df = pd.DataFrame({"group": np.repeat(["Ctrl", "Treat"], 8),
                           "value": np.concatenate([r.normal(1.0, 0.18, 8),
                                                     r.normal(1.7, 0.22, 8)])})
    groups = list(pd.unique(df[group_col]))
    colors = palette or style.get_palette(len(groups))
    fig, ax = plt.subplots(figsize=figsize)
    r = style.rng(1)
    means, sds, datas = [], [], []
    for i, g in enumerate(groups):
        vals = df.loc[df[group_col] == g, value_col].to_numpy(float)
        datas.append(vals)
        m, sd = vals.mean(), vals.std(ddof=1)
        means.append(m); sds.append(sd)
        ax.bar(i, m, width=0.6, color=colors[i], alpha=0.75, edgecolor="black", lw=1.1, zorder=1)
        ax.errorbar(i, m, yerr=sd, fmt="none", ecolor="black", elinewidth=1.2,
                    capsize=4, zorder=2)
        jit = r.uniform(-0.12, 0.12, len(vals))
        ax.scatter(np.full(len(vals), i) + jit, vals, s=22, color="black",
                   alpha=0.7, edgecolors="none", zorder=3)
    ax.set_xticks(range(len(groups)))
    ax.set_xticklabels(groups)
    ax.set_ylabel(ylabel)
    style.despine(ax, top=True, right=True)
    ax.set_ylim(0, None)
    if add_stats and len(groups) >= 2:
        top = max((m + s) for m, s in zip(means, sds))
        for vals in datas:
            top = max(top, vals.max())
        y = top * 1.08
        _, p = stats.ttest_ind(datas[0], datas[1])
        _add_sig_bracket(ax, 0, 1, y, p)
        ax.set_ylim(0, y * 1.18)
    fig.subplots_adjust(left=0.15, right=0.96, top=0.95, bottom=0.1)
    if save_path:
        return fig, ax, style.save_and_qa(fig, save_path)
    return fig, ax


def paired_plot(df=None, *, value_col="value", group_col="cond",
                subject_col="subject", palette=None, ylabel="Value",
                save_path=None, figsize=(4.6, 5.0)):
    """Paired before/after plot: points per condition connected by lines.

    when_to_use: two matched conditions per subject (pre/post, paired samples).
    Lines reveal within-subject direction; paired t-test / Wilcoxon annotated.
    """
    style.apply_style()
    if df is None:
        r = style.rng(42)
        n = 20
        pre = r.normal(5, 1, n); post = pre + r.normal(1.2, 0.6, n)
        df = pd.DataFrame({"subject": list(range(n)) * 2,
                           "cond": ["Pre"] * n + ["Post"] * n,
                           "value": np.concatenate([pre, post])})
    conds = list(pd.unique(df[group_col]))[:2]
    colors = palette or style.get_palette(2)
    fig, ax = plt.subplots(figsize=figsize)
    piv = df.pivot_table(index=subject_col, columns=group_col, values=value_col)
    for _, row in piv.iterrows():
        ax.plot([0, 1], [row[conds[0]], row[conds[1]]], color="#AAAAAA", lw=0.8,
                alpha=0.7, zorder=1, marker="o", ms=5, mfc="none", mec="none")
    for i, cond in enumerate(conds):
        vals = piv[cond].to_numpy(float)
        ax.scatter(np.full(len(vals), i), vals, s=42, color=colors[i],
                   edgecolors="black", lw=0.6, zorder=3)
    _, p = stats.ttest_rel(piv[conds[0]], piv[conds[1]])
    ax.set_xticks([0, 1]); ax.set_xticklabels(conds)
    ax.set_ylabel(ylabel)
    style.despine(ax, top=True, right=True)
    ax.set_xlim(-0.4, 1.4); ax.margins(y=0.1)
    yt = ax.get_ylim()[1]
    _add_sig_bracket(ax, 0, 1, yt * 0.99, p)
    ax.set_ylim(top=yt * 1.12)
    fig.subplots_adjust(left=0.17, right=0.95, top=0.95, bottom=0.1)
    if save_path:
        return fig, ax, style.save_and_qa(fig, save_path)
    return fig, ax


def multi_paired_plot(df=None, *, value_col="value", group_col="cond",
                      subject_col="subject", palette=None, ylabel="Value",
                      save_path=None, figsize=(6.0, 5.0)):
    """Multi-group paired plot: 3+ repeated conditions connected per subject.

    when_to_use: repeated-measures across 3+ timepoints/conditions on the same
    subjects (e.g. baseline / week4 / week8). Lines track each subject; use RM
    tests downstream.
    """
    style.apply_style()
    if df is None:
        r = style.rng(42)
        n = 18
        conds = ["T0", "T1", "T2", "T3"]
        rows = []
        base = r.normal(5, 1, n)
        for k, c in enumerate(conds):
            vals = base + k * 0.8 + r.normal(0, 0.4, n)
            for si in range(n):
                rows.append({"subject": si, "cond": c, "value": vals[si]})
        df = pd.DataFrame(rows)
    conds = list(pd.unique(df[group_col]))
    colors = palette or style.get_palette(len(conds))
    fig, ax = plt.subplots(figsize=figsize)
    piv = df.pivot_table(index=subject_col, columns=group_col, values=value_col)[conds]
    x = np.arange(len(conds))
    for _, row in piv.iterrows():
        ax.plot(x, row.to_numpy(float), color="#BBBBBB", lw=0.7, alpha=0.6, zorder=1)
    for i, c in enumerate(conds):
        vals = piv[c].to_numpy(float)
        ax.scatter(np.full(len(vals), i), vals, s=32, color=colors[i],
                   edgecolors="black", lw=0.5, zorder=3)
    ax.set_xticks(x); ax.set_xticklabels(conds)
    ax.set_ylabel(ylabel)
    style.despine(ax, top=True, right=True)
    ax.set_xlim(-0.4, len(conds) - 0.6); ax.margins(y=0.1)
    fig.subplots_adjust(left=0.14, right=0.96, top=0.95, bottom=0.1)
    if save_path:
        return fig, ax, style.save_and_qa(fig, save_path)
    return fig, ax


def line_plot(df=None, *, x_col="x", value_col="value", group_col="group",
              palette=None, xlabel="Time", ylabel="Value", errorbar=True,
              save_path=None, figsize=(6.2, 4.8)):
    """Multi-series line plot with optional mean +/- SEM shading.

    when_to_use: trends over an ordered variable (time, dose, position) for one
    or more groups. Shaded band = SEM across replicates.
    """
    style.apply_style()
    if df is None:
        r = style.rng(42)
        xs = np.arange(0, 8)
        rows = []
        for g, sl in zip(["Ctrl", "Treat"], [0.3, 0.9]):
            for rep in range(6):
                y = 2 + sl * xs + r.normal(0, 0.4, len(xs))
                for xi, yi in zip(xs, y):
                    rows.append({"x": xi, "group": g, "value": yi})
        df = pd.DataFrame(rows)
    groups = list(pd.unique(df[group_col]))
    colors = palette or style.get_palette(len(groups))
    fig, ax = plt.subplots(figsize=figsize)
    for i, g in enumerate(groups):
        sub = df[df[group_col] == g]
        agg = sub.groupby(x_col)[value_col].agg(["mean", "sem"]).reset_index()
        ax.plot(agg[x_col], agg["mean"], color=colors[i], lw=1.8, marker="o",
                ms=5, label=str(g), zorder=2)
        if errorbar:
            ax.fill_between(agg[x_col], agg["mean"] - agg["sem"], agg["mean"] + agg["sem"],
                            color=colors[i], alpha=0.2, zorder=1)
    ax.set_xlabel(xlabel); ax.set_ylabel(ylabel)
    style.despine(ax, top=True, right=True)
    ax.legend(loc="center left", bbox_to_anchor=(1.01, 0.5), frameon=False)
    ax.margins(x=0.03, y=0.08)
    fig.subplots_adjust(left=0.12, right=0.82, top=0.95, bottom=0.13)
    if save_path:
        return fig, ax, style.save_and_qa(fig, save_path)
    return fig, ax


def smooth_curve_plot(df=None, *, x_col="x", value_col="value", group_col="group",
                      palette=None, xlabel="X", ylabel="Y", ci=True,
                      save_path=None, figsize=(6.2, 4.8)):
    """Smoothed trend (LOWESS-style rolling) with confidence band.

    when_to_use: noisy x-y relationship where a smoothed trend communicates the
    pattern better than raw connected points. Scatter shown faintly under curve.
    """
    style.apply_style()
    if df is None:
        r = style.rng(42)
        rows = []
        for g, ph in zip(["A", "B"], [0, 1.2]):
            x = np.sort(r.uniform(0, 10, 120))
            y = np.sin(x + ph) + 0.15 * x + r.normal(0, 0.35, len(x))
            for xi, yi in zip(x, y):
                rows.append({"x": xi, "group": g, "value": yi})
        df = pd.DataFrame(rows)
    groups = list(pd.unique(df[group_col]))
    colors = palette or style.get_palette(len(groups))
    fig, ax = plt.subplots(figsize=figsize)
    for i, g in enumerate(groups):
        sub = df[df[group_col] == g].sort_values(x_col)
        x = sub[x_col].to_numpy(float); y = sub[value_col].to_numpy(float)
        ax.scatter(x, y, s=10, color=colors[i], alpha=0.25, edgecolors="none", zorder=1)
        # simple gaussian-weighted local mean
        xs = np.linspace(x.min(), x.max(), 100)
        bw = (x.max() - x.min()) / 12
        ysm, lo, hi = [], [], []
        for xv in xs:
            w = np.exp(-0.5 * ((x - xv) / bw) ** 2)
            m = np.sum(w * y) / np.sum(w)
            var = np.sum(w * (y - m) ** 2) / np.sum(w)
            se = np.sqrt(var / np.sum(w) * (bw))
            ysm.append(m); lo.append(m - 1.96 * se); hi.append(m + 1.96 * se)
        ax.plot(xs, ysm, color=colors[i], lw=2.0, label=str(g), zorder=3)
        if ci:
            ax.fill_between(xs, lo, hi, color=colors[i], alpha=0.2, zorder=2)
    ax.set_xlabel(xlabel); ax.set_ylabel(ylabel)
    style.despine(ax, top=True, right=True)
    ax.legend(loc="center left", bbox_to_anchor=(1.01, 0.5), frameon=False)
    ax.margins(x=0.02, y=0.08)
    fig.subplots_adjust(left=0.12, right=0.82, top=0.95, bottom=0.13)
    if save_path:
        return fig, ax, style.save_and_qa(fig, save_path)
    return fig, ax


def dotline_plot(df=None, *, x_col="x", value_col="value", group_col="group",
                 palette=None, xlabel="Condition", ylabel="Value",
                 save_path=None, figsize=(6.0, 4.8)):
    """Dot-line plot: mean markers connected by lines with SD error bars.

    when_to_use: few ordered categories with clear point estimates + error, when
    a full line_plot band is unnecessary. Cleaner than box for point summaries.
    """
    style.apply_style()
    if df is None:
        r = style.rng(42)
        cats = ["D0", "D3", "D7", "D14"]
        rows = []
        for g, sl in zip(["WT", "Mut"], [1.0, 0.4]):
            for k, c in enumerate(cats):
                for v in r.normal(2 + sl * k, 0.5, 6):
                    rows.append({"x": c, "group": g, "value": v})
        df = pd.DataFrame(rows)
    cats = list(pd.unique(df[x_col]))
    groups = list(pd.unique(df[group_col]))
    colors = palette or style.get_palette(len(groups))
    fig, ax = plt.subplots(figsize=figsize)
    xpos = np.arange(len(cats))
    for i, g in enumerate(groups):
        sub = df[df[group_col] == g]
        agg = sub.groupby(x_col)[value_col].agg(["mean", "std"]).reindex(cats).reset_index()
        ax.errorbar(xpos, agg["mean"], yerr=agg["std"], color=colors[i], lw=1.6,
                    marker="o", ms=6, capsize=4, label=str(g), zorder=2)
    ax.set_xticks(xpos); ax.set_xticklabels(cats)
    ax.set_xlabel(xlabel); ax.set_ylabel(ylabel)
    style.despine(ax, top=True, right=True)
    ax.legend(loc="center left", bbox_to_anchor=(1.01, 0.5), frameon=False)
    ax.margins(x=0.05, y=0.08)
    fig.subplots_adjust(left=0.12, right=0.82, top=0.95, bottom=0.12)
    if save_path:
        return fig, ax, style.save_and_qa(fig, save_path)
    return fig, ax


def strip_plot(df=None, *, value_col="value", group_col="group", palette=None,
               ylabel="Value", show_mean=True, save_path=None, figsize=(5.0, 5.0)):
    """Strip/band plot: jittered raw points per group with mean +/- SD crossbar.

    when_to_use: show every observation across groups when distributions are
    modest in size; mean bar summarizes central tendency. Alternative to box for
    transparent display of raw data.
    """
    style.apply_style()
    if df is None:
        r = style.rng(42)
        df = pd.DataFrame({"group": np.repeat(["A", "B", "C"], 25),
                           "value": np.concatenate([r.normal(3, 0.8, 25),
                                                     r.normal(4, 0.9, 25),
                                                     r.normal(3.6, 1.1, 25)])})
    groups = list(pd.unique(df[group_col]))
    colors = palette or style.get_palette(len(groups))
    fig, ax = plt.subplots(figsize=figsize)
    r = style.rng(2)
    for i, g in enumerate(groups):
        vals = df.loc[df[group_col] == g, value_col].to_numpy(float)
        jit = r.uniform(-0.15, 0.15, len(vals))
        ax.scatter(np.full(len(vals), i) + jit, vals, s=26, color=colors[i],
                   alpha=0.7, edgecolors="none", zorder=2)
        if show_mean:
            m, sd = vals.mean(), vals.std(ddof=1)
            ax.plot([i - 0.22, i + 0.22], [m, m], color="black", lw=2.0, zorder=3)
            ax.errorbar(i, m, yerr=sd, fmt="none", ecolor="black", elinewidth=1.2,
                        capsize=5, zorder=3)
    ax.set_xticks(range(len(groups))); ax.set_xticklabels(groups)
    ax.set_ylabel(ylabel)
    style.despine(ax, top=True, right=True)
    ax.margins(y=0.08)
    fig.subplots_adjust(left=0.15, right=0.96, top=0.95, bottom=0.1)
    if save_path:
        return fig, ax, style.save_and_qa(fig, save_path)
    return fig, ax


if __name__ == "__main__":
    for name, fn in [("raincloud_demo", raincloud_plot), ("box_demo", box_plot),
                     ("grouped_box_demo", grouped_box_plot),
                     ("box_violin_demo", box_violin_plot),
                     ("beeswarm_bar_demo", beeswarm_bar_plot),
                     ("paired_demo", paired_plot),
                     ("multi_paired_demo", multi_paired_plot),
                     ("line_demo", line_plot), ("smooth_demo", smooth_curve_plot),
                     ("dotline_demo", dotline_plot), ("strip_demo", strip_plot)]:
        res = fn(save_path=f"/workspace/preset_dev/previews/{name}")
        print(name, "QA:", res[2]["_qa_ok"], res[2]["_qa_issues"][:2])
    print("done")

