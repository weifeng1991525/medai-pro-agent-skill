---
id: "skill_59e7fe3f13aa444b8533224bca7398e6"
name: "sci-plot-organize"
description: "End-to-end scientific data analysis, publication-grade plotting, multi-document organization, and three independent full-content review rounds. Ships a runnable Python plotting-preset library (77 presets, ~150 SCI chart types across 7 categories, 58 fully coded + 19 templates) with a data-driven auto-selection router (suggest_plot); each preset carries a Chinese when-to-use note and passes a Layout QA protocol. Produces publication-ready English figures plus Chinese figure-caption, manuscript, and analysis-report documents."
category: "data_analysis"
visibility: "private"
---

# SCI Analysis, Publication-Grade Plotting & Organization

## Scope

This skill performs the complete workflow from raw analysis request to publication-ready deliverables: data acquisition/parsing → statistical/omics analysis → publication-grade English figure generation → multi-document organization (Chinese figure-caption doc, Chinese manuscript doc, Chinese analysis-report doc, Excel plotting data, clean analysis code) → three independent full-content review rounds. It explicitly does NOT fabricate data, invent references, or skip review rounds.

It also ships a **runnable Python plotting-preset library** (`scripts/sci_plot_presets/`, 77 registered presets covering ~150 SCI chart types across 7 categories — 58 fully coded + 19 specification templates) with a **data-driven auto-selection router** (`suggest_plot`). Each preset carries a Chinese "何时选用" (when-to-use) note and passes the Layout QA Protocol. See Step 3 → "Runnable Preset Library" and `references/preset_catalog.md`.

## Inputs

- **Uploaded files**: CSV, TSV, Excel (.xlsx/.xls), AnnData (.h5ad), VCF, BED, GTF, FASTA/FASTQ, TXT, JSON, or zipped bundles of the above.
- **Natural-language description**: analysis goals, comparisons, groups, variables, expected outputs — with or without uploaded data.
- **No data uploaded**: skill retrieves from GEO / TCGA / ArrayExpress based on the described accession or disease/gene context.
- **Identifier types**: gene symbols, Ensembl IDs, UniProt accessions, Entrez IDs — reconciled automatically.
- **Expected size**: from a few gene names to whole-genome matrices; routing and compute sizing adapt accordingly.

## Outputs

All deliverables saved to `/mnt/results/` under a Chinese-named folder structure. **所有生成的文件夹名与文件名均不要包含 `_` 而用空格**（强制命名规范，详见 Step 5）：

```
分析结果/
├── 01 差异表达分析/
│   ├── 图1 森林图.png / .svg
│   ├── 图1 作图数据.xlsx
│   ├── 图1 原始数据.csv
│   └── 图1 分析代码.py
├── 02 功能富集分析/
│   └── ...
├── 图说明文档.docx
├── 中文论文.docx
├── 分析报告.docx
└── 作图数据汇总.xlsx
```

- **Figures**: `.png` (300 dpi) + `.svg` (editable text), English labels, external legends, no titles.
- **图说明文档.docx**: per-figure Chinese caption (subtitle → method paragraph → SCI-style result paragraph starting with "结果显示" → Chinese legend), 宋体+Times New Roman 小四, 1.5× line spacing, black.
- **中文论文.docx**: complete Chinese manuscript with embedded figures, reproducible methods, PubMed-verified references with PMIDs.
- **分析报告.docx**: rigorous analysis-method report (statistical rationale, thresholds, correction, assumptions).
- **Excel plotting data**: one sheet per figure with Group / Data / X-axis label / Y-axis label, English, directly copyable.
- **Analysis code (.py)**: SCI-supplementary clean version, fully corresponds to data, no placeholders/simulated data/extra comments.

### Skill package layout (the preset library ships inside the skill)

```
sci-plot-organize/
├── SKILL.md
├── scripts/
│   └── sci_plot_presets/
│       ├── __init__.py        # PRESET_REGISTRY, CATEGORIES, list_presets, get_preset, suggest_plot
│       ├── style.py           # font chain, colorblind palette, rcParams, save_and_qa() (Layout QA + dual export)
│       ├── forest.py          # forest_plot (table-style, flagship)
│       ├── comparison.py      # raincloud (flagship) + box/violin/paired/line/strip … (12 full)
│       ├── diff_viz.py        # volcano family + MA + disease raincloud (6 full)
│       ├── bars.py            # bar/lollipop/dumbbell/error-bar/radial … (11 full)
│       ├── relation.py        # scatter/venn/upset/dot … (11 full + 5 template)
│       ├── partwhole.py       # pie/donut/treemap/waffle/sankey … (8 full + 5 template)
│       ├── scientific.py      # heatmap family + polar (5 full + 6 template)
│       └── basic.py           # radar/funnel/area/step/waveform (5 full + 3 template)
├── references/
│   └── preset_catalog.md      # full 77-row table: 中文名|键|函数|状态|何时选用|数据要求|依赖
└── assets/
    └── previews/              # flagship + core preset example PNGs (validation evidence & selection reference)
```

## Workflow

### Step 1 — Input Parsing & Data Acquisition

1. Inspect uploaded files: column names, dtypes, dimensions, value ranges, metadata (AnnData .obs/.var, VCF headers, sample structure). Surface anomalies (non-integer "counts", build mismatches, ID format inconsistencies) and confirm with the user before proceeding.
2. If only a natural-language description is provided, retrieve the matching dataset from GEO / TCGA / ArrayExpress (confirm accession or disease/gene context with the user first).
3. Auto-detect data type — omics (bulk/sc RNA-seq, proteomics, metabolomics, epigenomics, genomics/variants), wet-lab experimental, generic numerical, or mixed — and route to the matching analysis module.
4. Run data-integrity checks: missing values, outliers, ID-format consistency, genome-build consistency (GRCh37/GRCh38), sample/group structure.

### Step 2 — Analysis (Auto-Routed by Data Type)

- **Omics — bulk RNA-seq**: DESeq2 (or limma-voom / edgeR) differential expression → clusterProfiler GSEA + ORA enrichment → volcano, MA, DEG heatmap, enrichment bubble, GSEA, pathway plots.
- **Omics — scRNA-seq**: Scanpy/Seurat QC → normalization → clustering → cell-type annotation → marker plots → optional trajectory (pseudotime/RNA velocity), cell-cell communication (CellChat, **采用更美观的多种图展示**——circle plot / heatmap / bubble / chord 等多视角组合，而非单一图), spatial analysis.
- **Omics — proteomics**: limma/DEqMS differential protein → volcano, heatmap, PPI network.
- **Omics — metabolomics**: PCA/OPLS-DA → metabolite heatmap, pathway, volcano.
- **Omics — epigenomics**: methylation/ATAC/ChIP differential → DMR/peak plots, heatmaps, β-value distributions.
- **Omics — genomics/variants**: mutation landscape (oncoplot), CNV, circos, Manhattan/QQ, phylogeny.
- **Wet-lab experimental**: t-test / one-way ANOVA / Kruskal-Wallis / paired tests → bar, line, box, violin, survival (KM + Cox), flow cytometry, dose-response, colony, transwell, wound-healing, IHC scoring.
- **Generic numerical**: Pearson/Spearman correlation, linear/logistic regression, chi-square → scatter, correlation matrix, regression, residual, QQ.
- **Mixed**: route each sub-dataset to its module, integrate results.
- **Maximize figures**: for every analysis, generate as many relevant figure types as the data supports (the "尽可能多图" principle), drawing from the catalog below and beyond.

### Step 3 — Publication-Grade Plotting (HARD LAYOUT CONSTRAINTS)

#### Pre-Plot Data Consistency Check (mandatory before drawing AND before every redraw)

无论是首次绘图还是要求重新绘图，动笔前**必须**完成以下核对，未通过不得进入绘图：

1. **原始数据 ↔ 作图数据完全一致**：逐字段核对作图 DataFrame 与原始数据（CSV/Excel/分析中间产物）——行数、列名、数值、分组标签、单位一一对应，不得在搬运/聚合/筛选中丢行、错列、改值。重绘时尤其要确认用的是**同一份原始数据**而非上一次的中间缓存。
2. **图的信息完全**：图必须承载分析所需的全部信息维度（分组、样本量、统计检验、效应量/CI、时间点/剂量等），不得因预设默认值而漏掉关键维度。对照分析目的逐项清点，缺一即补。
3. **图的信息合理**：数值范围、坐标轴刻度、颜色映射、显著性标注须与数据语义一致——例如 HR>1 与红色上调对应、P 值阈值与统计方法匹配、连续变量未被当成类别强行排序。发现任何"图与数据语义不符"立即停笔修正，不得带病保存。

核对通过后再施加下方布局约束。重绘请求（"这张图重画/改样式/换图型"）同样从本核对起跑，不得跳过。

Apply these constraints to EVERY figure, without exception:

1. **External legend**: use `fig.add_axes()` or `gridspec` to allocate a dedicated legend subplot (`ax_leg`) for each panel (row/column).
2. **Physical isolation**: insert a narrow blank spacer column between the data panel and the legend column (`width_ratio=0.2`) so the legend is physically separated from the data area.
3. **Hide axes on legend subplot**: call `set_axis_off()` on `ax_leg`; render only the legend content.
4. **Lock layout on save**: save with `bbox_inches` disabled (do NOT use `bbox_inches='tight'`) to prevent layout recomputation from scrambling the arrangement.
5. **English only**: all axis labels, tick labels, legends, and annotations in English — no Chinese in any figure.
6. **No title**: figures contain no titles.
7. **No occlusion (mandatory overlap detection and redraw)**: after drawing each panel, **强制运行** programmatic bounding-box overlap check (see Layout QA Protocol below). 检测到任何遮挡/截断/超出边界后**必须重绘**，最多5次多策略重试（每次尝试不同策略：调wspace/hspace、缩字号、移图例位置、换width_ratios/height_ratios布局比例），仍失败则降级为简化图（移除部分标注、增大画布figsize、简化布局）。**只有所有遮挡检查通过后才允许保存图片** — 严禁跳过检查或保存有遮挡的图。
8. **Axis limits and ticks (top tick mandatory — SCI publication requirement)**: **所有 Y 轴有数值的图，Y 轴最顶端必须有数值刻度**——这是 SCI 出版的硬性要求，顶端留空白间隙会被审稿人判为排版不规范。explicitly set `ax.set_xlim()` and `ax.set_ylim()`, **且 ylim/xlim 上限必须对齐到最末刻度值** — 不允许 ylim 顶部留有无刻度的空白间隙。使用 `MaxNLocator(integer=True)` 或手动 `set_yticks()` 确保 `max(ax.get_yticks()) == ax.get_ylim()[1]`。例如数据最高2.3则设ylim=2.5，刻度0/0.5/1.0/1.5/2.0/2.5，最末刻度2.5等于ylim上限。matplotlib's default auto-ticks often extend beyond the data range, causing tick labels to be clipped at the figure edge. Always verify tick labels are within `fig.bbox` and the top tick value equals ylim upper bound.
9. **Dual format**: save both `.svg` (editable text, `svg.fonttype='none'`) and `.png` (300 dpi).
10. **Font**: Arial with fallback chain — `matplotlib.rcParams['font.family'] = ['Arial', 'Arimo', 'DejaVu Sans']`. Arial is the target font; Arimo is the metric-compatible substitute when Arial is unavailable; DejaVu Sans is the final fallback. Set `svg.fonttype='none'` so SVG text remains editable. **Arial 在 Linux 沙箱通常不可用**，自动回退到 Arimo（metric-compatible，视觉等效）；勿因 `findfont: Font family 'Arial' not found` 警告误判为错误，回退链已保证出版级字体效果。
11. **Color**: colorblind-friendly palette throughout.
12. **Media output check (mode-dependent, mandatory)**: after saving, every figure must pass a quality gate before it is considered done:
    - **MAX 模式（具备视觉能力）**：对**每一张**保存的图片执行视觉质检——用原分辨率逐图核查**遮挡/截断**（文字被同图层元素覆盖、标签溢出边界、图例压数据、刻度标签相撞）与**信息合理性**（坐标范围/刻度/颜色映射/显著性标注与数据语义一致、无误导性视觉、关键信息维度无缺失）。发现任一问题必须重绘并复检，不得放行。`_qa_ok=True` 不等于视觉通过——程序化布局 QA 查不到"文字被覆盖截断"这类问题，MAX 模式下以视觉核查为准。
    - **text-only 模式（无视觉能力）**：运行 Layout QA Protocol 的程序化 bounding-box 检查作为兜底，并在图注文档中标注"未经视觉核查，建议切到 MAX 模式复检"。
    - 无论哪种模式，blank/unreadable/clipped/low-quality 的图都必须重绘复检后再继续。
13. **Statistical significance marking (SCI convention — mandatory)**: 所有比较组必须准确标注显著性标记，不得遗漏或错标。同一图内存在多组两两比较时，用**符号种类区分比较组**：
    - **第一比较组**用星号体系：`***`(P<0.001) / `**`(P<0.01) / `*`(P<0.05) / `ns`(P≥0.05)。
    - **第二比较组**（同一图内不同比较对象，如 vs Model）用井号体系：`###`(P<0.001) / `##`(P<0.01) / `#`(P<0.05) / `ns`。
    - 标记须与实际 P 值一一对应，标注位置紧贴对应比较组的括号/连线，不得跨组错位；图注须说明符号体系（如 `* vs Control, # vs Model`）。单组比较时只用星号体系。
14. **Bar chart default (error-bar, unified style)**: 柱状图默认采用**误差线柱图**（mean±SD/SEM 误差线），并保持全文柱状图风格统一。**非用户提前告知需要体现每个样本点数据，则不采用豆荚图**（beeswarm_bar）或抖动散点叠加——豆荚图仅在用户明确要求展示个体点时才用，不分大/小样本。

#### Layout QA Protocol (mandatory for every figure)

After drawing and before saving, run this programmatic check to detect overlaps and clipping. **This protocol is mandatory — no figure may be saved until ALL checks pass.**

1. Call `fig.canvas.draw()` to finalize the renderer.
2. For every tick label and axis label in each data panel: get its window extent via `get_window_extent(renderer)` and verify it falls within `fig.bbox` (not clipped by figure edges).
3. For every pair of text artists within the same axes: check `bbox1.overlaps(bbox2)` — flag any overlapping text.
4. For legend text vs data-axis text: verify no legend-panel text overlaps data-panel text.
5. Verify the legend subplot position (`ax_leg.get_position()`) does not overlap the data subplot position (`ax.get_position()`) — the gap must be > 0.
6. **Y-axis top tick alignment (mandatory)**: verify `max(ax.get_yticks()) == ax.get_ylim()[1]` for every data panel — the topmost tick value must equal the ylim upper bound. If not, adjust ylim to align with the top tick (e.g., `ax.set_ylim(0, max(ax.get_yticks()))`) or set explicit ticks via `ax.set_yticks(np.arange(0, ylim_top+step, step))`.
7. **Graphical element overlap check**: for bar charts, verify error bars (capsize, error_kw) do not overlap significance brackets or adjacent bars; for scatter plots, verify jitter does not cause points to overlap axis labels; for multi-panel figures, verify subplot boundaries do not overlap.
8. **Mandatory redraw on failure**: if ANY check (steps 2-7) fails, **must redraw** with adjusted parameters. Retry up to 5 times, each attempt trying a different strategy:
   - Attempt 1: adjust `gridspec` margins (`left`, `right`, `bottom`, `top`) and `wspace`/`hspace`
   - Attempt 2: reduce font sizes (tick labels, axis labels, legend) by 1-2pt
   - Attempt 3: move legend position or reduce legend size
   - Attempt 4: change `width_ratios`/`height_ratios` to redistribute panel space
   - Attempt 5: increase figure size (`figsize`) by 10-20%
   - If all 5 attempts fail: **degrade to simplified figure** (remove non-essential annotations, use larger canvas, simplify to single-panel layout)
9. Only save the figure when ALL checks (steps 2-7) pass. **Never save a figure with known occlusion, clipping, or missing top tick.**

#### Figure Type Catalog (comprehensive but NOT limiting — generate non-preset types as needed)

**A. Transcriptomics (bulk & single-cell RNA-seq)**
Volcano plot, MA plot, DEG heatmap, expression-matrix heatmap, expression boxplot, violin plot, gene-expression dot plot, PCA, t-SNE, UMAP, cell-clustering plot, cell-type annotation plot, marker heatmap, marker bubble plot, marker violin plot, marker dot plot, pseudotime plot, RNA velocity, cell-fate plot, differentiation-trajectory plot, CellChat cell-cell communication, ligand-receptor network, signaling-pathway heatmap, spatial transcriptomics plot, spatial-domain plot, spatially variable gene plot, neighborhood-enrichment plot, differential splicing plot, splicing-event plot, transcript-structure plot, gene co-expression network, WGCNA module plot, module-trait association heatmap, hub-gene plot, regulatory network, TF motif plot, TF-activity heatmap, SCENIC regulon plot.

**B. Functional Enrichment & Pathways**
GO/KEGG enrichment bubble plot, GSEA enrichment plot, GO DAG plot, KEGG pathway plot, pathway-activity heatmap, gene-set enrichment heatmap, enrichment network plot, pathway crosstalk plot, Reactome pathway plot, WikiPathways plot, MSigDB enrichment plot.

**C. Epigenomics**
Methylation-level plot, DMR plot, methylation heatmap, β-value distribution plot, ATAC accessibility plot, peak plot, chromatin-openness heatmap, ChIP-seq enrichment plot, binding-site plot, TF-binding heatmap, histone-modification plot, promoter-region plot, CpG-island plot, regulatory-element plot.

**D. Proteomics**
Protein volcano plot, protein heatmap, protein-expression boxplot, protein-coverage plot, peptide-intensity plot, mass-spec chromatogram, PPI network, protein-complex plot, domain plot, protein-structure plot, AlphaFold confidence plot, docking-result plot.

**E. Metabolomics**
Metabolomics PCA, OPLS-DA plot, metabolite heatmap, metabolic-pathway plot, metabolite boxplot, metabolite-correlation plot, metabolic-flux plot, metabolite volcano plot.

**F. Genomics & Variants**
Oncoplot (mutation landscape), waterfall plot, mutation-spectrum plot, CNV plot, chromosome-distribution plot, circos plot, gene-structure plot, GWAS Manhattan plot, QQ plot, LD-decay plot, haplotype plot, selection-signal plot, population-structure plot, phylogenetic tree, evolutionary tree, sequence-logo plot, conservation plot, sequence-alignment plot.

**G. Wet-lab — Molecular & Cellular** (12 subcategories)

- **G1 Gene expression**: qPCR bar/line plot, RT-qPCR time-course plot, multi-gene expression heatmap, relative-expression bar plot, mRNA-stability decay curve.
- **G2 Protein analysis**: Western blot quantification plot, WB band schematic, multi-protein WB panel, Co-IP quantification, ChIP-qPCR, EMSA, GST pull-down, SPR binding curve, BLI binding curve, ITC thermogram.
- **G3 Reporter assays**: dual-luciferase reporter plot, single-luciferase plot, reporter dose-response curve.
- **G4 Cell viability & proliferation**: CCK-8 viability plot (**默认采用 OD450 原始值绘制**增殖曲线和终点柱状图，Y轴标签为 "OD450 value" 或 "Absorbance at 450 nm"；当数据仅含 fold 值或用户明确要求时使用 fold 值), MTT/MTS/XTT/SRB viability, colony-formation plot (soft agar), EdU/BrdU incorporation, cell-count growth curve, population-doubling plot.
- **G5 Cell death**: apoptosis (Annexin V/PI flow), apoptosis (TUNEL), necrosis, pyroptosis, ferroptosis, autophagy (LC3 puncta), mitophagy.
- **G6 Cell cycle**: PI-stain cell-cycle distribution, BrdU/EdU cell-cycle, G1/S/G2/M proportion plot.
- **G7 Migration & invasion**: Transwell migration, Transwell invasion (Matrigel), wound-healing (scratch) closure plot, closure-rate plot, 3D spheroid invasion.
- **G8 Flow cytometry**: flow scatter plot, flow histogram, flow overlay plot, flow t-SNE, multi-color panel, compensation plot, gating strategy, MFI comparison, population-frequency plot.
- **G9 Microscopy imaging**: immunofluorescence quantification, confocal colocalization, FRET, FRAP, live-cell imaging, Ca2+ imaging, mitochondrial morphology, ER morphology, lysosome staining.
- **G10 Mitochondria & metabolism**: membrane potential (JC-1/TMRE), ROS (DCFH-DA/MitoSOX), ATP, oxygen consumption rate (Seahorse OCR/ECAR), mitochondrial mass.
- **G11 Electrophysiology & gene editing**: patch clamp (voltage/current clamp), action potential, resting membrane potential, LTP/LTD, CRISPR efficiency, indel spectrum, HDR efficiency, base-editing efficiency.
- **G12 Drug response & microbiology**: dose-response curve, IC50, combination index (Bliss/Loewe/HSA), synergy matrix, time-kill curve, MIC/MBC, biofilm formation, bacterial growth curve, plaque assay.

**H. Wet-lab — Animal & Clinical** (14 subcategories)

- **H1 Tumor models**: tumor-growth curve, tumor-weight plot, tumor-volume plot, bioluminescence imaging, metastasis quantification, tumor-regression plot, PDX growth, syngeneic tumor, orthotopic tumor.
- **H2 Survival analysis**: Kaplan-Meier (single/multi-group), Cox forest plot, median survival, hazard-ratio plot.
- **H3 Body metrics**: body-weight curve, body composition, organ weight, organ coefficient, food/water intake, body temperature.
- **H4 Metabolism**: glucose-tolerance test (GTT), insulin-tolerance test (ITT), glucose AUC, insulin level, HbA1c, lipid profile, metabolic rate.
- **H5 Cardiovascular**: blood pressure (systolic/diastolic/mean), heart rate, echocardiography (EF/FS/LVID), ECG/EKG, cardiac hypertrophy, fibrosis, infarct size.
- **H6 Liver & kidney function**: ALT/AST/ALP/GGT/bilirubin, liver histology, liver fibrosis (Masson/Sirius), steatosis (Oil Red O)/NAS score, creatinine/BUN/cystatin C/urine protein, kidney histology, glomerular/tubular injury.
- **H7 Hematology & coagulation**: CBC (WBC/RBC/HGB/PLT), WBC differential, coagulation (PT/APTT/INR/D-dimer).
- **H8 Inflammation & immunity**: cytokine panel (multiplex), CRP/ESR/procalcitonin, inflammation score, immune-cell proportion, immune-organ index.
- **H9 Histopathology**: HE scoring (multi-organ), IHC H-score, tissue TUNEL, Ki67 proliferation index, angiogenesis (CD31/MVD), fibrosis (Masson/Sirius/collagen), inflammation scoring.
- **H10 Neurobehavior**: Morris water maze, open field, rotarod, forced swim, tail suspension, elevated plus maze, novel object recognition, pole test, grip strength, wire hang, gait analysis, neurological score, seizure score.
- **H11 Sensory & skeletal**: optomotor response, auditory brainstem response, ERG (vision), retinal OCT, micro-CT (BMD/BV-TV/Tb.Th), bone histomorphometry, OARSI cartilage score, synovitis.
- **H12 PK/PD & toxicology**: concentration-time curve, AUC/Cmax/Tmax/t1/2/clearance/Vd/bioavailability, PD biomarker, organ-weight ratio, histopathology grade, clinical chemistry, body-weight change.
- **H13 Disease models**: stroke (MCAO infarct/neuro score), myocardial infarction, heart failure, AKI, CKD, liver cirrhosis, NASH/NAFLD, diabetes (STZ), obesity (DIO), arthritis (CIA), EAE, colitis (DSS), asthma (OVA), pulmonary fibrosis (bleomycin), sepsis (CLP), Alzheimer's (APP/PS1/5xFAD), Parkinson's (MPTP/6-OHDA), ALS.
- **H14 Clinical metrics & scores**: laboratory-value comparison, vital-sign trend, medication use, RECIST response (ORR/DCR), PFS/OS/DFS, readmission/LOS/complications/AE, APACHE/SOFA/NEWS, Charlson comorbidity, Barthel/Karnofsky function, VAS/NRS pain, MMSE/MoCA cognition, PHQ-9/GAD-7.

**L. Immune cell function** (independent from G)
NK-cell killing, T-cell killing/CTL, mixed lymphocyte reaction, CFSE proliferation, intracellular cytokine staining, degranulation (CD107a), phagocytosis, ADCC.

**I. Immunity & Tumor Microenvironment**
Immune-infiltration plot, immune-cell proportion plot, CIBERSORT plot, immune-score plot, immune heatmap, immune-cell correlation plot, tumor-purity plot, ESTIMATE plot, immunotherapy-response plot, immune-checkpoint expression plot, TMB plot, MSI plot.

**J. Drug & Therapy**
Drug-sensitivity plot, IC50 plot, dose-response curve, combination-drug plot, resistance-index plot, drug-target network plot, drug combination-index (CI) plot.

**K. General Statistics & Machine Learning**
Correlation matrix, correlation scatter plot, regression plot, residual plot, QQ plot, histogram, density plot, radar plot, Sankey plot, chord plot, dendrogram, circular plot, area plot, stacked plot, error-bar plot, paired plot, multi-group comparison plot, interaction-effect plot, PCA plot, clustering plot, decision-tree plot, feature-importance plot, SHAP plot, confusion matrix, calibration plot, Venn diagram, UpSet plot, network plot, ML volcano plot.

**Non-preset generation principle**: when an analysis produces a visualization need outside this catalog, choose the most appropriate chart type based on data characteristics and analysis purpose (following Tufte's data-visualization principles), ensure it conforms to the publication-grade layout constraints above, and note in the figure-caption document that the figure is "根据分析需求定制" (customized per analysis need).

**预设 vs 自定义绘图选择 (preset vs custom plotting)**: 预设库（58 个 full）需**特定 DataFrame 格式**（固定列名/语义列，如 `forest` 需 `effect_col/lower_col/upper_col/label_col`），适合数据已是干净长表/宽表的标准图型快速出图。但**实际使用中自定义绘图函数比直接调预设更灵活**——因为数据提取逻辑因 Excel 结构而异（用户 Excel 的表头/合并单元格/多 sheet 结构千差万别，硬套预设列名常需反复重构数据）。判断准则：
- 数据已是预设要求的干净长表/宽表 → 用预设（`get_preset(id)(df=...)`）。
- 数据在非标准 Excel 结构中、需灵活提取/聚合/多 sheet 拼接 → 写自定义函数，仍套 `style.apply_style()` + `style.save_and_qa()` 保证出版级样式与 Layout QA，并在图注文档标注"根据分析需求定制"。
- 不要为套预设而强行把非标准 Excel 重构进预设列名；当重构成本高于直接写自定义函数时，优先自定义。

#### Conceptual Schematics (GenerateImage — mandatory for label-driven diagrams)

概念示意图/机制图（mechanism-of-action MOA、drug-target mechanism、pathway map、flowchart、infographic 等以**标签/框/箭头/说明文字为主**的图）**必须用 GenerateImage**，不得用 matplotlib 手绘。理由：matplotlib 手绘机制图标签拥挤、效果粗糙；GenerateImage 专为标签密集型示意图优化。

**工具选型边界**：
- **示意图/机制图/流程图/信息图**（标签驱动，无或极少数值数据）→ GenerateImage。
- **数据驱动图**（bar/line/scatter/heatmap/volcano/forest 等由数值绘制的图）→ matplotlib/seaborn 预设或自定义，**不用** GenerateImage。

**GenerateImage 使用规则**：
1. **prompt 要包含完整布局描述**——垂直/水平流向、每个元素的位置和颜色、箭头方向、文字内容，越具体生成质量越高。例：`"纵向机制图：顶部蓝色框'配体'→向下箭头→中部绿色框'受体'→向下箭头→底部红色框'下游信号通路'，箭头旁标注分子名"` 远优于 `"画一个信号通路机制图"`。
2. **比例匹配内容自然流向**：机制图用 **3:4 纵向**比例（匹配自上而下的机制流向）；时间线图用 **16:9 横向**比例（匹配时间轴自然流向）。
3. 生成后仍需视觉核查（MAX 模式）或程序化检查（text-only 模式），确认标签无遮挡/错位/拼写错误。

#### Composite Figure (multi-panel A/B/C — when hypothesis or paper provided)

当用户提供**假说或论文**时，按支持假说的关键图组合成一个 Figure 带 A/B/C 标记的组图；不提供假说/论文时保持单图独立输出。组图规格：

- **触发条件**：用户提供假说或论文 → 合成组图；否则单图独立。
- **子图统一样式**：所有子图使用统一 **Arial 10pt** 字体、**加粗坐标轴**；使用 **viridis 或 ColorBrewer** 专业配色方案，避免纯色块。
- **排列**：子图按 **A-E 顺序紧凑排列，更紧凑一些**，留白一致且较少（小 wspace/hspace，适配双栏期刊版面）。
- **输出**：最终输出为 **300dpi png**，适配双栏期刊版面；图片**不需要包含图标题**。
- **面板标签**：A, B, C... 使用 **14 号加粗字体**，放在**整个小图的左上角**，注意**不要覆盖图片任何信息**（标签须落在子图绘图区外的留白处，不得压数据/标签/刻度）。
- **中文 Word 版**：组图合成后嵌入 `中文论文.docx`，按 SCI 论文样式整理带图表的中文 Word 版本（字体宋体 + Times New Roman 小四，段落间距 1.5 倍行距，与现有图说明文档/中文论文文档格式一致）。

#### Single-cell Visualization Rules (UMAP clustering & CellChat)

单细胞分析的可视化规范：

- **UMAP 分群云团**：分群后不同细胞形成多个**界限相对清晰的独立"云团"或簇（Clusters）**——同类细胞紧密聚集、异类相互分离，表明不同细胞类群间基因表达特征存在显著差异。
- **分类着色**：图中每个点根据预设元数据（通常是**细胞类型注释或聚类身份**）被赋予不同颜色。
- **图例细节**：图例位于图表的**右上方**，不同细胞类群对应不同颜色。
- **细胞通讯多种图**：CellChat 细胞通讯采用更美观的多种图展示（circle plot / heatmap / bubble / chord 等多视角组合），展示配体-受体互作、信号通路强度、细胞群间权重等不同维度，而非单一图。

#### Flagship Restyled Presets — Forest Plot & Raincloud Plot

Two flagship presets are styled to specific publication references. Preview PNGs live in `assets/previews/`.

**Forest plot (`forest`, table-style Cox/HR)** — `forest.forest_plot()`:
- **Layout**: left text-table columns `Characteristics | Total(N) | HR (95% CI)` + central plot region + right `P value` column. Supports single or side-by-side multi-panel via `panels=` (e.g., two cohorts).
- **Rules**: exactly one horizontal solid line above the header row + one below the body; no outer frame, no grid, no y-axis spine.
- **Reference line**: black dashed vertical line at x=1.0 (`linestyle=(0,(4,4))`).
- **Points & whiskers**: filled circle (default `#D6604D` red / `#4ECDC4` teal, overridable via `point_color`); black capped error bars (`capsize`).
- **X-axis**: ticks only at the bottom of the plot region (auto-scaled to data, e.g., 0.50/0.75/1.00/1.25/1.50); no x-axis under the text columns.
- **Formatting**: HR(95%CI) and P value to 3 decimals; Arial→Arimo→DejaVu font chain; `svg.fonttype='none'`; PNG 300 dpi + SVG; `bbox_inches` disabled to lock layout.
- **Signature**: `forest_plot(df, effect_col, lower_col, upper_col, label_col, n_col=None, p_col=None, ref_line=1.0, xlabel='HR (95% CI)', point_color=..., panels=None, ...)`. Also fits OR/RR/β + CI, not just HR.
- **Cox CI caveat**: with `lifelines`, use `cph.summary['exp(coef) lower 95%']` / `['exp(coef) upper 95%']` (HR scale) — never pass log-HR CIs.

**Raincloud plot (`raincloud`, horizontal half-violin + box + jitter)** — `comparison.raincloud_plot()`:
- **Orientation**: horizontal (value on x, groups on y top-to-bottom).
- **Three elements per group**: half-violin/density above (filled, one color per group) + unfilled black-outlined boxplot (with whiskers & caps) + colored jittered points below.
- **Palette**: default 4-group muted palette `#5FA890 / #E08A4E / #8888C0 / #D98BA8` (matches reference); extends with colorblind-friendly colors for >4 groups; `palette=` overrides.
- **Grid/spines**: light gray vertical grid (`axis='x'`) only; no top/right spine; x-axis aligned to its last tick (Layout QA rule 6).
- **Signature**: `raincloud_plot(df, value_col, group_col, orient='h', palette=..., box=True, points=True, violin_side='top', ...)`. Native matplotlib+seaborn (no deprecated `ptitprince`).

Because both are "axis-inside-element" plots (categorical or self-labeled), their save path uses `run_qa=False` — the numeric top-tick check does not apply to categorical axes; layout is still visually QA'd against the reference.

#### LASSO Dual-Panel Plot (glmnet, no gene labels)

LASSO 回归双面板图规格（本次为作图规范，编码进预设库留后续）：

- **上图**：Misclassification Error vs Log(λ)——红点 + 误差棒，顶部标注非零变量数，虚线标 `lambda.min`。
- **下图**：Coefficients vs Fraction Deviance Explained（`xvar="dev"`）——不同颜色曲线代表变量，右侧**编号图例**（不标基因名）。
- **不标基因名**：两图均不标基因名，用编号图例代替（避免变量多时标签拥挤，且投稿前可隐藏特征名）。
- **glmnet ylab 重复陷阱（重要）**：`plot(cv.glmnet)` 自带 ylab（等于 `cvfit$name`），再手动 `mtext` 会重复。二选一：要么用默认 ylab 不加 `mtext`；要么 `plot(..., ylab="")` 清空后再 `mtext`。切勿既保留默认 ylab 又加 mtext。

#### Correlation Bubble Plot (gene × immune cell)

相关性气泡图规格（本次为作图规范，编码进预设库留后续）：

- **布局**：纵轴基因、横轴免疫细胞类型的**矩形点图**（符合"行=基因、列=免疫细胞"的描述）。
- **气泡颜色** = Spearman r，用**蓝-白-橙** diverging 配色（负相关蓝、零白、正相关橙）。
- **气泡大小** = -log10(FDR)（FDR 越小气泡越大，显著性越高）。
- **FDR≥0.05**：**空心灰点**（标记非显著，与显著实心彩色气泡区分）。

#### Calling Shared Presets for Forest / Table-Style Plots — Hard Lessons

When the task is "调用共享绘图预设做森林图/表格型图"（forest plot、Cox/HR 表、效应量汇总表等带定长文本列的图），以下 6 条为强制注意事项，违反即出文字截断/错色/假通过：

1. **多面板并排慎用于带长文本列的表格型图。** 当每行要显示 `x.xxx (l.lll − u.uuu)` 这类定长文本时，面板数 × 固定列宽比例决定了文字空间；面板越多越容易截断。行数多或标签长时，优先"单面板纵向堆叠 + 换行标签"，用标签前缀（如队列名）替代分面板，而不是无脑并排。
2. **预设的固定列宽/字号无法靠"加宽画布"解决文字截断。** 等比放大画布时，字号常是绝对值（pt），列内可容纳字符数不变。要么换行缩短单行文本，要么减少并排单元，而不是一味加宽 `figsize`。
3. **长标签一律预留换行策略。** 对 `A — B` 形式的复合标签，按分隔符拆成两行（`split(" — ")` → `f"{a}\n— {b}"`），能在不改预设的前提下大幅降低标签列压力。
4. **改共享资源前先判断影响域。** 预设位于多项目共享目录时，改调用层（数据重构、布局参数）而非改源码，避免影响其他项目。优先在调用处传参/重构数据，源码改动需评估跨项目影响。
5. **图必须做视觉核查，不能只看程序返回的 QA 通过。** 布局型 QA（`_qa_ok`）检查不到"文字被同图层其他元素覆盖截断"这类问题，务必用原分辨率人眼/视觉模型核查三个高危位置：**OR 文字末位、标签左端、x 轴刻度间距**。`_qa_ok=True` 不等于图可投稿。
6. **散点按分组重着色依赖 collections 存储顺序，很脆弱。** 若分组信息已能通过标签表达，优先用统一色；确需上色时，务必核查颜色与行的对应关系，别想当然用 `reversed()`——绘制顺序与数据行顺序未必一致。

#### Runnable Preset Library (`scripts/sci_plot_presets/`)

This skill ships a **runnable Python plotting-preset library** covering ~150 SCI chart types organized into 7 category modules. **77 presets are registered: 58 fully coded (call and render immediately) + 19 specification templates** (correct signature + example-data placeholder + recommended library; they `raise NotImplementedError` until completed). Every preset carries a Chinese `when_to_use` ("何时选用") note and a `data_shape` requirement. All full presets already pass the Layout QA Protocol above.

**Import and call:**

```python
import sys; sys.path.insert(0, "scripts")          # relative to the skill root
from sci_plot_presets import (
    PRESET_REGISTRY, CATEGORIES,
    list_presets, get_preset, suggest_plot,
)

# 1) List presets (optionally filter by category / status)
list_presets(category="bars", status="full")        # -> list of preset ids
list_presets(status="template")                       # 19 templates awaiting completion

# 2) Render with example data (df=None) — for preview/self-test ONLY, never real data
fig, ax = get_preset("raincloud")()                   # returns (fig, ax)

# 3) Render with real data — pass df + semantic column args + save_path
result = get_preset("forest")(
    df=my_df, effect_col="HR", lower_col="low", upper_col="high",
    label_col="Characteristics", n_col="N", p_col="P",
    save_path="/mnt/results/图1_森林图.png",
)
# when save_path is given, returns (fig, ax, qa_dict); qa_dict["_qa_ok"] must be True
```

- **Function contract**: `func(df=None, *, <semantic_col_args>, palette=None, save_path=None, figsize=..., ...) -> (fig, ax)` — or `(fig, ax, qa_dict)` when `save_path` is given.
- `df=None` triggers a **seed=42 example-data generator** (preview/self-test only). **Never feed real user data through the example generator; always pass `df` explicitly for real analyses** (the no-fabrication rule still applies).
- All presets call `style.apply_style()` (font chain, colorblind palette, `svg.fonttype='none'`) at import and route saving through `style.save_and_qa()`, which runs the full Layout QA Protocol + dual PNG/SVG export with `bbox_inches` disabled.
- `PRESET_REGISTRY[id]` → `{"func", "category", "cn_name", "when_to_use", "data_shape", "status", "deps"}`. `CATEGORIES` maps the 7 category codes → Chinese names.
- Category codes: `compare` (比较/分布), `bars` (柱状), `relation` (关系), `partwhole` (局部-整体), `scientific` (科学专用), `diff` (差异/效应), `basic` (基础/结构).
- **Full per-preset table** (中文名 / 键 / 函数 / 状态 / 何时选用 / 数据要求 / 依赖): see `references/preset_catalog.md`.
- **Templates**: 5 in `relation` (chord, meteor, raindrop, dot_matrix, scatter_pie), 5 in `partwhole` (half_pie, moon_phase_pie, packed_circles, voronoi_treemap, swim_lane), 6 in `scientific` (chromosome_ideogram, plasmid_map, phylo_tree, sequence_logo, sequence_matrix, anatomical_map), 3 in `basic` (flowchart, gantt, sunburst). Each names its recommended library in the docstring; complete the body and flip `status="full"` to enable.

#### Auto-Selection Routing (`suggest_plot`)

`suggest_plot(data_profile)` maps a **data-structure profile** to the most defensible chart types, each with a Chinese `why` (为什么选它) and `avoid_when` (什么时候不要用). It returns `{"recommended": [{preset, cn_name, status, why, avoid_when}, ...], "profile": ...}`. Use it to pick a preset when the analyst hasn't fixed a chart type.

**美观优先原则 (prefer richer chart types over bars)**: 除用户明确指定柱状图外，`suggest_plot` 优先推荐比柱状图更美观且信息更丰富的图型（云雨图、箱琴图、带边际分布散点、嵌套环、桑基、平滑曲线带等）；柱状图仅作 fallback 或用户明确要求时使用。在数据适配的前提下选视觉更精致的图型，但不为美观牺牲信息准确性。

**Profile keys**: `n_categorical`, `n_continuous`, `paired` (bool), `sample_size` ("small"|"large"), `effect_ci` (bool), `de` (bool) + `de_dense`/`de_multi`/`de_mean`, `sets` (int), `composition` (bool) + `hierarchy`/`flow`/`n_samples`, `time` (bool), `matrix`/`matrix_two_values`, `cyclic` (bool).

| Data profile | Recommended (in order) | Rationale |
|---|---|---|
| Effect size + 95% CI (`effect_ci`) | `forest` | HR/OR/RR/β + CI 的表格式汇总；多因素/亚组/meta 首选。不用于原始分布或趋势。 |
| Differential expression (`de`) | `volcano` (+`gradient_volcano` if `de_dense`, `grouped_volcano` if `de_multi`, `ma` if `de_mean`) | logFC + padj 的显著性全景；点极多用渐变密度、比多组用分组、看表达依赖偏倚用 MA。 |
| Set intersections (`sets`) | ≤3 → `proportional_venn`；≥4 → `upset` | 集合少用面积成比例韦恩；集合多韦恩不可读，改 UpSet 组合条形。 |
| Composition / 占比 (`composition`) | `nested_donut` (if `hierarchy`) / `sankey` (if `flow`) / `percent_stacked_bar` (if `n_samples`≥4) / `donut` | 层级用嵌套环、流向用桑基、多样本对比用百分比堆叠柱、少类别单样本用甜甜圈。 |
| 2 continuous vars (`n_continuous`=2) | `correlation_scatter` (+分组/分面变体) | 两连续变量相关性+回归+置信带；分组比较用 grouped、子集分面用 faceted。 |
| Time / trend (`time`) | `line`, `smooth_curve` | 等距/有序 x 的趋势；含噪用局部加权平滑曲线。 |
| 1 categorical + 1 continuous, large n | `raincloud`, `box_violin`, `grouped_box` | 大样本同时看分布形状+四分位+原始点；两层分组用分组箱线。 |
| 1 categorical + 1 continuous, small n | `error_bar` (默认), `beeswarm_bar`/`strip` (仅用户要求展示个体点) | 小样本(n≈3-8)湿实验默认误差线柱图(mean±SD)，全文柱状图统一；仅当用户提前告知需体现每个样本点时才用豆荚图/抖动散点。 |
| Paired design (`paired`) | `paired_raincloud`, `paired`, `dumbbell` | 配对/重复测量的逐样本连线与分布；多类别两状态差距用哑铃。 |
| 1 categorical only (`n_continuous`=0) | `bar_1d`, `lollipop` | 少数类别单值大小；类别多改棒棒糖省墨。 |
| Cyclic / periodic (`cyclic`) | `radial_bar`, `polar_heatmap` | 周期性类别（月/时/角度）沿半径或极坐标矩阵。 |
| (fallback) | `bar_1d` | 画像不明确时的安全默认。 |

Each recommendation is annotated with `avoid_when` so the analyst can reject a poor fit. `suggest_plot` never fabricates data — it only advises which registered preset to feed real data into.

### Step 4 — Document Generation

Generate all five deliverable types, in this order:

1. **Excel plotting data** (per figure): one sheet per figure containing Group, Data, X-axis label, Y-axis label — all English, directly copyable with no extra explanation needed. Also produce a combined `作图数据汇总.xlsx`.
2. **Analysis code (.py)** (per figure): clean SCI-supplementary version, fully corresponds to the data and figure, no placeholders, no simulated data, no extra commentary. Record software versions and random seed (seed=42) in a header comment.
3. **图说明文档.docx**: one Chinese caption per figure, structured as:
   - **Subtitle**: a short Chinese title derived from the figure's conclusion.
   - **Method paragraph**: one paragraph concisely stating what was measured, by what method, for what target — do NOT use the words "实验方法".
   - **Result paragraph**: a new paragraph starting with "结果显示", SCI-style professional Chinese description matching the figure exactly, including details, referencing panel labels (图1A, 图1B…), written as a single paragraph (no bullet points).
   - **Chinese legend**: the figure legend in Chinese.
   - Format: 宋体 + Times New Roman 小四 (12pt), 1.5× line spacing, black, paragraph spacing before/after = 0.
4. **中文论文.docx**: complete Chinese manuscript with embedded figures, structured as 摘要 / 引言 / 方法 / 结果 / 讨论 / 参考文献. Methods must be strictly reproducible (parameters, thresholds, software versions, random seed). References must be PubMed-verified (real existence confirmed) with PMIDs added, Vancouver style. Same font/spacing format as above.
5. **分析报告.docx**: standalone rigorous analysis-method report explaining statistical rationale, threshold choices, multiple-testing correction, assumption tests and fallbacks, and per-analysis reproducibility details. Same font/spacing format.

For all Word documents: write to `/workspace/` first, then `cp` to `/mnt/results/` (R `file.copy()` produces 0-byte files on S3-backed paths; use shell `cp`).

Excel 同理：pandas `to_excel` 直接写 `/mnt/results/` 会产生 **0 字节文件**（S3 FUSE 不支持随机写入，`.xlsx` 是 ZIP 随机写入格式），必须先 `to_excel` 到 `/workspace/` 再 shell `cp` 到 `/mnt/results/`。切勿 `df.to_excel("/mnt/results/xxx.xlsx")` 直写。

### Step 5 — Chinese Folder Organization

- **命名硬约束（强制）**：所有生成的文件夹名与文件名均**不要包含 `_` 而用空格**——如 `01 差异表达分析/`、`图1 森林图.png`、`图1 作图数据.xlsx`。下划线仅允许出现在技能包内部 Python 模块名（`sci_plot_presets/`、`forest.py` 等代码标识符，非生成文件名）。
- Create numbered Chinese directories by analysis category (e.g., `01 差异表达分析/`, `02 功能富集分析/`, `03 免疫浸润分析/`).
- Within each directory, name files as `图N 图名.png/.svg`, `图N 作图数据.xlsx`, `图N 原始数据.csv`, `图N 分析代码.py`（图名与后缀间用空格，不用下划线）。
- Figure numbers in filenames must strictly match the panel references in the caption document and manuscript.
- Place the three Word documents and the combined Excel at the root of `分析结果/`.

### Step 6 — Three Independent Full-Content Review Rounds

Run THREE complete, independent review rounds. Each round reviews ALL content (all figures, all data, all code, all documents, all references) across ALL eight dimensions:

1. Figure occlusion: no overlap/truncation/coverage; all elements clearly visible.
2. Cross-validation: key statistical values match source-data files and code.
3. Excel plotting data matches the actual figure data.
4. PubMed verification: every reference confirmed real, PMID added. **Verification must match the PMID to the cited paper's title, first author, and journal — not merely confirm the PMID exists.** A PMID may exist but point to a completely different paper. Procedure: query NCBI E-utilities `esummary` with the PMID, then verify that (a) the returned title contains the cited work's key terms, (b) the first author surname matches, and (c) the journal name matches. If any mismatch, search `esearch` by author+title keywords to find the correct PMID. Only accept the reference when all three fields match.
5. Method reproducibility: parameters, thresholds, software versions, random seed.
6. Code–method consistency: code matches the written method description.
7. Scientific soundness: logic, conclusions, biological plausibility.
8. Publication readiness: SCI-level figure types and quality.

**Per-round protocol**:
- Independently audit every figure, data file, code file, document, and reference against all eight dimensions.
- Record every issue found.
- Fix every issue immediately; re-verify the affected parts after fixing.
- Only advance to the next round when the current round finds no remaining issues.
- After all three rounds, perform a final full re-check to confirm directly-publishable quality.

Act as both reviewer and editor: provide professional suggestions, implement them, and re-verify until the output is free of obvious errors and ready for publication.

## Scientific Caveats

- **Genome build**: confirm GRCh37 vs GRCh38 from headers/metadata; never mix builds. Flag and confirm with the user if ambiguous.
- **Identifier consistency**: reconcile gene symbol → Ensembl → UniProt → Entrez before cross-database queries; never assume one-to-one mapping.
- **Statistical assumptions**: name assumption tests and fallbacks (e.g., Shapiro-Wilk for normality → non-parametric if violated; Schoenfeld residuals for Cox PH → report time-averaged effects if violated).
- **Multiple testing**: always name the correction method and adjusted threshold (default BH-FDR, padj < 0.05; |log2FC| > 1 for omics DE; p < 0.05 for wet-lab/generic).
- **No fabrication**: never invent data, simulate values, or fabricate references. All findings come from provided/retrieved data and PubMed-verified sources.
- **Discovery-only flag**: when no external validation cohort exists, flag ML/predictive results as discovery-only.
- **Sample adequacy**: note EPV ≥ 10 for regression; handle class imbalance explicitly (stratified CV, class weights).
- **Software versions**: record exact versions of all tools/packages in methods; use seed=42 for all stochastic processes.
- **lifelines Cox CI scale**: when using the `lifelines` package for Cox proportional hazards, the `confidence_intervals_` attribute returns intervals on the log-HR (coef) scale, NOT the HR scale. Always use `cph.summary['exp(coef) lower 95%']` and `cph.summary['exp(coef) upper 95%']` for forest plots and reporting — never pass log-scale CI values to `errorbar()` as HR-scale values (this causes negative error bar errors).
- **Limitations placement**: the 分析报告.docx is the dedicated document for rigorous limitations discussion (sample size, assumption violations, confounders). The 中文论文.docx discussion section should briefly acknowledge key limitations and reference the analysis report for full detail. Do not omit limitations from either document.
- **Random-access formats**: for `.h5ad`/`.h5`/`.xlsx`/`.docx`/`.pptx`, write to `/workspace/` first, then `cp` to `/mnt/results/`. S3 FUSE 不支持随机写入——`pandas.to_excel`、R `file.copy()` 直写 `/mnt/results/` 会产生 0 字节文件；`.xlsx` 是 ZIP 随机写入格式尤甚。务必先写本地 `/workspace/` 再 shell `cp`。
- **CCK-8 data handling**: when raw data contains both OD450 original values and OD450/fold fold-change values, **default to OD450 original values** for plotting (growth curve + endpoint bar). Only use fold-change values when the data solely contains fold values or when the user explicitly requests fold-change plotting. Y-axis label should be "OD450 value" or "Absorbance at 450 nm" for OD450 plots, "Cell viability (OD450 fold change)" for fold plots.
- **Y-axis top tick mandatory (SCI publication requirement)**: **所有 Y 轴有数值的图，Y 轴最顶端必须有数值刻度**——SCI 出版硬性要求，顶端留无刻度空白间隙会被判为排版不规范。every figure's Y-axis (and X-axis where applicable) must have a tick label at the topmost position — `max(ax.get_yticks())` must equal `ax.get_ylim()[1]`. Never leave a gap between the top tick and ylim upper bound. Use `MaxNLocator(integer=True)` or explicit `set_yticks()` to ensure alignment.
- **Mandatory overlap detection and redraw**: every figure must pass the full Layout QA Protocol (steps 1-9) before saving. If any overlap, clipping, or missing top tick is detected, the figure MUST be redrawn (up to 5 retry attempts with different strategies, then degrade to simplified figure). Never save a figure with known layout issues.
- **Conceptual schematics via GenerateImage (mandatory)**: 概念示意图/机制图/流程图/信息图（标签驱动的图）必须用 GenerateImage，不得用 matplotlib 手绘——matplotlib 手绘机制图标签拥挤、效果粗糙，GenerateImage 专为标签密集型示意图优化。数据驱动图（bar/line/scatter/heatmap/volcano 等）仍用 matplotlib/seaborn，不用 GenerateImage。
- **GenerateImage prompt & aspect ratio**: prompt 须含完整布局描述（流向/元素位置与颜色/箭头方向/文字内容，越具体质量越高）；机制图用 3:4 纵向比例（匹配自上而下机制流向），时间线图用 16:9 横向比例（匹配时间轴流向）。生成后仍需视觉/程序化核查标签无遮挡错位。
- **Statistical marking convention (SCI)**: 所有比较组必须准确标注显著性标记。第一比较组用星号体系（`***`/`**`/`*` 对应 P<0.001/0.01/0.05），第二比较组用井号体系（`###`/`##`/`#` 对应同级别），符号种类区分比较组、符号数量区分显著性层级；图注须说明符号体系（如 `* vs Control, # vs Model`）。标记须与实际 P 值一一对应，不得跨组错位或遗漏。
- **Bar chart default (error-bar, unified)**: 柱状图默认误差线柱图（mean±SD/SEM），全文柱状图风格统一；豆荚图（beeswarm_bar）仅在用户明确要求展示每个样本点时才用，不分大/小样本。非提前告知不得用豆荚图替代误差线柱图。
- **Prefer richer chart types over bars**: 除用户明确指定柱状图外，优先选比柱状图更美观且信息更丰富的图型（云雨图/箱琴图/带边际散点/嵌套环/桑基/平滑曲线带等），柱状图降为 fallback；在数据适配前提下选视觉更精致的图型，但不为美观牺牲信息准确性。

## Compute & Resource Guidance

| Data type | RAM | Est. time | Execution target |
|---|---|---|---|
| bulk RNA-seq (DESeq2) | 8–16 GB | 10–30 min | ManageMachine (16 CPU / 32 GB) |
| scRNA-seq (Scanpy) | 16–32 GB | 30–60 min | ManageMachine (16 CPU / 64 GB) |
| Wet-lab / generic numerical | < 2 GB | < 5 min | default worker-0 |
| Plotting + document generation | < 4 GB | < 10 min | default worker-0 |

- Use `ManageMachine` to create right-sized machines for omics workloads; keep light data on the default machine.
- For long omics jobs, chunk into ≤1–2 h pieces with checkpoints to `/mnt/shared-workspace/`.
- Estimate remaining time from measured throughput after a pilot chunk, not from LLM-only guesses.

## Default Assumptions (adjustable per task)

- Differential expression: padj < 0.05 AND |log2FC| > 1.
- Wet-lab / generic statistics: p < 0.05.
- Multiple-testing correction: BH-FDR (default).
- Figure format: SVG + PNG (300 dpi) dual format.
- Public databases: GEO / TCGA / ArrayExpress.
- Reference style: Vancouver, with PMID.
- Figure font: Arial; Word font: 宋体 + Times New Roman 小四 (12pt), 1.5× line spacing.
- Random seed: 42.
- Software versions: use currently installed versions; record them explicitly in methods.
