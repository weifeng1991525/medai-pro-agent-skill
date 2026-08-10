"""
Part-to-whole presets.

Fully coded:
  - pie chart
  - donut chart
  - compositional pie (multiple pies side-by-side, one per sample/group)
  - nested donut (two-ring, inner = coarse, outer = fine categories)
  - percent stacked bar (100% stacked, part-to-whole framing)
  - treemap (squarify)
  - waffle chart (pywaffle)
  - sankey (multi-stage flow, matplotlib patches — no plotly/kaleido needed)

Templates: voronoi treemap, swim-lane, packed circles (包珠图), moon-phase pie
(月相图), half pie (半饼图).

Runnable with no args; each fully-coded preset saves through style.save_and_qa.
"""
from __future__ import annotations
import numpy as np
import pandas as pd
import matplotlib.pyplot as plt
from matplotlib.path import Path
from matplotlib.patches import PathPatch
from . import style


# ----------------------------------------------------------- example generators
def _example_comp(k=5, seed=42):
    r = style.rng(seed)
    vals = r.uniform(1, 6, k)
    vals = vals / vals.sum() * 100
    labels = [f"Type {chr(65+i)}" for i in range(k)]
    return pd.DataFrame({"category": labels, "value": vals})


def _example_multi_comp(seed=42):
    r = style.rng(seed)
    cats = ["Type A", "Type B", "Type C", "Type D"]
    rows = []
    for s in ["Sample 1", "Sample 2", "Sample 3"]:
        v = r.uniform(1, 6, len(cats))
        v = v / v.sum() * 100
        rows.append(pd.DataFrame({"sample": s, "category": cats, "value": v}))
    return pd.concat(rows, ignore_index=True)


# ------------------------------------------------------------------------- pie
def pie_plot(df=None, *, cat_col="category", value_col="value", palette=None,
             donut=False, start_angle=90, pct=True, save_path=None,
             figsize=(5.8, 5.0)):
    """Pie chart (or donut when donut=True) of a single composition.

    when_to_use: one sample's composition with few categories (<=6). For many
    categories or multi-sample comparison use a stacked/percent bar instead —
    pies are hard to compare across panels.
    """
    style.apply_style()
    if df is None:
        df = _example_comp(5)
    vals = df[value_col].to_numpy(float)
    labels = df[cat_col].astype(str).tolist()
    cols = palette or style.get_palette(len(vals))
    fig, ax = plt.subplots(figsize=figsize)
    wedgeprops = dict(width=0.42, edgecolor="white", linewidth=1.5) if donut \
        else dict(edgecolor="white", linewidth=1.5)
    autopct = "%1.1f%%" if pct else None
    ax.pie(vals, labels=None, colors=cols, startangle=start_angle,
           autopct=autopct, pctdistance=0.78 if donut else 0.6,
           wedgeprops=wedgeprops, textprops=dict(fontsize=9, color="#222222"))
    ax.set_aspect("equal")
    ax.legend(labels, loc="center left", bbox_to_anchor=(1.0, 0.5), frameon=False)
    fig.subplots_adjust(left=0.02, right=0.74, top=0.96, bottom=0.04)
    if save_path:
        return fig, ax, style.save_and_qa(fig, save_path, run_qa=False)
    return fig, ax


def donut_plot(df=None, *, cat_col="category", value_col="value", palette=None,
               center_text=None, save_path=None, figsize=(5.8, 5.0)):
    """Donut chart: a pie with a hollow center (optionally a center label).

    when_to_use: same as a pie but with a cleaner look / space for a total in the
    middle. Keep categories few (<=6).
    """
    style.apply_style()
    if df is None:
        df = _example_comp(5)
    fig, ax = pie_plot(df, cat_col=cat_col, value_col=value_col, palette=palette,
                       donut=True, figsize=figsize)
    if center_text is None:
        center_text = f"n={df[value_col].sum():.0f}"
    ax.text(0, 0, center_text, ha="center", va="center", fontsize=13,
            fontweight="bold")
    if save_path:
        return fig, ax, style.save_and_qa(fig, save_path, run_qa=False)
    return fig, ax


def compositional_pie(df=None, *, sample_col="sample", cat_col="category",
                     value_col="value", palette=None, donut=True, save_path=None,
                     panel_size=(2.6, 2.6)):
    """Row of pies/donuts, one per sample/group, sharing a single legend.

    when_to_use: compare composition across a few samples/conditions when pies
    are specifically requested. For many samples prefer percent_stacked_bar.
    """
    style.apply_style()
    if df is None:
        df = _example_multi_comp()
    samples = list(pd.unique(df[sample_col]))
    cats = list(pd.unique(df[cat_col]))
    cols = palette or style.get_palette(len(cats))
    cmap = {c: cols[i] for i, c in enumerate(cats)}
    n = len(samples)
    fig, axes = plt.subplots(1, n, figsize=(panel_size[0] * n + 1.6, panel_size[1]),
                             squeeze=False)
    axes = axes[0]
    for i, s in enumerate(samples):
        sub = df[df[sample_col] == s]
        order = [c for c in cats if c in set(sub[cat_col])]
        vals = [sub[sub[cat_col] == c][value_col].sum() for c in order]
        wp = dict(width=0.42, edgecolor="white", linewidth=1.3) if donut \
            else dict(edgecolor="white", linewidth=1.3)
        axes[i].pie(vals, colors=[cmap[c] for c in order], startangle=90,
                    wedgeprops=wp)
        axes[i].set_title(str(s), fontsize=11)
        axes[i].set_aspect("equal")
    handles = [plt.Rectangle((0, 0), 1, 1, color=cmap[c]) for c in cats]
    fig.legend(handles, cats, loc="center left", bbox_to_anchor=(0.88, 0.5),
               frameon=False, fontsize=10)
    fig.subplots_adjust(left=0.02, right=0.86, top=0.90, bottom=0.05, wspace=0.15)
    if save_path:
        return fig, axes, style.save_and_qa(fig, save_path, run_qa=False)
    return fig, axes


def nested_donut(df=None, *, palette=None, save_path=None, figsize=(6.0, 5.2)):
    """Two-ring nested donut: inner ring = coarse groups, outer = subcategories.

    when_to_use: hierarchical composition with two levels (e.g. lineage ->
    cell type). Keep both levels small; deeper hierarchies -> treemap/sunburst.
    """
    style.apply_style()
    if df is None:
        # inner: 3 groups; outer: 2-3 subtypes each
        inner = pd.DataFrame({"group": ["G1", "G2", "G3"], "value": [45, 30, 25]})
        outer = pd.DataFrame({
            "group": ["G1", "G1", "G2", "G2", "G3", "G3", "G3"],
            "sub": ["a", "b", "a", "b", "a", "b", "c"],
            "value": [25, 20, 18, 12, 10, 9, 6]})
        df = (inner, outer)
    inner, outer = df
    gcols = palette or style.get_palette(len(inner))
    gmap = {g: gcols[i] for i, g in enumerate(inner["group"])}
    # outer colors = lighter shade of parent
    import matplotlib.colors as mc
    ocols = []
    for _, row in outer.iterrows():
        base = np.array(mc.to_rgb(gmap[row["group"]]))
        ocols.append(tuple(base + (1 - base) * 0.35))
    fig, ax = plt.subplots(figsize=figsize)
    ax.pie(inner["value"], radius=0.72, colors=[gmap[g] for g in inner["group"]],
           startangle=90, wedgeprops=dict(width=0.42, edgecolor="white", linewidth=1.4),
           labels=inner["group"], labeldistance=0.5, textprops=dict(fontsize=9))
    wedges, _ = ax.pie(outer["value"], radius=1.14, colors=ocols, startangle=90,
                       wedgeprops=dict(width=0.34, edgecolor="white", linewidth=1.2))
    # label outer subcategories just outside each wedge
    for w, sub in zip(wedges, outer["sub"]):
        ang = np.deg2rad((w.theta1 + w.theta2) / 2)
        r_lab = 1.02
        ax.text(r_lab * np.cos(ang), r_lab * np.sin(ang), str(sub),
                ha="center", va="center", fontsize=8, color="#333333")
    ax.set_aspect("equal")
    fig.subplots_adjust(left=0.06, right=0.94, top=0.94, bottom=0.06)
    if save_path:
        return fig, ax, style.save_and_qa(fig, save_path, run_qa=False)
    return fig, ax


def percent_stacked_bar(df=None, *, sample_col="sample", cat_col="category",
                       value_col="value", palette=None, orient="v",
                       xlabel="", ylabel="Proportion (%)", save_path=None,
                       figsize=(6.4, 4.8)):
    """100% stacked bar: composition per sample normalized to 100%.

    when_to_use: compare composition across MANY samples on a common 0-100% axis
    — the go-to alternative to multiple pies. Legend placed outside.
    """
    style.apply_style()
    if df is None:
        df = _example_multi_comp(seed=7)
    samples = list(pd.unique(df[sample_col]))
    cats = list(pd.unique(df[cat_col]))
    cols = palette or style.get_palette(len(cats))
    mat = np.zeros((len(cats), len(samples)))
    for j, s in enumerate(samples):
        sub = df[df[sample_col] == s]
        tot = sub[value_col].sum()
        for i, c in enumerate(cats):
            mat[i, j] = sub[sub[cat_col] == c][value_col].sum() / tot * 100
    fig, ax = plt.subplots(figsize=figsize)
    x = np.arange(len(samples))
    if orient == "v":
        bottom = np.zeros(len(samples))
        for i, c in enumerate(cats):
            ax.bar(x, mat[i], bottom=bottom, color=cols[i], label=str(c),
                   width=0.7, edgecolor="white", linewidth=0.6)
            bottom += mat[i]
        ax.set_xticks(x)
        ax.set_xticklabels(samples)
        ax.set_ylabel(ylabel)
        ax.set_ylim(0, 100)
        if xlabel:
            ax.set_xlabel(xlabel)
    else:
        left = np.zeros(len(samples))
        for i, c in enumerate(cats):
            ax.barh(x, mat[i], left=left, color=cols[i], label=str(c),
                    height=0.7, edgecolor="white", linewidth=0.6)
            left += mat[i]
        ax.set_yticks(x)
        ax.set_yticklabels(samples)
        ax.set_xlabel(ylabel)
        ax.set_xlim(0, 100)
    style.despine(ax)
    ax.legend(title=cat_col, loc="center left", bbox_to_anchor=(1.02, 0.5),
              frameon=False)
    fig.subplots_adjust(left=0.12, right=0.80, top=0.95, bottom=0.12)
    if save_path:
        return fig, ax, style.save_and_qa(fig, save_path, run_qa=(orient == "v"))
    return fig, ax


def treemap_plot(df=None, *, cat_col="category", value_col="value", palette=None,
                save_path=None, figsize=(6.6, 4.8)):
    """Treemap: nested rectangles whose areas encode value (squarify).

    when_to_use: part-to-whole with many categories where a pie fails; area is
    easier to compare than angle at high category counts.
    """
    style.apply_style()
    import squarify
    if df is None:
        df = _example_comp(9)
    d = df.sort_values(value_col, ascending=False)
    vals = d[value_col].to_numpy(float)
    labels = [f"{c}\n{v:.0f}" for c, v in zip(d[cat_col], vals)]
    cols = palette or style.get_palette(len(vals))
    fig, ax = plt.subplots(figsize=figsize)
    squarify.plot(sizes=vals, label=labels, color=cols, alpha=0.85, ax=ax,
                  text_kwargs=dict(fontsize=9, color="#111111"),
                  bar_kwargs=dict(edgecolor="white", linewidth=1.5))
    ax.axis("off")
    fig.subplots_adjust(left=0.02, right=0.98, top=0.97, bottom=0.03)
    if save_path:
        return fig, ax, style.save_and_qa(fig, save_path, run_qa=False)
    return fig, ax


def waffle_plot(df=None, *, cat_col="category", value_col="value", palette=None,
               rows=5, save_path=None, figsize=(6.6, 3.4)):
    """Waffle / unit chart: a grid of squares showing proportional composition.

    when_to_use: communicate proportions to broad audiences as intuitive counts
    of units (each square = a share of the whole). Few categories work best.
    """
    style.apply_style()
    from pywaffle import Waffle
    if df is None:
        df = _example_comp(4)
    vals = df[value_col].to_numpy(float)
    labels = df[cat_col].astype(str).tolist()
    cols = palette or style.get_palette(len(vals))
    frac = np.round(vals / vals.sum() * 100).astype(int)
    fig = plt.figure(FigureClass=Waffle, rows=rows, columns=20,
                     values={l: int(v) for l, v in zip(labels, frac)},
                     colors=cols, figsize=figsize,
                     legend={"loc": "center left", "bbox_to_anchor": (1.02, 0.5),
                             "frameon": False},
                     block_arranging_style="snake")
    fig.subplots_adjust(left=0.03, right=0.80, top=0.95, bottom=0.05)
    if save_path:
        return fig, fig.axes, style.save_and_qa(fig, save_path, run_qa=False)
    return fig, fig.axes


# ---------------------------------------------------------------------- sankey
def _cubic_ribbon(x0, x1, y0a, y0b, y1a, y1b, color, alpha=0.45):
    """Build a smooth ribbon PathPatch between two vertical spans."""
    mx = (x0 + x1) / 2
    verts = [
        (x0, y0a), (mx, y0a), (mx, y1a), (x1, y1a),   # top edge (cubic)
        (x1, y1b),                                     # right side down
        (mx, y1b), (mx, y0b), (x0, y0b),               # bottom edge (cubic back)
        (x0, y0a),                                     # close
    ]
    codes = [Path.MOVETO, Path.CURVE4, Path.CURVE4, Path.CURVE4,
             Path.LINETO,
             Path.CURVE4, Path.CURVE4, Path.CURVE4,
             Path.CLOSEPOLY]
    return PathPatch(Path(verts, codes), facecolor=color, edgecolor="none",
                     alpha=alpha)


def sankey_plot(links=None, *, palette=None, node_width=0.04, gap=0.02,
               save_path=None, figsize=(7.6, 5.0)):
    """Sankey flow diagram (matplotlib-native, no plotly/kaleido dependency).

    when_to_use: show quantities flowing across ordered stages (e.g. patients ->
    treatment -> outcome; taxonomy levels). Ribbon width = flow magnitude.

    `links` = DataFrame(source, target, value). Node x-position is inferred from
    a simple longest-path layering of the directed graph.
    """
    style.apply_style()
    if links is None:
        links = pd.DataFrame({
            "source": ["Cohort", "Cohort", "Drug A", "Drug A", "Drug B", "Drug B"],
            "target": ["Drug A", "Drug B", "Resp", "NonResp", "Resp", "NonResp"],
            "value":  [60, 40, 42, 18, 15, 25]})
    # layering: source nodes at layer 0, then BFS
    nodes = list(pd.unique(pd.concat([links["source"], links["target"]])))
    succ = {n: [] for n in nodes}
    for _, r in links.iterrows():
        succ[r["source"]].append(r["target"])
    layer = {n: 0 for n in nodes}
    for _ in range(len(nodes)):
        for _, r in links.iterrows():
            if layer[r["target"]] < layer[r["source"]] + 1:
                layer[r["target"]] = layer[r["source"]] + 1
    max_layer = max(layer.values())
    # node totals (max of in/out flow)
    out_tot = links.groupby("source")["value"].sum().to_dict()
    in_tot = links.groupby("target")["value"].sum().to_dict()
    node_tot = {n: max(out_tot.get(n, 0), in_tot.get(n, 0)) for n in nodes}
    # positions: stack nodes within each layer
    by_layer = {}
    for n in nodes:
        by_layer.setdefault(layer[n], []).append(n)
    total_scale = max(sum(node_tot[n] for n in ns) for ns in by_layer.values())
    ncols = len(palette or style.get_palette(len(nodes)))
    cols = palette or style.get_palette(len(nodes))
    cmap = {n: cols[i % ncols] for i, n in enumerate(nodes)}
    node_y = {}  # node -> (y_bottom, y_top)
    for lyr, ns in by_layer.items():
        ns_sorted = sorted(ns, key=lambda n: -node_tot[n])
        y = 1.0
        for n in ns_sorted:
            h = node_tot[n] / total_scale
            node_y[n] = (y - h, y)
            y -= h + gap
    fig, ax = plt.subplots(figsize=figsize)
    x_of = {n: layer[n] / max(max_layer, 1) for n in nodes}
    # draw ribbons, tracking consumed offsets on each side
    src_off = {n: node_y[n][1] for n in nodes}
    tgt_off = {n: node_y[n][1] for n in nodes}
    for _, r in links.sort_values("source").iterrows():
        s, t, v = r["source"], r["target"], r["value"]
        h = v / total_scale
        y0a = src_off[s]; y0b = y0a - h; src_off[s] = y0b
        y1a = tgt_off[t]; y1b = y1a - h; tgt_off[t] = y1b
        x0 = x_of[s] + node_width
        x1 = x_of[t]
        ax.add_patch(_cubic_ribbon(x0, x1, y0a, y0b, y1a, y1b, cmap[s],
                                   alpha=0.38))
    # draw nodes
    for n in nodes:
        yb, yt = node_y[n]
        ax.add_patch(plt.Rectangle((x_of[n], yb), node_width, yt - yb,
                                   facecolor=cmap[n], edgecolor="none"))
        side = "left" if x_of[n] < 0.5 else "right"
        tx = x_of[n] + node_width + 0.01 if side == "left" else x_of[n] - 0.01
        ax.text(tx, (yb + yt) / 2, str(n), ha=side, va="center", fontsize=10)
    ax.set_xlim(-0.16, 1.22)
    ax.set_ylim(min(v[0] for v in node_y.values()) - 0.03, 1.03)
    ax.axis("off")
    fig.subplots_adjust(left=0.02, right=0.98, top=0.98, bottom=0.02)
    if save_path:
        return fig, ax, style.save_and_qa(fig, save_path, run_qa=False)
    return fig, ax


# --------------------------------------------------------------------- TEMPLATES
def half_pie(df=None, *, save_path=None, **kwargs):
    """TEMPLATE — half pie (半饼图): a semicircular pie (gauge-like composition).

    when_to_use: composition in a compact half-disc, often for a single KPI or a
    'share of total' banner. recommended_lib: matplotlib ax.pie with wedges over
    180 degrees (counterclockwise from 0 to 180) or Wedge patches.
    data_shape: DataFrame(category, value). Skeleton: normalize values to 180
    degrees, draw Wedge(center,r,theta1,theta2) per category.
    """
    raise NotImplementedError(
        "half_pie is a template — draw Wedge patches spanning 180 degrees; see "
        "docstring.")


def moon_phase_pie(df=None, *, save_path=None, **kwargs):
    """TEMPLATE — moon-phase chart (月相图): a row of small circles each partially
    filled to encode a proportion (like lunar phases).

    when_to_use: show a single proportion per item as an at-a-glance filled-disc
    (0-100%). recommended_lib: matplotlib — clip a filled circle with a Wedge or
    use two arcs. data_shape: DataFrame(item, fraction in 0..1).
    """
    raise NotImplementedError(
        "moon_phase_pie is a template — fill each disc by fraction via Wedge; "
        "see docstring.")


def packed_circles(df=None, *, save_path=None, **kwargs):
    """TEMPLATE — circle packing (包珠图): nested/adjacent circles sized by value.

    when_to_use: part-to-whole or hierarchy where circle area encodes magnitude
    and packing shows grouping. recommended_lib: `circlify` (circle packing) then
    draw with matplotlib Circle patches. data_shape: DataFrame(id, value[, parent]).
    """
    raise NotImplementedError(
        "packed_circles is a template — use the `circlify` package then draw "
        "Circle patches; see docstring.")


def voronoi_treemap(df=None, *, save_path=None, **kwargs):
    """TEMPLATE — Voronoi treemap: organic part-to-whole cells (area ~ value).

    when_to_use: aesthetic alternative to a rectangular treemap for composition.
    recommended_lib: `foronoi` / custom weighted-Voronoi (Lloyd relaxation) then
    matplotlib PolyCollection. data_shape: DataFrame(category, value).
    """
    raise NotImplementedError(
        "voronoi_treemap is a template — compute a weighted Voronoi tessellation "
        "then draw polygons; see docstring.")


def swim_lane(df=None, *, save_path=None, **kwargs):
    """TEMPLATE — swim-lane diagram: horizontal lanes (actors) with time-ordered
    steps/blocks assigned to each lane.

    when_to_use: process/workflow across roles or stages over time.
    recommended_lib: matplotlib broken_barh / Rectangle patches per lane.
    data_shape: DataFrame(lane, start, duration, label).
    """
    raise NotImplementedError(
        "swim_lane is a template — draw broken_barh blocks per lane row; see "
        "docstring.")


# --------------------------------------------------------------------- __main__
if __name__ == "__main__":
    import os
    outdir = "/workspace/preset_dev/previews"
    os.makedirs(outdir, exist_ok=True)
    demos = [
        ("pie_demo", lambda p: pie_plot(save_path=p)),
        ("donut_demo", lambda p: donut_plot(save_path=p)),
        ("compositional_pie_demo", lambda p: compositional_pie(save_path=p)),
        ("nested_donut_demo", lambda p: nested_donut(save_path=p)),
        ("percent_stacked_demo", lambda p: percent_stacked_bar(save_path=p)),
        ("treemap_demo", lambda p: treemap_plot(save_path=p)),
        ("waffle_demo", lambda p: waffle_plot(save_path=p)),
        ("sankey_demo", lambda p: sankey_plot(save_path=p)),
    ]
    for name, fn in demos:
        r = fn(os.path.join(outdir, name))
        qa = r[2]
        print(f"{name} QA: {qa['_qa_ok']} {qa['_qa_issues']}")
        plt.close("all")
    print("done")
