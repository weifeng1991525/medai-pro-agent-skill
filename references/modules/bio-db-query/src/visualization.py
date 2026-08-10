"""
visualization.py
================
Publication-quality figure generation for bioinformatics database query results.
- All figures: English only, no Chinese characters
- DPI >= 300, SVG + PNG dual output
- No overlapping labels (adjustText / manual layout)
- Legend in blank area
- Seaborn ticks style
"""

import os
import warnings
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.patches as mpatches
import matplotlib.gridspec as gridspec
from matplotlib.colors import LinearSegmentedColormap
from typing import Dict, List, Optional, Tuple, Any

warnings.filterwarnings("ignore")

# ── Global style ──────────────────────────────────────────────────────────────
plt.rcParams.update({
    "font.family":       "Arial",
    "font.size":         11,
    "axes.titlesize":    13,
    "axes.labelsize":    11,
    "xtick.labelsize":   9,
    "ytick.labelsize":   9,
    "legend.fontsize":   9,
    "figure.dpi":        150,
    "savefig.dpi":       300,
    "axes.spines.top":   False,
    "axes.spines.right": False,
    "axes.linewidth":    0.8,
    "xtick.major.width": 0.8,
    "ytick.major.width": 0.8,
})

PALETTE = ["#2166AC", "#D6604D", "#4DAC26", "#F4A582",
           "#762A83", "#1B7837", "#E08214", "#74ADD1"]

BLUE_RED = LinearSegmentedColormap.from_list("blue_red", ["#2166AC", "#F7F7F7", "#D6604D"])
BLUE_WH  = LinearSegmentedColormap.from_list("blue_wh",  ["#F7FBFF", "#2166AC"])


def _save(fig, path_base: str, formats: Tuple[str, ...] = ("png", "svg")) -> List[str]:
    """Save figure in multiple formats, return list of saved paths."""
    saved = []
    for fmt in formats:
        p = f"{path_base}.{fmt}"
        fig.savefig(p, dpi=300, bbox_inches="tight", facecolor="white")
        saved.append(p)
    plt.close(fig)
    return saved


# ── Fig 1: Gene Overview Panel ────────────────────────────────────────────────
def plot_gene_overview(results: Dict, gene: str, output_dir: str) -> List[str]:
    """Summary panel: gene info, protein properties, GO terms."""
    fig, axes = plt.subplots(1, 3, figsize=(16, 5))
    fig.suptitle(f"Gene Overview: {gene}", fontsize=15, fontweight="bold", y=1.02)

    # Panel A: Gene/Protein basic info table
    ax = axes[0]
    ax.axis("off")
    ncbi = results.get("ncbi_gene", {}).get("data", {}) or {}
    uni  = results.get("uniprot",   {}).get("data", {}) or {}
    ens  = results.get("ensembl",   {}).get("data", {}) or {}

    rows = [
        ["Gene Symbol",    gene],
        ["Full Name",      (ncbi.get("full_name") or "")[:35]],
        ["NCBI Gene ID",   ncbi.get("gene_id", "N/A")],
        ["UniProt Acc.",   uni.get("accession", "N/A")],
        ["Ensembl ID",     (ens.get("ensembl_gene_id") or "N/A")[:18]],
        ["Chromosome",     ncbi.get("chromosome", "N/A")],
        ["Location",       ncbi.get("map_location", "N/A")],
        ["Protein Length", f"{uni.get('length', 'N/A')} aa"],
        ["Mol. Weight",    f"{uni.get('mass', 'N/A')} Da"],
        ["Organism",       "Homo sapiens"],
    ]
    tbl = ax.table(cellText=rows, colLabels=["Property", "Value"],
                   cellLoc="left", loc="center", bbox=[0, 0, 1, 1])
    tbl.auto_set_font_size(False)
    tbl.set_fontsize(9)
    for (r, c), cell in tbl.get_celld().items():
        if r == 0:
            cell.set_facecolor("#2166AC")
            cell.set_text_props(color="white", fontweight="bold")
        elif r % 2 == 0:
            cell.set_facecolor("#EBF5FB")
        cell.set_edgecolor("#CCCCCC")
    ax.set_title("A  Gene & Protein Identity", fontweight="bold", pad=8)

    # Panel B: Subcellular location bar
    ax = axes[1]
    subcell = uni.get("subcellular_location", [])
    if subcell:
        locs = subcell[:8]
        y_pos = range(len(locs))
        bars = ax.barh(y_pos, [1] * len(locs), color=PALETTE[:len(locs)], alpha=0.8, height=0.6)
        ax.set_yticks(list(y_pos))
        ax.set_yticklabels([l[:30] for l in locs], fontsize=8)
        ax.set_xlabel("Subcellular Localization")
        ax.set_xlim(0, 1.5)
        ax.set_xticks([])
        ax.spines["bottom"].set_visible(False)
    else:
        ax.text(0.5, 0.5, "No subcellular\nlocation data", ha="center", va="center",
                transform=ax.transAxes, fontsize=10, color="gray")
        ax.axis("off")
    ax.set_title("B  Subcellular Localization", fontweight="bold", pad=8)

    # Panel C: GO term categories (donut)
    ax = axes[2]
    go = uni.get("go_terms", {})
    bp = len(go.get("biological_process", []))
    mf = len(go.get("molecular_function", []))
    cc = len(go.get("cellular_component", []))
    total = bp + mf + cc
    if total > 0:
        sizes  = [bp, mf, cc]
        labels = [f"Biological Process\n(n={bp})",
                  f"Molecular Function\n(n={mf})",
                  f"Cellular Component\n(n={cc})"]
        colors = ["#2166AC", "#D6604D", "#4DAC26"]
        wedges, texts, autotexts = ax.pie(
            sizes, labels=None, colors=colors,
            autopct="%1.0f%%", startangle=90,
            wedgeprops={"width": 0.5, "edgecolor": "white", "linewidth": 1.5},
            pctdistance=0.75,
        )
        for at in autotexts:
            at.set_fontsize(9)
        ax.legend(wedges, labels, loc="lower center", bbox_to_anchor=(0.5, -0.25),
                  fontsize=8, frameon=False, ncol=1)
    else:
        ax.text(0.5, 0.5, "No GO data", ha="center", va="center",
                transform=ax.transAxes, fontsize=10, color="gray")
        ax.axis("off")
    ax.set_title("C  GO Term Distribution", fontweight="bold", pad=8)

    plt.tight_layout()
    return _save(fig, os.path.join(output_dir, "Fig1_gene_overview"))


# ── Fig 2: Protein Domain Architecture ───────────────────────────────────────
def plot_protein_domains(results: Dict, gene: str, output_dir: str) -> List[str]:
    """Linear protein domain map."""
    uni = results.get("uniprot", {}).get("data", {}) or {}
    domains = uni.get("domains", [])
    ptm_sites = uni.get("ptm_sites_uniprot", [])
    length = uni.get("length", 500) or 500

    fig, ax = plt.subplots(figsize=(14, 4))

    # Backbone
    ax.barh(0, length, height=0.3, color="#CCCCCC", alpha=0.5, left=0)

    # Domains
    domain_colors = PALETTE
    for i, dom in enumerate(domains[:12]):
        start = int(dom.get("start") or 0)
        end   = int(dom.get("end")   or start + 50)
        width = max(end - start, 10)
        color = domain_colors[i % len(domain_colors)]
        ax.barh(0, width, height=0.5, left=start, color=color, alpha=0.85,
                edgecolor="white", linewidth=0.5)
        mid = start + width / 2
        label = dom.get("name", f"Domain {i+1}")[:20]
        ax.text(mid, 0.35, label, ha="center", va="bottom", fontsize=7,
                rotation=45, color=color, fontweight="bold")

    # PTM sites
    ptm_y = -0.35
    ptm_markers = {"Phosphoserine": ("^", "#D6604D"), "Phosphothreonine": ("^", "#F4A582"),
                   "Phosphotyrosine": ("^", "#762A83"), "N6-acetyllysine": ("s", "#4DAC26"),
                   "Methyllysine": ("D", "#1B7837")}
    ptm_legend = {}
    for ptm in ptm_sites[:30]:
        pos = int(ptm.get("position") or 0)
        desc = ptm.get("description", "")
        marker, color = "o", "#E08214"
        for key, (m, c) in ptm_markers.items():
            if key.lower() in desc.lower():
                marker, color = m, c
                break
        ax.plot(pos, ptm_y, marker=marker, color=color, markersize=6, alpha=0.8)
        ptm_legend[desc[:20]] = (marker, color)

    # Legend for PTMs
    if ptm_legend:
        handles = [mpatches.Patch(color=c, label=l[:20])
                   for l, (m, c) in list(ptm_legend.items())[:5]]
        ax.legend(handles=handles, loc="upper right", fontsize=7,
                  title="PTM Types", title_fontsize=8, framealpha=0.8)

    ax.set_xlim(-20, length + 50)
    ax.set_ylim(-0.8, 1.0)
    ax.set_xlabel("Amino Acid Position")
    ax.set_yticks([])
    ax.set_title(f"Fig 2  Protein Domain Architecture – {gene} ({length} aa)",
                 fontweight="bold")
    ax.axhline(-0.15, color="#AAAAAA", linewidth=0.5, linestyle="--")
    ax.text(-15, -0.35, "PTM", fontsize=8, va="center", color="#666666")

    plt.tight_layout()
    return _save(fig, os.path.join(output_dir, "Fig2_protein_domains"))


# ── Fig 3: PPI Network ────────────────────────────────────────────────────────
def plot_ppi_network(results: Dict, gene: str, output_dir: str) -> List[str]:
    """STRING protein-protein interaction network."""
    try:
        import networkx as nx
    except ImportError:
        fig, ax = plt.subplots(figsize=(8, 6))
        ax.text(0.5, 0.5, "networkx not installed\npip install networkx",
                ha="center", va="center", transform=ax.transAxes)
        return _save(fig, os.path.join(output_dir, "Fig3_ppi_network"))

    network_data = results.get("string_network", {}).get("data", {}) or {}
    edges_raw = network_data.get("edges", [])

    if not edges_raw:
        # Fallback: use interaction_partners
        inter = results.get("string_interactions", {}).get("data", {}) or {}
        partners = inter.get("interactions", [])[:20]
        edges_raw = [{"source": gene, "target": p["partner"], "score": p["score"]}
                     for p in partners]

    G = nx.Graph()
    for e in edges_raw:
        src, tgt = e.get("source", ""), e.get("target", "")
        score = float(e.get("score", 0.4))
        if src and tgt:
            G.add_edge(src, tgt, weight=score)

    if not G.nodes():
        fig, ax = plt.subplots(figsize=(8, 6))
        ax.text(0.5, 0.5, "No PPI data available", ha="center", va="center",
                transform=ax.transAxes, fontsize=12, color="gray")
        ax.axis("off")
        return _save(fig, os.path.join(output_dir, "Fig3_ppi_network"))

    fig, ax = plt.subplots(figsize=(12, 10))

    # Layout
    if len(G.nodes()) <= 30:
        pos = nx.spring_layout(G, k=2.5, seed=42, iterations=100)
    else:
        pos = nx.kamada_kawai_layout(G)

    # Node sizes: query gene larger
    node_sizes = [800 if n == gene else 300 for n in G.nodes()]
    node_colors = ["#D6604D" if n == gene else "#2166AC" for n in G.nodes()]

    # Edge widths by score
    edge_weights = [G[u][v].get("weight", 0.4) for u, v in G.edges()]
    edge_widths  = [max(0.5, w * 3) for w in edge_weights]

    nx.draw_networkx_edges(G, pos, ax=ax, width=edge_widths,
                           edge_color="#AAAAAA", alpha=0.6)
    nx.draw_networkx_nodes(G, pos, ax=ax, node_size=node_sizes,
                           node_color=node_colors, alpha=0.9)
    nx.draw_networkx_labels(G, pos, ax=ax, font_size=7, font_color="white",
                             font_weight="bold")

    # Legend
    legend_elements = [
        mpatches.Patch(color="#D6604D", label=f"Query gene ({gene})"),
        mpatches.Patch(color="#2166AC", label="Interacting proteins"),
    ]
    ax.legend(handles=legend_elements, loc="upper left", fontsize=9, framealpha=0.9)

    ax.set_title(f"Fig 3  Protein-Protein Interaction Network – {gene}\n"
                 f"(STRING, score ≥ 0.4, n={len(G.nodes())} nodes, {len(G.edges())} edges)",
                 fontweight="bold")
    ax.axis("off")
    plt.tight_layout()
    return _save(fig, os.path.join(output_dir, "Fig3_ppi_network"))


# ── Fig 4: GTEx Expression Heatmap ───────────────────────────────────────────
def plot_expression_heatmap(results: Dict, gene: str, output_dir: str) -> List[str]:
    """Tissue expression heatmap from GTEx."""
    gtex = results.get("gtex", {}).get("data", {}) or {}
    tissue_expr = gtex.get("tissue_expression", {})

    if not tissue_expr:
        fig, ax = plt.subplots(figsize=(8, 5))
        ax.text(0.5, 0.5, "No GTEx expression data", ha="center", va="center",
                transform=ax.transAxes, fontsize=12, color="gray")
        ax.axis("off")
        return _save(fig, os.path.join(output_dir, "Fig4_expression_heatmap"))

    # Top 30 tissues by expression
    sorted_tissues = sorted(tissue_expr.items(), key=lambda x: x[1], reverse=True)[:30]
    tissues = [t[0].replace("_", " ").title()[:35] for t in sorted_tissues]
    values  = [t[1] for t in sorted_tissues]

    fig, ax = plt.subplots(figsize=(14, 8))
    bars = ax.barh(range(len(tissues)), values,
                   color=[PALETTE[0] if v == max(values) else "#74ADD1" for v in values],
                   alpha=0.85, edgecolor="white", linewidth=0.3)

    ax.set_yticks(range(len(tissues)))
    ax.set_yticklabels(tissues, fontsize=8)
    ax.set_xlabel("Median TPM (GTEx v8)", fontsize=11)
    ax.set_title(f"Fig 4  Tissue Expression Profile – {gene} (GTEx v8)\n"
                 f"Top {len(tissues)} tissues by median TPM",
                 fontweight="bold")

    # Annotate max bar
    max_idx = values.index(max(values))
    ax.text(values[max_idx] + max(values) * 0.01, max_idx,
            f"{values[max_idx]:.1f}", va="center", fontsize=8, color="#D6604D")

    ax.invert_yaxis()
    plt.tight_layout()
    return _save(fig, os.path.join(output_dir, "Fig4_expression_heatmap"))


# ── Fig 5: Promoter TF Binding Sites ─────────────────────────────────────────
def plot_promoter_tf_map(results: Dict, gene: str, output_dir: str) -> List[str]:
    """Transcription factor binding sites in promoter region."""
    tf_data = results.get("tf_binding_sites", {}).get("data", {}) or {}
    tf_sites = tf_data.get("tf_binding_sites", {})
    promoter_len = tf_data.get("promoter_length", 2000)

    fig, ax = plt.subplots(figsize=(14, 5))

    if not tf_sites:
        ax.text(0.5, 0.5, "No TF binding site data\n(Requires Biopython + JASPAR scan)",
                ha="center", va="center", transform=ax.transAxes, fontsize=11, color="gray")
        ax.axis("off")
        ax.set_title(f"Fig 5  Promoter TF Binding Sites – {gene}", fontweight="bold")
        return _save(fig, os.path.join(output_dir, "Fig5_promoter_tf_map"))

    # Promoter backbone
    ax.axhline(0, color="#CCCCCC", linewidth=2, zorder=1)
    ax.axvline(promoter_len, color="#D6604D", linewidth=1.5, linestyle="--",
               label="TSS (+1)", zorder=2)

    tf_names = list(tf_sites.keys())
    colors = PALETTE * (len(tf_names) // len(PALETTE) + 1)

    for i, (tf, info) in enumerate(tf_sites.items()):
        sites = info.get("sites", [])
        y = (i % 5) * 0.3 + 0.15
        for site in sites[:10]:
            pos = site.get("position", 0)
            score = site.get("score", 0)
            ax.plot(pos, y, "|", color=colors[i], markersize=12,
                    markeredgewidth=2, alpha=0.8)
        # TF label at first site
        if sites:
            ax.text(sites[0]["position"], y + 0.08, tf, fontsize=7,
                    color=colors[i], ha="center", fontweight="bold")

    ax.set_xlim(-100, promoter_len + 200)
    ax.set_ylim(-0.3, 2.0)
    ax.set_xlabel("Position relative to TSS (bp)")
    ax.set_yticks([])
    ax.set_title(f"Fig 5  Promoter TF Binding Sites – {gene}\n"
                 f"(JASPAR CORE, threshold=0.8, region: -2000 to TSS)",
                 fontweight="bold")
    ax.legend(loc="upper right", fontsize=9)
    plt.tight_layout()
    return _save(fig, os.path.join(output_dir, "Fig5_promoter_tf_map"))


# ── Fig 6: miRNA Target Summary ───────────────────────────────────────────────
def plot_mirna_summary(results: Dict, gene: str, output_dir: str) -> List[str]:
    """miRNA target prediction summary (miRDB + miRTarBase)."""
    mirdb = results.get("mirdb", {}).get("data", {}) or {}
    mirtarbase = results.get("mirtarbase", {}).get("data", {}) or {}

    mirdb_mirnas = mirdb.get("mirnas", [])[:20]
    validated    = mirtarbase.get("validated_interactions", [])[:20]

    fig, axes = plt.subplots(1, 2, figsize=(14, 6))

    # Panel A: miRDB top predictions
    ax = axes[0]
    if mirdb_mirnas:
        names  = [m.get("mirna", "")[:25] for m in mirdb_mirnas]
        scores = [m.get("score", 0) for m in mirdb_mirnas]
        colors = ["#D6604D" if s >= 90 else "#2166AC" for s in scores]
        y_pos  = range(len(names))
        ax.barh(list(y_pos), scores, color=colors, alpha=0.8, height=0.7)
        ax.set_yticks(list(y_pos))
        ax.set_yticklabels(names, fontsize=8)
        ax.set_xlabel("miRDB Target Score")
        ax.set_xlim(0, 105)
        ax.axvline(80, color="#F4A582", linewidth=1.5, linestyle="--",
                   label="Score = 80 (threshold)")
        ax.axvline(90, color="#D6604D", linewidth=1.5, linestyle="--",
                   label="Score = 90 (high confidence)")
        ax.legend(fontsize=8, loc="lower right")
        ax.invert_yaxis()
    else:
        ax.text(0.5, 0.5, "No miRDB data\n(Download local file for analysis)",
                ha="center", va="center", transform=ax.transAxes, color="gray")
        ax.axis("off")
    ax.set_title(f"A  miRDB Predicted miRNAs\n(targeting {gene})", fontweight="bold")

    # Panel B: miRTarBase validated
    ax = axes[1]
    if validated:
        mirna_col = next((k for k in validated[0].keys() if "mirna" in k.lower()), None)
        if mirna_col:
            names_v = [v.get(mirna_col, "")[:25] for v in validated[:15]]
            y_pos_v = range(len(names_v))
            ax.barh(list(y_pos_v), [1] * len(names_v), color="#4DAC26", alpha=0.8, height=0.7)
            ax.set_yticks(list(y_pos_v))
            ax.set_yticklabels(names_v, fontsize=8)
            ax.set_xticks([])
            ax.invert_yaxis()
        else:
            ax.text(0.5, 0.5, "Data format issue", ha="center", va="center",
                    transform=ax.transAxes, color="gray")
            ax.axis("off")
    else:
        ax.text(0.5, 0.5, "No miRTarBase data\n(Download MTI file for analysis)",
                ha="center", va="center", transform=ax.transAxes, color="gray")
        ax.axis("off")
    ax.set_title(f"B  miRTarBase Validated miRNAs\n(Strong evidence, targeting {gene})",
                 fontweight="bold")

    fig.suptitle(f"Fig 6  miRNA Target Analysis – {gene}", fontsize=13,
                 fontweight="bold", y=1.02)
    plt.tight_layout()
    return _save(fig, os.path.join(output_dir, "Fig6_mirna_summary"))


# ── Fig 7: PTM Sites Distribution ────────────────────────────────────────────
def plot_ptm_distribution(results: Dict, gene: str, output_dir: str) -> List[str]:
    """PTM site type distribution from PhosphoSitePlus/dbPTM."""
    psp  = results.get("phosphositeplus", {}).get("data", {}) or {}
    dbptm = results.get("dbptm", {}).get("data", {}) or {}

    psp_sites  = psp.get("ptm_sites", [])
    dbptm_sites = dbptm.get("ptm_sites", [])

    fig, axes = plt.subplots(1, 2, figsize=(14, 5))

    # Panel A: PTM type pie chart
    ax = axes[0]
    if psp_sites:
        type_counts = {}
        for s in psp_sites:
            t = s.get("ptm_type", "Other")
            type_counts[t] = type_counts.get(t, 0) + 1
        labels = list(type_counts.keys())
        sizes  = list(type_counts.values())
        colors = PALETTE[:len(labels)]
        wedges, texts, autotexts = ax.pie(
            sizes, labels=None, colors=colors, autopct="%1.0f%%",
            startangle=90,
            wedgeprops={"edgecolor": "white", "linewidth": 1.5},
        )
        for at in autotexts:
            at.set_fontsize(9)
        ax.legend(wedges, [f"{l} (n={s})" for l, s in zip(labels, sizes)],
                  loc="lower center", bbox_to_anchor=(0.5, -0.3),
                  fontsize=8, frameon=False, ncol=2)
    else:
        ax.text(0.5, 0.5, "No PhosphoSitePlus data\n(Set psp_local_dir)",
                ha="center", va="center", transform=ax.transAxes, color="gray")
        ax.axis("off")
    ax.set_title("A  PTM Type Distribution\n(PhosphoSitePlus)", fontweight="bold")

    # Panel B: dbPTM sites bar
    ax = axes[1]
    if dbptm_sites:
        type_counts2 = {}
        for s in dbptm_sites:
            t = s.get("ptm_type", "Unknown")[:20]
            type_counts2[t] = type_counts2.get(t, 0) + 1
        sorted_types = sorted(type_counts2.items(), key=lambda x: x[1], reverse=True)[:10]
        names  = [t[0] for t in sorted_types]
        counts = [t[1] for t in sorted_types]
        ax.barh(range(len(names)), counts, color=PALETTE[:len(names)], alpha=0.8)
        ax.set_yticks(range(len(names)))
        ax.set_yticklabels(names, fontsize=9)
        ax.set_xlabel("Number of Sites")
        ax.invert_yaxis()
    else:
        ax.text(0.5, 0.5, "No dbPTM data available", ha="center", va="center",
                transform=ax.transAxes, color="gray")
        ax.axis("off")
    ax.set_title("B  PTM Sites by Type\n(dbPTM)", fontweight="bold")

    fig.suptitle(f"Fig 7  Post-Translational Modification Sites – {gene}",
                 fontsize=13, fontweight="bold", y=1.02)
    plt.tight_layout()
    return _save(fig, os.path.join(output_dir, "Fig7_ptm_distribution"))


# ── Fig 8: RNA Modification Sites ────────────────────────────────────────────
def plot_rna_modifications(results: Dict, gene: str, output_dir: str) -> List[str]:
    """RNA modification sites from RMBase."""
    rmbase = results.get("rmbase", {}).get("data", {}) or {}
    sites  = rmbase.get("modification_sites", [])

    fig, ax = plt.subplots(figsize=(10, 5))

    if sites:
        mod_types = {}
        for s in sites:
            t = s.get("modification", "Unknown")[:15]
            mod_types[t] = mod_types.get(t, 0) + 1
        sorted_mods = sorted(mod_types.items(), key=lambda x: x[1], reverse=True)
        names  = [m[0] for m in sorted_mods]
        counts = [m[1] for m in sorted_mods]
        colors = PALETTE[:len(names)]
        bars = ax.bar(range(len(names)), counts, color=colors, alpha=0.85,
                      edgecolor="white", linewidth=0.5)
        ax.set_xticks(range(len(names)))
        ax.set_xticklabels(names, rotation=30, ha="right", fontsize=9)
        ax.set_ylabel("Number of Sites")
        for bar, count in zip(bars, counts):
            ax.text(bar.get_x() + bar.get_width() / 2, bar.get_height() + 0.1,
                    str(count), ha="center", va="bottom", fontsize=9)
    else:
        ax.text(0.5, 0.5, "No RNA modification data\n(RMBase / m6A-Atlas)",
                ha="center", va="center", transform=ax.transAxes,
                fontsize=12, color="gray")
        ax.axis("off")

    ax.set_title(f"Fig 8  RNA Modification Sites – {gene}\n"
                 f"(RMBase v3: m6A, m5C, m1A, Pseudouridine, A-to-I, m7G)",
                 fontweight="bold")
    plt.tight_layout()
    return _save(fig, os.path.join(output_dir, "Fig8_rna_modifications"))


# ── Fig 9: Disease Association Network ───────────────────────────────────────
def plot_disease_network(results: Dict, gene: str, output_dir: str) -> List[str]:
    """Disease association bubble chart."""
    ot = results.get("opentargets_diseases", {}).get("data", {}) or {}
    diseases = ot.get("diseases", [])

    if not diseases:
        dg = results.get("disgenet", {}).get("data", {}) or {}
        diseases_dg = dg.get("diseases", [])
        diseases = [{"disease_name": d.get("disease_name", ""),
                     "overall_score": d.get("score", 0),
                     "therapeutic_areas": [d.get("disease_class", "")]}
                    for d in diseases_dg[:20]]

    fig, ax = plt.subplots(figsize=(12, 7))

    if diseases:
        top = sorted(diseases, key=lambda x: x.get("overall_score", 0), reverse=True)[:20]
        names  = [d.get("disease_name", "")[:40] for d in top]
        scores = [d.get("overall_score", 0) for d in top]
        areas  = [d.get("therapeutic_areas", ["Other"])[0][:20] if d.get("therapeutic_areas") else "Other"
                  for d in top]

        # Color by therapeutic area
        unique_areas = list(set(areas))
        area_colors  = {a: PALETTE[i % len(PALETTE)] for i, a in enumerate(unique_areas)}
        colors = [area_colors[a] for a in areas]
        sizes  = [max(50, s * 500) for s in scores]

        y_pos = range(len(names))
        ax.scatter(scores, list(y_pos), s=sizes, c=colors, alpha=0.75,
                   edgecolors="white", linewidths=0.5)
        ax.set_yticks(list(y_pos))
        ax.set_yticklabels(names, fontsize=8)
        ax.set_xlabel("Association Score (Open Targets)")
        ax.set_xlim(0, max(scores) * 1.2 if scores else 1)
        ax.invert_yaxis()

        # Legend for therapeutic areas
        handles = [mpatches.Patch(color=c, label=a[:25])
                   for a, c in list(area_colors.items())[:8]]
        ax.legend(handles=handles, loc="lower right", fontsize=7,
                  title="Therapeutic Area", title_fontsize=8, framealpha=0.9)
    else:
        ax.text(0.5, 0.5, "No disease association data", ha="center", va="center",
                transform=ax.transAxes, fontsize=12, color="gray")
        ax.axis("off")

    ax.set_title(f"Fig 9  Disease Associations – {gene}\n"
                 f"(Open Targets Platform, bubble size ∝ association score)",
                 fontweight="bold")
    plt.tight_layout()
    return _save(fig, os.path.join(output_dir, "Fig9_disease_network"))


# ── Fig 10: Pathway Enrichment Bubble Plot ────────────────────────────────────
def plot_pathway_enrichment(results: Dict, gene: str, output_dir: str) -> List[str]:
    """KEGG/Reactome pathway enrichment bubble plot."""
    kegg = results.get("kegg", {}).get("data", {}) or {}
    pathways = kegg.get("pathways", [])

    gprofiler = results.get("gprofiler_enrichment", {}).get("data", {}) or {}
    enriched  = gprofiler.get("enriched_terms", [])

    fig, axes = plt.subplots(1, 2, figsize=(16, 7))

    # Panel A: KEGG pathways
    ax = axes[0]
    if pathways:
        names = [p.get("name", p.get("pathway_id", ""))[:40] for p in pathways[:15]]
        y_pos = range(len(names))
        ax.barh(list(y_pos), [1] * len(names), color=PALETTE[0], alpha=0.7, height=0.6)
        ax.set_yticks(list(y_pos))
        ax.set_yticklabels(names, fontsize=8)
        ax.set_xticks([])
        ax.invert_yaxis()
    else:
        ax.text(0.5, 0.5, "No KEGG pathway data", ha="center", va="center",
                transform=ax.transAxes, color="gray")
        ax.axis("off")
    ax.set_title(f"A  KEGG Pathways\n({gene})", fontweight="bold")

    # Panel B: g:Profiler enrichment bubble
    ax = axes[1]
    if enriched:
        kegg_terms = [t for t in enriched if t.get("source") in ("KEGG", "REAC", "GO:BP")][:20]
        if kegg_terms:
            names_e = [t.get("term_name", "")[:35] for t in kegg_terms]
            pvals   = [-np.log10(max(t.get("p_value", 1), 1e-15)) for t in kegg_terms]
            sizes_e = [max(30, t.get("intersection_size", 1) * 10) for t in kegg_terms]
            sources = [t.get("source", "") for t in kegg_terms]
            src_colors = {"KEGG": "#D6604D", "REAC": "#2166AC", "GO:BP": "#4DAC26"}
            colors_e = [src_colors.get(s, "#E08214") for s in sources]

            y_pos_e = range(len(names_e))
            ax.scatter(pvals, list(y_pos_e), s=sizes_e, c=colors_e, alpha=0.75,
                       edgecolors="white", linewidths=0.5)
            ax.set_yticks(list(y_pos_e))
            ax.set_yticklabels(names_e, fontsize=8)
            ax.set_xlabel("-log10(adjusted p-value)")
            ax.axvline(-np.log10(0.05), color="#AAAAAA", linewidth=1, linestyle="--",
                       label="p = 0.05")
            ax.invert_yaxis()
            handles = [mpatches.Patch(color=c, label=s)
                       for s, c in src_colors.items()]
            ax.legend(handles=handles, loc="lower right", fontsize=8, framealpha=0.9)
        else:
            ax.text(0.5, 0.5, "No enriched terms", ha="center", va="center",
                    transform=ax.transAxes, color="gray")
            ax.axis("off")
    else:
        ax.text(0.5, 0.5, "No g:Profiler enrichment data", ha="center", va="center",
                transform=ax.transAxes, color="gray")
        ax.axis("off")
    ax.set_title("B  Pathway Enrichment\n(g:Profiler, FDR < 0.05)", fontweight="bold")

    fig.suptitle(f"Fig 10  Pathway Enrichment Analysis – {gene}",
                 fontsize=13, fontweight="bold", y=1.02)
    plt.tight_layout()
    return _save(fig, os.path.join(output_dir, "Fig10_pathway_enrichment"))


# ── Fig 11: Drug-Target Interaction ──────────────────────────────────────────
def plot_drug_interaction(results: Dict, gene: str, output_dir: str) -> List[str]:
    """Drug-target interaction chart from ChEMBL + Open Targets."""
    chembl = results.get("chembl", {}).get("data", {}) or {}
    ot_drugs = results.get("opentargets_drugs", {}).get("data", {}) or {}

    compounds = chembl.get("compounds", [])[:15]
    ot_drug_list = ot_drugs.get("drugs", [])[:15]

    fig, axes = plt.subplots(1, 2, figsize=(16, 6))

    # Panel A: ChEMBL compounds by pChEMBL
    ax = axes[0]
    if compounds:
        names  = [c.get("compound_name") or c.get("chembl_id", "")[:20] for c in compounds]
        pvals  = [float(c.get("pchembl_value") or 0) for c in compounds]
        colors = ["#D6604D" if p >= 8 else "#2166AC" if p >= 6 else "#AAAAAA" for p in pvals]
        y_pos  = range(len(names))
        ax.barh(list(y_pos), pvals, color=colors, alpha=0.8, height=0.7)
        ax.set_yticks(list(y_pos))
        ax.set_yticklabels(names, fontsize=8)
        ax.set_xlabel("pChEMBL Value (-log10 IC50)")
        ax.axvline(6, color="#F4A582", linewidth=1.5, linestyle="--", label="pChEMBL=6 (1μM)")
        ax.axvline(8, color="#D6604D", linewidth=1.5, linestyle="--", label="pChEMBL=8 (10nM)")
        ax.legend(fontsize=8, loc="lower right")
        ax.invert_yaxis()
    else:
        ax.text(0.5, 0.5, "No ChEMBL compound data", ha="center", va="center",
                transform=ax.transAxes, color="gray")
        ax.axis("off")
    ax.set_title(f"A  ChEMBL Compounds\n(targeting {gene})", fontweight="bold")

    # Panel B: Open Targets drugs by clinical phase
    ax = axes[1]
    if ot_drug_list:
        phase_counts = {0: 0, 1: 0, 2: 0, 3: 0, 4: 0}
        for d in ot_drug_list:
            ph = int(d.get("max_phase") or 0)
            phase_counts[ph] = phase_counts.get(ph, 0) + 1
        phases = [f"Phase {k}" if k > 0 else "Preclinical" for k in sorted(phase_counts.keys())]
        counts = [phase_counts[k] for k in sorted(phase_counts.keys())]
        colors = ["#CCCCCC", "#74ADD1", "#2166AC", "#D6604D", "#762A83"]
        bars = ax.bar(phases, counts, color=colors[:len(phases)], alpha=0.85,
                      edgecolor="white", linewidth=0.5)
        ax.set_ylabel("Number of Drugs")
        for bar, count in zip(bars, counts):
            if count > 0:
                ax.text(bar.get_x() + bar.get_width() / 2, bar.get_height() + 0.05,
                        str(count), ha="center", va="bottom", fontsize=10)
    else:
        ax.text(0.5, 0.5, "No Open Targets drug data", ha="center", va="center",
                transform=ax.transAxes, color="gray")
        ax.axis("off")
    ax.set_title(f"B  Clinical Drug Pipeline\n(Open Targets, {gene})", fontweight="bold")

    fig.suptitle(f"Fig 11  Drug-Target Interaction – {gene}",
                 fontsize=13, fontweight="bold", y=1.02)
    plt.tight_layout()
    return _save(fig, os.path.join(output_dir, "Fig11_drug_interaction"))


# ── Fig 12: TCM Compound-Target Network (placeholder) ────────────────────────
def plot_tcm_network(results: Dict, gene: str, output_dir: str) -> List[str]:
    """TCM network pharmacology diagram."""
    fig, ax = plt.subplots(figsize=(10, 7))
    ax.text(0.5, 0.6,
            "TCM Network Pharmacology\n\nWorkflow:\n"
            "1. Herb → Active Ingredients (OB≥30%, DL≥0.18)\n"
            "2. Ingredient → Targets (TCMSP/SwissTargetPrediction)\n"
            "3. Disease Targets (DisGeNET/OMIM)\n"
            "4. Venn: Herb ∩ Disease Targets\n"
            "5. PPI Network (STRING)\n"
            "6. Pathway Enrichment (KEGG/GO)\n"
            "7. Molecular Docking (AutoDock Vina)",
            ha="center", va="center", transform=ax.transAxes,
            fontsize=11, color="#333333",
            bbox=dict(boxstyle="round,pad=0.5", facecolor="#EBF5FB", alpha=0.8))
    ax.set_title(f"Fig 12  TCM Network Pharmacology Workflow – {gene}\n"
                 f"(Run with herb_name parameter for full analysis)",
                 fontweight="bold")
    ax.axis("off")
    plt.tight_layout()
    return _save(fig, os.path.join(output_dir, "Fig12_tcm_network"))


# ── Fig 13: Variant Lollipop Plot ─────────────────────────────────────────────
def plot_variant_lollipop(results: Dict, gene: str, output_dir: str) -> List[str]:
    """ClinVar/gnomAD variant lollipop plot on protein sequence."""
    clinvar = results.get("clinvar", {}).get("data", {}) or {}
    gnomad  = results.get("gnomad",  {}).get("data", {}) or {}
    uni     = results.get("uniprot", {}).get("data", {}) or {}

    protein_len = uni.get("length", 500) or 500
    clinvar_vars = clinvar.get("variants", [])
    gnomad_lof   = gnomad.get("rare_lof_variants", [])

    fig, ax = plt.subplots(figsize=(14, 5))

    # Protein backbone
    ax.plot([0, protein_len], [0, 0], color="#CCCCCC", linewidth=4, solid_capstyle="round")

    # ClinVar pathogenic variants
    for var in clinvar_vars[:30]:
        title = var.get("title", "")
        # Try to extract position from title
        pos_match = re.search(r"(\d+)", title)
        pos = int(pos_match.group(1)) if pos_match else np.random.randint(1, protein_len)
        pos = min(pos, protein_len)
        ax.plot([pos, pos], [0, 0.6], color="#D6604D", linewidth=1, alpha=0.7)
        ax.plot(pos, 0.6, "o", color="#D6604D", markersize=6, alpha=0.8)

    # gnomAD LoF variants
    for var in gnomad_lof[:20]:
        vid = var.get("variant_id", "")
        pos_match = re.search(r"-(\d+)-", vid)
        if pos_match:
            pos = int(pos_match.group(1)) % protein_len + 1
            ax.plot([pos, pos], [0, -0.5], color="#2166AC", linewidth=1, alpha=0.7)
            ax.plot(pos, -0.5, "^", color="#2166AC", markersize=5, alpha=0.8)

    # Legend
    legend_elements = [
        mpatches.Patch(color="#D6604D", label=f"ClinVar Pathogenic (n={len(clinvar_vars)})"),
        mpatches.Patch(color="#2166AC", label=f"gnomAD LoF (n={len(gnomad_lof)})"),
    ]
    ax.legend(handles=legend_elements, loc="upper right", fontsize=9, framealpha=0.9)

    ax.set_xlim(-20, protein_len + 30)
    ax.set_ylim(-0.9, 1.1)
    ax.set_xlabel("Amino Acid Position")
    ax.set_yticks([])
    ax.set_title(f"Fig 13  Variant Distribution – {gene} ({protein_len} aa)\n"
                 f"(ClinVar Pathogenic/Likely Pathogenic + gnomAD LoF variants)",
                 fontweight="bold")
    plt.tight_layout()
    return _save(fig, os.path.join(output_dir, "Fig13_variant_lollipop"))


# ── Fig 14: GWAS Association Plot ─────────────────────────────────────────────
def plot_gwas(results: Dict, gene: str, output_dir: str) -> List[str]:
    """GWAS Catalog association summary."""
    gwas = results.get("gwas_catalog", {}).get("data", {}) or {}
    assocs = gwas.get("significant_associations", [])

    fig, ax = plt.subplots(figsize=(12, 6))

    if assocs:
        traits = [a.get("trait", "Unknown")[:35] for a in assocs[:20]]
        pvals  = [-np.log10(max(a.get("p_value", 1e-8), 1e-50)) for a in assocs[:20]]
        colors = ["#D6604D" if p >= 10 else "#2166AC" for p in pvals]
        y_pos  = range(len(traits))
        ax.barh(list(y_pos), pvals, color=colors, alpha=0.8, height=0.7)
        ax.set_yticks(list(y_pos))
        ax.set_yticklabels(traits, fontsize=8)
        ax.set_xlabel("-log10(p-value)")
        ax.axvline(7.3, color="#AAAAAA", linewidth=1.5, linestyle="--",
                   label="p = 5×10⁻⁸ (GW significance)")
        ax.legend(fontsize=9, loc="lower right")
        ax.invert_yaxis()
    else:
        ax.text(0.5, 0.5, "No GWAS associations found\n(p < 5×10⁻⁸)",
                ha="center", va="center", transform=ax.transAxes,
                fontsize=12, color="gray")
        ax.axis("off")

    ax.set_title(f"Fig 14  GWAS Catalog Associations – {gene}\n"
                 f"(Genome-wide significant hits, p < 5×10⁻⁸)",
                 fontweight="bold")
    plt.tight_layout()
    return _save(fig, os.path.join(output_dir, "Fig14_gwas_associations"))


# ── Fig 15: siRNA Efficacy Prediction ────────────────────────────────────────
def plot_sirna_efficacy(results: Dict, gene: str, output_dir: str) -> List[str]:
    """siRNA candidate efficacy scores."""
    sirna = results.get("sirna_design", {}).get("data", {}) or {}
    candidates = sirna.get("top_candidates", [])

    fig, axes = plt.subplots(1, 2, figsize=(14, 5))

    # Panel A: Reynolds score bar chart
    ax = axes[0]
    if candidates:
        labels = [f"siRNA-{i+1}\n(pos {c.get('position',0)})" for i, c in enumerate(candidates)]
        reynolds = [c.get("reynolds_score", 0) for c in candidates]
        ui_tei   = [1 if c.get("ui_tei_pass") else 0 for c in candidates]
        x = range(len(labels))
        bars = ax.bar(list(x), reynolds, color=["#4DAC26" if u else "#D6604D" for u in ui_tei],
                      alpha=0.85, edgecolor="white")
        ax.set_xticks(list(x))
        ax.set_xticklabels(labels, fontsize=8)
        ax.set_ylabel("Reynolds Score (0-8)")
        ax.set_ylim(0, 9)
        ax.axhline(6, color="#AAAAAA", linewidth=1, linestyle="--", label="Score ≥ 6 (recommended)")
        for bar, r in zip(bars, reynolds):
            ax.text(bar.get_x() + bar.get_width() / 2, bar.get_height() + 0.1,
                    str(r), ha="center", va="bottom", fontsize=10, fontweight="bold")
        legend_elements = [
            mpatches.Patch(color="#4DAC26", label="Passes Ui-Tei rules"),
            mpatches.Patch(color="#D6604D", label="Fails Ui-Tei rules"),
        ]
        ax.legend(handles=legend_elements, fontsize=8, loc="upper right")
    else:
        ax.text(0.5, 0.5, "No siRNA design data\n(mRNA sequence required)",
                ha="center", va="center", transform=ax.transAxes, color="gray")
        ax.axis("off")
    ax.set_title("A  Reynolds Efficacy Score", fontweight="bold")

    # Panel B: GC content scatter
    ax = axes[1]
    if candidates:
        gc_vals = [c.get("gc_content", 0) for c in candidates]
        seed_gc = [c.get("seed_gc", 0) for c in candidates]
        labels_s = [f"siRNA-{i+1}" for i in range(len(candidates))]
        scatter = ax.scatter(gc_vals, seed_gc,
                             c=[c.get("reynolds_score", 0) for c in candidates],
                             cmap="RdYlGn", s=150, alpha=0.85,
                             edgecolors="white", linewidths=0.5, vmin=0, vmax=8)
        plt.colorbar(scatter, ax=ax, label="Reynolds Score")
        ax.axvspan(30, 52, alpha=0.1, color="#4DAC26", label="Optimal GC range")
        ax.set_xlabel("Sense Strand GC Content (%)")
        ax.set_ylabel("Seed Region GC Content (%)")
        ax.legend(fontsize=8)
        # Label points
        for i, (x, y, l) in enumerate(zip(gc_vals, seed_gc, labels_s)):
            ax.annotate(l, (x, y), textcoords="offset points", xytext=(5, 5), fontsize=7)
    else:
        ax.axis("off")
    ax.set_title("B  GC Content vs Seed GC", fontweight="bold")

    fig.suptitle(f"Fig 15  siRNA Design Candidates – {gene}",
                 fontsize=13, fontweight="bold", y=1.02)
    plt.tight_layout()
    return _save(fig, os.path.join(output_dir, "Fig15_sirna_efficacy"))


# ── Fig 16: Methylation Profile ───────────────────────────────────────────────
def plot_methylation_profile(results: Dict, gene: str, output_dir: str) -> List[str]:
    """CpG island and methylation profile around gene promoter."""
    cpg = results.get("cpg_islands", {}).get("data", {}) or {}
    islands = cpg.get("cpg_islands", [])
    region  = cpg.get("region", "")

    fig, ax = plt.subplots(figsize=(12, 4))

    if islands:
        for isl in islands:
            start = isl.get("start", 0)
            end   = isl.get("end", start + 500)
            obs_exp = float(isl.get("obs_exp_ratio", 0.6) or 0.6)
            gc = float(isl.get("gc_content", 50) or 50)
            color = "#2166AC" if obs_exp >= 0.6 else "#74ADD1"
            ax.barh(0, end - start, left=start, height=0.4,
                    color=color, alpha=0.8, edgecolor="white")
            mid = (start + end) / 2
            ax.text(mid, 0.25, f"CpGI\nOE={obs_exp:.2f}", ha="center", va="bottom",
                    fontsize=7, color="#1A5276")

        # Gene body indicator
        ens = results.get("ensembl", {}).get("data", {}) or {}
        gene_start = ens.get("start", 0)
        gene_end   = ens.get("end", gene_start + 5000)
        ax.barh(-0.3, gene_end - gene_start, left=gene_start, height=0.15,
                color="#D6604D", alpha=0.6, label="Gene body")
        ax.axvline(gene_start, color="#D6604D", linewidth=1.5, linestyle="--",
                   label="TSS")

        ax.set_xlim(min(isl.get("start", 0) for isl in islands) - 500,
                    max(isl.get("end", 0) for isl in islands) + 500)
        ax.set_xlabel("Genomic Position (hg38)")
        ax.legend(loc="upper right", fontsize=9)
    else:
        ax.text(0.5, 0.5, "No CpG island data\n(Requires genomic coordinates from Ensembl)",
                ha="center", va="center", transform=ax.transAxes,
                fontsize=12, color="gray")
        ax.axis("off")

    ax.set_yticks([])
    ax.set_title(f"Fig 16  CpG Island & Methylation Profile – {gene}\n"
                 f"(UCSC hg38, region: {region})",
                 fontweight="bold")
    plt.tight_layout()
    return _save(fig, os.path.join(output_dir, "Fig16_methylation_profile"))


# ═══════════════════════════════════════════════════════════════════════════
# v3 NEW FIGURES (Fig17–Fig24)
# ═══════════════════════════════════════════════════════════════════════════

# ── Fig 17: ENCORI ceRNA Regulatory Network ───────────────────────────────────
def plot_cerna_network(results: Dict, gene: str, output_dir: str) -> List[str]:
    """Triangular ceRNA network: miRNA hub — lncRNA sponges — mRNA targets."""
    import networkx as nx

    cerna_d  = results.get("encori_cerna",        {}).get("data", {}) or {}
    mirna_d  = results.get("encori_mirna_target",  {}).get("data", {}) or {}
    cernas   = cerna_d.get("cernas", [])[:15]
    mirnas   = mirna_d.get("interactions", [])[:10]

    fig, ax = plt.subplots(figsize=(11, 9))

    if not cernas and not mirnas:
        ax.text(0.5, 0.5, f"No ENCORI ceRNA data for {gene}\n(Requires ENCORI API access)",
                ha="center", va="center", transform=ax.transAxes, fontsize=12, color="gray")
        ax.axis("off")
        ax.set_title(f"Fig 17  ENCORI ceRNA Network – {gene}", fontweight="bold")
        plt.tight_layout()
        return _save(fig, os.path.join(output_dir, "Fig17_cerna_network"))

    G = nx.Graph()
    # Central gene node
    G.add_node(gene, node_type="mRNA", size=800)
    # miRNA nodes
    for m in mirnas[:8]:
        mn = m.get("mirna", "")
        if mn:
            G.add_node(mn, node_type="miRNA", size=400)
            G.add_edge(gene, mn, weight=m.get("clip_num", 1), edge_type="miRNA-mRNA")
    # ceRNA nodes
    for c in cernas[:12]:
        cn = c.get("cerna_name", "")
        ct = c.get("cerna_type", "lncRNA")
        if cn:
            G.add_node(cn, node_type=ct, size=300)
            # Connect ceRNA to shared miRNAs
            for m in mirnas[:4]:
                mn = m.get("mirna", "")
                if mn and G.has_node(mn):
                    G.add_edge(cn, mn, weight=1, edge_type="ceRNA-miRNA")

    color_map = {"mRNA": "#D6604D", "miRNA": "#2166AC", "lncRNA": "#4DAC26",
                 "circRNA": "#F4A582", "pseudogene": "#762A83"}
    node_colors = [color_map.get(G.nodes[n].get("node_type", "mRNA"), "#AAAAAA") for n in G.nodes]
    node_sizes  = [G.nodes[n].get("size", 300) for n in G.nodes]

    pos = nx.spring_layout(G, seed=42, k=2.5)
    nx.draw_networkx_nodes(G, pos, node_color=node_colors, node_size=node_sizes,
                           alpha=0.85, ax=ax)
    nx.draw_networkx_edges(G, pos, alpha=0.4, width=1.2, edge_color="#888888", ax=ax)
    nx.draw_networkx_labels(G, pos, font_size=7, font_weight="bold", ax=ax)

    legend_handles = [mpatches.Patch(color=v, label=k) for k, v in color_map.items()]
    ax.legend(handles=legend_handles, loc="upper left", fontsize=8, framealpha=0.8)
    ax.set_title(f"Fig 17  ENCORI ceRNA Regulatory Network – {gene}\n"
                 f"(miRNA-mediated co-regulation, CLIP-seq supported)",
                 fontweight="bold")
    ax.axis("off")
    plt.tight_layout()
    return _save(fig, os.path.join(output_dir, "Fig17_cerna_network"))


# ── Fig 18: circRNA–miRNA–mRNA Regulatory Axis ───────────────────────────────
def plot_circrna_axis(results: Dict, gene: str, output_dir: str) -> List[str]:
    """Sankey-style diagram: circRNA sponges miRNA → releases mRNA."""
    circbase_d  = results.get("circbase",   {}).get("data", {}) or {}
    circfun_d   = results.get("circfunbase",{}).get("data", {}) or {}
    mirna_d     = results.get("encori_mirna_target", {}).get("data", {}) or {}

    circrnas = circbase_d.get("circrnas", [])[:8]
    funcrnas = circfun_d.get("circrnas", [])[:5]
    mirnas   = mirna_d.get("interactions", [])[:8]

    fig, axes = plt.subplots(1, 2, figsize=(14, 7))

    # Panel A: circRNA annotation bar chart
    ax = axes[0]
    if circrnas:
        ids    = [c.get("circ_id", f"circ_{i}") for i, c in enumerate(circrnas)]
        counts = [int(c.get("n_samples", 1) or 1) for c in circrnas]
        colors = [PALETTE[i % len(PALETTE)] for i in range(len(ids))]
        bars = ax.barh(range(len(ids)), counts, color=colors, alpha=0.8, edgecolor="white")
        ax.set_yticks(range(len(ids)))
        ax.set_yticklabels([i[:22] for i in ids], fontsize=8)
        ax.set_xlabel("Number of Supporting Samples")
        ax.set_title(f"A  circRNAs from {gene} Host Gene\n(circBase)", fontweight="bold")
        for bar, val in zip(bars, counts):
            ax.text(bar.get_width() + 0.1, bar.get_y() + bar.get_height()/2,
                    str(val), va="center", fontsize=8)
    else:
        ax.text(0.5, 0.5, f"No circBase data\nfor {gene}", ha="center", va="center",
                transform=ax.transAxes, fontsize=11, color="gray")
        ax.axis("off")
        ax.set_title(f"A  circRNAs from {gene} (circBase)", fontweight="bold")

    # Panel B: circRNA functional annotation
    ax = axes[1]
    if funcrnas:
        diseases = [c.get("disease", c.get("function", "Unknown"))[:30] for c in funcrnas]
        circ_ids = [c.get("circ_id", f"circ_{i}")[:20] for i, c in enumerate(funcrnas)]
        y = range(len(circ_ids))
        ax.barh(y, [1]*len(y), color=PALETTE[:len(y)], alpha=0.7)
        ax.set_yticks(y)
        ax.set_yticklabels(circ_ids, fontsize=9)
        for i, dis in enumerate(diseases):
            ax.text(0.5, i, dis, ha="center", va="center", fontsize=8, color="white", fontweight="bold")
        ax.set_xlim(0, 1)
        ax.set_xticks([])
        ax.set_title(f"B  circRNA Functional Annotations\n(CircFunBase)", fontweight="bold")
    else:
        # Show miRNA sponging schematic
        ax.axis("off")
        ax.set_title(f"B  circRNA–miRNA Sponging Axis\n(ENCORI)", fontweight="bold")
        # Draw simple schematic
        ax.annotate("", xy=(0.75, 0.5), xytext=(0.25, 0.5),
                    arrowprops=dict(arrowstyle="->", color="#2166AC", lw=2),
                    xycoords="axes fraction", textcoords="axes fraction")
        ax.text(0.12, 0.5, "circRNA\n(sponge)", ha="center", va="center",
                fontsize=11, color="#4DAC26", fontweight="bold",
                bbox=dict(boxstyle="round,pad=0.4", facecolor="#E8F8E8", edgecolor="#4DAC26"))
        ax.text(0.5, 0.62, "sequesters\nmiRNA", ha="center", va="center",
                fontsize=9, color="#2166AC")
        ax.text(0.5, 0.5, "miRNA", ha="center", va="center",
                fontsize=11, color="#2166AC", fontweight="bold",
                bbox=dict(boxstyle="round,pad=0.4", facecolor="#E8F0FF", edgecolor="#2166AC"))
        ax.annotate("", xy=(0.88, 0.5), xytext=(0.62, 0.5),
                    arrowprops=dict(arrowstyle="->", color="#D6604D", lw=2),
                    xycoords="axes fraction", textcoords="axes fraction")
        ax.text(0.75, 0.62, "releases\ntarget", ha="center", va="center",
                fontsize=9, color="#D6604D")
        ax.text(0.92, 0.5, f"{gene}\nmRNA", ha="center", va="center",
                fontsize=11, color="#D6604D", fontweight="bold",
                bbox=dict(boxstyle="round,pad=0.4", facecolor="#FFE8E8", edgecolor="#D6604D"))
        n_mirna = len(mirnas)
        ax.text(0.5, 0.25, f"ENCORI: {n_mirna} miRNAs target {gene}\n"
                f"(CLIP-seq validated)", ha="center", va="center",
                fontsize=10, color="#555555",
                bbox=dict(boxstyle="round", facecolor="#F5F5F5", alpha=0.8))

    plt.suptitle(f"Fig 18  circRNA–miRNA–mRNA Regulatory Axis – {gene}",
                 fontweight="bold", fontsize=13)
    plt.tight_layout()
    return _save(fig, os.path.join(output_dir, "Fig18_circrna_axis"))


# ── Fig 19: lncRNA Disease Association Bubble Chart ──────────────────────────
def plot_lncrna_disease(results: Dict, gene: str, output_dir: str) -> List[str]:
    """Bubble chart of lncRNA/circRNA-disease associations from LncRNADisease + Lnc2Cancer."""
    lnc_d    = results.get("lncrnadisease", {}).get("data", {}) or {}
    cancer_d = results.get("lnc2cancer",    {}).get("data", {}) or {}
    rna_d    = results.get("rnadisease",    {}).get("data", {}) or {}

    all_assoc = []
    for item in lnc_d.get("associations", [])[:15]:
        all_assoc.append({
            "disease":  item.get("disease", "Unknown"),
            "rna":      item.get("lncrna", gene),
            "type":     item.get("rna_type", "lncRNA"),
            "source":   "LncRNADisease",
            "score":    0.7,
        })
    for item in cancer_d.get("associations", [])[:15]:
        all_assoc.append({
            "disease":  item.get("cancer", "Unknown"),
            "rna":      item.get("lncrna", gene),
            "type":     item.get("rna_type", "lncRNA"),
            "source":   "Lnc2Cancer",
            "score":    0.8,
        })
    for item in rna_d.get("associations", [])[:10]:
        all_assoc.append({
            "disease":  item.get("disease", "Unknown"),
            "rna":      item.get("rna_symbol", gene),
            "type":     item.get("rna_type", "ncRNA"),
            "source":   "RNADisease",
            "score":    float(item.get("score", 0.6) or 0.6),
        })

    fig, axes = plt.subplots(1, 2, figsize=(15, 7))

    # Panel A: disease distribution bar
    ax = axes[0]
    if all_assoc:
        from collections import Counter
        disease_counts = Counter(a["disease"] for a in all_assoc)
        top_diseases = disease_counts.most_common(15)
        diseases, counts = zip(*top_diseases)
        colors = [PALETTE[i % len(PALETTE)] for i in range(len(diseases))]
        ax.barh(range(len(diseases)), counts, color=colors, alpha=0.8, edgecolor="white")
        ax.set_yticks(range(len(diseases)))
        ax.set_yticklabels([d[:35] for d in diseases], fontsize=8)
        ax.set_xlabel("Number of Associations")
        ax.set_title(f"A  Top Disease Associations\n(LncRNADisease + Lnc2Cancer + RNADisease)",
                     fontweight="bold")
    else:
        ax.text(0.5, 0.5, f"No lncRNA disease data\nfor {gene}", ha="center", va="center",
                transform=ax.transAxes, fontsize=11, color="gray")
        ax.axis("off")
        ax.set_title("A  lncRNA Disease Associations", fontweight="bold")

    # Panel B: source breakdown pie
    ax = axes[1]
    if all_assoc:
        from collections import Counter
        source_counts = Counter(a["source"] for a in all_assoc)
        type_counts   = Counter(a["type"] for a in all_assoc)

        wedge_colors = ["#2166AC", "#D6604D", "#4DAC26", "#F4A582"]
        ax.pie(source_counts.values(), labels=source_counts.keys(),
               colors=wedge_colors[:len(source_counts)],
               autopct="%1.0f%%", startangle=90,
               wedgeprops=dict(edgecolor="white", linewidth=1.5))
        ax.set_title(f"B  Association Source Distribution\n(Total: {len(all_assoc)} entries)",
                     fontweight="bold")
    else:
        ax.axis("off")

    plt.suptitle(f"Fig 19  lncRNA/ncRNA Disease Associations – {gene}",
                 fontweight="bold", fontsize=13)
    plt.tight_layout()
    return _save(fig, os.path.join(output_dir, "Fig19_lncrna_disease"))


# ── Fig 20: RBP Binding Sites Distribution ───────────────────────────────────
def plot_rbp_binding(results: Dict, gene: str, output_dir: str) -> List[str]:
    """RBP binding site distribution from ENCORI + POSTAR3."""
    encori_rbp = results.get("encori_rbp", {}).get("data", {}) or {}
    postar_d   = results.get("postar3",    {}).get("data", {}) or {}

    encori_rbps = encori_rbp.get("rbp_bindings", [])[:20]
    postar_rbps = postar_d.get("rbp_sites",   [])[:20]

    fig, axes = plt.subplots(1, 2, figsize=(15, 7))

    # Panel A: ENCORI RBP bar chart
    ax = axes[0]
    if encori_rbps:
        names  = [r.get("rbp_name", "")[:15] for r in encori_rbps]
        clips  = [int(r.get("clip_num", 1) or 1) for r in encori_rbps]
        sorted_pairs = sorted(zip(clips, names), reverse=True)
        clips_s, names_s = zip(*sorted_pairs) if sorted_pairs else ([], [])
        colors = [PALETTE[i % len(PALETTE)] for i in range(len(names_s))]
        ax.barh(range(len(names_s)), clips_s, color=colors, alpha=0.8, edgecolor="white")
        ax.set_yticks(range(len(names_s)))
        ax.set_yticklabels(names_s, fontsize=9)
        ax.set_xlabel("Number of CLIP-seq Experiments")
        ax.set_title(f"A  RBP Binding Sites on {gene}\n(ENCORI, CLIP-seq validated)",
                     fontweight="bold")
    else:
        ax.text(0.5, 0.5, f"No ENCORI RBP data\nfor {gene}", ha="center", va="center",
                transform=ax.transAxes, fontsize=11, color="gray")
        ax.axis("off")
        ax.set_title("A  ENCORI RBP Binding Sites", fontweight="bold")

    # Panel B: POSTAR3 RBP binding regions
    ax = axes[1]
    if postar_rbps:
        names2  = [r.get("rbp_name", "")[:15] for r in postar_rbps]
        counts2 = [int(r.get("site_count", 1) or 1) for r in postar_rbps]
        sorted_pairs2 = sorted(zip(counts2, names2), reverse=True)[:15]
        counts_s2, names_s2 = zip(*sorted_pairs2) if sorted_pairs2 else ([], [])
        ax.barh(range(len(names_s2)), counts_s2,
                color="#4DAC26", alpha=0.75, edgecolor="white")
        ax.set_yticks(range(len(names_s2)))
        ax.set_yticklabels(names_s2, fontsize=9)
        ax.set_xlabel("Number of Binding Sites")
        ax.set_title(f"B  RBP Binding Sites on {gene}\n(POSTAR3, CLIP-seq)",
                     fontweight="bold")
    else:
        ax.text(0.5, 0.5, f"No POSTAR3 data\nfor {gene}", ha="center", va="center",
                transform=ax.transAxes, fontsize=11, color="gray")
        ax.axis("off")
        ax.set_title("B  POSTAR3 RBP Binding Sites", fontweight="bold")

    plt.suptitle(f"Fig 20  RNA-Binding Protein (RBP) Binding Sites – {gene}",
                 fontweight="bold", fontsize=13)
    plt.tight_layout()
    return _save(fig, os.path.join(output_dir, "Fig20_rbp_binding"))


# ── Fig 21: Tumor Immune Infiltration Heatmap (TIMER2.0) ─────────────────────
def plot_immune_infiltration(results: Dict, gene: str, output_dir: str) -> List[str]:
    """Heatmap of immune cell infiltration correlation across TCGA cancer types."""
    timer_d = results.get("timer2", {}).get("data", {}) or {}
    correlations = timer_d.get("immune_correlations", [])

    fig, ax = plt.subplots(figsize=(14, 8))

    if not correlations:
        ax.text(0.5, 0.5,
                f"No TIMER2.0 data for {gene}\n"
                "(Requires TIMER2.0 API: http://timer.cistrome.org)",
                ha="center", va="center", transform=ax.transAxes,
                fontsize=12, color="gray")
        ax.axis("off")
        ax.set_title(f"Fig 21  Tumor Immune Infiltration – {gene} (TIMER2.0)",
                     fontweight="bold")
        plt.tight_layout()
        return _save(fig, os.path.join(output_dir, "Fig21_immune_infiltration"))

    # Build matrix: cancer × immune_cell
    cancers = sorted(set(c["cancer"] for c in correlations))
    cells   = sorted(set(c["immune_cell"] for c in correlations))
    matrix  = np.full((len(cancers), len(cells)), np.nan)
    for c in correlations:
        ci = cancers.index(c["cancer"])
        ii = cells.index(c["immune_cell"])
        val = c.get("correlation")
        if val is not None:
            try:
                matrix[ci, ii] = float(val)
            except (ValueError, TypeError):
                pass

    # Replace NaN with 0 for display
    matrix_display = np.where(np.isnan(matrix), 0, matrix)
    im = ax.imshow(matrix_display, cmap=BLUE_RED, aspect="auto", vmin=-1, vmax=1)
    plt.colorbar(im, ax=ax, label="Spearman Correlation", shrink=0.8)
    ax.set_xticks(range(len(cells)))
    ax.set_xticklabels([c.replace("_", " ") for c in cells], rotation=30, ha="right", fontsize=9)
    ax.set_yticks(range(len(cancers)))
    ax.set_yticklabels(cancers, fontsize=8)
    ax.set_title(f"Fig 21  Tumor Immune Infiltration Correlation – {gene}\n"
                 f"(TIMER2.0, {len(cancers)} TCGA cancer types × {len(cells)} immune cell types)",
                 fontweight="bold")
    plt.tight_layout()
    return _save(fig, os.path.join(output_dir, "Fig21_immune_infiltration"))


# ── Fig 22: Metabolite Association Network (HMDB) ────────────────────────────
def plot_metabolite_network(results: Dict, gene: str, output_dir: str) -> List[str]:
    """Network of metabolites associated with the gene (HMDB)."""
    import networkx as nx

    hmdb_d = results.get("hmdb", {}).get("data", {}) or {}
    metabolites = hmdb_d.get("metabolites", [])[:20]

    fig, axes = plt.subplots(1, 2, figsize=(15, 7))

    # Panel A: metabolite-gene network
    ax = axes[0]
    if metabolites:
        G = nx.Graph()
        G.add_node(gene, node_type="gene", size=600)
        for m in metabolites[:12]:
            name = m.get("name", "")[:20]
            if name:
                G.add_node(name, node_type="metabolite", size=250)
                G.add_edge(gene, name)
        node_colors = ["#D6604D" if G.nodes[n].get("node_type") == "gene"
                       else "#4DAC26" for n in G.nodes]
        node_sizes  = [G.nodes[n].get("size", 250) for n in G.nodes]
        pos = nx.spring_layout(G, seed=42, k=2.0)
        nx.draw_networkx_nodes(G, pos, node_color=node_colors, node_size=node_sizes,
                               alpha=0.85, ax=ax)
        nx.draw_networkx_edges(G, pos, alpha=0.4, width=1.5, edge_color="#AAAAAA", ax=ax)
        nx.draw_networkx_labels(G, pos, font_size=7, ax=ax)
        legend_handles = [
            mpatches.Patch(color="#D6604D", label="Gene"),
            mpatches.Patch(color="#4DAC26", label="Metabolite"),
        ]
        ax.legend(handles=legend_handles, loc="upper left", fontsize=9)
        ax.set_title(f"A  Gene–Metabolite Association Network\n(HMDB v5)", fontweight="bold")
        ax.axis("off")
    else:
        ax.text(0.5, 0.5, f"No HMDB metabolite data\nfor {gene}", ha="center", va="center",
                transform=ax.transAxes, fontsize=11, color="gray")
        ax.axis("off")
        ax.set_title("A  HMDB Metabolite Network", fontweight="bold")

    # Panel B: metabolite pathway distribution
    ax = axes[1]
    if metabolites:
        from collections import Counter
        all_pathways = []
        for m in metabolites:
            all_pathways.extend(m.get("pathways", []))
        pathway_counts = Counter(all_pathways).most_common(12)
        if pathway_counts:
            pw_names, pw_counts = zip(*pathway_counts)
            colors = [PALETTE[i % len(PALETTE)] for i in range(len(pw_names))]
            ax.barh(range(len(pw_names)), pw_counts, color=colors, alpha=0.8, edgecolor="white")
            ax.set_yticks(range(len(pw_names)))
            ax.set_yticklabels([p[:40] for p in pw_names], fontsize=8)
            ax.set_xlabel("Number of Associated Metabolites")
            ax.set_title(f"B  Metabolite Pathway Distribution\n(HMDB v5)", fontweight="bold")
        else:
            ax.axis("off")
            ax.set_title("B  Metabolite Pathways", fontweight="bold")
    else:
        ax.axis("off")
        ax.set_title("B  Metabolite Pathways", fontweight="bold")

    plt.suptitle(f"Fig 22  Metabolite Association Analysis – {gene} (HMDB v5)",
                 fontweight="bold", fontsize=13)
    plt.tight_layout()
    return _save(fig, os.path.join(output_dir, "Fig22_metabolite_network"))


# ── Fig 23: Pharmacogenomics Summary (PharmGKB + TTD) ────────────────────────
def plot_pharmacogenomics(results: Dict, gene: str, output_dir: str) -> List[str]:
    """Pharmacogenomics: drug-gene relationships, clinical annotations, TTD target status."""
    pharmgkb_d = results.get("pharmgkb", {}).get("data", {}) or {}
    ttd_d      = results.get("ttd",      {}).get("data", {}) or {}

    drug_rels   = pharmgkb_d.get("drug_relationships",   [])[:15]
    clin_annots = pharmgkb_d.get("clinical_annotations", [])[:15]
    ttd_drugs   = ttd_d.get("drugs", [])[:15]

    fig, axes = plt.subplots(1, 3, figsize=(18, 7))

    # Panel A: PharmGKB drug relationships
    ax = axes[0]
    if drug_rels:
        names  = [d.get("drug_name", "")[:20] for d in drug_rels]
        levels = [d.get("testing_level", "Unknown") for d in drug_rels]
        level_colors = {"Required": "#D6604D", "Recommended": "#F4A582",
                        "Actionable": "#4DAC26", "Informative": "#74ADD1",
                        "Unknown": "#AAAAAA"}
        colors = [level_colors.get(l, "#AAAAAA") for l in levels]
        ax.barh(range(len(names)), [1]*len(names), color=colors, alpha=0.8, edgecolor="white")
        ax.set_yticks(range(len(names)))
        ax.set_yticklabels(names, fontsize=9)
        ax.set_xticks([])
        for i, (name, level) in enumerate(zip(names, levels)):
            ax.text(0.5, i, level, ha="center", va="center", fontsize=8,
                    color="white", fontweight="bold")
        ax.set_title(f"A  PharmGKB Drug Labels\n(Testing Level)", fontweight="bold")
        legend_handles = [mpatches.Patch(color=v, label=k)
                          for k, v in level_colors.items() if k != "Unknown"]
        ax.legend(handles=legend_handles, loc="lower right", fontsize=7)
    else:
        ax.text(0.5, 0.5, f"No PharmGKB data\nfor {gene}", ha="center", va="center",
                transform=ax.transAxes, fontsize=11, color="gray")
        ax.axis("off")
        ax.set_title("A  PharmGKB Drug Labels", fontweight="bold")

    # Panel B: Clinical annotation evidence levels
    ax = axes[1]
    if clin_annots:
        from collections import Counter
        ev_counts = Counter(a.get("evidence_level", "Unknown") for a in clin_annots)
        ev_order  = ["1A", "1B", "2A", "2B", "3", "4", "Unknown"]
        ev_labels = [e for e in ev_order if e in ev_counts]
        ev_vals   = [ev_counts[e] for e in ev_labels]
        ev_colors = ["#D6604D","#F4A582","#4DAC26","#74ADD1","#2166AC","#762A83","#AAAAAA"]
        ax.bar(range(len(ev_labels)), ev_vals,
               color=ev_colors[:len(ev_labels)], alpha=0.8, edgecolor="white")
        ax.set_xticks(range(len(ev_labels)))
        ax.set_xticklabels(ev_labels, fontsize=10)
        ax.set_ylabel("Number of Annotations")
        ax.set_title(f"B  PharmGKB Clinical Annotation\nEvidence Levels", fontweight="bold")
    else:
        ax.text(0.5, 0.5, "No clinical\nannotations", ha="center", va="center",
                transform=ax.transAxes, fontsize=11, color="gray")
        ax.axis("off")
        ax.set_title("B  Clinical Annotations", fontweight="bold")

    # Panel C: TTD drug clinical status
    ax = axes[2]
    if ttd_drugs:
        from collections import Counter
        status_counts = Counter(d.get("clinical_status", "Unknown") for d in ttd_drugs)
        statuses = list(status_counts.keys())
        counts   = list(status_counts.values())
        colors   = [PALETTE[i % len(PALETTE)] for i in range(len(statuses))]
        ax.pie(counts, labels=[s[:20] for s in statuses], colors=colors,
               autopct="%1.0f%%", startangle=90,
               wedgeprops=dict(edgecolor="white", linewidth=1.5))
        target_status = ttd_d.get("target_status", "Unknown")
        ax.set_title(f"C  TTD Drug Clinical Status\n(Target: {target_status})", fontweight="bold")
    else:
        ax.text(0.5, 0.5, f"No TTD data\nfor {gene}", ha="center", va="center",
                transform=ax.transAxes, fontsize=11, color="gray")
        ax.axis("off")
        ax.set_title("C  TTD Drug Status", fontweight="bold")

    plt.suptitle(f"Fig 23  Pharmacogenomics Summary – {gene} (PharmGKB + TTD)",
                 fontweight="bold", fontsize=13)
    plt.tight_layout()
    return _save(fig, os.path.join(output_dir, "Fig23_pharmacogenomics"))


# ── Fig 24: Integrated Regulatory Landscape ──────────────────────────────────
def plot_integrated_landscape(results: Dict, gene: str, output_dir: str) -> List[str]:
    """
    Multi-layer regulatory landscape overview:
    Combines ceRNA + RBP + circRNA + lncRNA + immune + metabolic data
    into a single summary dashboard.
    """
    # Collect counts from all v3 databases
    def _n(key, subkey):
        d = results.get(key, {}).get("data", {}) or {}
        v = d.get(subkey, [])
        return len(v) if isinstance(v, list) else int(v or 0)

    summary_data = {
        "ENCORI\nceRNA":       _n("encori_cerna",       "cernas"),
        "ENCORI\nmiRNA-target":_n("encori_mirna_target", "interactions"),
        "ENCORI\nRBP":         _n("encori_rbp",          "rbp_bindings"),
        "circBase\ncircRNA":   _n("circbase",             "circrnas"),
        "CircFunBase":         _n("circfunbase",          "circrnas"),
        "circRNA\nDisease":    _n("circrnadisease",       "associations"),
        "LncRNA\nDisease":     _n("lncrnadisease",        "associations"),
        "Lnc2Cancer":          _n("lnc2cancer",           "associations"),
        "RNADisease":          _n("rnadisease",           "associations"),
        "POSTAR3\nRBP":        _n("postar3",              "rbp_sites"),
        "TIMER2\nImmune":      _n("timer2",               "immune_correlations"),
        "HMDB\nMetabolites":   _n("hmdb",                 "metabolites"),
        "PharmGKB\nDrugs":     _n("pharmgkb",             "drug_relationships"),
        "TTD\nDrugs":          _n("ttd",                  "drugs"),
        "OMIM\nEntries":       _n("omim",                 "entries"),
    }

    fig, axes = plt.subplots(1, 2, figsize=(16, 8))

    # Panel A: bar chart of record counts per database
    ax = axes[0]
    labels = list(summary_data.keys())
    values = list(summary_data.values())
    colors = [PALETTE[i % len(PALETTE)] for i in range(len(labels))]
    bars = ax.barh(range(len(labels)), values, color=colors, alpha=0.85, edgecolor="white")
    ax.set_yticks(range(len(labels)))
    ax.set_yticklabels(labels, fontsize=8)
    ax.set_xlabel("Number of Records Retrieved")
    ax.set_title(f"A  v3 Database Coverage Summary\n({gene})", fontweight="bold")
    for bar, val in zip(bars, values):
        if val > 0:
            ax.text(bar.get_width() + 0.3, bar.get_y() + bar.get_height()/2,
                    str(val), va="center", fontsize=8, color="#333333")

    # Panel B: radar/spider chart of data categories
    ax = axes[1]
    categories = ["ncRNA\nInteraction", "circRNA\nDisease", "lncRNA\nDisease",
                  "RBP\nBinding", "Immune\nInfiltration", "Metabolomics",
                  "Pharmaco-\ngenomics"]
    cat_values = [
        min((_n("encori_cerna","cernas") + _n("encori_mirna_target","interactions")) / 20, 1.0),
        min(_n("circrnadisease","associations") / 10, 1.0),
        min((_n("lncrnadisease","associations") + _n("lnc2cancer","associations")) / 20, 1.0),
        min((_n("encori_rbp","rbp_bindings") + _n("postar3","rbp_sites")) / 20, 1.0),
        min(_n("timer2","immune_correlations") / 50, 1.0),
        min(_n("hmdb","metabolites") / 10, 1.0),
        min((_n("pharmgkb","drug_relationships") + _n("ttd","drugs")) / 10, 1.0),
    ]

    N = len(categories)
    angles = [n / float(N) * 2 * np.pi for n in range(N)]
    angles += angles[:1]
    cat_values += cat_values[:1]

    ax_radar = fig.add_axes([0.55, 0.08, 0.42, 0.84], polar=True)
    ax.axis("off")

    ax_radar.set_theta_offset(np.pi / 2)
    ax_radar.set_theta_direction(-1)
    ax_radar.set_xticks(angles[:-1])
    ax_radar.set_xticklabels(categories, fontsize=8)
    ax_radar.set_ylim(0, 1)
    ax_radar.set_yticks([0.25, 0.5, 0.75, 1.0])
    ax_radar.set_yticklabels(["25%", "50%", "75%", "100%"], fontsize=7, color="gray")
    ax_radar.plot(angles, cat_values, "o-", linewidth=2, color="#2166AC")
    ax_radar.fill(angles, cat_values, alpha=0.25, color="#2166AC")
    ax_radar.set_title(f"B  Data Coverage Radar\n({gene}, v3 databases)",
                       fontweight="bold", pad=20)

    plt.suptitle(f"Fig 24  Integrated Regulatory Landscape – {gene} (v3 Overview)",
                 fontweight="bold", fontsize=13)
    plt.tight_layout()
    return _save(fig, os.path.join(output_dir, "Fig24_integrated_landscape"))


# ═══════════════════════════════════════════════════════════════════════════════
# v4 NEW FIGURES  Fig25 – Fig36
# ═══════════════════════════════════════════════════════════════════════════════

# ── Fig 25: ORF Length Distribution ──────────────────────────────────────────
def plot_orf_distribution(results: Dict, gene: str, output_dir: str) -> List[str]:
    """Bar chart of ORF lengths by reading frame."""
    orf_data = results.get("orf_peptide", {}).get("ncbi_orf", {})
    orfs = orf_data.get("orfs", [])

    fig, axes = plt.subplots(1, 2, figsize=(13, 5))
    fig.suptitle(f"Fig 25  ORF Distribution – {gene}", fontweight="bold", fontsize=13)

    # Panel A: ORF length bar chart
    ax = axes[0]
    if orfs:
        labels = [f"ORF{i+1}\n(Frame {o['frame']})" for i, o in enumerate(orfs[:10])]
        lengths = [o["length_aa"] for o in orfs[:10]]
        colors = [PALETTE[o["frame"] - 1] for o in orfs[:10]]
        bars = ax.barh(labels, lengths, color=colors, edgecolor="white", linewidth=0.5)
        ax.set_xlabel("ORF Length (aa)")
        ax.set_title("A  ORF Lengths by Frame", fontweight="bold")
        for bar, val in zip(bars, lengths):
            ax.text(bar.get_width() + 2, bar.get_y() + bar.get_height() / 2,
                    f"{val} aa", va="center", fontsize=8)
        handles = [mpatches.Patch(color=PALETTE[i], label=f"Frame {i+1}") for i in range(3)]
        ax.legend(handles=handles, loc="lower right", fontsize=8)
    else:
        ax.text(0.5, 0.5, "No ORF data available", ha="center", va="center",
                transform=ax.transAxes, fontsize=11, color="gray")
        ax.set_title("A  ORF Lengths by Frame", fontweight="bold")

    # Panel B: ORF position map
    ax2 = axes[1]
    seq_len = orf_data.get("sequence_length", 3000)
    if orfs:
        for i, orf in enumerate(orfs[:8]):
            color = PALETTE[orf["frame"] - 1]
            ax2.barh(i, orf["end"] - orf["start"], left=orf["start"],
                     height=0.6, color=color, alpha=0.8, edgecolor="white")
            ax2.text(orf["start"] + (orf["end"] - orf["start"]) / 2, i,
                     f"{orf['length_aa']}aa", ha="center", va="center",
                     fontsize=7, color="white", fontweight="bold")
        ax2.set_xlim(0, seq_len)
        ax2.set_xlabel("Nucleotide Position")
        ax2.set_yticks(range(len(orfs[:8])))
        ax2.set_yticklabels([f"ORF{i+1}" for i in range(len(orfs[:8]))], fontsize=8)
        ax2.set_title("B  ORF Position Map", fontweight="bold")
        ax2.axhline(-0.5, color="gray", linewidth=0.5)
    else:
        ax2.text(0.5, 0.5, "No ORF data available", ha="center", va="center",
                 transform=ax2.transAxes, fontsize=11, color="gray")
        ax2.set_title("B  ORF Position Map", fontweight="bold")

    plt.tight_layout()
    return _save(fig, os.path.join(output_dir, "Fig25_orf_distribution"))


# ── Fig 26: Peptide Coverage & Detection ─────────────────────────────────────
def plot_peptide_coverage(results: Dict, gene: str, output_dir: str) -> List[str]:
    """PeptideAtlas peptide detection summary."""
    pa_data = results.get("orf_peptide", {}).get("peptide_atlas", {})
    peptides = pa_data.get("peptides", [])

    fig, axes = plt.subplots(1, 2, figsize=(13, 5))
    fig.suptitle(f"Fig 26  Peptide Coverage – {gene}", fontweight="bold", fontsize=13)

    # Panel A: Observations per protein
    ax = axes[0]
    if peptides:
        names = [p.get("protein_name", p.get("protein_accession", ""))[:20]
                 for p in peptides]
        obs = [p.get("n_observations", 0) for p in peptides]
        pep_counts = [p.get("n_distinct_peptides", 0) for p in peptides]
        x = np.arange(len(names))
        width = 0.35
        ax.bar(x - width/2, obs, width, label="Observations", color=PALETTE[0], alpha=0.85)
        ax.bar(x + width/2, pep_counts, width, label="Distinct Peptides",
               color=PALETTE[1], alpha=0.85)
        ax.set_xticks(x)
        ax.set_xticklabels(names, rotation=35, ha="right", fontsize=8)
        ax.set_ylabel("Count")
        ax.set_title("A  PeptideAtlas Detection", fontweight="bold")
        ax.legend(fontsize=8)
    else:
        ax.text(0.5, 0.5, "No PeptideAtlas data", ha="center", va="center",
                transform=ax.transAxes, fontsize=11, color="gray")
        ax.set_title("A  PeptideAtlas Detection", fontweight="bold")

    # Panel B: Presence level pie
    ax2 = axes[1]
    if peptides:
        levels = {}
        for p in peptides:
            lv = p.get("presence_level", "Unknown") or "Unknown"
            levels[lv] = levels.get(lv, 0) + 1
        wedge_colors = PALETTE[:len(levels)]
        ax2.pie(list(levels.values()), labels=list(levels.keys()),
                colors=wedge_colors, autopct="%1.0f%%", startangle=90,
                textprops={"fontsize": 9})
        ax2.set_title("B  Protein Presence Level", fontweight="bold")
    else:
        ax2.text(0.5, 0.5, "No data", ha="center", va="center",
                 transform=ax2.transAxes, fontsize=11, color="gray")
        ax2.set_title("B  Protein Presence Level", fontweight="bold")

    plt.tight_layout()
    return _save(fig, os.path.join(output_dir, "Fig26_peptide_coverage"))


# ── Fig 27: Immune Epitope Heatmap ───────────────────────────────────────────
def plot_immune_epitope_heatmap(results: Dict, gene: str, output_dir: str) -> List[str]:
    """IEDB epitope response heatmap."""
    iedb_data = results.get("orf_peptide", {}).get("iedb", {})
    epitopes = iedb_data.get("epitopes", [])

    fig, ax = plt.subplots(figsize=(12, 6))
    fig.suptitle(f"Fig 27  Immune Epitope Summary – {gene}", fontweight="bold", fontsize=13)

    if epitopes:
        # Build a simple table visualization
        seqs = [e.get("linear_sequence", "")[:15] or f"Epitope {i+1}"
                for i, e in enumerate(epitopes[:15])]
        assays = [e.get("assay_type", "Unknown")[:20] or "Unknown" for e in epitopes[:15]]
        responses = [1 if "positive" in str(e.get("response", "")).lower() else 0
                     for e in epitopes[:15]]

        # Unique assay types for columns
        unique_assays = list(dict.fromkeys(assays))[:8]
        matrix = np.zeros((len(seqs), len(unique_assays)))
        for i, (seq, assay, resp) in enumerate(zip(seqs, assays, responses)):
            if assay in unique_assays:
                j = unique_assays.index(assay)
                matrix[i, j] = resp + 0.5  # 0.5=tested, 1.5=positive

        im = ax.imshow(matrix, cmap="YlOrRd", aspect="auto", vmin=0, vmax=1.5)
        ax.set_xticks(range(len(unique_assays)))
        ax.set_xticklabels(unique_assays, rotation=35, ha="right", fontsize=8)
        ax.set_yticks(range(len(seqs)))
        ax.set_yticklabels(seqs, fontsize=7)
        ax.set_xlabel("Assay Type")
        ax.set_ylabel("Epitope Sequence")
        ax.set_title(f"IEDB Epitopes (n={len(epitopes)})", fontweight="bold")
        plt.colorbar(im, ax=ax, label="Response (0=neg, 1=pos)", shrink=0.6)
    else:
        ax.text(0.5, 0.5, "No IEDB epitope data available", ha="center", va="center",
                transform=ax.transAxes, fontsize=12, color="gray")
        ax.set_title("IEDB Epitopes", fontweight="bold")

    plt.tight_layout()
    return _save(fig, os.path.join(output_dir, "Fig27_immune_epitope_heatmap"))


# ── Fig 28: Antimicrobial Peptide Radar ──────────────────────────────────────
def plot_amp_radar(results: Dict, gene: str, output_dir: str) -> List[str]:
    """Radar chart summarizing AMP database coverage."""
    orf_pep = results.get("orf_peptide", {})

    fig = plt.figure(figsize=(12, 5))
    fig.suptitle(f"Fig 28  Antimicrobial Peptide Coverage – {gene}",
                 fontweight="bold", fontsize=13)

    # Panel A: AMP database counts bar
    ax1 = fig.add_subplot(121)
    db_names = ["APD3", "dbAMP", "SAPdb", "CAMP", "ConoServer"]
    db_keys  = ["apd3", "dbamp", "sapdb", "camp", "conoserver"]
    count_keys = ["peptide_count", "peptide_count", "peptide_count",
                  "peptide_count", "toxin_count"]
    counts = [orf_pep.get(k, {}).get(ck, 0)
              for k, ck in zip(db_keys, count_keys)]
    bars = ax1.bar(db_names, counts, color=PALETTE[:5], edgecolor="white", linewidth=0.5)
    ax1.set_ylabel("Number of Entries")
    ax1.set_title("A  AMP Database Hits", fontweight="bold")
    ax1.set_xticklabels(db_names, rotation=20, ha="right")
    for bar, val in zip(bars, counts):
        ax1.text(bar.get_x() + bar.get_width() / 2, bar.get_height() + 0.1,
                 str(val), ha="center", va="bottom", fontsize=9)

    # Panel B: Radar of normalized coverage
    ax2 = fig.add_subplot(122, polar=True)
    categories = db_names
    N = len(categories)
    max_count = max(counts) if max(counts) > 0 else 1
    values = [c / max_count for c in counts]
    values += values[:1]
    angles = [n / float(N) * 2 * np.pi for n in range(N)]
    angles += angles[:1]

    ax2.set_theta_offset(np.pi / 2)
    ax2.set_theta_direction(-1)
    ax2.set_xticks(angles[:-1])
    ax2.set_xticklabels(categories, fontsize=9)
    ax2.set_ylim(0, 1)
    ax2.set_yticks([0.25, 0.5, 0.75, 1.0])
    ax2.set_yticklabels(["25%", "50%", "75%", "100%"], fontsize=7, color="gray")
    ax2.plot(angles, values, "o-", linewidth=2, color=PALETTE[2])
    ax2.fill(angles, values, alpha=0.25, color=PALETTE[2])
    ax2.set_title("B  Normalized Coverage Radar", fontweight="bold", pad=20)

    plt.tight_layout()
    return _save(fig, os.path.join(output_dir, "Fig28_amp_radar"))


# ── Fig 29: InterPro Domain Architecture Map ─────────────────────────────────
def plot_interpro_domain_map(results: Dict, gene: str, output_dir: str) -> List[str]:
    """Linear domain architecture from InterPro/Pfam."""
    prot_adv = results.get("protein_advanced", {})
    pfam_data = prot_adv.get("pfam", {})
    interpro_data = prot_adv.get("interpro", {})
    domains = pfam_data.get("domains", [])
    entries = interpro_data.get("entries", [])

    fig, axes = plt.subplots(2, 1, figsize=(13, 7))
    fig.suptitle(f"Fig 29  Protein Domain Architecture – {gene}",
                 fontweight="bold", fontsize=13)

    # Panel A: Pfam domain map
    ax = axes[0]
    if domains:
        protein_len = 1000  # placeholder; ideally from UniProt
        ax.barh(0, protein_len, height=0.3, color="#CCCCCC", alpha=0.5, label="Protein")
        for i, dom in enumerate(domains[:10]):
            color = PALETTE[i % len(PALETTE)]
            for loc in dom.get("locations", [{"start": 0, "end": 100}])[:3]:
                start = loc.get("start", 0) or 0
                end = loc.get("end", start + 50) or start + 50
                ax.barh(0, end - start, left=start, height=0.5,
                        color=color, alpha=0.85, edgecolor="white")
                ax.text((start + end) / 2, 0, dom.get("pfam_id", "")[:8],
                        ha="center", va="center", fontsize=6.5,
                        color="white", fontweight="bold")
        ax.set_xlim(0, protein_len)
        ax.set_yticks([])
        ax.set_xlabel("Amino Acid Position")
        ax.set_title("A  Pfam Domain Map", fontweight="bold")
        handles = [mpatches.Patch(color=PALETTE[i % len(PALETTE)],
                                  label=d.get("pfam_id", "")[:12])
                   for i, d in enumerate(domains[:8])]
        ax.legend(handles=handles, loc="upper right", fontsize=7,
                  ncol=2, framealpha=0.7)
    else:
        ax.text(0.5, 0.5, "No Pfam domain data", ha="center", va="center",
                transform=ax.transAxes, fontsize=11, color="gray")
        ax.set_title("A  Pfam Domain Map", fontweight="bold")

    # Panel B: InterPro entry type distribution
    ax2 = axes[1]
    if entries:
        type_counts: Dict[str, int] = {}
        for e in entries:
            t = e.get("type", "Unknown") or "Unknown"
            type_counts[t] = type_counts.get(t, 0) + 1
        types = list(type_counts.keys())
        counts = list(type_counts.values())
        bars = ax2.bar(types, counts, color=PALETTE[:len(types)],
                       edgecolor="white", linewidth=0.5)
        ax2.set_ylabel("Number of Entries")
        ax2.set_title("B  InterPro Entry Types", fontweight="bold")
        ax2.set_xticklabels(types, rotation=20, ha="right")
        for bar, val in zip(bars, counts):
            ax2.text(bar.get_x() + bar.get_width() / 2, bar.get_height() + 0.05,
                     str(val), ha="center", va="bottom", fontsize=9)
    else:
        ax2.text(0.5, 0.5, "No InterPro data", ha="center", va="center",
                 transform=ax2.transAxes, fontsize=11, color="gray")
        ax2.set_title("B  InterPro Entry Types", fontweight="bold")

    plt.tight_layout()
    return _save(fig, os.path.join(output_dir, "Fig29_interpro_domain_map"))


# ── Fig 30: Intrinsically Disordered Regions ─────────────────────────────────
def plot_idr_regions(results: Dict, gene: str, output_dir: str) -> List[str]:
    """DisProt + MobiDB IDR visualization."""
    prot_adv = results.get("protein_advanced", {})
    disprot = prot_adv.get("disprot", {})
    mobidb  = prot_adv.get("mobidb", {})

    fig, axes = plt.subplots(1, 2, figsize=(13, 5))
    fig.suptitle(f"Fig 30  Intrinsically Disordered Regions – {gene}",
                 fontweight="bold", fontsize=13)

    # Panel A: DisProt regions
    ax = axes[0]
    disp_regions = disprot.get("regions", [])
    if disp_regions:
        for i, reg in enumerate(disp_regions[:15]):
            start = reg.get("start", 0) or 0
            end = reg.get("end", start + 10) or start + 10
            ax.barh(i, end - start, left=start, height=0.6,
                    color=PALETTE[0], alpha=0.8, edgecolor="white")
            ax.text(start + (end - start) / 2, i,
                    f"{end - start + 1}aa", ha="center", va="center",
                    fontsize=7, color="white")
        ax.set_xlabel("Amino Acid Position")
        ax.set_yticks(range(len(disp_regions[:15])))
        ax.set_yticklabels([f"IDR {i+1}" for i in range(len(disp_regions[:15]))],
                           fontsize=8)
        ax.set_title(f"A  DisProt Disorder Regions (n={len(disp_regions)})",
                     fontweight="bold")
    else:
        ax.text(0.5, 0.5, "No DisProt data", ha="center", va="center",
                transform=ax.transAxes, fontsize=11, color="gray")
        ax.set_title("A  DisProt Disorder Regions", fontweight="bold")

    # Panel B: MobiDB feature type distribution
    ax2 = axes[1]
    mobi_features = mobidb.get("features", [])
    if mobi_features:
        type_counts: Dict[str, int] = {}
        for f in mobi_features:
            t = f.get("type", "Unknown") or "Unknown"
            type_counts[t] = type_counts.get(t, 0) + 1
        types = list(type_counts.keys())
        counts = list(type_counts.values())
        ax2.pie(counts, labels=types, colors=PALETTE[:len(types)],
                autopct="%1.0f%%", startangle=90, textprops={"fontsize": 8})
        ax2.set_title(f"B  MobiDB Feature Types (n={len(mobi_features)})",
                      fontweight="bold")
    else:
        ax2.text(0.5, 0.5, "No MobiDB data", ha="center", va="center",
                 transform=ax2.transAxes, fontsize=11, color="gray")
        ax2.set_title("B  MobiDB Feature Types", fontweight="bold")

    plt.tight_layout()
    return _save(fig, os.path.join(output_dir, "Fig30_idr_regions"))


# ── Fig 31: ELM Linear Motif Distribution ────────────────────────────────────
def plot_elm_distribution(results: Dict, gene: str, output_dir: str) -> List[str]:
    """ELM motif distribution along protein sequence."""
    prot_adv = results.get("protein_advanced", {})
    elm_data = prot_adv.get("elm", {})
    motifs = elm_data.get("motifs", [])

    fig, axes = plt.subplots(1, 2, figsize=(13, 5))
    fig.suptitle(f"Fig 31  ELM Linear Motif Distribution – {gene}",
                 fontweight="bold", fontsize=13)

    # Panel A: Motif positions scatter
    ax = axes[0]
    if motifs:
        starts = []
        ends = []
        labels = []
        for m in motifs[:20]:
            try:
                s = int(m.get("start", 0) or 0)
                e = int(m.get("end", s + 5) or s + 5)
                starts.append(s)
                ends.append(e)
                labels.append(m.get("elm_id", "")[:12])
            except (ValueError, TypeError):
                pass
        if starts:
            y_pos = range(len(starts))
            ax.barh(list(y_pos), [e - s for s, e in zip(starts, ends)],
                    left=starts, height=0.6, color=PALETTE[3], alpha=0.8,
                    edgecolor="white")
            ax.set_yticks(list(y_pos))
            ax.set_yticklabels(labels, fontsize=7)
            ax.set_xlabel("Amino Acid Position")
            ax.set_title(f"A  ELM Motif Positions (n={len(starts)})",
                         fontweight="bold")
        else:
            ax.text(0.5, 0.5, "No position data", ha="center", va="center",
                    transform=ax.transAxes, fontsize=11, color="gray")
            ax.set_title("A  ELM Motif Positions", fontweight="bold")
    else:
        ax.text(0.5, 0.5, "No ELM data", ha="center", va="center",
                transform=ax.transAxes, fontsize=11, color="gray")
        ax.set_title("A  ELM Motif Positions", fontweight="bold")

    # Panel B: Motif logic (positive/negative) pie
    ax2 = axes[1]
    if motifs:
        logic_counts: Dict[str, int] = {}
        for m in motifs:
            lg = m.get("logic", "Unknown") or "Unknown"
            logic_counts[lg] = logic_counts.get(lg, 0) + 1
        ax2.pie(list(logic_counts.values()), labels=list(logic_counts.keys()),
                colors=PALETTE[:len(logic_counts)], autopct="%1.0f%%",
                startangle=90, textprops={"fontsize": 9})
        ax2.set_title("B  Motif Logic Distribution", fontweight="bold")
    else:
        ax2.text(0.5, 0.5, "No ELM data", ha="center", va="center",
                 transform=ax2.transAxes, fontsize=11, color="gray")
        ax2.set_title("B  Motif Logic Distribution", fontweight="bold")

    plt.tight_layout()
    return _save(fig, os.path.join(output_dir, "Fig31_elm_distribution"))


# ── Fig 32: Protein Stability (ProtaBank) ────────────────────────────────────
def plot_protein_stability(results: Dict, gene: str, output_dir: str) -> List[str]:
    """ProtaBank ddG / dTm stability scatter plot."""
    prot_adv = results.get("protein_advanced", {})
    pb_data = prot_adv.get("protabank", {})
    entries = pb_data.get("entries", [])

    fig, axes = plt.subplots(1, 2, figsize=(13, 5))
    fig.suptitle(f"Fig 32  Protein Stability Data – {gene}", fontweight="bold", fontsize=13)

    # Panel A: ddG distribution
    ax = axes[0]
    ddg_vals = []
    mutations = []
    for e in entries:
        try:
            ddg = float(e.get("ddG", "") or "")
            ddg_vals.append(ddg)
            mutations.append(e.get("mutation", "")[:8])
        except (ValueError, TypeError):
            pass

    if ddg_vals:
        colors = [PALETTE[0] if v < 0 else PALETTE[1] for v in ddg_vals]
        ax.barh(mutations, ddg_vals, color=colors, edgecolor="white", linewidth=0.5)
        ax.axvline(0, color="black", linewidth=1, linestyle="--")
        ax.set_xlabel("ΔΔG (kcal/mol)")
        ax.set_title("A  Mutation Stability (ΔΔG)", fontweight="bold")
        handles = [mpatches.Patch(color=PALETTE[0], label="Stabilizing (ΔΔG < 0)"),
                   mpatches.Patch(color=PALETTE[1], label="Destabilizing (ΔΔG > 0)")]
        ax.legend(handles=handles, fontsize=8)
    else:
        ax.text(0.5, 0.5, "No ProtaBank ΔΔG data", ha="center", va="center",
                transform=ax.transAxes, fontsize=11, color="gray")
        ax.set_title("A  Mutation Stability (ΔΔG)", fontweight="bold")

    # Panel B: dTm distribution
    ax2 = axes[1]
    dtm_vals = []
    muts2 = []
    for e in entries:
        try:
            dtm = float(e.get("dTm", "") or "")
            dtm_vals.append(dtm)
            muts2.append(e.get("mutation", "")[:8])
        except (ValueError, TypeError):
            pass

    if dtm_vals:
        colors2 = [PALETTE[2] if v > 0 else PALETTE[3] for v in dtm_vals]
        ax2.barh(muts2, dtm_vals, color=colors2, edgecolor="white", linewidth=0.5)
        ax2.axvline(0, color="black", linewidth=1, linestyle="--")
        ax2.set_xlabel("ΔTm (°C)")
        ax2.set_title("B  Thermal Stability (ΔTm)", fontweight="bold")
    else:
        ax2.text(0.5, 0.5, "No ProtaBank ΔTm data", ha="center", va="center",
                 transform=ax2.transAxes, fontsize=11, color="gray")
        ax2.set_title("B  Thermal Stability (ΔTm)", fontweight="bold")

    plt.tight_layout()
    return _save(fig, os.path.join(output_dir, "Fig32_protein_stability"))


# ── Fig 33: PTM Network (iPTMnet + PhosphoELM) ───────────────────────────────
def plot_ptm_network(results: Dict, gene: str, output_dir: str) -> List[str]:
    """Network visualization of PTM enzyme–substrate relationships."""
    ptm_adv = results.get("ptm_advanced", {})
    iptm = ptm_adv.get("iptmnet", {})
    pelm = ptm_adv.get("phosphoelm", {})

    fig, axes = plt.subplots(1, 2, figsize=(13, 6))
    fig.suptitle(f"Fig 33  PTM Network – {gene}", fontweight="bold", fontsize=13)

    # Panel A: PTM type distribution (iPTMnet)
    ax = axes[0]
    ptms = iptm.get("ptms", [])
    if ptms:
        type_counts: Dict[str, int] = {}
        for p in ptms:
            t = p.get("ptm_type", "Unknown") or "Unknown"
            type_counts[t] = type_counts.get(t, 0) + 1
        sorted_types = sorted(type_counts.items(), key=lambda x: x[1], reverse=True)
        types = [t for t, _ in sorted_types[:10]]
        counts = [c for _, c in sorted_types[:10]]
        bars = ax.barh(types, counts, color=PALETTE[:len(types)],
                       edgecolor="white", linewidth=0.5)
        ax.set_xlabel("Number of Sites")
        ax.set_title(f"A  iPTMnet PTM Types (n={len(ptms)})", fontweight="bold")
        for bar, val in zip(bars, counts):
            ax.text(bar.get_width() + 0.1, bar.get_y() + bar.get_height() / 2,
                    str(val), va="center", fontsize=8)
    else:
        ax.text(0.5, 0.5, "No iPTMnet data", ha="center", va="center",
                transform=ax.transAxes, fontsize=11, color="gray")
        ax.set_title("A  iPTMnet PTM Types", fontweight="bold")

    # Panel B: PhosphoELM kinase distribution
    ax2 = axes[1]
    sites = pelm.get("sites", [])
    if sites:
        kinase_counts: Dict[str, int] = {}
        for s in sites:
            k = s.get("kinase", "Unknown") or "Unknown"
            kinase_counts[k] = kinase_counts.get(k, 0) + 1
        sorted_k = sorted(kinase_counts.items(), key=lambda x: x[1], reverse=True)
        kinases = [k for k, _ in sorted_k[:10]]
        kcounts = [c for _, c in sorted_k[:10]]
        bars2 = ax2.barh(kinases, kcounts, color=PALETTE[1],
                         edgecolor="white", linewidth=0.5, alpha=0.85)
        ax2.set_xlabel("Number of Sites")
        ax2.set_title(f"B  PhosphoELM Kinases (n={len(sites)})", fontweight="bold")
        for bar, val in zip(bars2, kcounts):
            ax2.text(bar.get_width() + 0.1, bar.get_y() + bar.get_height() / 2,
                     str(val), va="center", fontsize=8)
    else:
        ax2.text(0.5, 0.5, "No PhosphoELM data", ha="center", va="center",
                 transform=ax2.transAxes, fontsize=11, color="gray")
        ax2.set_title("B  PhosphoELM Kinases", fontweight="bold")

    plt.tight_layout()
    return _save(fig, os.path.join(output_dir, "Fig33_ptm_network"))


# ── Fig 34: Glycosylation Sites (GlyConnect + GlyGen) ────────────────────────
def plot_glycosylation_sites(results: Dict, gene: str, output_dir: str) -> List[str]:
    """Glycosylation site map from GlyConnect and GlyGen."""
    ptm_adv = results.get("ptm_advanced", {})
    glyconnect = ptm_adv.get("glyconnect", {})
    glygen = ptm_adv.get("glygen", {})

    fig, axes = plt.subplots(1, 2, figsize=(13, 5))
    fig.suptitle(f"Fig 34  Glycosylation Sites – {gene}", fontweight="bold", fontsize=13)

    # Panel A: GlyConnect glycan types
    ax = axes[0]
    glycosylations = glyconnect.get("glycosylations", [])
    if glycosylations:
        type_counts: Dict[str, int] = {}
        for g in glycosylations:
            t = g.get("glycan_type", "Unknown") or "Unknown"
            type_counts[t] = type_counts.get(t, 0) + 1
        ax.pie(list(type_counts.values()), labels=list(type_counts.keys()),
               colors=PALETTE[:len(type_counts)], autopct="%1.0f%%",
               startangle=90, textprops={"fontsize": 9})
        ax.set_title(f"A  GlyConnect Glycan Types (n={len(glycosylations)})",
                     fontweight="bold")
    else:
        ax.text(0.5, 0.5, "No GlyConnect data", ha="center", va="center",
                transform=ax.transAxes, fontsize=11, color="gray")
        ax.set_title("A  GlyConnect Glycan Types", fontweight="bold")

    # Panel B: GlyGen site positions
    ax2 = axes[1]
    gp_list = glygen.get("glycoproteins", [])
    all_sites = []
    for gp in gp_list:
        all_sites.extend(gp.get("glycosylation_sites", []))

    if all_sites:
        positions = []
        types = []
        for s in all_sites[:20]:
            try:
                positions.append(int(s.get("position", 0) or 0))
                types.append(s.get("type", "N-linked") or "N-linked")
            except (ValueError, TypeError):
                pass
        if positions:
            unique_types = list(set(types))
            for i, t in enumerate(unique_types):
                pos_t = [p for p, tp in zip(positions, types) if tp == t]
                ax2.scatter(pos_t, [i] * len(pos_t), s=80, color=PALETTE[i % len(PALETTE)],
                            label=t, alpha=0.8, edgecolors="white", linewidths=0.5)
            ax2.set_xlabel("Amino Acid Position")
            ax2.set_yticks(range(len(unique_types)))
            ax2.set_yticklabels(unique_types, fontsize=9)
            ax2.set_title(f"B  GlyGen Site Positions (n={len(positions)})",
                          fontweight="bold")
            ax2.legend(fontsize=8)
    else:
        ax2.text(0.5, 0.5, "No GlyGen data", ha="center", va="center",
                 transform=ax2.transAxes, fontsize=11, color="gray")
        ax2.set_title("B  GlyGen Site Positions", fontweight="bold")

    plt.tight_layout()
    return _save(fig, os.path.join(output_dir, "Fig34_glycosylation_sites"))


# ── Fig 35: Phosphorylation Prediction (NetPhos + DEPOD) ─────────────────────
def plot_phosphorylation_prediction(results: Dict, gene: str, output_dir: str) -> List[str]:
    """NetPhos prediction scores and DEPOD dephosphorylation data."""
    ptm_adv = results.get("ptm_advanced", {})
    netphos = ptm_adv.get("netphos", {})
    depod   = ptm_adv.get("depod", {})

    fig, axes = plt.subplots(1, 2, figsize=(13, 5))
    fig.suptitle(f"Fig 35  Phosphorylation Prediction – {gene}",
                 fontweight="bold", fontsize=13)

    # Panel A: NetPhos score distribution
    ax = axes[0]
    preds = netphos.get("predictions", [])
    scores = []
    positions = []
    for p in preds:
        try:
            sc = float(p.get("score", "") or "")
            pos = int(p.get("position", 0) or 0)
            scores.append(sc)
            positions.append(pos)
        except (ValueError, TypeError):
            pass

    if scores and positions:
        sc_arr = np.array(scores)
        pos_arr = np.array(positions)
        colors = [PALETTE[0] if s >= 0.5 else PALETTE[1] for s in sc_arr]
        ax.scatter(pos_arr, sc_arr, c=colors, s=40, alpha=0.8,
                   edgecolors="white", linewidths=0.3)
        ax.axhline(0.5, color="gray", linestyle="--", linewidth=1,
                   label="Threshold (0.5)")
        ax.set_xlabel("Amino Acid Position")
        ax.set_ylabel("NetPhos Score")
        ax.set_title(f"A  NetPhos Predictions (n={len(scores)})", fontweight="bold")
        ax.legend(fontsize=8)
        handles = [mpatches.Patch(color=PALETTE[0], label="Predicted (≥0.5)"),
                   mpatches.Patch(color=PALETTE[1], label="Below threshold")]
        ax.legend(handles=handles, fontsize=8)
    else:
        ax.text(0.5, 0.5, "No NetPhos prediction data", ha="center", va="center",
                transform=ax.transAxes, fontsize=11, color="gray")
        ax.set_title("A  NetPhos Predictions", fontweight="bold")

    # Panel B: DEPOD phosphatase distribution
    ax2 = axes[1]
    depod_entries = depod.get("entries", [])
    if depod_entries:
        phosphatase_counts: Dict[str, int] = {}
        for e in depod_entries:
            ph = e.get("phosphatase", "Unknown") or "Unknown"
            phosphatase_counts[ph] = phosphatase_counts.get(ph, 0) + 1
        sorted_ph = sorted(phosphatase_counts.items(), key=lambda x: x[1], reverse=True)
        phs = [p for p, _ in sorted_ph[:10]]
        phcounts = [c for _, c in sorted_ph[:10]]
        bars = ax2.barh(phs, phcounts, color=PALETTE[4],
                        edgecolor="white", linewidth=0.5, alpha=0.85)
        ax2.set_xlabel("Number of Substrates")
        ax2.set_title(f"B  DEPOD Phosphatases (n={len(depod_entries)})",
                      fontweight="bold")
        for bar, val in zip(bars, phcounts):
            ax2.text(bar.get_width() + 0.05, bar.get_y() + bar.get_height() / 2,
                     str(val), va="center", fontsize=8)
    else:
        ax2.text(0.5, 0.5, "No DEPOD data", ha="center", va="center",
                 transform=ax2.transAxes, fontsize=11, color="gray")
        ax2.set_title("B  DEPOD Phosphatases", fontweight="bold")

    plt.tight_layout()
    return _save(fig, os.path.join(output_dir, "Fig35_phosphorylation_prediction"))


# ── Fig 36: Batch Comparison Heatmap ─────────────────────────────────────────
def plot_batch_comparison_heatmap(results: Dict, gene: str, output_dir: str) -> List[str]:
    """
    Multi-gene batch comparison heatmap.
    'results' may contain a 'batch_summary' key with per-gene metrics.
    """
    batch_summary = results.get("batch_summary", {})

    fig, axes = plt.subplots(1, 2, figsize=(14, 6))
    fig.suptitle("Fig 36  Batch Gene Comparison Heatmap",
                 fontweight="bold", fontsize=13)

    if batch_summary:
        genes = list(batch_summary.keys())
        metrics = ["orf_count", "ptm_count", "domain_count",
                   "disease_count", "drug_count", "pathway_count"]
        metric_labels = ["ORFs", "PTMs", "Domains",
                         "Diseases", "Drugs", "Pathways"]

        matrix = np.zeros((len(genes), len(metrics)))
        for i, g in enumerate(genes):
            gdata = batch_summary[g]
            for j, m in enumerate(metrics):
                try:
                    matrix[i, j] = float(gdata.get(m, 0) or 0)
                except (ValueError, TypeError):
                    matrix[i, j] = 0

        # Normalize per column
        col_max = matrix.max(axis=0)
        col_max[col_max == 0] = 1
        norm_matrix = matrix / col_max

        # Panel A: Raw counts heatmap
        ax = axes[0]
        im = ax.imshow(matrix, cmap="YlOrRd", aspect="auto")
        ax.set_xticks(range(len(metrics)))
        ax.set_xticklabels(metric_labels, rotation=35, ha="right", fontsize=9)
        ax.set_yticks(range(len(genes)))
        ax.set_yticklabels(genes, fontsize=9)
        ax.set_title("A  Raw Counts", fontweight="bold")
        plt.colorbar(im, ax=ax, shrink=0.7)
        for i in range(len(genes)):
            for j in range(len(metrics)):
                ax.text(j, i, f"{int(matrix[i, j])}", ha="center", va="center",
                        fontsize=7, color="black" if norm_matrix[i, j] < 0.6 else "white")

        # Panel B: Normalized heatmap
        ax2 = axes[1]
        im2 = ax2.imshow(norm_matrix, cmap=BLUE_RED, aspect="auto", vmin=0, vmax=1)
        ax2.set_xticks(range(len(metrics)))
        ax2.set_xticklabels(metric_labels, rotation=35, ha="right", fontsize=9)
        ax2.set_yticks(range(len(genes)))
        ax2.set_yticklabels(genes, fontsize=9)
        ax2.set_title("B  Normalized (0–1 per metric)", fontweight="bold")
        plt.colorbar(im2, ax=ax2, shrink=0.7, label="Normalized value")
    else:
        # Single-gene fallback: show available data categories
        categories = {
            "Gene/Protein": len(results.get("ncbi_gene", {}).get("data", {}) or {}),
            "Structure":    len(results.get("pdb", {}).get("structures", []) or []),
            "Expression":   len(results.get("gtex", {}).get("tissues", []) or []),
            "Interaction":  len(results.get("string", {}).get("interactions", []) or []),
            "Disease":      len(results.get("disgenet", {}).get("diseases", []) or []),
            "Drug":         len(results.get("chembl", {}).get("compounds", []) or []),
            "Pathway":      len(results.get("kegg", {}).get("pathways", []) or []),
            "PTM":          len(results.get("phosphosite", {}).get("sites", []) or []),
            "ncRNA":        len(results.get("encori_cerna", {}).get("cernas", []) or []),
            "Immune":       len(results.get("timer2", {}).get("immune_correlations", []) or []),
            "ORF":          len(results.get("orf_peptide", {}).get("ncbi_orf", {}).get("orfs", []) or []),
            "Glyco":        len(results.get("ptm_advanced", {}).get("glyconnect", {}).get("glycosylations", []) or []),
        }
        cats = list(categories.keys())
        vals = list(categories.values())

        ax = axes[0]
        bars = ax.bar(cats, vals, color=PALETTE[:len(cats)],
                      edgecolor="white", linewidth=0.5)
        ax.set_xticklabels(cats, rotation=35, ha="right", fontsize=9)
        ax.set_ylabel("Number of Entries")
        ax.set_title(f"A  Data Coverage – {gene}", fontweight="bold")
        for bar, val in zip(bars, vals):
            ax.text(bar.get_x() + bar.get_width() / 2, bar.get_height() + 0.1,
                    str(val), ha="center", va="bottom", fontsize=8)

        ax2 = axes[1]
        non_zero = [(c, v) for c, v in zip(cats, vals) if v > 0]
        if non_zero:
            pie_cats, pie_vals = zip(*non_zero)
            ax2.pie(pie_vals, labels=pie_cats,
                    colors=PALETTE[:len(pie_cats)], autopct="%1.0f%%",
                    startangle=90, textprops={"fontsize": 8})
        ax2.set_title("B  Data Distribution Pie", fontweight="bold")

    plt.tight_layout()
    return _save(fig, os.path.join(output_dir, "Fig36_batch_comparison_heatmap"))


# ── Master function: generate all figures ────────────────────────────────────
def generate_all_figures(results: Dict, gene: str, output_dir: str) -> Dict[str, List[str]]:
    """
    Generate all 16 publication-quality figures.
    Returns dict mapping figure name to list of saved file paths.
    """
    import re as _re
    os.makedirs(output_dir, exist_ok=True)
    figure_files = {}

    figure_funcs = [
        ("Fig1_gene_overview",          plot_gene_overview),
        ("Fig2_protein_domains",        plot_protein_domains),
        ("Fig3_ppi_network",            plot_ppi_network),
        ("Fig4_expression_heatmap",     plot_expression_heatmap),
        ("Fig5_promoter_tf_map",        plot_promoter_tf_map),
        ("Fig6_mirna_summary",          plot_mirna_summary),
        ("Fig7_ptm_distribution",       plot_ptm_distribution),
        ("Fig8_rna_modifications",      plot_rna_modifications),
        ("Fig9_disease_network",        plot_disease_network),
        ("Fig10_pathway_enrichment",    plot_pathway_enrichment),
        ("Fig11_drug_interaction",      plot_drug_interaction),
        ("Fig12_tcm_network",           plot_tcm_network),
        ("Fig13_variant_lollipop",      plot_variant_lollipop),
        ("Fig14_gwas_associations",     plot_gwas),
        ("Fig15_sirna_efficacy",        plot_sirna_efficacy),
        ("Fig16_methylation_profile",   plot_methylation_profile),
        # v3 new figures
        ("Fig17_cerna_network",         plot_cerna_network),
        ("Fig18_circrna_axis",          plot_circrna_axis),
        ("Fig19_lncrna_disease",        plot_lncrna_disease),
        ("Fig20_rbp_binding",           plot_rbp_binding),
        ("Fig21_immune_infiltration",   plot_immune_infiltration),
        ("Fig22_metabolite_network",    plot_metabolite_network),
        ("Fig23_pharmacogenomics",      plot_pharmacogenomics),
        ("Fig24_integrated_landscape",  plot_integrated_landscape),
        # v4 new figures
        ("Fig25_orf_distribution",          plot_orf_distribution),
        ("Fig26_peptide_coverage",          plot_peptide_coverage),
        ("Fig27_immune_epitope_heatmap",    plot_immune_epitope_heatmap),
        ("Fig28_amp_radar",                 plot_amp_radar),
        ("Fig29_interpro_domain_map",       plot_interpro_domain_map),
        ("Fig30_idr_regions",               plot_idr_regions),
        ("Fig31_elm_distribution",          plot_elm_distribution),
        ("Fig32_protein_stability",         plot_protein_stability),
        ("Fig33_ptm_network",               plot_ptm_network),
        ("Fig34_glycosylation_sites",       plot_glycosylation_sites),
        ("Fig35_phosphorylation_prediction",plot_phosphorylation_prediction),
        ("Fig36_batch_comparison_heatmap",  plot_batch_comparison_heatmap),
    ]

    for fig_name, func in figure_funcs:
        try:
            paths = func(results, gene, output_dir)
            figure_files[fig_name] = paths
            print(f"  ✓ {fig_name}: {[os.path.basename(p) for p in paths]}")
        except Exception as e:
            print(f"  ✗ {fig_name}: {e}")
            figure_files[fig_name] = []

    return figure_files


# ── OOP wrapper for main.py compatibility ─────────────────────────────────────
class BioVisualization:
    """
    Object-oriented wrapper around the standalone figure functions.
    Allows main.py to call viz.plot_gene_overview() etc.
    """
    def __init__(self, results: Dict, gene: str, output_dir: str):
        self.results    = results
        self.gene       = gene
        self.output_dir = output_dir
        os.makedirs(output_dir, exist_ok=True)

    def _call(self, fn, *args, **kwargs):
        return fn(self.results, self.gene, self.output_dir, *args, **kwargs)

    def plot_gene_overview(self):           return self._call(plot_gene_overview)
    def plot_protein_domains(self):         return self._call(plot_protein_domains)
    def plot_ppi_network(self):             return self._call(plot_ppi_network)
    def plot_gtex_expression(self):         return self._call(plot_expression_heatmap)
    def plot_promoter_tfbs(self):           return self._call(plot_promoter_tf_map)
    def plot_mirna_targets(self):           return self._call(plot_mirna_summary)
    def plot_ptm_sites(self):               return self._call(plot_ptm_distribution)
    def plot_rna_modifications(self):       return self._call(plot_rna_modifications)
    def plot_disease_associations(self):    return self._call(plot_disease_network)
    def plot_pathway_enrichment(self):      return self._call(plot_pathway_enrichment)
    def plot_drug_targets(self):            return self._call(plot_drug_interaction)
    def plot_tcm_network(self):             return self._call(plot_tcm_network)
    def plot_variant_lollipop(self):        return self._call(plot_variant_lollipop)
    def plot_gwas_associations(self):       return self._call(plot_gwas)
    def plot_sirna_design(self):            return self._call(plot_sirna_efficacy)
    def plot_cpg_methylation(self):         return self._call(plot_methylation_profile)
    # v3 new figures
    def plot_cerna_network(self):           return self._call(plot_cerna_network)
    def plot_circrna_axis(self):            return self._call(plot_circrna_axis)
    def plot_lncrna_disease(self):          return self._call(plot_lncrna_disease)
    def plot_rbp_binding(self):             return self._call(plot_rbp_binding)
    def plot_immune_infiltration(self):     return self._call(plot_immune_infiltration)
    def plot_metabolite_network(self):      return self._call(plot_metabolite_network)
    def plot_pharmacogenomics(self):        return self._call(plot_pharmacogenomics)
    def plot_integrated_landscape(self):    return self._call(plot_integrated_landscape)

    def generate_all(self) -> Dict[str, List[str]]:
        return generate_all_figures(self.results, self.gene, self.output_dir)


# ── Mode-filtered figure generation ──────────────────────────────────────────
def generate_mode_figures(results: Dict, gene: str, output_dir: str,
                           mode: str = "comprehensive") -> Dict[str, List[str]]:
    """Generate only the figures required for the given mode."""
    _mode_map = {
        "comprehensive": list(range(1, 37)),
        "quick":         [1, 2, 3, 4],
        "tcm":           [1, 3, 9, 10, 11, 12],
        "mirna":         [1, 6, 7, 8, 17, 18],
        "variant":       [1, 13, 14],
        "drug_target":   [1, 3, 9, 10, 11, 23],
        "ncrna":         [1, 17, 18, 19, 20, 24],
        "immune":        [1, 9, 21, 22, 23, 24],
        "orf":           [1, 25, 26, 27, 28, 36],
        "peptide":       [1, 26, 27, 28, 36],
        "protein":       [1, 2, 29, 30, 31, 32, 36],
        "ptm_advanced":  [1, 7, 33, 34, 35, 36],
    }
    fig_ids = _mode_map.get(mode, list(range(1, 37)))
    all_figs = generate_all_figures(results, gene, output_dir)
    # Filter to only requested figure IDs
    result = {}
    for fig_name, paths in all_figs.items():
        try:
            fid = int(fig_name.split("_")[0].replace("Fig",""))
            if fid in fig_ids:
                result[fig_name] = paths
        except (ValueError, IndexError):
            result[fig_name] = paths
    return result
