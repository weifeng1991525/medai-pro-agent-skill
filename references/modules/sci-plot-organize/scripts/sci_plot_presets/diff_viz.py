"""
Differential-expression visualization presets.

volcano (basic / grouped / diagonal / gradient) + MA (long / wide) +
disease-vs-nondisease raincloud + paired-sample raincloud. Runnable with no
args; each saves through style.save_and_qa (Layout QA on numeric axes).
"""
from __future__ import annotations
import numpy as np
import pandas as pd
import matplotlib.pyplot as plt
from . import style


def _example_de(n=2000, seed=42):
    r = style.rng(seed)
    lfc = r.normal(0, 1.1, n)
    # inflate tails
    lfc[: n // 10] += r.normal(3, 0.6, n // 10)
    lfc[n // 10: n // 5] -= r.normal(3, 0.6, n // 10)
    base = -np.log10(np.clip(r.beta(0.6, 6, n), 1e-8, 1))
    pval = base + np.abs(lfc) * r.uniform(0.3, 1.0, n)
    genes = [f"G{i}" for i in range(n)]
    return pd.DataFrame({"gene": genes, "log2FC": lfc, "neglog10p": pval,
                         "baseMean": r.lognormal(4, 1.2, n)})


def volcano_plot(df=None, *, lfc_col="log2FC", p_col="neglog10p", label_col="gene",
                 lfc_thresh=1.0, p_thresh=1.30103, n_labels=8, gradient=False,
                 xlabel="log2 fold change", ylabel="-log10 (P value)",
                 save_path=None, figsize=(6.0, 5.4)):
    """Volcano plot: log2FC vs -log10(P), up/down/NS colored, top genes labeled.

    when_to_use: differential expression / proteomics results. Set gradient=True
    to color by significance intensity (渐变火山) for very dense results.
    p_col expects -log10(P); thresholds default padj<0.05 & |log2FC|>1.
    """
    style.apply_style()
    if df is None:
        df = _example_de()
    x = df[lfc_col].to_numpy(float)
    y = df[p_col].to_numpy(float)
    up = (x > lfc_thresh) & (y > p_thresh)
    dn = (x < -lfc_thresh) & (y > p_thresh)
    ns = ~(up | dn)
    fig, ax = plt.subplots(figsize=figsize)
    if gradient:
        sig = up | dn
        sc = ax.scatter(x[sig], y[sig], c=y[sig], cmap="viridis", s=14,
                        edgecolors="none", zorder=2)
        ax.scatter(x[ns], y[ns], color=style.NS_COLOR, s=8, alpha=0.4,
                   edgecolors="none", zorder=1)
        cb = fig.colorbar(sc, ax=ax, fraction=0.046, pad=0.02)
        cb.set_label(ylabel)
    else:
        ax.scatter(x[ns], y[ns], color=style.NS_COLOR, s=8, alpha=0.45,
                   edgecolors="none", zorder=1, label="NS")
        ax.scatter(x[up], y[up], color=style.UP_COLOR, s=14, alpha=0.8,
                   edgecolors="none", zorder=2, label="Up")
        ax.scatter(x[dn], y[dn], color=style.DOWN_COLOR, s=14, alpha=0.8,
                   edgecolors="none", zorder=2, label="Down")
    ax.axvline(lfc_thresh, ls="--", color="#999", lw=0.9)
    ax.axvline(-lfc_thresh, ls="--", color="#999", lw=0.9)
    ax.axhline(p_thresh, ls="--", color="#999", lw=0.9)
    # label top genes
    if label_col in df and n_labels > 0:
        cand = df[up | dn].copy()
        cand["score"] = cand[p_col] * cand[lfc_col].abs()
        top = cand.nlargest(n_labels, "score")
        try:
            from adjustText import adjust_text
            texts = [ax.text(rw[lfc_col], rw[p_col], rw[label_col], fontsize=8)
                     for _, rw in top.iterrows()]
            adjust_text(texts, ax=ax, expand=(1.6, 1.9), force_text=(0.5, 0.8),
                        arrowprops=dict(arrowstyle="-", color="#888", lw=0.5))
        except Exception:
            for _, rw in top.iterrows():
                ax.text(rw[lfc_col], rw[p_col], rw[label_col], fontsize=8)
    ax.set_xlabel(xlabel); ax.set_ylabel(ylabel)
    style.despine(ax, top=True, right=True)
    if not gradient:
        ax.legend(loc="center left", bbox_to_anchor=(1.01, 0.5), frameon=False)
        fig.subplots_adjust(left=0.12, right=0.82, top=0.95, bottom=0.11)
    else:
        fig.subplots_adjust(left=0.12, right=0.88, top=0.95, bottom=0.11)
    if save_path:
        return fig, ax, style.save_and_qa(fig, save_path)
    return fig, ax


def grouped_volcano_plot(df=None, *, lfc_col="log2FC", p_col="neglog10p",
                         group_col="contrast", lfc_thresh=1.0, p_thresh=1.30103,
                         save_path=None, figsize=(7.6, 5.2)):
    """Grouped/faceted volcano: several contrasts as horizontal strips colored
    by up/down, x = log2FC, y = contrast category (分组火山).

    when_to_use: compare DE direction/magnitude across multiple contrasts or
    cell types in one compact figure.
    """
    style.apply_style()
    if df is None:
        parts = []
        for k, g in enumerate(["C1_vs_Ctrl", "C2_vs_Ctrl", "C3_vs_Ctrl"]):
            d = _example_de(800, seed=42 + k)
            d[group_col] = g
            parts.append(d)
        df = pd.concat(parts, ignore_index=True)
    groups = list(pd.unique(df[group_col]))
    fig, ax = plt.subplots(figsize=figsize)
    r = style.rng(5)
    for i, g in enumerate(groups):
        sub = df[df[group_col] == g]
        x = sub[lfc_col].to_numpy(float); y = sub[p_col].to_numpy(float)
        jit = r.uniform(-0.28, 0.28, len(sub))
        up = (x > lfc_thresh) & (y > p_thresh)
        dn = (x < -lfc_thresh) & (y > p_thresh)
        ns = ~(up | dn)
        ax.scatter(x[ns], np.full(ns.sum(), i) + jit[ns], color=style.NS_COLOR,
                   s=6, alpha=0.35, edgecolors="none", zorder=1)
        ax.scatter(x[up], np.full(up.sum(), i) + jit[up], color=style.UP_COLOR,
                   s=12, alpha=0.75, edgecolors="none", zorder=2)
        ax.scatter(x[dn], np.full(dn.sum(), i) + jit[dn], color=style.DOWN_COLOR,
                   s=12, alpha=0.75, edgecolors="none", zorder=2)
    ax.axvline(lfc_thresh, ls="--", color="#999", lw=0.9)
    ax.axvline(-lfc_thresh, ls="--", color="#999", lw=0.9)
    ax.axvline(0, color="#555", lw=0.8)
    ax.set_yticks(range(len(groups))); ax.set_yticklabels(groups)
    ax.set_xlabel("log2 fold change")
    style.despine(ax, top=True, right=True)
    ax.set_ylim(-0.6, len(groups) - 0.4)
    h = [plt.Line2D([0], [0], marker="o", ls="", mfc=c, mec="none")
         for c in [style.UP_COLOR, style.DOWN_COLOR, style.NS_COLOR]]
    ax.legend(h, ["Up", "Down", "NS"], loc="center left",
              bbox_to_anchor=(1.01, 0.5), frameon=False)
    fig.subplots_adjust(left=0.16, right=0.84, top=0.95, bottom=0.12)
    if save_path:
        return fig, ax, style.save_and_qa(fig, save_path)
    return fig, ax


def ma_plot(df=None, *, mean_col="baseMean", lfc_col="log2FC", p_col="neglog10p",
            lfc_thresh=1.0, p_thresh=1.30103, save_path=None, figsize=(6.0, 5.0)):
    """MA plot: log2 mean expression (x) vs log2 fold change (y), sig colored.

    when_to_use: DESeq2/edgeR style diagnostic — shows fold change vs expression
    level and reveals intensity-dependent bias. Complementary to the volcano.
    """
    style.apply_style()
    if df is None:
        df = _example_de()
    a = np.log2(df[mean_col].to_numpy(float) + 1)
    m = df[lfc_col].to_numpy(float)
    sig = (np.abs(m) > lfc_thresh) & (df[p_col].to_numpy(float) > p_thresh)
    fig, ax = plt.subplots(figsize=figsize)
    ax.scatter(a[~sig], m[~sig], color=style.NS_COLOR, s=7, alpha=0.4, edgecolors="none")
    up = sig & (m > 0); dn = sig & (m < 0)
    ax.scatter(a[up], m[up], color=style.UP_COLOR, s=12, alpha=0.8, edgecolors="none", label="Up")
    ax.scatter(a[dn], m[dn], color=style.DOWN_COLOR, s=12, alpha=0.8, edgecolors="none", label="Down")
    ax.axhline(0, color="#555", lw=0.9)
    ax.axhline(lfc_thresh, ls="--", color="#999", lw=0.8)
    ax.axhline(-lfc_thresh, ls="--", color="#999", lw=0.8)
    ax.set_xlabel("log2 mean expression"); ax.set_ylabel("log2 fold change")
    style.despine(ax, top=True, right=True)
    ax.legend(loc="center left", bbox_to_anchor=(1.01, 0.5), frameon=False)
    fig.subplots_adjust(left=0.12, right=0.82, top=0.95, bottom=0.11)
    if save_path:
        return fig, ax, style.save_and_qa(fig, save_path)
    return fig, ax


def disease_raincloud(df=None, *, value_col="score", group_col="status",
                      palette=None, save_path=None, figsize=(6.5, 4.2)):
    """Disease vs non-disease raincloud (two-group signature comparison).

    when_to_use: compare a continuous signature/score between disease and
    control (or any two clinical groups) showing distribution + box + points.
    """
    from .comparison import raincloud_plot
    if df is None:
        r = style.rng(42)
        n = 200
        df = pd.DataFrame({
            "status": ["Non-disease"] * n + ["Disease"] * n,
            "score": np.concatenate([r.normal(0, 1, n), r.normal(1.4, 1.1, n)]),
        })
    return raincloud_plot(df, value_col=value_col, group_col=group_col,
                          palette=palette or ["#4C9BD4", "#D6604D"], orient="h",
                          xlabel="Signature score", ylabel="Group",
                          save_path=save_path, figsize=figsize)


if __name__ == "__main__":
    for name, fn in [("volcano_demo", volcano_plot),
                     ("volcano_gradient_demo", lambda **k: volcano_plot(gradient=True, **k)),
                     ("grouped_volcano_demo", grouped_volcano_plot),
                     ("ma_demo", ma_plot), ("disease_raincloud_demo", disease_raincloud)]:
        res = fn(save_path=f"/workspace/preset_dev/previews/{name}")
        print(name, "QA:", res[2]["_qa_ok"], res[2]["_qa_issues"][:2])
    print("done")
