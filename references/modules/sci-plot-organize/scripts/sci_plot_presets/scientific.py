"""
Scientific / specialized presets.

Fully coded:
  - bubble heatmap (dot heatmap: color = value, size = second value)
  - heatmap-dotplot (scRNA marker style: mean expr color + % cells size)
  - time-series heatmap (features x timepoints, sequential cmap)
  - annotated heatmap (clustered-style matrix with optional cell annotations)
  - polar heatmap (radial matrix, e.g. circular genome bins)

Templates: chromosome ideogram / karyotype, plasmid map, phylogenetic /
evolution tree, sequence logo, sequence-alignment matrix, anatomical map.

Runnable with no args; each fully-coded preset saves through style.save_and_qa
(run_qa=False for matrix/polar axes whose ticks are categorical or angular).
"""
from __future__ import annotations
import numpy as np
import pandas as pd
import matplotlib.pyplot as plt
from . import style


# ----------------------------------------------------------- example generators
def _example_matrix(nr=8, nc=10, seed=42):
    r = style.rng(seed)
    genes = [f"Gene {i+1}" for i in range(nr)]
    samples = [f"S{j+1}" for j in range(nc)]
    mat = r.normal(0, 1, (nr, nc))
    mat[: nr // 2] += 1.0
    return pd.DataFrame(mat, index=genes, columns=samples)


def _example_dot(nr=8, nc=6, seed=42):
    r = style.rng(seed)
    genes = [f"Gene {i+1}" for i in range(nr)]
    groups = [f"Cluster {j+1}" for j in range(nc)]
    color = r.uniform(-1, 3, (nr, nc))
    size = r.uniform(0, 100, (nr, nc))
    return genes, groups, color, size


# ------------------------------------------------------------- bubble heatmap
def bubble_heatmap(color=None, size=None, *, row_labels=None, col_labels=None,
                  cmap="RdBu_r", color_label="Value", size_label="Size (%)",
                  palette=None, save_path=None, figsize=(7.4, 5.4)):
    """Bubble/dot heatmap: a grid where each cell is a dot; color encodes one
    value and dot area encodes a second value.

    when_to_use: two quantities per (row, col) at once — e.g. effect size (color)
    and significance/abundance (size). Common for marker-gene panels and
    enrichment dot plots. Legends for color (colorbar) and size drawn outside.
    """
    style.apply_style()
    if color is None:
        rows, cols, color, size = _example_dot()
        row_labels = row_labels or rows
        col_labels = col_labels or cols
    nr, nc = color.shape
    row_labels = row_labels or [f"R{i+1}" for i in range(nr)]
    col_labels = col_labels or [f"C{j+1}" for j in range(nc)]
    xx, yy = np.meshgrid(np.arange(nc), np.arange(nr))
    smax = np.nanmax(size) if size is not None else 1.0
    sizes = (size / smax) * 300 + 10 if size is not None else np.full(color.size, 120)
    fig, ax = plt.subplots(figsize=figsize)
    sc = ax.scatter(xx.ravel(), yy.ravel(), c=color.ravel(), s=sizes.ravel(),
                    cmap=cmap, edgecolors="#666666", linewidths=0.4,
                    vmin=np.nanmin(color), vmax=np.nanmax(color))
    ax.set_xticks(range(nc)); ax.set_xticklabels(col_labels, rotation=45, ha="right")
    ax.set_yticks(range(nr)); ax.set_yticklabels(row_labels)
    ax.set_xlim(-0.6, nc - 0.4); ax.set_ylim(-0.6, nr - 0.4)
    ax.invert_yaxis()
    ax.set_axisbelow(True)
    ax.grid(True, color="#EEEEEE", lw=0.6)
    style.despine(ax, top=True, right=True, left=False, bottom=False)
    cb = fig.colorbar(sc, ax=ax, fraction=0.045, pad=0.03)
    cb.set_label(color_label)
    # size legend
    handles = []
    for frac in [0.25, 0.5, 1.0]:
        handles.append(ax.scatter([], [], s=frac * 300 + 10, color="#999999",
                                   edgecolors="#666666"))
    leg = ax.legend(handles, [f"{int(frac*smax)}" for frac in [0.25, 0.5, 1.0]],
                    title=size_label, loc="center left", bbox_to_anchor=(1.24, 0.5),
                    frameon=False, labelspacing=1.4, borderpad=1.0)
    fig.subplots_adjust(left=0.13, right=0.76, top=0.96, bottom=0.20)
    if save_path:
        return fig, ax, style.save_and_qa(fig, save_path, run_qa=False)
    return fig, ax


def heatmap_dotplot(color=None, size=None, *, row_labels=None, col_labels=None,
                   cmap="Reds", color_label="Mean expression",
                   size_label="% cells", save_path=None, figsize=(6.8, 5.4)):
    """scRNA-style marker dot plot: color = mean expression, size = % expressing.

    when_to_use: single-cell / flow marker panels — show, per gene x cluster,
    both the average level (color) and the fraction of cells expressing (size).
    A specialization of bubble_heatmap with sequential colormap.
    """
    style.apply_style()
    if color is None:
        rows, cols, color, size = _example_dot()
        color = np.clip(color, 0, None)
        row_labels = row_labels or rows
        col_labels = col_labels or cols
    return bubble_heatmap(color, size, row_labels=row_labels, col_labels=col_labels,
                          cmap=cmap, color_label=color_label, size_label=size_label,
                          save_path=save_path, figsize=figsize)


# ---------------------------------------------------------- time-series heatmap
def timeseries_heatmap(df=None, *, cmap="viridis", value_label="Z-score",
                      xlabel="Time", ylabel="", save_path=None, figsize=(7.2, 5.2)):
    """Heatmap of features (rows) across ordered timepoints (columns).

    when_to_use: temporal expression/abundance dynamics for many features at
    once — rows optionally pre-clustered by trajectory. Sequential/diverging
    colormap; a single colorbar. Not for unordered categorical columns.
    """
    style.apply_style()
    if df is None:
        r = style.rng(42)
        genes = [f"Gene {i+1}" for i in range(14)]
        times = [f"{t}h" for t in [0, 2, 4, 8, 12, 24, 48]]
        base = np.linspace(0, np.pi, len(times))
        mat = np.array([np.sin(base + r.uniform(0, np.pi)) * r.uniform(0.5, 1.5)
                        for _ in genes])
        df = pd.DataFrame(mat, index=genes, columns=times)
    mat = df.to_numpy(float)
    fig, ax = plt.subplots(figsize=figsize)
    im = ax.imshow(mat, aspect="auto", cmap=cmap, interpolation="nearest")
    ax.set_xticks(range(df.shape[1])); ax.set_xticklabels(df.columns)
    ax.set_yticks(range(df.shape[0])); ax.set_yticklabels(df.index)
    ax.set_xlabel(xlabel)
    if ylabel:
        ax.set_ylabel(ylabel)
    cb = fig.colorbar(im, ax=ax, fraction=0.045, pad=0.03)
    cb.set_label(value_label)
    fig.subplots_adjust(left=0.16, right=0.86, top=0.96, bottom=0.10)
    if save_path:
        return fig, ax, style.save_and_qa(fig, save_path, run_qa=False)
    return fig, ax


def annotated_heatmap(df=None, *, cmap="RdBu_r", annotate=False, value_label="Value",
                     save_path=None, figsize=(7.0, 5.4)):
    """Matrix heatmap with optional per-cell numeric annotations.

    when_to_use: general matrix (correlation, distance, expression) where exact
    values are useful in-cell. For large matrices set annotate=False.
    """
    style.apply_style()
    if df is None:
        df = _example_matrix()
    mat = df.to_numpy(float)
    fig, ax = plt.subplots(figsize=figsize)
    vmax = np.nanmax(np.abs(mat))
    im = ax.imshow(mat, aspect="auto", cmap=cmap, vmin=-vmax, vmax=vmax)
    ax.set_xticks(range(df.shape[1])); ax.set_xticklabels(df.columns, rotation=45,
                                                          ha="right")
    ax.set_yticks(range(df.shape[0])); ax.set_yticklabels(df.index)
    if annotate:
        for i in range(mat.shape[0]):
            for j in range(mat.shape[1]):
                ax.text(j, i, f"{mat[i, j]:.1f}", ha="center", va="center",
                        fontsize=7,
                        color="white" if abs(mat[i, j]) > vmax * 0.5 else "#222222")
    cb = fig.colorbar(im, ax=ax, fraction=0.045, pad=0.03)
    cb.set_label(value_label)
    fig.subplots_adjust(left=0.14, right=0.85, top=0.96, bottom=0.18)
    if save_path:
        return fig, ax, style.save_and_qa(fig, save_path, run_qa=False)
    return fig, ax


def polar_heatmap(mat=None, *, cmap="magma", value_label="Value", save_path=None,
                 figsize=(6.2, 5.6)):
    """Polar (radial) heatmap: matrix drawn on concentric rings x angular sectors.

    when_to_use: cyclic/circular structure — genomic bins around a circular
    chromosome, circadian time, or angular data. Rings = radial variable,
    sectors = angular variable.
    """
    style.apply_style()
    if mat is None:
        r = style.rng(42)
        mat = r.uniform(0, 1, (6, 24))  # 6 rings x 24 sectors
    nr, nc = mat.shape
    theta = np.linspace(0, 2 * np.pi, nc + 1)
    radii = np.linspace(0.3, 1.0, nr + 1)
    fig, ax = plt.subplots(figsize=figsize, subplot_kw=dict(projection="polar"))
    T, R = np.meshgrid(theta, radii)
    pc = ax.pcolormesh(T, R, mat, cmap=cmap, shading="flat")
    ax.set_yticklabels([])
    ax.set_xticks(np.linspace(0, 2 * np.pi, 8, endpoint=False))
    ax.set_xticklabels([f"{int(a)}°" for a in np.linspace(0, 360, 8, endpoint=False)])
    ax.grid(False)
    cb = fig.colorbar(pc, ax=ax, fraction=0.045, pad=0.10)
    cb.set_label(value_label)
    fig.subplots_adjust(left=0.02, right=0.86, top=0.95, bottom=0.05)
    if save_path:
        return fig, ax, style.save_and_qa(fig, save_path, run_qa=False)
    return fig, ax


# --------------------------------------------------------------------- TEMPLATES
def chromosome_ideogram(df=None, *, save_path=None, **kwargs):
    """TEMPLATE — chromosome ideogram / karyotype with cytobands and feature marks.

    when_to_use: map genes/variants/peaks onto chromosome coordinates (genomic
    location plots). recommended_lib: `pycytoband`+matplotlib, or draw cytobands
    as rounded rectangles (Giemsa color map) + scatter for features.
    data_shape: cytoband table (chrom, start, end, band, stain) + feature table
    (chrom, pos, label).
    """
    raise NotImplementedError(
        "chromosome_ideogram is a template — draw cytoband rectangles per "
        "chromosome then overlay features; see docstring.")


def plasmid_map(df=None, *, save_path=None, **kwargs):
    """TEMPLATE — circular plasmid / vector map with feature arcs and arrows.

    when_to_use: annotate a circular DNA construct (ori, resistance, promoters,
    CDS) with directional arcs. recommended_lib: `pycirclize` (Circos features)
    or matplotlib Wedge/FancyArrow on a polar axis.
    data_shape: DataFrame(feature, start, end, strand, kind); total length.
    """
    raise NotImplementedError(
        "plasmid_map is a template — use pycirclize or polar Wedge/arrows around "
        "a ring; see docstring.")


def phylo_tree(df=None, *, save_path=None, **kwargs):
    """TEMPLATE — phylogenetic / evolution tree (dendrogram with support values).

    when_to_use: evolutionary relationships or hierarchical clustering trees.
    recommended_lib: `Bio.Phylo` (Biopython) + matplotlib, `ete3`, or
    scipy.cluster.hierarchy.dendrogram for clustering trees.
    data_shape: Newick string / linkage matrix.
    """
    raise NotImplementedError(
        "phylo_tree is a template — render via Bio.Phylo.draw or scipy "
        "dendrogram; see docstring.")


def sequence_logo(df=None, *, save_path=None, **kwargs):
    """TEMPLATE — sequence logo (per-position residue frequency, height = bits).

    when_to_use: motif / conservation across aligned sequences (DNA/protein).
    recommended_lib: `logomaker` (matplotlib-native). data_shape: position x
    residue probability/count matrix. Skeleton: logomaker.Logo(prob_matrix).
    """
    raise NotImplementedError(
        "sequence_logo is a template — use logomaker.Logo(matrix); see docstring.")


def sequence_matrix(df=None, *, save_path=None, **kwargs):
    """TEMPLATE — sequence-alignment matrix (residues as a colored character grid).

    when_to_use: show a multiple-sequence alignment with per-residue coloring.
    recommended_lib: matplotlib text grid + color map by residue class, or
    `pyMSAviz`. data_shape: list of aligned sequences (equal length).
    """
    raise NotImplementedError(
        "sequence_matrix is a template — draw a colored character grid or use "
        "pyMSAviz; see docstring.")


def anatomical_map(df=None, *, save_path=None, **kwargs):
    """TEMPLATE — anatomical map: values painted onto organ/body-region shapes.

    when_to_use: tissue-level quantities on an anatomical schematic (expression
    across organs, lesion burden). recommended_lib: `gganatogram` (R), or
    matplotlib PolyCollection over SVG-derived region paths.
    data_shape: DataFrame(region, value) + region polygon paths.
    """
    raise NotImplementedError(
        "anatomical_map is a template — fill region polygons by value; see "
        "docstring.")


# --------------------------------------------------------------------- __main__
if __name__ == "__main__":
    import os
    outdir = "/workspace/preset_dev/previews"
    os.makedirs(outdir, exist_ok=True)
    demos = [
        ("bubble_heatmap_demo", lambda p: bubble_heatmap(save_path=p)),
        ("heatmap_dotplot_demo", lambda p: heatmap_dotplot(save_path=p)),
        ("timeseries_heatmap_demo", lambda p: timeseries_heatmap(save_path=p)),
        ("annotated_heatmap_demo", lambda p: annotated_heatmap(annotate=True, save_path=p)),
        ("polar_heatmap_demo", lambda p: polar_heatmap(save_path=p)),
    ]
    for name, fn in demos:
        r = fn(os.path.join(outdir, name))
        qa = r[2]
        print(f"{name} QA: {qa['_qa_ok']} {qa['_qa_issues']}")
        plt.close("all")
    print("done")
