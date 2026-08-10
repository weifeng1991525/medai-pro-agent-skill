---
name: bio_db_query_skill
description: 针对基因或蛋白执行多数据库检索、知识整合，并输出图表、Excel 和 Word 报告。 触发词：基因查询、蛋白查询、生信数据库、基因功能、通路、互作网络、药物靶点、耐药机制。
metadata:
  short-description: 基因蛋白数据库查询
  language: zh
  startup-target: under-5-min
  category: 生信分析与数据库
---

<!-- ROUTING-CARD:START -->
## 技能路由卡片

- 技能名称：`bio_db_query_skill`
- 展示名称：Bio DB Query Skill 基因蛋白数据库查询
- 技能类型：入口技能
- 分类：生信分析与数据库
- 入口脚本：`main.py`（建议先运行 `--help`）
- 适用任务：针对基因或蛋白执行多数据库检索、知识整合，并输出图表、Excel 和 Word 报告。
- 避免误调：如果任务是完整组学差异分析或单细胞流程，优先用 bioinformatics-best-practices。

### 高命中关键词
`基因查询`、`蛋白查询`、`生信数据库`、`基因功能`、`通路`、`互作网络`、`药物靶点`、`耐药机制`、`变异注释`、`miRNA`、`circRNA`、`免疫浸润`

### 最佳简短提示词
```text
请使用 $bio_db_query_skill，分析 TP53 在肺癌中的药物靶点、耐药机制和互作网络，并导出图表和 Word 报告。
```

### 标准提示词模板
```text
请使用 $bio_db_query_skill 执行任务。
任务目标：针对基因或蛋白执行多数据库检索、知识整合，并输出图表、Excel 和 Word 报告。
输入资料：基因或蛋白名称，可选疾病背景、物种、查询目标。
输出要求：数据库整合结果、图表、Excel、Word 报告。
质量标准：明确格式、完整性、引用一致性和关键字段检查项。
约束条件：说明是否联网、时间要求、是否允许改模板。
```

### 最小输入 / 主要输出
- 最小输入：基因或蛋白名称，可选疾病背景、物种、查询目标。
- 主要输出：数据库整合结果、图表、Excel、Word 报告。
<!-- ROUTING-CARD:END -->

# Bio DB Query Skill v4.2

## When To Use
Use this skill when the user needs gene-centric or protein-centric database retrieval, especially for:
- functional annotation across multiple databases
- drug target, variant, miRNA, ncRNA, or immune analyses
- fast NCBI-only summaries
- batch analysis for multiple genes
- publication-ready figures, Excel workbooks, or Word reports

Chinese triggers: `基因数据库查询`、`蛋白数据库查询`、`药物靶点分析`、`变异注释`、`miRNA`、`ncRNA`、`肿瘤免疫`、`基因功能注释`、`批量基因分析`。

## Quick Start
```powershell
python main.py --gene TP53
python main.py --gene TP53 --ncbi-only
python main.py --gene B2m --species rat --chip-qpcr
python main.py --gene EGFR --query "analyze drug target evidence in lung cancer"
python main.py --batch "TP53,BRCA1,EGFR" --mode quick
```

## Required Inputs
- Single-gene mode: `--gene SYMBOL`
- Batch mode: `--batch` with a comma-separated list, `.txt`, or `.csv`
- Optional routing goal: `--query "natural language goal"`
- Optional mode: `--mode comprehensive|quick|drug_target|variant|mirna|ncrna|immune|tcm|orf|peptide|protein|ptm_advanced`

## Main Entry Points
- Standard run: `python main.py --gene TP53`
- Fast run: `python main.py --gene TP53 --fast`
- NCBI-only summary: `python main.py --gene TP53 --ncbi-only`
- ChIP-qPCR promoter workflow: `python main.py --gene B2m --species rat --chip-qpcr`
- Routing preview: `python main.py --gene EGFR --query "..." --show-plan`

## Outputs
- `output/{GENE}/figures/`: PNG and SVG figures
- `output/{GENE}/reports/*.xlsx`: Excel workbooks
- `output/{GENE}/reports/*.docx`: legend and paper-style reports
- `output/{GENE}/chip_qpcr/*`: promoter FASTA + ChIP-qPCR primer TSV + summary JSON
- `output/batch_summary/`: batch comparison outputs

## Notes
- `--query` activates the natural-language routing layer.
- `--fast` limits work to higher-priority database waves for quicker turnaround.
- `--ncbi-only` is the lowest-latency option when the user only needs a concise gene summary.
- `--chip-qpcr` designs primer pairs around canonical TSS using Ensembl promoter sequence.
- For Ensembl, `--species rat` is internally normalized to `rattus_norvegicus`.
