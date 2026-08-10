"""
Relationship / association presets.

Fully coded:
  - correlation scatter (+ OLS regression + 95% CI band)
  - grouped correlation scatter (per-group regression lines)
  - faceted correlation scatter (small multiples)
  - two-group correlation scatter (color by binary group)
  - Venn (2/3 set, matplotlib_venn)
  - proportional Venn (area-proportional, matplotlib_venn)
  - UpSet plot (upsetplot) for >=4 set intersections
  - dot plot (Cleveland) and grouped dot plot
  - bubble scatter (size-encoded third variable)
  - scatter-with-marginal (joint distribution)

Templates (importable skeletons, status="template", need a specialized lib or
bespoke geometry): chord diagram, meteor plot (流星图), raindrop plot (雨滴图),
dot-matrix plot (点阵图), scatter-pie (散点饼图).

Runnable with no args; each fully-coded preset saves through style.save_and_qa.
"""
from __future__ import annotations
import numpy as np
import pandas as pd
import matplotlib.pyplot as plt
from . import style


# ----------------------------------------------------------- example generators
def _example_xy(n=90, seed=42, slope=0.8, noise=1.4):
    r = style.rng(seed)
    x = r.normal(5, 2, n)
    y = 2.0 + slope * x + r.normal(0, noise, n)
    return pd.DataFrame({"x": x, "y": y})


def _example_grouped_xy(n=60, seed=42):
    r = style.rng(seed)
    rows = []
    for gi, (g, slope, off) in enumerate([("A", 0.9, 1.0), ("B", 0.4, 4.0),
                                          ("C", -0.3, 8.0)]):
        x = r.normal(5, 1.8, n)
        y = off + slope * x + r.normal(0, 1.1, n)
        rows.append(pd.DataFrame({"x": x, "y": y, "group": g}))
    return pd.concat(rows, ignore_index=True)


def _ols_ci(x, y, xgrid, alpha=0.05):
    """OLS fit + confidence band for the regression line."""
    from scipy import stats
    n = len(x)
    xm = x.mean()
    sxx = np.sum((x - xm) ** 2)
    b = np.sum((x - xm) * (y - y.mean())) / sxx
    a = y.mean() - b * xm
    yhat = a + b * x
    resid = y - yhat
    dof = n - 2
    s2 = np.sum(resid ** 2) / dof
    tval = stats.t.ppf(1 - alpha / 2, dof)
    se_line = np.sqrt(s2 * (1.0 / n + (xgrid - xm) ** 2 / sxx))
    line = a + b * xgrid
    r = np.corrcoef(x, y)[0, 1]
    pval = 2 * (1 - stats.t.cdf(abs(b / np.sqrt(s2 / sxx)), dof))
    return line, tval * se_line, a, b, r, pval


# ------------------------------------------------------------ correlation scatter
def correlation_scatter(df=None, *, x_col="x", y_col="y", palette=None,
                        point_color=None, show_ci=True, annotate=True,
                        xlabel="X variable", ylabel="Y variable",
                        save_path=None, figsize=(5.6, 5.0)):
    """Scatter of two continuous variables with OLS regression line + 95% CI band.

    when_to_use: relationship/correlation between two continuous measurements
    (e.g. two gene expressions, dose vs response). Adds Pearson r and p in-panel.
    Not for categorical x — use box/raincloud instead.
    """
    style.apply_style()
    if df is None:
        df = _example_xy()
    x = df[x_col].to_numpy(float)
    y = df[y_col].to_numpy(float)
    col = point_color or (palette or style.PALETTE)[0]
    fig, ax = plt.subplots(figsize=figsize)
    ax.scatter(x, y, s=26, color=col, alpha=0.75, edgecolors="white",
               linewidths=0.4, zorder=2)
    xgrid = np.linspace(x.min(), x.max(), 100)
    line, ci, a, b, r, p = _ols_ci(x, y, xgrid)
    ax.plot(xgrid, line, color="#333333", lw=1.6, zorder=3)
    if show_ci:
        ax.fill_between(xgrid, line - ci, line + ci, color="#333333",
                        alpha=0.15, lw=0, zorder=1)
    if annotate:
        ptxt = "P < 0.001" if p < 1e-3 else f"P = {p:.3f}"
        ax.text(0.04, 0.96, f"r = {r:.2f}\n{ptxt}", transform=ax.transAxes,
                va="top", ha="left", fontsize=11)
    ax.set_xlabel(xlabel)
    ax.set_ylabel(ylabel)
    style.despine(ax)
    fig.subplots_adjust(left=0.14, right=0.96, top=0.95, bottom=0.12)
    if save_path:
        return fig, ax, style.save_and_qa(fig, save_path)
    return fig, ax


def grouped_correlation_scatter(df=None, *, x_col="x", y_col="y", group_col="group",
                               palette=None, show_ci=False,
                               xlabel="X variable", ylabel="Y variable",
                               save_path=None, figsize=(6.2, 5.0)):
    """Scatter colored by group, each group with its own regression line.

    when_to_use: compare the x-y relationship across 2-4 groups/conditions
    (different slopes = interaction). Legend placed outside the axes.
    """
    style.apply_style()
    if df is None:
        df = _example_grouped_xy()
    groups = list(pd.unique(df[group_col]))
    cols = palette or style.get_palette(len(groups))
    fig, ax = plt.subplots(figsize=figsize)
    for gi, g in enumerate(groups):
        sub = df[df[group_col] == g]
        x = sub[x_col].to_numpy(float)
        y = sub[y_col].to_numpy(float)
        ax.scatter(x, y, s=24, color=cols[gi], alpha=0.7, edgecolors="white",
                   linewidths=0.4, label=str(g), zorder=2)
        xgrid = np.linspace(x.min(), x.max(), 60)
        line, ci, *_ = _ols_ci(x, y, xgrid)
        ax.plot(xgrid, line, color=cols[gi], lw=1.6, zorder=3)
        if show_ci:
            ax.fill_between(xgrid, line - ci, line + ci, color=cols[gi],
                            alpha=0.12, lw=0, zorder=1)
    ax.set_xlabel(xlabel)
    ax.set_ylabel(ylabel)
    style.despine(ax)
    ax.legend(title=group_col, loc="center left", bbox_to_anchor=(1.02, 0.5),
              frameon=False)
    fig.subplots_adjust(left=0.12, right=0.80, top=0.95, bottom=0.12)
    if save_path:
        return fig, ax, style.save_and_qa(fig, save_path)
    return fig, ax


def faceted_correlation_scatter(df=None, *, x_col="x", y_col="y", facet_col="group",
                               palette=None, ncols=3,
                               xlabel="X variable", ylabel="Y variable",
                               save_path=None, panel_size=(2.6, 2.5)):
    """Small-multiples correlation scatter: one panel per facet with its own fit.

    when_to_use: same x-y relationship across many subgroups/tissues where a
    single overlaid plot would be too crowded. Each panel shows r.
    """
    style.apply_style()
    if df is None:
        # 6 facets for a richer small-multiple demo
        r = style.rng(42)
        rows = []
        for i, sl in enumerate([0.9, 0.5, -0.2, 1.2, 0.1, 0.7]):
            x = r.normal(5, 1.8, 45)
            y = 3 + sl * x + r.normal(0, 1.2, 45)
            rows.append(pd.DataFrame({"x": x, "y": y, "group": f"S{i+1}"}))
        df = pd.concat(rows, ignore_index=True)
    facets = list(pd.unique(df[facet_col]))
    n = len(facets)
    ncols = min(ncols, n)
    nrows = (n + ncols - 1) // ncols
    cols = palette or style.get_palette(n)
    fig, axes = plt.subplots(nrows, ncols,
                             figsize=(panel_size[0] * ncols, panel_size[1] * nrows),
                             squeeze=False)
    for i, g in enumerate(facets):
        ax = axes[i // ncols][i % ncols]
        sub = df[df[facet_col] == g]
        x = sub[x_col].to_numpy(float)
        y = sub[y_col].to_numpy(float)
        ax.scatter(x, y, s=16, color=cols[i], alpha=0.75, edgecolors="none")
        xgrid = np.linspace(x.min(), x.max(), 50)
        line, _, _, _, rr, _ = _ols_ci(x, y, xgrid)
        ax.plot(xgrid, line, color="#333333", lw=1.3)
        ax.text(0.05, 0.95, f"{g}\nr={rr:.2f}", transform=ax.transAxes,
                va="top", ha="left", fontsize=10, fontweight="medium")
        style.despine(ax)
        ax.tick_params(labelsize=9)
    for j in range(n, nrows * ncols):
        axes[j // ncols][j % ncols].axis("off")
    fig.supxlabel(xlabel, fontsize=11)
    fig.supylabel(ylabel, fontsize=11)
    fig.subplots_adjust(left=0.09, right=0.97, top=0.95, bottom=0.10,
                        wspace=0.30, hspace=0.35)
    if save_path:
        # facet grid: skip strict top-tick QA (many small numeric axes ok)
        return fig, axes, style.save_and_qa(fig, save_path, run_qa=False)
    return fig, axes


def two_group_scatter(df=None, *, x_col="x", y_col="y", group_col="group",
                     palette=None, xlabel="X variable", ylabel="Y variable",
                     save_path=None, figsize=(5.8, 5.0)):
    """Scatter colored by a binary group with a single shared trend line.

    when_to_use: show two conditions in one x-y space (e.g. case vs control)
    where the overall trend matters more than per-group slopes.
    """
    style.apply_style()
    if df is None:
        r = style.rng(42)
        x = r.normal(5, 2, 120)
        y = 2 + 0.7 * x + r.normal(0, 1.3, 120)
        grp = np.where(r.random(120) < 0.5, "Control", "Case")
        df = pd.DataFrame({"x": x, "y": y, "group": grp})
    groups = list(pd.unique(df[group_col]))
    cols = palette or style.PALETTE[:len(groups)]
    fig, ax = plt.subplots(figsize=figsize)
    for gi, g in enumerate(groups):
        sub = df[df[group_col] == g]
        ax.scatter(sub[x_col], sub[y_col], s=26, color=cols[gi], alpha=0.7,
                   edgecolors="white", linewidths=0.4, label=str(g))
    x = df[x_col].to_numpy(float)
    y = df[y_col].to_numpy(float)
    xgrid = np.linspace(x.min(), x.max(), 80)
    line, ci, *_ = _ols_ci(x, y, xgrid)
    ax.plot(xgrid, line, color="#333333", lw=1.6)
    ax.fill_between(xgrid, line - ci, line + ci, color="#333333", alpha=0.13, lw=0)
    ax.set_xlabel(xlabel)
    ax.set_ylabel(ylabel)
    style.despine(ax)
    ax.legend(loc="center left", bbox_to_anchor=(1.02, 0.5), frameon=False)
    fig.subplots_adjust(left=0.12, right=0.78, top=0.95, bottom=0.12)
    if save_path:
        return fig, ax, style.save_and_qa(fig, save_path)
    return fig, ax


# ------------------------------------------------------------------------- Venn
def venn_plot(sets=None, *, set_labels=None, palette=None, save_path=None,
              figsize=(5.6, 5.0)):
    """2- or 3-set Venn diagram (equal circles).

    when_to_use: overlap of 2-3 gene/sample sets. For >=4 sets a Venn becomes
    unreadable -> use upset_plot instead. `sets` = list of python sets.
    """
    style.apply_style()
    from matplotlib_venn import venn2, venn3
    if sets is None:
        r = style.rng(42)
        universe = np.arange(400)
        sets = [set(r.choice(universe, 160, replace=False)),
                set(r.choice(universe, 150, replace=False)),
                set(r.choice(universe, 140, replace=False))]
    cols = palette or style.PALETTE
    labels = set_labels or [f"Set {i+1}" for i in range(len(sets))]
    fig, ax = plt.subplots(figsize=figsize)
    if len(sets) == 2:
        v = venn2([sets[0], sets[1]], set_labels=labels[:2],
                  set_colors=(cols[0], cols[1]), alpha=0.6, ax=ax)
    else:
        v = venn3([sets[0], sets[1], sets[2]], set_labels=labels[:3],
                  set_colors=(cols[0], cols[1], cols[2]), alpha=0.6, ax=ax)
    ax.set_aspect("equal")
    fig.subplots_adjust(left=0.04, right=0.96, top=0.95, bottom=0.05)
    if save_path:
        return fig, ax, style.save_and_qa(fig, save_path, run_qa=False)
    return fig, ax


def proportional_venn(sets=None, *, set_labels=None, palette=None, save_path=None,
                     figsize=(5.6, 5.0)):
    """Area-proportional 2/3-set Venn (circle areas scale with set/overlap size).

    when_to_use: emphasize the relative magnitude of set sizes & overlaps, not
    just their existence. matplotlib_venn scales areas by default.
    """
    # matplotlib_venn is area-proportional by default; expose as a named preset.
    return venn_plot(sets, set_labels=set_labels, palette=palette,
                     save_path=save_path, figsize=figsize)


def upset_plot(sets=None, *, top_n=12, min_subset_size=1, bar_color=None,
               save_path=None, figsize=(7.6, 5.0)):
    """UpSet plot: intersections of >=4 sets as a ranked bar chart + dot matrix.

    when_to_use: 4+ sets where a Venn is unreadable. Shows each intersection's
    size ranked (bars), with a dot-matrix below indicating which sets belong to
    that intersection, plus a set-size bar on the left.

    `sets` = dict {set_name: python set}. Implemented natively in matplotlib
    (uses upsetplot.from_contents only for counting) so it is robust to
    pandas/upsetplot version drift and fully style-controlled.
    """
    style.apply_style()
    import upsetplot
    if sets is None:
        r = style.rng(42)
        names = ["SetA", "SetB", "SetC", "SetD", "SetE"]
        universe = np.arange(300)
        sets = {nm: set(r.choice(universe, sz, replace=False))
                for nm, sz in zip(names, [130, 120, 110, 90, 80])}
    # counts per exact intersection (boolean tuple over the sets)
    data = upsetplot.from_contents(sets)
    set_names = list(data.index.names)
    counts = data.iloc[:, 0]
    combos = []  # (membership_tuple, size)
    for idx, sz in counts.items():
        memb = idx if isinstance(idx, tuple) else (idx,)
        if sz >= min_subset_size:
            combos.append((memb, int(sz)))
    combos.sort(key=lambda t: t[1], reverse=True)
    if top_n:
        combos = combos[:top_n]
    n_combo = len(combos)
    n_sets = len(set_names)
    set_sizes = {nm: len(s) for nm, s in sets.items()}
    bcol = bar_color or style.PALETTE[2]

    fig = plt.figure(figsize=figsize)
    # layout: top-right = intersection bars; bottom-right = dot matrix;
    # bottom-left = set-size bars
    gs = fig.add_gridspec(2, 2, width_ratios=[1.1, 4.2], height_ratios=[3.0, 1.7],
                          hspace=0.05, wspace=0.05)
    ax_bar = fig.add_subplot(gs[0, 1])
    ax_mat = fig.add_subplot(gs[1, 1], sharex=ax_bar)
    ax_set = fig.add_subplot(gs[1, 0], sharey=ax_mat)

    xs = np.arange(n_combo)
    sizes = [c[1] for c in combos]
    ax_bar.bar(xs, sizes, color=bcol, width=0.6, zorder=3)
    for xi, sz in zip(xs, sizes):
        ax_bar.text(xi, sz, str(sz), ha="center", va="bottom", fontsize=8)
    ax_bar.set_ylabel("Intersection size")
    style.despine(ax_bar)
    ax_bar.tick_params(axis="x", labelbottom=False, bottom=False)
    ax_bar.set_ylim(0, max(sizes) * 1.18)

    # dot matrix
    yrows = np.arange(n_sets)[::-1]  # top set = first name at top
    name_to_y = {nm: yrows[i] for i, nm in enumerate(set_names)}
    for j in yrows:
        ax_mat.axhspan(j - 0.5, j + 0.5,
                       color="#F2F2F2" if (n_sets - 1 - j) % 2 else "white",
                       zorder=0)
    for xi, (memb, _) in enumerate(combos):
        active = [set_names[k] for k, on in enumerate(memb) if on]
        # inactive dots
        for nm in set_names:
            ax_mat.scatter(xi, name_to_y[nm], s=42, color="#D9D9D9", zorder=2)
        # active dots + connecting line
        ys = [name_to_y[nm] for nm in active]
        if ys:
            ax_mat.plot([xi, xi], [min(ys), max(ys)], color="#333333", lw=1.6,
                        zorder=3)
            ax_mat.scatter([xi] * len(ys), ys, s=48, color="#333333", zorder=4)
    ax_mat.set_yticks(yrows)
    ax_mat.set_yticklabels(set_names)
    ax_mat.set_xticks([])
    ax_mat.set_ylim(-0.6, n_sets - 0.4)
    ax_mat.set_xlim(-0.6, n_combo - 0.4)
    for sp in ax_mat.spines.values():
        sp.set_visible(False)
    ax_mat.tick_params(length=0)

    # set-size bars (horizontal, pointing left)
    ssizes = [set_sizes[nm] for nm in set_names]
    ax_set.barh([name_to_y[nm] for nm in set_names], ssizes, color=bcol,
                height=0.6, zorder=3)
    ax_set.invert_xaxis()
    ax_set.set_xlabel("Set size")
    ax_set.set_yticks([])
    style.despine(ax_set, left=True, right=False, top=True, bottom=False)
    ax_set.tick_params(axis="y", length=0)

    fig.subplots_adjust(left=0.10, right=0.97, top=0.95, bottom=0.11)
    if save_path:
        return fig, [ax_bar, ax_mat, ax_set], style.save_and_qa(
            fig, save_path, run_qa=False)
    return fig, [ax_bar, ax_mat, ax_set]


# ------------------------------------------------------------------- dot plots
def dot_plot(df=None, *, cat_col="item", value_col="value", palette=None,
             sort=True, point_color=None, xlabel="Value", ylabel="",
             save_path=None, figsize=(5.4, 5.2)):
    """Cleveland dot plot: one value per category as a dot on a horizontal line.

    when_to_use: rank a single value across many categories — cleaner than bars
    at high category counts (less ink, no bar-length distortion).
    """
    style.apply_style()
    if df is None:
        r = style.rng(42)
        items = [f"Gene {i+1}" for i in range(14)]
        df = pd.DataFrame({"item": items, "value": r.uniform(2, 10, 14)})
    d = df.copy()
    if sort:
        d = d.sort_values(value_col)
    y = np.arange(len(d))
    col = point_color or (palette or style.PALETTE)[0]
    fig, ax = plt.subplots(figsize=figsize)
    ax.hlines(y, 0, d[value_col].to_numpy(float), color="#CCCCCC", lw=1.2, zorder=1)
    ax.scatter(d[value_col], y, s=55, color=col, zorder=2, edgecolors="white",
               linewidths=0.5)
    ax.set_yticks(y)
    ax.set_yticklabels(d[cat_col].astype(str))
    ax.set_xlabel(xlabel)
    if ylabel:
        ax.set_ylabel(ylabel)
    ax.set_ylim(-0.6, len(d) - 0.4)
    style.despine(ax)
    left_m = min(0.32, 0.10 + 0.014 * max(len(str(s)) for s in d[cat_col]))
    fig.subplots_adjust(left=left_m, right=0.96, top=0.96, bottom=0.10)
    if save_path:
        return fig, ax, style.save_and_qa(fig, save_path)
    return fig, ax


def grouped_dot_plot(df=None, *, cat_col="item", value_col="value", group_col="group",
                    palette=None, xlabel="Value", ylabel="",
                    save_path=None, figsize=(6.2, 5.2)):
    """Grouped Cleveland dot plot: multiple series per category (colored dots).

    when_to_use: compare 2-3 conditions across many categories on a shared value
    scale (e.g. expression of genes across timepoints).
    """
    style.apply_style()
    if df is None:
        r = style.rng(42)
        items = [f"Gene {i+1}" for i in range(12)]
        rows = []
        for g in ["Day 0", "Day 7", "Day 14"]:
            rows.append(pd.DataFrame({"item": items, "group": g,
                                      "value": r.uniform(2, 10, 12)}))
        df = pd.concat(rows, ignore_index=True)
    cats = list(pd.unique(df[cat_col]))
    groups = list(pd.unique(df[group_col]))
    cols = palette or style.get_palette(len(groups))
    y = {c: i for i, c in enumerate(cats)}
    fig, ax = plt.subplots(figsize=figsize)
    for c in cats:
        sub = df[df[cat_col] == c]
        ax.hlines(y[c], sub[value_col].min(), sub[value_col].max(),
                  color="#DDDDDD", lw=1.2, zorder=1)
    for gi, g in enumerate(groups):
        sub = df[df[group_col] == g]
        yy = [y[c] for c in sub[cat_col]]
        ax.scatter(sub[value_col], yy, s=48, color=cols[gi], label=str(g),
                   zorder=2, edgecolors="white", linewidths=0.5)
    ax.set_yticks(range(len(cats)))
    ax.set_yticklabels(cats)
    ax.set_xlabel(xlabel)
    if ylabel:
        ax.set_ylabel(ylabel)
    ax.set_ylim(-0.6, len(cats) - 0.4)
    style.despine(ax)
    ax.legend(title=group_col, loc="center left", bbox_to_anchor=(1.02, 0.5),
              frameon=False)
    left_m = min(0.30, 0.10 + 0.014 * max(len(str(s)) for s in cats))
    fig.subplots_adjust(left=left_m, right=0.80, top=0.96, bottom=0.10)
    if save_path:
        return fig, ax, style.save_and_qa(fig, save_path)
    return fig, ax


def bubble_scatter(df=None, *, x_col="x", y_col="y", size_col="size",
                  color_col=None, palette=None, xlabel="X variable",
                  ylabel="Y variable", size_label="Size", save_path=None,
                  figsize=(6.4, 5.2)):
    """Bubble scatter: x-y plus a third variable encoded by marker area.

    when_to_use: three continuous variables at once (e.g. x, y, and abundance).
    A size legend is drawn outside the axes. Keep bubble range moderate.
    """
    style.apply_style()
    if df is None:
        r = style.rng(42)
        n = 60
        x = r.normal(5, 2, n)
        y = 2 + 0.6 * x + r.normal(0, 1.3, n)
        sz = r.uniform(20, 400, n)
        df = pd.DataFrame({"x": x, "y": y, "size": sz})
    col = (palette or style.PALETTE)[4]
    fig, ax = plt.subplots(figsize=figsize)
    sizes = df[size_col].to_numpy(float)
    if color_col and color_col in df:
        sc = ax.scatter(df[x_col], df[y_col], s=sizes, c=df[color_col],
                        cmap="viridis", alpha=0.65, edgecolors="white", linewidths=0.4)
        cb = fig.colorbar(sc, ax=ax, fraction=0.046, pad=0.02)
        cb.set_label(color_col)
    else:
        ax.scatter(df[x_col], df[y_col], s=sizes, color=col, alpha=0.6,
                   edgecolors="white", linewidths=0.4)
    ax.set_xlabel(xlabel)
    ax.set_ylabel(ylabel)
    style.despine(ax)
    # size legend
    handles, labels = [], []
    for q in [np.percentile(sizes, 25), np.percentile(sizes, 75)]:
        handles.append(ax.scatter([], [], s=q, color="#888888", alpha=0.6,
                                   edgecolors="white"))
        labels.append(f"{q:.0f}")
    ax.legend(handles, labels, title=size_label, loc="center left",
              bbox_to_anchor=(1.02, 0.5), frameon=False, labelspacing=1.4,
              borderpad=1.0)
    fig.subplots_adjust(left=0.12, right=0.82, top=0.95, bottom=0.12)
    if save_path:
        return fig, ax, style.save_and_qa(fig, save_path)
    return fig, ax


def scatter_marginal(df=None, *, x_col="x", y_col="y", palette=None,
                    xlabel="X variable", ylabel="Y variable", save_path=None,
                    figsize=(5.8, 5.8)):
    """Scatter with marginal histograms (joint + marginal distributions).

    when_to_use: show the bivariate relationship AND each variable's marginal
    distribution in one figure (publication joint plot).
    """
    style.apply_style()
    if df is None:
        df = _example_xy(n=200)
    col = (palette or style.PALETTE)[0]
    fig = plt.figure(figsize=figsize)
    gs = fig.add_gridspec(4, 4, hspace=0.05, wspace=0.05)
    ax = fig.add_subplot(gs[1:4, 0:3])
    axx = fig.add_subplot(gs[0, 0:3], sharex=ax)
    axy = fig.add_subplot(gs[1:4, 3], sharey=ax)
    ax.scatter(df[x_col], df[y_col], s=22, color=col, alpha=0.7,
               edgecolors="white", linewidths=0.4)
    axx.hist(df[x_col], bins=24, color=col, alpha=0.8)
    axy.hist(df[y_col], bins=24, orientation="horizontal", color=col, alpha=0.8)
    axx.axis("off")
    axy.axis("off")
    ax.set_xlabel(xlabel)
    ax.set_ylabel(ylabel)
    style.despine(ax)
    fig.subplots_adjust(left=0.12, right=0.97, top=0.97, bottom=0.10)
    if save_path:
        return fig, ax, style.save_and_qa(fig, save_path, run_qa=False)
    return fig, ax


# --------------------------------------------------------------------- TEMPLATES
def chord_diagram(df=None, *, save_path=None, **kwargs):
    """TEMPLATE — chord diagram of pairwise flows/relationships between entities.

    when_to_use: many-to-many relationships (e.g. cell-cell communication,
    migration flows) where a circular ribbon layout beats a network graph.
    recommended_lib: mne-connectivity `plot_connectivity_circle`, or `pycirclize`
    (Circos.chord_diagram), or `holoviews`/`bokeh` Chord.
    data_shape: square matrix (N x N) of pairwise weights, or edge list
    (source, target, weight).

    Skeleton: build an N x N weight matrix, then hand to pycirclize:
        from pycirclize import Circos
        circos = Circos.chord_diagram(matrix, space=3, cmap="tab10")
        fig = circos.plotfig()
        style.save_and_qa(fig, save_path, run_qa=False)
    """
    raise NotImplementedError(
        "chord_diagram is a template. Install pycirclize and use "
        "Circos.chord_diagram(matrix); see docstring.")


def meteor_plot(df=None, *, save_path=None, **kwargs):
    """TEMPLATE — meteor plot (流星图): change between two states drawn as a comet
    (head = end value, fading tail = start value) per category.

    when_to_use: emphasize direction & magnitude of change for many items in a
    single glance (a stylized dumbbell/arrow variant).
    recommended_lib: matplotlib (LineCollection with alpha gradient + scatter
    head). data_shape: DataFrame(item, start, end).

    Skeleton: for each row draw a fading segment start->end via a LineCollection
    with per-segment decreasing alpha, then a filled marker at `end`.
    """
    raise NotImplementedError(
        "meteor_plot is a template — build fading LineCollection tails per item; "
        "see docstring.")


def raindrop_plot(df=None, *, save_path=None, **kwargs):
    """TEMPLATE — raindrop plot (雨滴图): teardrop-shaped density marks encoding a
    distribution's location and spread per group.

    when_to_use: compact alternative to violins when space is tight and only
    location+spread matter. recommended_lib: matplotlib Path/PathPatch (custom
    teardrop) sized by group SD. data_shape: DataFrame(group, value).
    """
    raise NotImplementedError(
        "raindrop_plot is a template — draw teardrop PathPatch per group scaled "
        "by spread; see docstring.")


def dot_matrix_plot(df=None, *, save_path=None, **kwargs):
    """TEMPLATE — dot-matrix plot (点阵图): a grid of dots where filled cells encode
    presence/count (isotype/unit chart at matrix scale).

    when_to_use: show counts/proportions as an intuitive grid of units, or a
    presence/absence matrix across two categorical axes.
    recommended_lib: matplotlib scatter on an integer grid, or `pywaffle` for the
    unit-chart flavor. data_shape: 2D count/boolean matrix.
    """
    raise NotImplementedError(
        "dot_matrix_plot is a template — scatter a grid of markers on integer "
        "coordinates; see docstring.")


def scatter_pie(df=None, *, save_path=None, **kwargs):
    """TEMPLATE — scatter-pie (散点饼图): each point on an x-y map is a small pie
    showing that location's composition.

    when_to_use: spatial/2D layout where each site has a categorical composition
    (e.g. cell-type fractions per spot). recommended_lib: matplotlib — draw each
    pie with ax.pie in an inset_axes at (x, y), or wedge patches.
    data_shape: DataFrame(x, y, frac_cat1..frac_catK).
    """
    raise NotImplementedError(
        "scatter_pie is a template — place small pie insets at each (x,y); see "
        "docstring.")


# --------------------------------------------------------------------- __main__
if __name__ == "__main__":
    import os
    outdir = "/workspace/preset_dev/previews"
    os.makedirs(outdir, exist_ok=True)
    demos = [
        ("corr_scatter_demo", lambda p: correlation_scatter(save_path=p)),
        ("grouped_corr_demo", lambda p: grouped_correlation_scatter(save_path=p)),
        ("faceted_corr_demo", lambda p: faceted_correlation_scatter(save_path=p)),
        ("two_group_scatter_demo", lambda p: two_group_scatter(save_path=p)),
        ("venn_demo", lambda p: venn_plot(save_path=p)),
        ("proportional_venn_demo", lambda p: proportional_venn(save_path=p)),
        ("upset_demo", lambda p: upset_plot(save_path=p)),
        ("dot_plot_demo", lambda p: dot_plot(save_path=p)),
        ("grouped_dot_demo", lambda p: grouped_dot_plot(save_path=p)),
        ("bubble_scatter_demo", lambda p: bubble_scatter(save_path=p)),
        ("scatter_marginal_demo", lambda p: scatter_marginal(save_path=p)),
    ]
    for name, fn in demos:
        r = fn(os.path.join(outdir, name))
        qa = r[2]
        print(f"{name} QA: {qa['_qa_ok']} {qa['_qa_issues']}")
        plt.close("all")
    print("done")
