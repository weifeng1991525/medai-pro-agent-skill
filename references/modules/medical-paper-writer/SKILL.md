---
name: medical-paper-writer
description: 基于结果图自动生成中英文医学论文草稿。输入编号结果图（jpg/png/tiff），经 Agent 视觉图分析、PubMed 真实文献检索（引言/讨论双文献池，目标≥25篇）、分节写作、author-year 引用处理（(Zhang, Li, et al., 2023)格式）、正则QC+八维度AI审查、英文翻译，输出含嵌入原始图谱的 paper_cn.docx / paper_en.docx / references.xlsx / references.nbib / qc_report.md / paper_output.zip。自动判别临床研究与分子实验两类场景。触发词：医学论文、快速写论文、图写论文、figure to paper、医学稿件、临床研究论文、队列研究写作。
---

# medical-paper-writer-v2

基于结果图自动生成中英文医学论文草稿的技能（v3 优化版）。

## 架构说明（Agent 驱动）

本技能采用 **Agent 驱动架构**：
- **AI 任务**（图分析、分节写作、翻译、八维度审查）由 **Agent 自身能力**完成，不调用任何外部 API。
- **机械任务**（PubMed 检索、引用处理、docx 构建、正则 QC、打包）由 **Python 工具函数**完成。
- `SKILL.md` 描述完整工作流，引导 Agent 逐步执行。

## Scope（适用范围）

- **输入**：按编号顺序排列的研究结果图（jpg / jpeg / png / gif / webp / tiff），可选研究背景提示文本。
- **研究类型**：自动判别两类场景并适配文献检索词与 QC 规则——
  - 临床研究（队列研究、生存分析、倾向评分/重叠加权、治疗强度比较、SEER 外部基准等）；
  - 分子实验（基因功能、细胞实验、信号通路、动物实验等）。
- **输出**：论文草稿（docx **嵌入原始图谱**），供人工复核、补全后投稿。
- **不适用**：需要期刊模板排版、需要 AI 写作质量直接投稿的场景。

## Requirements（环境与依赖）

- Python 3.9+；依赖：`requests`、`python-docx`、`openpyxl`、`Pillow`（仅 tiff 转换时需要）。
- **无需 ANTHROPIC_API_KEY**：AI 任务由 Agent 自身能力完成。
- **环境变量**：
  - `ANTHROPIC_MOCK=1`（可选，测试用）：使用确定性 Mock LLM 客户端替代 Agent，仅验证机械管线流程与产物结构，不验证写作质量。
  - `NCBI_API_KEY` / `NCBI_EMAIL` / `NCBI_TOOL`（可选）：覆盖 PubMed E-utilities 默认配置；API key 失效（400）时自动降级为无 key 限速模式。

## Inputs（输入参数）

```bash
# Mock 测试模式（验证机械管线）
ANTHROPIC_MOCK=1 python run_paper.py --figures 图1.png 图2.png [图3.png ...] [选项]
```

| 参数 | 必需 | 默认 | 说明 |
|---|---|---|---|
| `--figures, -f` | 是 | — | 结果图路径列表，按图编号顺序；支持通配符；自然排序（Figure2 在 Figure10 前） |
| `--output, -o` | 否 | `./output` | 输出目录 |
| `--no-english` | 否 | 关 | 只生成中文稿（默认同时生成英文稿） |
| `--context, -c` | 否 | 空 | 研究背景提示（帮助 Agent 更准确分析图片与检索文献） |
| `--force` | 否 | 关 | 强制重新检索文献（忽略缓存） |
| `--max-lit` | 否 | 15 | 每个 PubMed 查询的最大文献数（1-25） |

**正常使用时**，Agent 按 SKILL.md 工作流逐步执行，不直接运行 `run_paper.py`（除非 Mock 测试）。

## Outputs（输出产物）

```
output/
  paper_cn.docx              — 中文稿件（含英文题目/摘要/关键词区块、嵌入原始图谱、声明部分）
  paper_en.docx              — 英文稿件（英文图题、嵌入原始图谱；--no-english 时不生成）
  references.xlsx            — 参考文献表（按字母序，PMID/作者/题目/期刊/年卷期页/DOI，列宽自适应）
  references.nbib            — 完整 NBIB 文件（可直接导入 EndNote/Zotero）
  qc_report.md               — 正则QC报告（含流程级警告与人工复核清单）
  paper_output.zip           — 全部产物打包（含 sections/ 与 cache/）
  figure_analysis.json       — 图分析缓存（含图片 MD5 清单，换图自动失效）
  literature_intro_cache.json / literature_disc_cache.json — 文献缓存
  sections/                  — 各章节纯文本（中英文）
```

## v3 核心改进

1. **参考文献增至 25 篇**：引言文献池 6 组查询（临床）/ 5 组（分子），讨论文献池 8 组查询，`--max-lit` 默认 15，讨论池最多 25 篇非引言文献。
2. **author-year 引用格式**：正文引用为 `(Zhang, Li, et al., 2023)` 行内格式（3+作者显示前两名+et al.）；参考文献列表按第一作者姓氏字母序排列，不编号；同年同作者多篇加 a/b 后缀。
3. **八维度 AI 写作质量验证**：正则 QC 先跑（捕获机械问题），八维度 AI 审查再跑（捕获语义问题），综合两份报告驱动最终修订，输出最终稿（不保留修改痕迹）。
4. **docx 嵌入原始图谱**：每个结果小节（3.1, 3.2...）正文后紧跟对应原始图片+图题，单栏 8cm / 双栏 16cm 自动判断。
5. **不调用 ANTHROPIC_API_KEY**：AI 任务由 Agent 自身能力完成，Python 脚本仅做机械任务。

## Workflow（Agent 驱动工作流）

Agent 按以下步骤执行，AI 任务由 Agent 自身能力完成，机械任务调用 Python 工具函数。

### Step 1: 准备环境与加载图片

```python
# Agent 执行：
import sys, os
sys.path.insert(0, "<技能包路径>")

from run_paper import validate_figures, _natural_sort_key
figure_paths = validate_figures(["图1.png", "图2.png", ...])
# figure_paths 已按自然排序
```

### Step 2: 图分析（AI 任务 — Agent 视觉能力）

Agent 逐图分析，为每张图生成：
- `fig_title_cn`：中文图题（主要结论式，非描述性）
- `fig_caption_cn`：中文图例说明（含各小图说明、缩写、统计标记）
- `result_desc_cn`：中文结果描述（一段话，客观描述，不含数值）
- `sub_figures`：小图标签列表 [A, B, C...]
- `methods_hint`：涉及的实验方法列表
- `fig_title_en`：英文图题
- `fig_caption_en`：英文图例说明

```python
# Agent 构造 FigureResult 并保存：
from figure_tools import create_figure_result, save_figure_results, load_figure_results

# 检查缓存
figures = load_figure_results(output_dir, figure_paths, force_reanalyze=False)
if figures is None:
    # Agent 逐图分析（使用自身视觉能力）
    figures = []
    for i, fig_path in enumerate(figure_paths, 1):
        # Agent 查看图片，生成分析结果
        fig = create_figure_result(
            fig_num=i,
            fig_path=fig_path,
            fig_title_cn="...",  # Agent 生成
            fig_caption_cn="...",
            result_desc_cn="...",
            sub_figures=["A", "B", "C"],
            methods_hint=["队列研究", "倾向评分重叠加权"],
            fig_title_en="...",
            fig_caption_en="..."
        )
        figures.append(fig)
    # 保存缓存
    save_figure_results(figures, output_dir, figure_paths)
```

### Step 3: 生成结果汇总

```python
from figure_tools import get_combined_results_summary, get_all_methods
results_summary = get_combined_results_summary(figures)
methods_list = get_all_methods(figures)
```

### Step 4: 文献检索 — 引言池（机械任务 — PubMed API）

```python
from text_utils import search_literature_for_intro
intro_lit_text, intro_all_lits, intro_pmid_to_lit = search_literature_for_intro(
    results_summary, max_per_query=15
)
# intro_lit_text: 格式化的文献列表文本（含PMID和摘要摘录），供 Agent 写作时参考
# intro_pmid_to_lit: {pmid: Literature} 映射
```

### Step 5: 文献检索 — 讨论池（机械任务 — PubMed API）

```python
from text_utils import search_literature_for_discussion
intro_pmids_set = set(intro_pmid_to_lit.keys())
disc_lit_text, disc_all_lits, disc_pmid_to_lit = search_literature_for_discussion(
    results_summary, intro_pmids_set, max_per_query=15
)
# 讨论文献池与引言独立，优先使用非引言文献
```

### Step 6: 分节写作（AI 任务 — Agent 写作能力）

Agent 使用 `resources/prompts.txt` 中的提示词模板，结合图分析结果和文献列表，逐节写作。

**写作顺序**：结果 → 方法 → 引言 → 讨论 → 中文摘要 → 英文摘要与关键词 → 中英文题目

```python
from text_utils import load_prompts, save_section
prompts = load_prompts(resources_dir)

# 6a. 结果部分（直接从图分析结果构建）
results_cn = "\n\n".join(
    f"3.{fig.fig_num}. {fig.fig_title_cn}\n\n{fig.result_desc_cn}"
    for fig in figures
)
save_section(sections_dir, "results_cn.txt", results_cn)

# 6b. 方法部分（Agent 使用 METHODS 提示词 + results_summary + methods_list）
# Agent 生成 methods_cn，使用 [PMID:xxx] 格式引用
save_section(sections_dir, "methods_cn.txt", methods_cn)

# 6c. 引言部分（Agent 使用 INTRODUCTION 提示词 + results_summary + intro_lit_text）
# Agent 生成 introduction_cn，目标引用约10篇，使用 [PMID:xxx] 格式
save_section(sections_dir, "introduction_cn.txt", introduction_cn)

# 6d. 讨论部分（Agent 使用 DISCUSSION_MAIN + DISCUSSION_END 提示词 + results_summary + disc_lit_text）
# Agent 生成 discussion_cn，目标引用约15篇，使用 [PMID:xxx] 格式
save_section(sections_dir, "discussion_cn.txt", discussion_cn)

# 6e. 中文摘要（Agent 使用 ABSTRACT_CN 提示词）
save_section(sections_dir, "abstract_cn.txt", abstract_cn)

# 6f. 英文摘要与关键词（Agent 使用 ABSTRACT_EN 提示词）
from text_utils import parse_abstract_and_keywords
# Agent 生成 raw 响应，然后解析
abstract_en, keywords_cn, keywords_en = parse_abstract_and_keywords(raw_response)
save_section(sections_dir, "abstract_en.txt", abstract_en)
save_section(sections_dir, "keywords_cn.txt", keywords_cn)
save_section(sections_dir, "keywords_en.txt", keywords_en)

# 6g. 题目（Agent 使用 TITLE 提示词）
from text_utils import parse_title
title_cn, title_en = parse_title(raw_response)
save_section(sections_dir, "title.txt", f"【中文题目】\n{title_cn}\n【英文题目】\n{title_en}")
```

**引用规则**（Agent 写作时必须遵守）：
- 正文中使用 `[PMID:xxx]` 格式引用（后处理时自动转换为 author-year 格式）
- 每个 `[PMID:xxx]` 必须能在提供的文献列表中找到对应条目
- 禁止编造 PMID
- 只有当文献摘要明确支持该论点时才引用
- 引言目标引用约 10 篇，讨论目标引用约 15 篇，全文 ≥25 篇

### Step 7: 英文翻译（AI 任务 — Agent 翻译能力）

```python
# Agent 使用 TRANSLATE 提示词，逐节翻译
# 必须保留 (Author, Year) 格式的引用标记
# 注意：翻译在引用处理之后进行，此时正文已含 author-year 引用
translate_template = prompts.get("TRANSLATE", "")
# Agent 翻译 introduction_cn → introduction_en 等
save_section(sections_dir, "introduction_en.txt", introduction_en)
save_section(sections_dir, "methods_en.txt", methods_en)
save_section(sections_dir, "results_en.txt", results_en)
save_section(sections_dir, "discussion_en.txt", discussion_en)
```

### Step 8: author-year 引用处理（机械任务）

```python
from citation_utils import process_all_citations, generate_reference_list_author_year

# 收集含 [PMID:xxx] 的各节文本
raw_texts = {
    "introduction": introduction_cn,  # 原始文本（含 [PMID:xxx]）
    "methods": methods_cn,
    "results": results_cn,
    "discussion": discussion_cn,
}

# 合并全局文献池
all_pmid_to_lit = {**intro_pmid_to_lit, **disc_pmid_to_lit}

# 处理全文引用：[PMID:xxx] → (Author, Year)
processed_texts, pmid_to_citation, sorted_cited_lits = process_all_citations(
    raw_texts, all_pmid_to_lit
)

# 保存处理后的各节
for key, filename in [("introduction", "introduction_cn.txt"), ...]:
    save_section(sections_dir, filename, processed_texts[key])

# 生成参考文献列表（按字母序，无编号）
ref_list_cn = generate_reference_list_author_year(sorted_cited_lits, pmid_to_citation)
save_section(sections_dir, "references_cn.txt", ref_list_cn)
```

### Step 9: 正则 QC 检查（机械任务）

```python
from paper_checker import run_full_qc

qc_report = run_full_qc(
    abstract_cn=abstract_cn,
    introduction_cn=processed_texts["introduction"],
    methods_cn=processed_texts["methods"],
    results_cn=processed_texts["results"],
    discussion_cn=processed_texts["discussion"],
    references_text=ref_list_cn,
    num_figures=len(figures),
    output_dir=output_dir
)
# QC 报告保存到 output/qc_report.md
```

### Step 10: 八维度 AI 写作质量审查（AI 任务 — Agent 审查能力）

Agent 按 `resources/review_dimensions.md` 中的 8 个维度审查全文：

1. **描述性规范**：错别字、语法、标点、中英文混排、图表编号、单位计量、斜体、上下标
2. **术语与缩写**：首次出现全称、缩写统一、缩写表完整
3. **专业性与方法学**：术语准确、方法适配、试剂货号、报告规范（CONSORT/STROBE/ARRIVE等）
4. **统计学规范**：统计方法匹配、正态性检验、样本量、多重比较校正、置信区间、统计软件
5. **科学性与逻辑**：常识符合、假设依据、因果与相关区分、过度推论、逻辑链连贯
6. **文献与引用**：漏引检查、引用充分性、引文准确性、格式统一、引用数量≥25篇
7. **完整性与伦理**：创新点、目标对应、局限性、伦理声明、利益冲突、基金资助、数据可用性
8. **语言表达**：英文学术写作习惯、避免中式英语、时态语态、句式多样性

```python
# Agent 读取 review_dimensions.md 作为审查规则参考
with open(os.path.join(resources_dir, "review_dimensions.md"), 'r', encoding='utf-8') as f:
    review_rules = f.read()

# Agent 读取正则 QC 报告作为参考
with open(os.path.join(output_dir, "qc_report.md"), 'r', encoding='utf-8') as f:
    qc_report = f.read()

# Agent 按八维度审查全文，输出审查报告
# 审查结果格式：
# 【定位】章节名称+段落位置+"关键文字"
# 【严重程度】🔴严重/🟡中等/🟢轻微
# 【维度】维度一~维度八
# 【问题描述】具体问题描述
# 【建议修改】具体修改建议或补充内容

# Agent 将审查报告保存
review_report_path = os.path.join(output_dir, "review_report.md")
with open(review_report_path, 'w', encoding='utf-8') as f:
    f.write(review_report)
```

### Step 11: 最终修订（AI 任务 — Agent 修订能力）

Agent 综合正则 QC 报告和八维度审查报告，对全文进行最终修订：
- 修正所有 🔴 严重问题和 🟡 中等问题
- 优化 🟢 轻微问题
- **不保留修改痕迹**，直接输出修订后的最终稿
- 修订时保持 author-year 引用格式不变

```python
# Agent 修订各节文本
# 修订后的文本覆盖保存到 sections/ 目录
save_section(sections_dir, "introduction_cn.txt", revised_introduction_cn)
save_section(sections_dir, "methods_cn.txt", revised_methods_cn)
save_section(sections_dir, "results_cn.txt", revised_results_cn)
save_section(sections_dir, "discussion_cn.txt", revised_discussion_cn)
# 如有英文稿，同样修订
save_section(sections_dir, "introduction_en.txt", revised_introduction_en)
# ...
```

### Step 12: 构建 Word 文档与打包（机械任务）

```python
from pipeline import run_mechanical_pipeline

# 准备 sections 字典（修订后的最终稿）
sections = {
    "introduction_cn": revised_introduction_cn,
    "methods_cn": revised_methods_cn,
    "results_cn": revised_results_cn,
    "discussion_cn": revised_discussion_cn,
    "abstract_cn": abstract_cn,
    "abstract_en": abstract_en,
    "keywords_cn": keywords_cn,
    "keywords_en": keywords_en,
    "title_cn": title_cn,
    "title_en": title_en,
    "introduction_en": revised_introduction_en,
    "methods_en": revised_methods_en,
    "results_en": revised_results_en,
    "discussion_en": revised_discussion_en,
}

# 运行机械管线（文献检索→引用处理→docx构建→QC→打包）
zip_path = run_mechanical_pipeline(
    figure_paths=figure_paths,
    output_dir=output_dir,
    resources_dir=resources_dir,
    figures=figures,
    sections=sections,
    need_english=True,
    force_regen=False,
    max_lit_per_query=15
)
```

**注意**：如果 Agent 在 Step 4-5 已完成文献检索并保存了缓存，`run_mechanical_pipeline` 会自动加载缓存。如果 Agent 直接将已检索的文献池传入，可设置 `force_regen=True` 跳过缓存重新检索（但通常不需要）。

## 模块说明

| 模块 | 职责 | AI/机械 |
|---|---|---|
| `figure_tools.py` | FigureResult 数据结构、图片工具、缓存管理 | 机械 |
| `text_utils.py` | 文献检索、PMID处理、关键词提取、提示词加载、章节存取 | 机械 |
| `citation_utils.py` | author-year 引用处理、参考文献排序与列表生成 | 机械 |
| `docx_builder.py` | Word 文档构建（含图片嵌入、基因斜体、author-year引用） | 机械 |
| `paper_checker.py` | 正则 QC 检查（9项检查维度） | 机械 |
| `pipeline.py` | 机械管线编排（文献→引用→docx→QC→打包） | 机械 |
| `pubmed_api.py` | PubMed E-utilities API 检索与 NBIB 生成 | 机械 |
| `run_paper.py` | 入口脚本（Mock 测试模式） | 机械 |
| `mock_llm.py` | 确定性 Mock LLM 客户端（仅测试用） | 测试 |
| `resources/prompts.txt` | 提示词模板（供 Agent 写作时参考） | AI 参考 |
| `resources/review_dimensions.md` | 八维度审查规则（供 Agent 审查时参考） | AI 参考 |
| `resources/knowledge.txt` | QC 规则手册（供 paper_checker 参考） | 机械参考 |

## Caveats（科学注意事项）

- **AI 生成内容必须人工复核**：本技能定位为草稿生成器，所有文本（尤其结果描述、方法细节、讨论论点）需研究者逐句核对后方可投稿。
- **引用真实性**：所有参考文献均来自 PubMed 真实检索（限近 5 年），PMID 可溯源；但"引用是否真正支持该论点"由 Agent 判断，需人工抽查。
- **docx 嵌入原始图谱**：每个结果小节正文后嵌入对应原始图片，单栏 8cm / 双栏 16cm 自动判断，TIFF 自动转 JPEG。
- **声明部分为占位文本**：作者贡献/利益冲突/数据可用性需投稿前补全（QC 人工复核清单已提示）。
- **图分析失败降级**：任一图分析失败时使用占位结果并在控制台与 QC 报告标记 🔴 警告。
- **Mock 模式仅用于测试**：`ANTHROPIC_MOCK=1` 返回确定性占位文本，不验证写作质量。
- **八维度审查为 AI 辅助**：Agent 的八维度审查可发现大部分语义问题，但不替代人工同行评审。

## Testing（测试）

```bash
# 单元测试（不依赖 API，<1 分钟）
python -m pytest tests/test_units.py -v

# 端到端 Mock 测试（Mock LLM + 真实 PubMed，约 3-8 分钟）
ANTHROPIC_MOCK=1 python -m pytest tests/test_e2e_mock.py -v
```

Agent 驱动模式：Agent 按 SKILL.md 工作流逐步执行，无需运行 `run_paper.py`。