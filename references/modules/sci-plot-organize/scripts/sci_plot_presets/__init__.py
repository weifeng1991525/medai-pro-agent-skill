"""
sci_plot_presets — publication-grade SCI figure preset library.

A registry of runnable matplotlib/seaborn plotting presets. Each preset:
  - is a callable ``func(df=None, *, <semantic columns>, palette=None,
    save_path=None, ...) -> (fig, ax)`` or ``(fig, ax, qa_dict)`` when
    ``save_path`` is given;
  - runs with NO arguments (built-in seed=42 example data) so it is instantly
    previewable — example data is for preview ONLY and never substitutes for a
    user's real data;
  - shares one publication style (``style.py``) and passes the Layout QA
    Protocol (overlap / clipping / numeric top-tick alignment) before saving
    dual PNG (300 dpi) + editable SVG.

Two entry points drive automatic figure selection:
  - ``list_presets(category=None)`` — browse the catalog.
  - ``suggest_plot(data_profile)`` — map a described data shape to the most
    reasonable preset(s), with a Chinese rationale ("为什么选它 / 什么时候不要").

Status values:
  - ``"full"``     : fully implemented + rendered + Layout-QA validated.
  - ``"template"`` : importable skeleton with when_to_use + recommended library;
    calling it raises NotImplementedError with build instructions. Complete on
    demand.
"""
from __future__ import annotations

from . import style
from . import forest
from . import comparison
from . import diff_viz
from . import bars
from . import relation
from . import partwhole
from . import scientific
from . import basic

# Category codes (align with the 12 groups the user listed) -------------------
CATEGORIES = {
    "compare":   "基础/分布比较图表",
    "bars":      "柱状比较图表",
    "relation":  "关系情况类 / 特殊关系",
    "partwhole": "局部整体",
    "scientific":"科学图表 / 其他专业",
    "diff":      "差异可视化",
    "basic":     "基础图表",
}


def _p(func, category, cn_name, when_to_use, data_shape, status="full", deps=None):
    return {
        "func": func,
        "category": category,
        "cn_name": cn_name,
        "when_to_use": when_to_use,
        "data_shape": data_shape,
        "status": status,
        "deps": deps or ["matplotlib", "numpy", "pandas"],
    }


# =============================================================================
# PRESET REGISTRY
# =============================================================================
PRESET_REGISTRY = {
    # ----------------------------------------------------- forest
    "forest": _p(
        forest.forest_plot, "diff", "森林图（表格式）",
        "效应量+95%置信区间的表格式汇总（Cox HR / logistic OR / RR / meta beta）；"
        "多因素模型、亚组分析首选。支持并排双面板。不用于原始分布或趋势。",
        "DataFrame(label, effect, low, high[, N, P])；或多组 panels。",
        deps=["matplotlib", "numpy", "pandas"]),

    # ----------------------------------------------------- comparison / distribution
    "raincloud": _p(
        comparison.raincloud_plot, "compare", "云雨图（横向 半小提琴+箱线+抖动散点）",
        "1 分类 + 1 连续、样本量较大且想同时看分布形状/中位数/原始点。半小提琴显形状、"
        "箱线显四分位、抖动点显样本。样本很少时用豆荚图。",
        "长表 DataFrame(group, value)。"),
    "paired_raincloud": _p(
        comparison.paired_raincloud, "compare", "配对云雨图",
        "配对/重复测量的两状态分布对比（前后、配对样本），既看分布又看配对连线。",
        "DataFrame(subject, condition, value)（两 condition）。"),
    "box": _p(
        comparison.box_plot, "compare", "箱线图（含显著性）",
        "少数组的分布位置与离散度对比，自动加两两 t 检验显著性括号。数据非正态或有离群值时优于均值柱。",
        "长表 DataFrame(group, value)。"),
    "grouped_box": _p(
        comparison.grouped_box_plot, "compare", "分组箱线图",
        "两层分组（主组 x 子组）的分布对比，如多基因 x 多处理。",
        "DataFrame(group, subgroup, value)。"),
    "box_violin": _p(
        comparison.box_violin_plot, "compare", "箱琴图（箱线+小提琴）",
        "既要密度形状（小提琴）又要四分位（内嵌箱线），样本量中大。",
        "长表 DataFrame(group, value)。"),
    "beeswarm_bar": _p(
        comparison.beeswarm_bar_plot, "compare", "豆荚图（柱+SD+散点）",
        "小样本湿实验（n≈3-8）：柱显均值、须显 SD、散点显每个重复。审稿人要求展示个体点时首选。",
        "长表 DataFrame(group, value)（每组样本少）。"),
    "paired": _p(
        comparison.paired_plot, "compare", "配对图（前后连线）",
        "配对设计的两状态（前/后、处理前后）逐样本连线，直观显示每个体的变化方向。",
        "DataFrame(subject, condition, value)（两 condition）。"),
    "multi_paired": _p(
        comparison.multi_paired_plot, "compare", "多组配对图",
        "3+ 个有序状态的配对轨迹（如多时间点重复测量），逐样本折线。",
        "DataFrame(subject, condition, value)（多 condition）。"),
    "line": _p(
        comparison.line_plot, "compare", "折线图（均值±SEM 带）",
        "时间序列/剂量梯度的趋势，含均值线与 SEM 阴影带。等距/有序 x。",
        "DataFrame(x, value[, group])。"),
    "smooth_curve": _p(
        comparison.smooth_curve_plot, "compare", "平滑曲线（局部加权+CI）",
        "含噪连续关系的平滑趋势与置信带（局部加权平均），揭示非线性走向。",
        "DataFrame(x, y)。"),
    "dotline": _p(
        comparison.dotline_plot, "compare", "点线图",
        "少数有序类别的点+连线（均值随类别变化），比折线更强调离散测点。",
        "DataFrame(x, value[, group])。"),
    "strip": _p(
        comparison.strip_plot, "compare", "条带图（抖动散点）",
        "少数组的全部原始点分布（无汇总），样本量中等、想完全透明展示数据时。",
        "长表 DataFrame(group, value)。"),

    # ----------------------------------------------------- differential viz
    "volcano": _p(
        diff_viz.volcano_plot, "diff", "火山图",
        "差异表达/蛋白组：log2FC vs -log10P，上/下调/非显著三色，标注 Top 基因。"
        "点非常多时设 gradient=True（渐变火山）。",
        "DataFrame(gene, log2FC, neglog10p)。",
        deps=["matplotlib", "numpy", "pandas", "adjustText (optional, 标签避让)"]),
    "gradient_volcano": _p(
        lambda **k: diff_viz.volcano_plot(gradient=True, **k), "diff", "渐变火山图",
        "差异点极多、想用颜色深浅表达显著性强度而非离散三色时。",
        "DataFrame(gene, log2FC, neglog10p)。",
        deps=["matplotlib", "numpy", "pandas", "adjustText (optional, 标签避让)"]),
    "grouped_volcano": _p(
        diff_viz.grouped_volcano_plot, "diff", "分组火山图",
        "多个对比（多条件/多时间点）的差异并排为横条，快速比较各对比的上下调分布。",
        "DataFrame(gene, log2FC, neglog10p, contrast)。",
        deps=["matplotlib", "numpy", "pandas", "adjustText (optional, 标签避让)"]),
    "ma": _p(
        diff_viz.ma_plot, "diff", "MA 火山图",
        "差异表达按平均表达量(A) vs log 比值(M) 展示，检查表达依赖的偏倚。",
        "DataFrame(gene, log2FC, baseMean)。",
        deps=["matplotlib", "numpy", "pandas", "adjustText (optional, 标签避让)"]),
    "disease_raincloud": _p(
        diff_viz.disease_raincloud, "diff", "云雨图（疾病 vs 非疾病）",
        "两组（疾病/对照）单指标分布对比的云雨图特化（红/蓝配色）。",
        "DataFrame(group, value)（两组）。"),

    # ----------------------------------------------------- bars
    "bar_1d": _p(
        bars.bar_1d, "bars", "一维柱状图",
        "少数类别的单一数值大小对比。类别很多时改用点图/棒棒糖减少墨迹。",
        "DataFrame(cat, value)。"),
    "bidirectional_bar": _p(
        bars.bidirectional_bar, "bars", "双向柱状图（发散）",
        "带符号的数值（上调/下调、正/负）以 0 为中心左右发散，颜色区分方向。",
        "DataFrame(cat, value)（有正有负）。"),
    "dual_value_bar": _p(
        bars.dual_value_bar, "bars", "双值柱状图（背靠背金字塔）",
        "同一类别的两个可比数值背靠背对比（如男/女、两条件），人口金字塔式。",
        "DataFrame(cat, left, right)。"),
    "stacked_bar": _p(
        bars.stacked_bar, "bars", "叠加柱状图",
        "各样本的分部构成（绝对量或 normalize=True 百分比）。多样本构成对比首选。",
        "长表 DataFrame(sample, cat, value)。"),
    "clustered_stacked_bar": _p(
        bars.clustered_stacked_bar, "bars", "聚类叠加柱状图",
        "两层分组的叠加构成（组 x 样本 x 类别），组间并排、组内叠加。",
        "DataFrame(group, sample, cat, value)。"),
    "lollipop": _p(
        bars.lollipop_plot, "bars", "棒棒糖图",
        "多类别单值排序，比长柱更省墨、更易读长列表（富集分数、相关系数）。",
        "DataFrame(cat, value)。"),
    "paired_lollipop": _p(
        bars.paired_lollipop, "bars", "配对棒棒糖图",
        "配对两状态的棒棒糖（各自从 0 起茎），强调每个状态相对 0 的大小。",
        "DataFrame(cat, start, end)。"),
    "dumbbell": _p(
        bars.dumbbell_plot, "bars", "哑铃趋势图",
        "多类别两状态之间的差距/方向（前后、两时间点），连线突出 gap。",
        "DataFrame(cat, start, end)。"),
    "inset_bar": _p(
        bars.inset_bar, "bars", "内嵌柱状图",
        "数值跨度极大、少数小柱在主轴上不可读时，用缩放内嵌面板放大小柱。",
        "DataFrame(cat, value)（量级差异大）。"),
    "error_bar": _p(
        bars.error_bar_plot, "bars", "误差线柱状图",
        "均值±SD/SEM 柱状（不展示原始点）。小样本且需展示个体点时改用豆荚图。",
        "DataFrame(cat, value, err)。"),
    "radial_bar": _p(
        bars.radial_bar, "bars", "放射/极坐标柱状图",
        "周期性类别（月/时）或多类别紧凑排序，柱长沿半径。",
        "DataFrame(cat, value)。"),

    # ----------------------------------------------------- relation
    "correlation_scatter": _p(
        relation.correlation_scatter, "relation", "相关性散点图（+回归+置信带）",
        "两连续变量的相关关系，含 OLS 回归线+95%置信带+Pearson r/p。x 为分类时改用箱/云雨。",
        "DataFrame(x, y)。"),
    "grouped_correlation_scatter": _p(
        relation.grouped_correlation_scatter, "relation", "分组相关散点图",
        "2-4 组各自的 x-y 关系与回归线（斜率不同=交互效应）。",
        "DataFrame(x, y, group)。"),
    "faceted_correlation_scatter": _p(
        relation.faceted_correlation_scatter, "relation", "相关性散点-分面",
        "同一 x-y 关系跨多个子组，叠加会太挤时用小多图分面，每面板显 r。",
        "DataFrame(x, y, facet)。"),
    "two_group_scatter": _p(
        relation.two_group_scatter, "relation", "两组相关散点图",
        "两条件（病例/对照）共享一条总趋势线的散点，强调整体关系。",
        "DataFrame(x, y, group)（两组）。"),
    "venn": _p(
        relation.venn_plot, "relation", "韦恩图",
        "2-3 个集合的交集关系（基因/样本重叠）。≥4 集用 UpSet。",
        "list[set]（2 或 3 个）。", deps=["matplotlib", "matplotlib_venn"]),
    "proportional_venn": _p(
        relation.proportional_venn, "relation", "比例韦恩图",
        "强调集合大小与交集的相对量级（面积成比例），而非仅有无。",
        "list[set]（2 或 3 个）。", deps=["matplotlib", "matplotlib_venn"]),
    "upset": _p(
        relation.upset_plot, "relation", "UpSet 图",
        "4+ 集合的交集，韦恩不可读时用（交集条形+点阵矩阵+集合大小条）。",
        "dict{set_name: set}。", deps=["matplotlib", "upsetplot"]),
    "dot_plot": _p(
        relation.dot_plot, "relation", "点图（Cleveland）",
        "多类别单值排序，比柱更干净（少墨、无长度失真）。",
        "DataFrame(item, value)。"),
    "grouped_dot_plot": _p(
        relation.grouped_dot_plot, "relation", "分组点图",
        "多类别、2-3 条件在共享数值轴上的对比（如基因在多时间点）。",
        "DataFrame(item, group, value)。"),
    "bubble_scatter": _p(
        relation.bubble_scatter, "relation", "气泡散点图",
        "三连续变量：x、y 加第三变量用气泡面积编码。",
        "DataFrame(x, y, size[, color])。"),
    "scatter_marginal": _p(
        relation.scatter_marginal, "relation", "带边际分布散点图",
        "同时展示二维关系与各变量的边际分布（联合图）。",
        "DataFrame(x, y)。"),

    # ----------------------------------------------------- part-whole
    "pie": _p(
        partwhole.pie_plot, "partwhole", "饼图",
        "单样本、少类别(≤6)的构成占比。多类别或多样本对比改用叠加柱。",
        "DataFrame(category, value)。"),
    "donut": _p(
        partwhole.donut_plot, "partwhole", "甜甜圈图",
        "同饼图但中空更简洁、可在中心放总数。类别少。",
        "DataFrame(category, value)。"),
    "compositional_pie": _p(
        partwhole.compositional_pie, "partwhole", "组成性饼图（多样本一排）",
        "少数样本/条件的构成并排对比（明确要求饼图时）。样本多改用百分比叠加柱。",
        "长表 DataFrame(sample, category, value)。"),
    "nested_donut": _p(
        partwhole.nested_donut, "partwhole", "多重甜甜圈（嵌套两层）",
        "两级层次构成（如谱系→细胞类型），内环粗类、外环细类。",
        "(inner DataFrame(group,value), outer DataFrame(group,sub,value))。"),
    "percent_stacked_bar": _p(
        partwhole.percent_stacked_bar, "partwhole", "百分比叠加柱（100%）",
        "多样本构成归一到 100% 在同一轴对比——替代多张饼图的首选。",
        "长表 DataFrame(sample, category, value)。"),
    "treemap": _p(
        partwhole.treemap_plot, "partwhole", "矩形树图",
        "类别很多的局部整体，用面积编码值（面积比角度更易比较）。",
        "DataFrame(category, value)。", deps=["matplotlib", "squarify"]),
    "waffle": _p(
        partwhole.waffle_plot, "partwhole", "华夫饼图（单位方块）",
        "面向大众直观展示占比（每方块=一份），类别少最佳。",
        "DataFrame(category, value)。", deps=["matplotlib", "pywaffle"]),
    "sankey": _p(
        partwhole.sankey_plot, "partwhole", "桑基图（多级流向）",
        "跨有序阶段的数量流动（队列→治疗→结局；分类层级），带宽=流量。",
        "DataFrame(source, target, value)。"),

    # ----------------------------------------------------- scientific
    "bubble_heatmap": _p(
        scientific.bubble_heatmap, "scientific", "气泡热图（点热图）",
        "每格两个量：颜色编码一个值、点面积编码第二个值（效应量×显著性/丰度）。",
        "color 矩阵 + size 矩阵（同形状）。"),
    "heatmap_dotplot": _p(
        scientific.heatmap_dotplot, "scientific", "热图-点图（scRNA marker）",
        "单细胞/流式 marker 面板：颜色=平均表达、点大小=表达细胞比例。",
        "color 矩阵(均值) + size 矩阵(百分比)。"),
    "timeseries_heatmap": _p(
        scientific.timeseries_heatmap, "scientific", "时间序列热图",
        "众多特征跨有序时间点的动态（行可按轨迹预聚类）。列须有序。",
        "宽表 DataFrame(index=feature, columns=timepoints)。"),
    "annotated_heatmap": _p(
        scientific.annotated_heatmap, "scientific", "注释热图",
        "通用矩阵（相关/距离/表达），可在格内标数值。大矩阵关闭标注。",
        "宽表 DataFrame(index x columns)。"),
    "polar_heatmap": _p(
        scientific.polar_heatmap, "scientific", "极坐标热图",
        "环形/周期结构：环形基因组分箱、昼夜节律、角度数据。环=径向、扇=角向。",
        "2D 矩阵(rings x sectors)。"),

    # ----------------------------------------------------- basic
    "radar": _p(
        basic.radar_plot, "basic", "雷达/蛛网图",
        "少数实体跨 3-8 个已归一化指标的多维对比（模型评分、性质谱）。序列≤4。",
        "DataFrame(metric, value[, group])。"),
    "funnel": _p(
        basic.funnel_plot, "basic", "漏斗图",
        "顺序阶段的数量衰减（筛选→合格→入组→完成），显示留存。",
        "DataFrame(stage, value)（递减）。"),
    "stacked_area": _p(
        basic.stacked_area, "basic", "堆叠面积图",
        "少数组分随连续 x 的累积演化（normalize=True 为 100% 面积）。组分≤6。",
        "宽表 DataFrame(x, comp1, comp2, ...)。"),
    "step": _p(
        basic.step_plot, "basic", "阶梯图",
        "离散跳变的量（生存式阶梯、累计计数、状态随时间）。非平滑变化。",
        "DataFrame(x, y[, group])。"),
    "waveform": _p(
        basic.waveform_plot, "basic", "量化波形图",
        "连续仪器信号轨迹（电生理、色谱、类音频）。细线、宽幅。",
        "DataFrame(t, signal)。"),

    # =====================================================================
    # TEMPLATES (importable skeletons; complete on demand)
    # =====================================================================
    "chord": _p(
        relation.chord_diagram, "relation", "和弦图",
        "多对多关系（细胞通讯、迁移流）用环形 ribbon 优于网络图。",
        "N x N 权重矩阵 或 边表(source,target,weight)。",
        status="template", deps=["pycirclize | mne-connectivity | holoviews"]),
    "meteor": _p(
        relation.meteor_plot, "relation", "流星图",
        "众多条目两状态的变化方向与幅度，彗星式（头=终值、拖尾=始值）。",
        "DataFrame(item, start, end)。",
        status="template", deps=["matplotlib (LineCollection)"]),
    "raindrop": _p(
        relation.raindrop_plot, "relation", "雨滴图",
        "空间紧张、仅需位置+离散度时的紧凑分布标记（水滴形）。",
        "DataFrame(group, value)。",
        status="template", deps=["matplotlib (PathPatch)"]),
    "dot_matrix": _p(
        relation.dot_matrix_plot, "relation", "点阵图",
        "用点网格直观表达计数/占比，或两分类轴的有无矩阵。",
        "2D 计数/布尔矩阵。",
        status="template", deps=["matplotlib | pywaffle"]),
    "scatter_pie": _p(
        relation.scatter_pie, "relation", "散点饼图",
        "二维布局中每个点是小饼，显示该位点的分类构成（如空间细胞比例）。",
        "DataFrame(x, y, frac_cat1..K)。",
        status="template", deps=["matplotlib (inset pies)"]),
    "half_pie": _p(
        partwhole.half_pie, "partwhole", "半饼图",
        "半圆形构成（仪表式），常用于单一 KPI 或占比横幅。",
        "DataFrame(category, value)。",
        status="template", deps=["matplotlib (Wedge)"]),
    "moon_phase_pie": _p(
        partwhole.moon_phase_pie, "partwhole", "月相图",
        "每条目一个部分填充的圆表达占比（如月相），一目了然。",
        "DataFrame(item, fraction)。",
        status="template", deps=["matplotlib (Wedge)"]),
    "packed_circles": _p(
        partwhole.packed_circles, "partwhole", "包珠图（圆形填充）",
        "圆面积编码量级、打包展示分组的局部整体/层次。",
        "DataFrame(id, value[, parent])。",
        status="template", deps=["circlify", "matplotlib"]),
    "voronoi_treemap": _p(
        partwhole.voronoi_treemap, "partwhole", "维诺树图",
        "有机形态的局部整体（面积≈值），矩形树图的美观替代。",
        "DataFrame(category, value)。",
        status="template", deps=["foronoi | 自定义加权 Voronoi", "matplotlib"]),
    "swim_lane": _p(
        partwhole.swim_lane, "partwhole", "泳道图",
        "跨角色/阶段随时间的流程步骤（每泳道一行）。",
        "DataFrame(lane, start, duration, label)。",
        status="template", deps=["matplotlib (broken_barh)"]),
    "chromosome_ideogram": _p(
        scientific.chromosome_ideogram, "scientific", "染色体定位图 / 核型图",
        "把基因/变异/peak 映射到染色体坐标（基因组定位）。",
        "cytoband 表 + feature 表。",
        status="template", deps=["pycytoband | 自定义", "matplotlib"]),
    "plasmid_map": _p(
        scientific.plasmid_map, "scientific", "质粒图",
        "环形 DNA 构建注释（ori/抗性/启动子/CDS）方向弧。",
        "DataFrame(feature, start, end, strand, kind)。",
        status="template", deps=["pycirclize | matplotlib (polar Wedge)"]),
    "phylo_tree": _p(
        scientific.phylo_tree, "scientific", "演化树 / 系统发育树",
        "进化关系或层次聚类树（含支持值）。",
        "Newick / linkage matrix。",
        status="template", deps=["Bio.Phylo | ete3 | scipy.dendrogram"]),
    "sequence_logo": _p(
        scientific.sequence_logo, "scientific", "序列 logo 图",
        "比对序列的逐位保守性/motif（高度=信息量 bits）。",
        "位置 x 残基 概率/计数矩阵。",
        status="template", deps=["logomaker"]),
    "sequence_matrix": _p(
        scientific.sequence_matrix, "scientific", "序列矩阵图（比对）",
        "多序列比对的逐残基彩色字符网格。",
        "等长比对序列列表。",
        status="template", deps=["matplotlib | pyMSAviz"]),
    "anatomical_map": _p(
        scientific.anatomical_map, "scientific", "解剖图",
        "把组织级数值涂到器官/身体区域示意图（跨器官表达、病灶负荷）。",
        "DataFrame(region, value) + 区域多边形。",
        status="template", deps=["gganatogram(R) | matplotlib (PolyCollection)"]),
    "flowchart": _p(
        basic.flowchart, "basic", "流程图",
        "研究设计、分析流程、CONSORT 参与者流。示意图优先用平台配图工具。",
        "节点列表 + 边列表。",
        status="template", deps=["graphviz | matplotlib (FancyBboxPatch)"]),
    "gantt": _p(
        basic.gantt_chart, "basic", "甘特图",
        "项目时间线、实验排期、采样窗口（任务条沿时间轴）。",
        "DataFrame(task, start, end[, category])。",
        status="template", deps=["matplotlib (broken_barh)"]),
    "sunburst": _p(
        basic.sunburst, "basic", "旭日图",
        "3+ 级层次构成的嵌套环（嵌套甜甜圈太浅时）。",
        "DataFrame(level1, level2, ..., value)。",
        status="template", deps=["plotly | matplotlib (Wedge rings)"]),
}


# =============================================================================
# Helpers
# =============================================================================
def list_presets(category=None, status=None):
    """Return preset metadata, optionally filtered by category and/or status.

    Parameters
    ----------
    category : str, optional
        One of CATEGORIES keys (compare/bars/relation/partwhole/scientific/
        diff/basic).
    status : str, optional
        "full" or "template".

    Returns
    -------
    dict[str, dict] : subset of PRESET_REGISTRY (without the callable, for
    readability) keyed by preset id.
    """
    out = {}
    for k, v in PRESET_REGISTRY.items():
        if category and v["category"] != category:
            continue
        if status and v["status"] != status:
            continue
        out[k] = {kk: vv for kk, vv in v.items() if kk != "func"}
    return out


def get_preset(preset_id):
    """Return the callable for a preset id (raises KeyError if unknown)."""
    return PRESET_REGISTRY[preset_id]["func"]


def _rule(preset_ids, why, avoid):
    return {"presets": preset_ids, "why": why, "avoid_when": avoid}


def suggest_plot(data_profile):
    """Recommend the most reasonable preset(s) for a described data shape.

    ``data_profile`` is a dict describing the data. Recognized keys (all
    optional; more keys -> more specific routing):

      - n_categorical : int   number of categorical/grouping variables
      - n_continuous  : int   number of continuous variables
      - paired        : bool  paired / repeated-measures design
      - sample_size   : "small" | "large"   per-group n (small ~ <=8)
      - effect_ci     : bool  has effect size + confidence interval (HR/OR/RR)
      - de            : bool  differential expression (logFC + p) result
      - de_dense      : bool  very many DE points
      - de_multi      : bool  multiple DE contrasts
      - de_mean       : bool  want mean-vs-difference (MA) framing
      - sets          : int   number of sets for intersection analysis
      - composition   : bool  parts summing to a whole (proportions)
      - n_samples     : int   number of samples (for composition routing)
      - hierarchy     : bool  composition has nested levels
      - flow          : bool  quantities flowing across ordered stages
      - time          : bool  time-series / ordered-x trend
      - matrix        : bool  a features x conditions matrix
      - matrix_two_values : bool  two values per cell (color + size)
      - cyclic        : bool  cyclic / angular structure

    Returns
    -------
    dict with keys:
      - "recommended" : ordered list of {"preset", "cn_name", "why",
        "avoid_when"} (best first)
      - "profile"     : the input echoed back
    Rationale ("why" / "avoid_when") is in Chinese, matching the skill's
    figure-selection guidance.
    """
    dp = dict(data_profile or {})
    rules = []  # (preset_id, why, avoid_when)

    # ---- effect size + CI -> forest
    if dp.get("effect_ci"):
        rules.append(("forest",
                      "效应量+置信区间的最佳表达是表格式森林图，一屏读完点估计、区间与 P。",
                      "只有原始分布或单点数值、无区间时不要用。"))

    # ---- differential expression -> volcano family
    if dp.get("de"):
        if dp.get("de_mean"):
            rules.append(("ma", "含平均表达量信息、想查表达依赖偏倚时用 MA 图。",
                          "只关心显著性排序时 volcano 更直接。"))
        if dp.get("de_multi"):
            rules.append(("grouped_volcano", "多个对比并排比较上下调分布用分组火山。",
                          "单一对比时用普通火山即可。"))
        if dp.get("de_dense"):
            rules.append(("gradient_volcano", "差异点极多时用渐变火山，用色深表达显著性强度。",
                          "点不多时离散三色的普通火山更清晰。"))
        rules.append(("volcano", "差异表达标准表达：log2FC vs -log10P，三色分区+Top 标注。",
                      "非差异表达数据不要套用。"))

    # ---- set intersections
    if dp.get("sets"):
        if dp["sets"] <= 3:
            rules.append(("proportional_venn",
                          "2-3 个集合用（比例）韦恩最直观，面积可表达量级。",
                          "≥4 集合时韦恩不可读。"))
        else:
            rules.append(("upset",
                          "4+ 集合用 UpSet：交集条形+点阵矩阵，远比韦恩清晰。",
                          "仅 2-3 集合时韦恩更简洁。"))

    # ---- composition / part-whole
    if dp.get("composition"):
        if dp.get("hierarchy"):
            rules.append(("nested_donut", "两级层次构成用嵌套甜甜圈；3+ 级用旭日图(模板)。",
                          "只有一层时用饼/百分比柱。"))
        if dp.get("flow"):
            rules.append(("sankey", "跨多级阶段的流向/转移用桑基图，带宽=流量。",
                          "单层构成不需要桑基。"))
        n_samp = dp.get("n_samples", 1)
        if n_samp >= 4:
            rules.append(("percent_stacked_bar",
                          "多样本构成对比用 100% 叠加柱，共享 0-100% 轴、可比性最强。",
                          "只有一个样本时用饼/甜甜圈。"))
        else:
            rules.append(("donut", "少样本、少类别的构成用饼/甜甜圈。",
                          "样本多或类别多时改用叠加柱/树图。"))

    # ---- flow without explicit composition flag
    elif dp.get("flow"):
        rules.append(("sankey", "有序阶段间的数量流动用桑基图。", "非流向数据不适用。"))

    # ---- matrix
    if dp.get("matrix"):
        if dp.get("matrix_two_values"):
            rules.append(("bubble_heatmap",
                          "每格两个量（值+丰度/显著性）用气泡热图：颜色+点大小双编码。",
                          "每格只有一个值时普通热图即可。"))
        if dp.get("time"):
            rules.append(("timeseries_heatmap", "特征×有序时间点的动态用时间序列热图。",
                          "列无序时用普通聚类热图。"))
        rules.append(("annotated_heatmap", "通用矩阵（相关/距离/表达）用热图，可选格内标值。",
                      "类别极少(≤4)时柱/点图可能更清晰。"))

    # ---- two continuous -> correlation scatter family
    if dp.get("n_continuous", 0) >= 2 and not dp.get("de") and not dp.get("matrix"):
        if dp.get("n_categorical", 0) >= 1:
            rules.append(("grouped_correlation_scatter",
                          "分组的两连续变量关系用分组相关散点，比较各组斜率。",
                          "组很多、叠加太挤时改用分面。"))
            rules.append(("faceted_correlation_scatter",
                          "子组很多时用相关性散点-分面（小多图），每面板独立回归。",
                          "组少时叠加更省空间。"))
        else:
            rules.append(("correlation_scatter",
                          "两连续变量相关用散点+回归线+95%置信带，标注 r/p。",
                          "x 为分类时改用箱/云雨。"))

    # ---- time-series trend (non-matrix)
    if dp.get("time") and not dp.get("matrix"):
        rules.append(("line", "时间/有序 x 的趋势用折线+SEM 带。", "离散跳变用阶梯图。"))
        rules.append(("smooth_curve", "含噪连续趋势用平滑曲线+置信带。",
                      "测点稀疏且离散时用点线图。"))

    # ---- 1 categorical + 1 continuous distribution (the classic case)
    if dp.get("n_categorical", 0) >= 1 and dp.get("n_continuous", 0) >= 1 \
            and not dp.get("effect_ci") and not dp.get("de"):
        if dp.get("paired"):
            rules.append(("paired_raincloud",
                          "配对且想看分布用配对云雨图；只看配对变化用配对图/哑铃图。",
                          "非配对数据不要用配对连线。"))
            rules.append(("paired", "配对两状态逐样本连线，强调个体变化方向。",
                          "组数多或非配对时不适用。"))
            rules.append(("dumbbell", "多类别两状态的差距用哑铃图。",
                          "需要看分布形状时用配对云雨。"))
        elif dp.get("sample_size") == "small":
            rules.append(("beeswarm_bar",
                          "小样本(n≈3-8)用豆荚图：柱均值+SD须+每个重复点，满足审稿人展示个体点。",
                          "样本量大时点会糊，改用云雨/箱琴。"))
            rules.append(("strip", "小样本也可用条带图完全透明展示所有点。",
                          "样本很大时点重叠严重。"))
        else:
            rules.append(("raincloud",
                          "大样本 1 分类+1 连续用云雨图：半小提琴(形状)+箱线(四分位)+抖动点(样本)。",
                          "样本很少(n<8)时用豆荚图/点图。"))
            rules.append(("box_violin", "想同时要密度与四分位用箱琴图。",
                          "样本很少时形状不可靠。"))
            rules.append(("grouped_box", "两层分组分布对比用分组箱线图。",
                          "只有一层分组时用普通箱线/云雨。"))

    # ---- single categorical + single value magnitude (no continuous spread)
    if dp.get("n_categorical", 0) >= 1 and dp.get("n_continuous", 0) == 0 \
            and not dp.get("composition") and not dp.get("sets"):
        rules.append(("bar_1d", "少数类别的单值大小对比用一维柱状图。",
                      "类别很多时用点图/棒棒糖减少墨迹。"))
        rules.append(("lollipop", "类别较多时用棒棒糖/点图，更省墨、易读排序。",
                      "只有 2-3 类时柱状更直观。"))

    # ---- cyclic
    if dp.get("cyclic"):
        rules.append(("radial_bar", "周期性类别(月/时)用放射柱状图。", "非周期数据用普通柱。"))
        rules.append(("polar_heatmap", "环形/角度矩阵(环形基因组、节律)用极坐标热图。",
                      "非环形结构用普通热图。"))

    # de-duplicate preserving order
    seen = set()
    recommended = []
    for pid, why, avoid in rules:
        if pid in seen or pid not in PRESET_REGISTRY:
            continue
        seen.add(pid)
        recommended.append({
            "preset": pid,
            "cn_name": PRESET_REGISTRY[pid]["cn_name"],
            "status": PRESET_REGISTRY[pid]["status"],
            "why": why,
            "avoid_when": avoid,
        })

    if not recommended:
        recommended.append({
            "preset": "bar_1d",
            "cn_name": PRESET_REGISTRY["bar_1d"]["cn_name"],
            "status": "full",
            "why": "数据画像信息不足，默认给出最通用的一维柱状图作为起点。",
            "avoid_when": "请补充 n_categorical/n_continuous/paired 等字段以获得精准推荐。",
        })

    return {"recommended": recommended, "profile": dp}


__all__ = [
    "PRESET_REGISTRY", "CATEGORIES", "list_presets", "get_preset",
    "suggest_plot", "style", "forest", "comparison", "diff_viz", "bars",
    "relation", "partwhole", "scientific", "basic",
]
