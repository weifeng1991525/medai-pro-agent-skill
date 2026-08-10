---
name: pubmed-search
description: "批量检索 PubMed 文献并导出 JSON、Excel 和 nbib。用于最新论文、系统综述检索、中文文献和批量初筛；关键词：PubMed、PMID、nbib、xlsx、文献初筛、Europe PMC。"
metadata:
  short-description: PubMed 批量检索导出（可选 Europe PMC 中文补充源）
  language: zh
  category: 文献与检索
---

# PubMed Literature Search

## When To Use
当需要批量检索生物医学文献并导出结构化候选结果（JSON / manifest / xlsx / nbib）时使用。

- **默认（推荐）**：检索 **PubMed**（NCBI E-utilities），英文生物医学文献主库。
- **可选**：当**明确需要中文文献**或欧洲来源补充时，使用 `--provider europepmc` 走 **Europe PMC** REST API（无需浏览器、无需密钥）。

全部检索均需联网，无需浏览器自动化或额外依赖。

中文触发词：`PubMed`、`PMID`、`文献检索`、`摘要分析`、`批量导出`、`nbib`、`xlsx`、`文献初筛`、`系统综述检索`、`中文文献`、`Europe PMC`。

## Scope
- 做：PubMed 批量检索、初筛、结构化结果导出（JSON、manifest、可选 xlsx / nbib）。
- 做（可选）：通过 Europe PMC 检索被 MEDLINE/PMC 索引的中文/欧洲文献，作为 PubMed 之外的补充来源。
- 不做：CNKI / 万方 / 维普 / 百度学术等中文期刊全库检索（无开放 API、需机构订阅与登录，沙箱不可用，已彻底移除）；正式排版的参考文献 DOCX 交付。

## Inputs
- 单个检索式：`--query "<query>"`
- 多个检索式：重复 `--query`，或用 `--query-file <queries.txt>`
- 来源选择：`--provider {auto,pubmed,europepmc}`（默认 `auto`，等同 PubMed）
  - `--provider europepmc`：使用 Europe PMC（中文/欧洲文献补充源）
  - `--epmc-lang-chi`：仅 Europe PMC 下生效，追加 `LANG:"chi"` 过滤，只返回中文期刊文献
  - `--epmc-timeout <秒>`：Europe PMC 请求超时（默认 45）
- 可选：`--max-results`、`--start-year`、`--end-year`、`--outdir`、`--prefix`
- 最新检索：`--latest` 会自动使用 PubMed 发布日期排序并排除 comment/editorial/letter/news/retraction 等噪音；`--no-latest-noise-filter` 可关闭该过滤。
- 细胞死亡方式最新三篇：`--cell-death-latest` 会自动检索标题中明确出现 ferroptosis、pyroptosis、necroptosis、apoptosis、PANoptosis、NETosis、cell death 等的最新文章，并过滤 PD-1/PD-L1 噪音。

## Outputs
- **默认（对话响应）**：以 **Markdown 表格**在回复中直接呈现检索结果，不生成任何文件。每篇文献一行，列依次为：
  - **序号**
  - **标题题目**（Title）
  - **出版年**（Year）
  - **PubMed ID（PMID）**
  - **文献链接**（PubMed 详情页 URL，格式 `https://pubmed.ncbi.nlm.nih.gov/<PMID>/`）
  - **关键点说明**（基于摘要的前1–2句，标注研究设计与结论要点；无摘要时注明“该文献未提供摘要”）
- 表格顶部可附一行检索概览：来源（PubMed / Europe PMC）、检索式、命中篇数。
- **仅当用户明确要求导出材料时**才额外生成文件，且只生成用户指定的类型：
  - `xlsx`（Excel 初筛表）
  - `nbib`（EndNote / NoteExpress 引文）
  - `json` + `manifest json`（结构化结果，便于复现）
  - 可选 `docx`（摘要分析报告）
- 不要求导出时，一律只输出对话内表格，**不写盘、不生成 json/xlsx/nbib**。

## Quick Start
```bash
# 默认：PubMed，仅返回对话内表格，不写盘
python scripts/literature_query.py --query "ferroptosis AND pancreatic cancer" --max-results 20 --summary-only
# 示例：用户要求导出 Excel/nbib 时才生成文件
python scripts/literature_query.py --query "ferroptosis AND pancreatic cancer" --max-results 20 --outdir <output_dir> --prefix pubmed_a
python scripts/strict_check.py --manifest <manifest.json>
```

## Recommended Patterns
**默认每次查询都以表格输出（含标题、出版年、PMID、文献链接、关键点说明），不导出文件。**
- 最新 3 篇细胞死亡方式/死亡模式论文（最快路径，表格输出）：
  ```bash
  python scripts/literature_query.py --cell-death-latest
  ```
- 任意主题最新 N 篇（PubMed，发布日期排序 + 噪音过滤，表格输出）：
  ```bash
  python scripts/literature_query.py --query "<query>" --latest --max-results 3 --summary-only
  ```
- 快速口头答复（PubMed，表格输出）：
  ```bash
  python scripts/literature_query.py --query "<query>" --max-results 10 --summary-only
  ```
- 多主题 PubMed 快速评估（表格输出）：
  ```bash
  python scripts/literature_query.py --query-file <queries.txt> --max-results 5 --summary-only --parallel-pubmed
  ```
- **需要中文文献时（Europe PMC，表格输出）**：
  ```bash
  # 仅返回中文期刊文献
  python scripts/literature_query.py --provider europepmc --epmc-lang-chi \
    --query "铁死亡 卵巢" --max-results 10 --summary-only
  # 不限语言（中英混合，相关性优先）
  python scripts/literature_query.py --provider europepmc \
    --query "ferroptosis ovary" --max-results 10 --summary-only
  ```
- **仅当用户要求导出 Excel / nbib / json 等材料时**，才去掉 `--summary-only` 并指定 `--outdir` 生成文件：
  ```bash
  # 导出 Excel + nbib
  python scripts/literature_query.py --query "<query>" --max-results 10 --outdir <output_dir> --prefix pubmed_a
  # 仅导出 json/manifest（不生成 xlsx/nbib）
  python scripts/literature_query.py --query "<query>" --max-results 10 --json-only --outdir <output_dir> --prefix pubmed_a
  ```
- 风险因素/关联性问题：先并行跑一条 broad query 确认主题框架，再补一条 meta-analysis / systematic review / cohort / risk 定量证据检索；适合回答“某暴露因素是否增加某疾病风险”。
  ```bash
  python scripts/literature_query.py \
    --query "((obesity[tiab] OR overweight[tiab]) AND (hepatocellular carcinoma[tiab] OR liver cancer[tiab]))" \
    --query "((obesity[tiab] OR overweight[tiab]) AND (hepatocellular carcinoma[tiab] OR liver cancer[tiab]) AND (meta-analysis[tiab] OR systematic review[tiab] OR cohort[tiab] OR risk[tiab]))" \
    --max-results 10 --json-only --parallel-pubmed --outdir <output_dir> --prefix risk_review
  ```

## Workflow
1. 准备一个或多个检索式。
2. 选择来源：默认 PubMed；**仅在明确需要中文文献时**加 `--provider europepmc`（可再加 `--epmc-lang-chi` 限定中文）。
3. 首轮检索默认加 `--summary-only`，把结果以 Markdown 表格输出到对话（列：序号、标题、出版年、PMID、文献链接、关键点说明）。
4. 多检索式（PubMed）可加 `--parallel-pubmed` 并行；Europe PMC 为顺序检索。
5. **只有当用户明确要求导出 Excel、nbib、json 等材料时**，才去掉 `--summary-only` 并指定 `--outdir` 生成文件；需要核对导出完整性时运行 `strict_check.py --manifest <manifest.json>`。
6. 未要求导出时，不写盘、不生成任何文件。

## Guardrails
- **默认每次查询都以表格输出（含标题、出版年、PMID、文献链接、关键点说明），不导出文件。**
- 只有用户明确要求导出 Excel / nbib / json 等材料时，才生成文件；且只生成用户指定的类型。
- 默认走 PubMed；Europe PMC 仅在显式 `--provider europepmc` 时启用，不改变默认行为。
- 简单查询默认优先 `--summary-only`（仅在对话内输出表格，不写盘）。
- 遇到硬失败只重试一次，然后返回准确错误。
- 文本输出统一使用 UTF-8 无 BOM。
- PowerShell 查看中文技能文件时使用 `Get-Content -Raw -Encoding UTF8 <file>`，避免控制台默认编码造成乱码误判。
- NBIB 导出前自动校验每条记录的作者、标题、卷期号、页码是否完整；存在不完整记录时在终端输出 WARN 并列出缺失字段，导出仍会继续。

## Scientific Caveats
- 检索结果取决于 PubMed / Europe PMC 实时索引与检索式写法，初筛结果不等于最终纳入文献。
- **Europe PMC 中文覆盖的重要限制**：
  - 它收录的是被 **MEDLINE / PMC 索引的中文期刊**（主要为中华系列等），**不是 CNKI / 万方 / 维普全库**，中文期刊覆盖面显著窄于商业中文数据库。
  - MEDLINE 来源（source=MED）的中文论文，**标题与摘要通常为英文翻译版**（如 `[Ferroptosis and liver diseases].`），仅 PMC 全文来源（source=PMC）多为真正的中文标题；本技能**原样保留**返回内容，不做机器翻译。
  - 结果中 `language` 字段（chi/eng）与来源前缀（MED/PMC）可用于判断哪些是中文期刊文献。
- 本技能只做检索与导出，不对文献的科学结论或证据等级做背书；纳入前请人工阅读核对。