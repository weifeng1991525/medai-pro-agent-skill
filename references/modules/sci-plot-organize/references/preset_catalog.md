# 预设图表总表 (Preset Catalog)

`sci_plot_presets` 预设库共 **77 个图型**，其中 **58 个完整实现（full，加载即可出图）** + **19 个规范模板（template，含签名/示例数据占位/推荐库，可一键补全）**，按 7 大类组织。

- **完整 (full)**：`get_preset(id)()` 直接渲染示例图，已过 Layout QA；对接真实数据时传入 `df`。
- **模板 (template)**：调用即 `raise NotImplementedError`，函数体内注明实现思路与推荐库；补全后改 `status="full"` 即可。

调用示例：
```python
from sci_plot_presets import get_preset, list_presets, suggest_plot
fig, ax = get_preset('raincloud')(df=my_df, value_col='A', group_col='grp', save_path='out.png')
list_presets(category='bars', status='full')      # 按类别/状态筛选
suggest_plot({'n_categorical':1,'n_continuous':1,'sample_size':'large'})  # 自动选图
```

## 比较 / 分布 (Comparison & Distribution)  —  12 图型 (12 完整 / 0 模板)

| 中文名 | 键 (preset id) | 函数 | 状态 | 何时选用 | 数据要求 | 依赖 |
|---|---|---|---|---|---|---|
| 豆荚图（柱+SD+散点） | `beeswarm_bar` | `beeswarm_bar_plot` | 完整 | 小样本湿实验（n≈3-8）：柱显均值、须显 SD、散点显每个重复。审稿人要求展示个体点时首选。 | 长表 DataFrame(group, value)（每组样本少）。 | matplotlib, numpy, pandas |
| 箱线图（含显著性） | `box` | `box_plot` | 完整 | 少数组的分布位置与离散度对比，自动加两两 t 检验显著性括号。数据非正态或有离群值时优于均值柱。 | 长表 DataFrame(group, value)。 | matplotlib, numpy, pandas |
| 箱琴图（箱线+小提琴） | `box_violin` | `box_violin_plot` | 完整 | 既要密度形状（小提琴）又要四分位（内嵌箱线），样本量中大。 | 长表 DataFrame(group, value)。 | matplotlib, numpy, pandas |
| 点线图 | `dotline` | `dotline_plot` | 完整 | 少数有序类别的点+连线（均值随类别变化），比折线更强调离散测点。 | DataFrame(x, value[, group])。 | matplotlib, numpy, pandas |
| 分组箱线图 | `grouped_box` | `grouped_box_plot` | 完整 | 两层分组（主组 x 子组）的分布对比，如多基因 x 多处理。 | DataFrame(group, subgroup, value)。 | matplotlib, numpy, pandas |
| 折线图（均值±SEM 带） | `line` | `line_plot` | 完整 | 时间序列/剂量梯度的趋势，含均值线与 SEM 阴影带。等距/有序 x。 | DataFrame(x, value[, group])。 | matplotlib, numpy, pandas |
| 多组配对图 | `multi_paired` | `multi_paired_plot` | 完整 | 3+ 个有序状态的配对轨迹（如多时间点重复测量），逐样本折线。 | DataFrame(subject, condition, value)（多 condition）。 | matplotlib, numpy, pandas |
| 配对图（前后连线） | `paired` | `paired_plot` | 完整 | 配对设计的两状态（前/后、处理前后）逐样本连线，直观显示每个体的变化方向。 | DataFrame(subject, condition, value)（两 condition）。 | matplotlib, numpy, pandas |
| 配对云雨图 | `paired_raincloud` | `paired_raincloud` | 完整 | 配对/重复测量的两状态分布对比（前后、配对样本），既看分布又看配对连线。 | DataFrame(subject, condition, value)（两 condition）。 | matplotlib, numpy, pandas |
| 云雨图（横向 半小提琴+箱线+抖动散点） | `raincloud` | `raincloud_plot` | 完整 | 1 分类 + 1 连续、样本量较大且想同时看分布形状/中位数/原始点。半小提琴显形状、箱线显四分位、抖动点显样本。样本很少时用豆荚图。 | 长表 DataFrame(group, value)。 | matplotlib, numpy, pandas |
| 平滑曲线（局部加权+CI） | `smooth_curve` | `smooth_curve_plot` | 完整 | 含噪连续关系的平滑趋势与置信带（局部加权平均），揭示非线性走向。 | DataFrame(x, y)。 | matplotlib, numpy, pandas |
| 条带图（抖动散点） | `strip` | `strip_plot` | 完整 | 少数组的全部原始点分布（无汇总），样本量中等、想完全透明展示数据时。 | 长表 DataFrame(group, value)。 | matplotlib, numpy, pandas |

## 柱状类 (Bar family)  —  11 图型 (11 完整 / 0 模板)

| 中文名 | 键 (preset id) | 函数 | 状态 | 何时选用 | 数据要求 | 依赖 |
|---|---|---|---|---|---|---|
| 一维柱状图 | `bar_1d` | `bar_1d` | 完整 | 少数类别的单一数值大小对比。类别很多时改用点图/棒棒糖减少墨迹。 | DataFrame(cat, value)。 | matplotlib, numpy, pandas |
| 双向柱状图（发散） | `bidirectional_bar` | `bidirectional_bar` | 完整 | 带符号的数值（上调/下调、正/负）以 0 为中心左右发散，颜色区分方向。 | DataFrame(cat, value)（有正有负）。 | matplotlib, numpy, pandas |
| 聚类叠加柱状图 | `clustered_stacked_bar` | `clustered_stacked_bar` | 完整 | 两层分组的叠加构成（组 x 样本 x 类别），组间并排、组内叠加。 | DataFrame(group, sample, cat, value)。 | matplotlib, numpy, pandas |
| 双值柱状图（背靠背金字塔） | `dual_value_bar` | `dual_value_bar` | 完整 | 同一类别的两个可比数值背靠背对比（如男/女、两条件），人口金字塔式。 | DataFrame(cat, left, right)。 | matplotlib, numpy, pandas |
| 哑铃趋势图 | `dumbbell` | `dumbbell_plot` | 完整 | 多类别两状态之间的差距/方向（前后、两时间点），连线突出 gap。 | DataFrame(cat, start, end)。 | matplotlib, numpy, pandas |
| 误差线柱状图 | `error_bar` | `error_bar_plot` | 完整 | 均值±SD/SEM 柱状（不展示原始点）。小样本且需展示个体点时改用豆荚图。 | DataFrame(cat, value, err)。 | matplotlib, numpy, pandas |
| 内嵌柱状图 | `inset_bar` | `inset_bar` | 完整 | 数值跨度极大、少数小柱在主轴上不可读时，用缩放内嵌面板放大小柱。 | DataFrame(cat, value)（量级差异大）。 | matplotlib, numpy, pandas |
| 棒棒糖图 | `lollipop` | `lollipop_plot` | 完整 | 多类别单值排序，比长柱更省墨、更易读长列表（富集分数、相关系数）。 | DataFrame(cat, value)。 | matplotlib, numpy, pandas |
| 配对棒棒糖图 | `paired_lollipop` | `paired_lollipop` | 完整 | 配对两状态的棒棒糖（各自从 0 起茎），强调每个状态相对 0 的大小。 | DataFrame(cat, start, end)。 | matplotlib, numpy, pandas |
| 放射/极坐标柱状图 | `radial_bar` | `radial_bar` | 完整 | 周期性类别（月/时）或多类别紧凑排序，柱长沿半径。 | DataFrame(cat, value)。 | matplotlib, numpy, pandas |
| 叠加柱状图 | `stacked_bar` | `stacked_bar` | 完整 | 各样本的分部构成（绝对量或 normalize=True 百分比）。多样本构成对比首选。 | 长表 DataFrame(sample, cat, value)。 | matplotlib, numpy, pandas |

## 关系类 (Relationship)  —  16 图型 (11 完整 / 5 模板)

| 中文名 | 键 (preset id) | 函数 | 状态 | 何时选用 | 数据要求 | 依赖 |
|---|---|---|---|---|---|---|
| 气泡散点图 | `bubble_scatter` | `bubble_scatter` | 完整 | 三连续变量：x、y 加第三变量用气泡面积编码。 | DataFrame(x, y, size[, color])。 | matplotlib, numpy, pandas |
| 相关性散点图（+回归+置信带） | `correlation_scatter` | `correlation_scatter` | 完整 | 两连续变量的相关关系，含 OLS 回归线+95%置信带+Pearson r/p。x 为分类时改用箱/云雨。 | DataFrame(x, y)。 | matplotlib, numpy, pandas |
| 点图（Cleveland） | `dot_plot` | `dot_plot` | 完整 | 多类别单值排序，比柱更干净（少墨、无长度失真）。 | DataFrame(item, value)。 | matplotlib, numpy, pandas |
| 相关性散点-分面 | `faceted_correlation_scatter` | `faceted_correlation_scatter` | 完整 | 同一 x-y 关系跨多个子组，叠加会太挤时用小多图分面，每面板显 r。 | DataFrame(x, y, facet)。 | matplotlib, numpy, pandas |
| 分组相关散点图 | `grouped_correlation_scatter` | `grouped_correlation_scatter` | 完整 | 2-4 组各自的 x-y 关系与回归线（斜率不同=交互效应）。 | DataFrame(x, y, group)。 | matplotlib, numpy, pandas |
| 分组点图 | `grouped_dot_plot` | `grouped_dot_plot` | 完整 | 多类别、2-3 条件在共享数值轴上的对比（如基因在多时间点）。 | DataFrame(item, group, value)。 | matplotlib, numpy, pandas |
| 比例韦恩图 | `proportional_venn` | `proportional_venn` | 完整 | 强调集合大小与交集的相对量级（面积成比例），而非仅有无。 | list[set]（2 或 3 个）。 | matplotlib, matplotlib_venn |
| 带边际分布散点图 | `scatter_marginal` | `scatter_marginal` | 完整 | 同时展示二维关系与各变量的边际分布（联合图）。 | DataFrame(x, y)。 | matplotlib, numpy, pandas |
| 两组相关散点图 | `two_group_scatter` | `two_group_scatter` | 完整 | 两条件（病例/对照）共享一条总趋势线的散点，强调整体关系。 | DataFrame(x, y, group)（两组）。 | matplotlib, numpy, pandas |
| UpSet 图 | `upset` | `upset_plot` | 完整 | 4+ 集合的交集，韦恩不可读时用（交集条形+点阵矩阵+集合大小条）。 | dict{set_name: set}。 | matplotlib, upsetplot |
| 韦恩图 | `venn` | `venn_plot` | 完整 | 2-3 个集合的交集关系（基因/样本重叠）。≥4 集用 UpSet。 | list[set]（2 或 3 个）。 | matplotlib, matplotlib_venn |
| 和弦图 | `chord` | `chord_diagram` | 模板 | 多对多关系（细胞通讯、迁移流）用环形 ribbon 优于网络图。 | N x N 权重矩阵 或 边表(source,target,weight)。 | pycirclize ／ mne-connectivity ／ holoviews |
| 点阵图 | `dot_matrix` | `dot_matrix_plot` | 模板 | 用点网格直观表达计数/占比，或两分类轴的有无矩阵。 | 2D 计数/布尔矩阵。 | matplotlib ／ pywaffle |
| 流星图 | `meteor` | `meteor_plot` | 模板 | 众多条目两状态的变化方向与幅度，彗星式（头=终值、拖尾=始值）。 | DataFrame(item, start, end)。 | matplotlib (LineCollection) |
| 雨滴图 | `raindrop` | `raindrop_plot` | 模板 | 空间紧张、仅需位置+离散度时的紧凑分布标记（水滴形）。 | DataFrame(group, value)。 | matplotlib (PathPatch) |
| 散点饼图 | `scatter_pie` | `scatter_pie` | 模板 | 二维布局中每个点是小饼，显示该位点的分类构成（如空间细胞比例）。 | DataFrame(x, y, frac_cat1..K)。 | matplotlib (inset pies) |

## 局部-整体 (Part-to-whole)  —  13 图型 (8 完整 / 5 模板)

| 中文名 | 键 (preset id) | 函数 | 状态 | 何时选用 | 数据要求 | 依赖 |
|---|---|---|---|---|---|---|
| 组成性饼图（多样本一排） | `compositional_pie` | `compositional_pie` | 完整 | 少数样本/条件的构成并排对比（明确要求饼图时）。样本多改用百分比叠加柱。 | 长表 DataFrame(sample, category, value)。 | matplotlib, numpy, pandas |
| 甜甜圈图 | `donut` | `donut_plot` | 完整 | 同饼图但中空更简洁、可在中心放总数。类别少。 | DataFrame(category, value)。 | matplotlib, numpy, pandas |
| 多重甜甜圈（嵌套两层） | `nested_donut` | `nested_donut` | 完整 | 两级层次构成（如谱系→细胞类型），内环粗类、外环细类。 | (inner DataFrame(group,value), outer DataFrame(group,sub,value))。 | matplotlib, numpy, pandas |
| 百分比叠加柱（100%） | `percent_stacked_bar` | `percent_stacked_bar` | 完整 | 多样本构成归一到 100% 在同一轴对比——替代多张饼图的首选。 | 长表 DataFrame(sample, category, value)。 | matplotlib, numpy, pandas |
| 饼图 | `pie` | `pie_plot` | 完整 | 单样本、少类别(≤6)的构成占比。多类别或多样本对比改用叠加柱。 | DataFrame(category, value)。 | matplotlib, numpy, pandas |
| 桑基图（多级流向） | `sankey` | `sankey_plot` | 完整 | 跨有序阶段的数量流动（队列→治疗→结局；分类层级），带宽=流量。 | DataFrame(source, target, value)。 | matplotlib, numpy, pandas |
| 矩形树图 | `treemap` | `treemap_plot` | 完整 | 类别很多的局部整体，用面积编码值（面积比角度更易比较）。 | DataFrame(category, value)。 | matplotlib, squarify |
| 华夫饼图（单位方块） | `waffle` | `waffle_plot` | 完整 | 面向大众直观展示占比（每方块=一份），类别少最佳。 | DataFrame(category, value)。 | matplotlib, pywaffle |
| 半饼图 | `half_pie` | `half_pie` | 模板 | 半圆形构成（仪表式），常用于单一 KPI 或占比横幅。 | DataFrame(category, value)。 | matplotlib (Wedge) |
| 月相图 | `moon_phase_pie` | `moon_phase_pie` | 模板 | 每条目一个部分填充的圆表达占比（如月相），一目了然。 | DataFrame(item, fraction)。 | matplotlib (Wedge) |
| 包珠图（圆形填充） | `packed_circles` | `packed_circles` | 模板 | 圆面积编码量级、打包展示分组的局部整体/层次。 | DataFrame(id, value[, parent])。 | circlify, matplotlib |
| 泳道图 | `swim_lane` | `swim_lane` | 模板 | 跨角色/阶段随时间的流程步骤（每泳道一行）。 | DataFrame(lane, start, duration, label)。 | matplotlib (broken_barh) |
| 维诺树图 | `voronoi_treemap` | `voronoi_treemap` | 模板 | 有机形态的局部整体（面积≈值），矩形树图的美观替代。 | DataFrame(category, value)。 | foronoi ／ 自定义加权 Voronoi, matplotlib |

## 科学专用 (Scientific / domain)  —  11 图型 (5 完整 / 6 模板)

| 中文名 | 键 (preset id) | 函数 | 状态 | 何时选用 | 数据要求 | 依赖 |
|---|---|---|---|---|---|---|
| 注释热图 | `annotated_heatmap` | `annotated_heatmap` | 完整 | 通用矩阵（相关/距离/表达），可在格内标数值。大矩阵关闭标注。 | 宽表 DataFrame(index x columns)。 | matplotlib, numpy, pandas |
| 气泡热图（点热图） | `bubble_heatmap` | `bubble_heatmap` | 完整 | 每格两个量：颜色编码一个值、点面积编码第二个值（效应量×显著性/丰度）。 | color 矩阵 + size 矩阵（同形状）。 | matplotlib, numpy, pandas |
| 热图-点图（scRNA marker） | `heatmap_dotplot` | `heatmap_dotplot` | 完整 | 单细胞/流式 marker 面板：颜色=平均表达、点大小=表达细胞比例。 | color 矩阵(均值) + size 矩阵(百分比)。 | matplotlib, numpy, pandas |
| 极坐标热图 | `polar_heatmap` | `polar_heatmap` | 完整 | 环形/周期结构：环形基因组分箱、昼夜节律、角度数据。环=径向、扇=角向。 | 2D 矩阵(rings x sectors)。 | matplotlib, numpy, pandas |
| 时间序列热图 | `timeseries_heatmap` | `timeseries_heatmap` | 完整 | 众多特征跨有序时间点的动态（行可按轨迹预聚类）。列须有序。 | 宽表 DataFrame(index=feature, columns=timepoints)。 | matplotlib, numpy, pandas |
| 解剖图 | `anatomical_map` | `anatomical_map` | 模板 | 把组织级数值涂到器官/身体区域示意图（跨器官表达、病灶负荷）。 | DataFrame(region, value) + 区域多边形。 | gganatogram(R) ／ matplotlib (PolyCollection) |
| 染色体定位图 / 核型图 | `chromosome_ideogram` | `chromosome_ideogram` | 模板 | 把基因/变异/peak 映射到染色体坐标（基因组定位）。 | cytoband 表 + feature 表。 | pycytoband ／ 自定义, matplotlib |
| 演化树 / 系统发育树 | `phylo_tree` | `phylo_tree` | 模板 | 进化关系或层次聚类树（含支持值）。 | Newick / linkage matrix。 | Bio.Phylo ／ ete3 ／ scipy.dendrogram |
| 质粒图 | `plasmid_map` | `plasmid_map` | 模板 | 环形 DNA 构建注释（ori/抗性/启动子/CDS）方向弧。 | DataFrame(feature, start, end, strand, kind)。 | pycirclize ／ matplotlib (polar Wedge) |
| 序列 logo 图 | `sequence_logo` | `sequence_logo` | 模板 | 比对序列的逐位保守性/motif（高度=信息量 bits）。 | 位置 x 残基 概率/计数矩阵。 | logomaker |
| 序列矩阵图（比对） | `sequence_matrix` | `sequence_matrix` | 模板 | 多序列比对的逐残基彩色字符网格。 | 等长比对序列列表。 | matplotlib ／ pyMSAviz |

## 差异可视化 (Differential expression & effect)  —  6 图型 (6 完整 / 0 模板)

| 中文名 | 键 (preset id) | 函数 | 状态 | 何时选用 | 数据要求 | 依赖 |
|---|---|---|---|---|---|---|
| 云雨图（疾病 vs 非疾病） | `disease_raincloud` | `disease_raincloud` | 完整 | 两组（疾病/对照）单指标分布对比的云雨图特化（红/蓝配色）。 | DataFrame(group, value)（两组）。 | matplotlib, numpy, pandas |
| 森林图（表格式） | `forest` | `forest_plot` | 完整 | 效应量+95%置信区间的表格式汇总（Cox HR / logistic OR / RR / meta beta）；多因素模型、亚组分析首选。支持并排双面板。不用于原始分布或趋势。 | DataFrame(label, effect, low, high[, N, P])；或多组 panels。 | matplotlib, numpy, pandas |
| 渐变火山图 | `gradient_volcano` | `volcano_plot(...)` | 完整 | 差异点极多、想用颜色深浅表达显著性强度而非离散三色时。 | DataFrame(gene, log2FC, neglog10p)。 | matplotlib, numpy, pandas, adjustText (optional, 标签避让) |
| 分组火山图 | `grouped_volcano` | `grouped_volcano_plot` | 完整 | 多个对比（多条件/多时间点）的差异并排为横条，快速比较各对比的上下调分布。 | DataFrame(gene, log2FC, neglog10p, contrast)。 | matplotlib, numpy, pandas, adjustText (optional, 标签避让) |
| MA 火山图 | `ma` | `ma_plot` | 完整 | 差异表达按平均表达量(A) vs log 比值(M) 展示，检查表达依赖的偏倚。 | DataFrame(gene, log2FC, baseMean)。 | matplotlib, numpy, pandas, adjustText (optional, 标签避让) |
| 火山图 | `volcano` | `volcano_plot` | 完整 | 差异表达/蛋白组：log2FC vs -log10P，上/下调/非显著三色，标注 Top 基因。点非常多时设 gradient=True（渐变火山）。 | DataFrame(gene, log2FC, neglog10p)。 | matplotlib, numpy, pandas, adjustText (optional, 标签避让) |

## 基础 / 结构 (Basic & structural)  —  8 图型 (5 完整 / 3 模板)

| 中文名 | 键 (preset id) | 函数 | 状态 | 何时选用 | 数据要求 | 依赖 |
|---|---|---|---|---|---|---|
| 漏斗图 | `funnel` | `funnel_plot` | 完整 | 顺序阶段的数量衰减（筛选→合格→入组→完成），显示留存。 | DataFrame(stage, value)（递减）。 | matplotlib, numpy, pandas |
| 雷达/蛛网图 | `radar` | `radar_plot` | 完整 | 少数实体跨 3-8 个已归一化指标的多维对比（模型评分、性质谱）。序列≤4。 | DataFrame(metric, value[, group])。 | matplotlib, numpy, pandas |
| 堆叠面积图 | `stacked_area` | `stacked_area` | 完整 | 少数组分随连续 x 的累积演化（normalize=True 为 100% 面积）。组分≤6。 | 宽表 DataFrame(x, comp1, comp2, ...)。 | matplotlib, numpy, pandas |
| 阶梯图 | `step` | `step_plot` | 完整 | 离散跳变的量（生存式阶梯、累计计数、状态随时间）。非平滑变化。 | DataFrame(x, y[, group])。 | matplotlib, numpy, pandas |
| 量化波形图 | `waveform` | `waveform_plot` | 完整 | 连续仪器信号轨迹（电生理、色谱、类音频）。细线、宽幅。 | DataFrame(t, signal)。 | matplotlib, numpy, pandas |
| 流程图 | `flowchart` | `flowchart` | 模板 | 研究设计、分析流程、CONSORT 参与者流。示意图优先用平台配图工具。 | 节点列表 + 边列表。 | graphviz ／ matplotlib (FancyBboxPatch) |
| 甘特图 | `gantt` | `gantt_chart` | 模板 | 项目时间线、实验排期、采样窗口（任务条沿时间轴）。 | DataFrame(task, start, end[, category])。 | matplotlib (broken_barh) |
| 旭日图 | `sunburst` | `sunburst` | 模板 | 3+ 级层次构成的嵌套环（嵌套甜甜圈太浅时）。 | DataFrame(level1, level2, ..., value)。 | plotly ／ matplotlib (Wedge rings) |
