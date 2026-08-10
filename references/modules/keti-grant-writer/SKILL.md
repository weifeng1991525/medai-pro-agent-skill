---
name: keti
description: 负责 NSFC 模板感知写作、提示生成和最终文档拼装的核心引擎。 触发词：NSFC core、模板感知、国自然核心、final assembly、prompt
  generation、申请书拼装。
metadata:
  short-description: 写课题（需要告知国自然还是省课题）
  language: zh
  startup-target: under-5-min
  category: 基金与课题
---

<!-- ROUTING-CARD:START -->
## 技能路由卡片

- 技能名称：`nsfc-template-filler-v14-core`
- 展示名称：Nsfc Template Filler V14 Core NSFC 模板核心
- 技能类型：核心技能
- 分类：基金与课题
- 入口脚本：`code/main.py`（建议先运行 `--help`）
- 适用任务：负责 NSFC 模板感知写作、提示生成和最终文档拼装的核心引擎。
- 避免误调：普通国自然申请书任务优先用入口技能 nsfc-template-filler-v14。

### 高命中关键词
`NSFC core`、`模板感知`、`国自然核心`、`final assembly`、`prompt generation`、`申请书拼装`

### 最佳简短提示词
```text
请使用 $nsfc-template-filler-v14-core，生成国自然模板写作提示并完成最终文档拼装。
```

### 标准提示词模板
```text
请使用 $nsfc-template-filler-v14-core 执行任务。
任务目标：负责 NSFC 模板感知写作、提示生成和最终文档拼装的核心引擎。
输入资料：模板文件、研究内容、可选配置。
输出要求：中间提示、拼装后的最终文档。
质量标准：明确格式、完整性、引用一致性和关键字段检查项。
约束条件：说明是否联网、时间要求、是否允许改模板。
```

### 最小输入 / 主要输出
- 最小输入：模板文件、研究内容、可选配置。
- 主要输出：中间提示、拼装后的最终文档。
<!-- ROUTING-CARD:END -->

# NSFC Template Filler V14 Core

## When To Use
Use this core skill for prompt generation, final document merge, and custom-template modes.

## 5-Minute Fast Start
1. Run the primary command below immediately.
2. Run `--help` only if arguments are unclear.
3. Prefer quick mode flags and single-pass execution.
4. Stop after one retry and report concrete errors.

## Inputs
- Hypothesis text, preliminary work JSON, research content text, and optional final section texts.

## Outputs
- Prompt text files, merged final DOCX package, and citation artifacts. Formal citation artifacts should come from `codex-paper-handoff-pipeline-skill`.

## Literature And Citation Handling
- Use [codex-paper-handoff-pipeline](C:\Users\Administrator\.codex\skills\codex-paper-handoff-pipeline-skill\SKILL.md) as the canonical workflow whenever NSFC background sections need literature retrieval, evidence descriptions, reference lists, `references.*`, `citation_map.json`, or `citations_to_insert.xlsx`.
- Feed the resulting evidence pack into this core skill for template-aware drafting and final assembly.

## Entry Commands
```powershell
python code/main.py --help
python code/main.py --mode prompts --hypothesis-file "<hypothesis.txt>" --preliminary-work-file "<prelim.json>" --research-content-file "<research.txt>" --project-type regional --output-dir "<output_dir>"
python code/main.py --mode final --hypothesis-file "<hypothesis.txt>" --preliminary-work-file "<prelim.json>" --research-content-file "<research.txt>" --rationale-file "<rationale.txt>" --research-scheme-file "<scheme.txt>" --innovation-file "<innovation.txt>" --annual-plan-file "<annual.txt>" --project-type regional --output-dir "<output_dir>"
```

## Provincial Template Mode
- Bundled template: `templates/海南省自然科学基金面上项目模板.docx`
- Use `--project-type 省课题` or aliases such as `provincial`, `省面上`, `海南省自然`
- Required extra input: `--project-title`
- Optional admin/profile input: `--province-profile-file <province_profile.json>`
- Prompt mode will emit:
  - province template field analysis
  - region-style scientific section prompts adapted for the provincial template
  - a reusable `province_profile_template.json`
- Final mode will:
  - reuse the region-style rationale / research-content processing pipeline
  - auto-fill provincial summary blocks, foundation blocks, and table defaults
  - merge everything into a provincial DOCX package
- Province-specific writing defaults:
  - `3.1 实验方法` uses SCI-style detailed method prompts with grouping, inclusion/exclusion criteria, modeling steps, dose/PMID requirements, and 200-300字 single-paragraph method blocks
  - `3.2 技术路线` is left blank by default for the user to draw manually
  - `3.3 关键技术说明` is generated as numbered concise key-technology paragraphs with PMID-based standards/model references when available
  - `4. 本项目的特色与创新之处` must be split into “特色之处” and “创新之处”
  - provincial foundation sections should preserve user-provided preliminary data as directly as possible instead of aggressive summarization

## Performance Guardrails
- Start directly from the declared entry command. Do not pre-scan unrelated files.
- Use quick flags when available: --fast, --json-only, --mode auto/quick.
- Reuse existing manifests and intermediate outputs instead of regenerating them.
- Retry at most one time after a hard failure, then return the exact blocking error.
- Keep generated text artifacts in UTF-8 without BOM to avoid encoding issues.
- Do not create an independent reference export path here; reuse the outputs from `codex-paper-handoff-pipeline-skill`.

## Writing Quality Defaults
- All sections should read like a human expert has carefully drafted and revised them, not like template-expanded AI prose.
- Prefer fluent, professional, easy-to-follow Chinese academic writing over terminology stacking.
- Avoid repetitive sentence frames, empty transition lines, and visible AI phrases such as “值得注意的是”“不难发现”“综上所述”.
- Each paragraph should have a clear topic sentence and natural progression within the paragraph.
