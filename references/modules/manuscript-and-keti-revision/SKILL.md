---
name: "lunwen-keti-revision"
description: "Manuscript and keti (课题) revision workflow for DOCX files. CHECK mode: self-review and revise manuscripts. COMMENTS mode: answer reviewer comments point-by-point and revise. Features word-level minimal Track Changes, table cell revision with SCI three-line table formatting, pre-revision statistics validation, EndNote citation marker preservation, font formatting (bold/italic for gene names, P values, Latin terms), format markup tokens, quality gates, academic English native review, Chinese text diff strategy, VML image format detection, document type detection (grant vs manuscript), and abbreviation classification. Triggers: 稿件修改, 审稿, 返修, 答复意见, 修改意见, 课题修改, 课题检查, manuscript revision, track changes, response to reviewers."
---

# Manuscript and Keti Revision

Manuscript and 课题 (keti) revision workflow with two modes. CHECK mode: the skill self-reviews and revises. COMMENTS mode: user-supplied comments are reference; the skill adds other-issue checks, answers comments, and revises.

## Core Rule

Edit conservatively. Do not invent experiments, alter research data, change P values/sample sizes, delete participant quotations, or rewrite reference-list content unless the user explicitly supplies the verified replacement. **Preserve citation markers (e.g., `[14]`, `[1,2]`, `[3-5]`, superscript reference numbers) exactly as they are — never delete, renumber, or retype them, because they carry EndNote/field links.** If a revision must touch text containing a citation marker, modify only the surrounding text and leave the marker run untouched; if impossible, downgrade the item to the author-check list. When a request requires new experiments, raw data, figure panels, or author confirmation, put it in the unresolved/author-check list instead of silently claiming it was done.

**仅支持 .docx 格式。** 旧版 .doc 文件不被支持（二进制格式无法可靠解析 OOXML，且转换过程中会丢失域结构、图片、格式等信息）。如果用户上传 .doc 文件，提示其在 Microsoft Word 中打开并另存为 .docx 格式后重新上传。上传 .docx 后，系统自动执行完整性预检（检测纯文本 ADDIN 域、图片缺失、表格缺失等异常），预检结果写入 `_integrity_warnings.txt`。

## Two Modes

| Mode | Trigger | Meaning | Outputs |
|---|---|---|---|
| **check** | Only a manuscript/keti is provided (no comments file) | Skill self-reviews to generate opinions, then revises accordingly | `审稿意见清单.docx` + `*_clean.docx` + `*_tracked.docx` + `未能解决或需要我核对.docx` |
| **comments** | A manuscript/keti AND a comments file are provided | Comments are reference; skill runs additional issue checks, answers comments point by point, and revises | `Response_to_Reviewers.docx` (bilingual for English manuscripts; Chinese-only for Chinese manuscripts/keti) + `补充实验方案.docx` + `*_clean.docx` + `*_tracked.docx` + `未能解决或需要我核对.docx` + `额外问题清单.docx` |

Mode is auto-detected: `--comments` present → comments; absent → check. Explicit `--mode {check,comments,auto}` overrides auto-detection. In explicit `check` mode, a provided comments file is ignored.

## Default Behavior

When the user provides a manuscript/keti and asks to 检查修改/审稿/返修/答复意见/修改意见/课题修改/课题检查, default to the full deliverable package for the detected mode without asking whether to produce each file:

1. Detect mode (check vs comments).
2. Run `revision_fastpack.py` to prepare the accepted baseline, indexed text, and mode-specific skeletons.
3. Generate the opinion list (check mode) OR run additional issue checks beyond the user comments (comments mode).
4. Revise the manuscript/keti according to the opinions/comments.
5. Produce a clean version and a tracked-change version.
6. Produce mode-specific deliverables (response + supplementary experiments in comments mode; opinion list in check mode).
7. Produce a concise Chinese author-check document for items that cannot be resolved by text editing.

If the user asks only for analysis or explicitly declines editing, follow that narrower request. Otherwise, act on the documents and create the deliverables.

## Fast Start

For any revision task, run `revision_fastpack.py` first to prepare skeletons, then use `run.py` for the full pipeline:

```bash
# === CHECK mode (self-review then revise) ===
# Step 1: Prepare skeletons
python revision_fastpack.py manuscript.docx --output results

# Step 2: Full pipeline (rule review + revision + polish + quality gates)
python run.py manuscript.docx --output results --no-llm          # rule-only
python run.py manuscript.docx --output results                    # rule + LLM prompts
python run.py manuscript.docx --llm-results llm_review.json --academic-review-results academic_review.json --output results

# === COMMENTS mode (comments as reference + other-issue check + reply) ===
# Step 1: Prepare skeletons
python revision_fastpack.py manuscript.docx --comments 修改意见.docx --output results

# Step 2: Full COMMENTS pipeline (comment analysis + revision + response docs)
python run.py manuscript.docx --comments 修改意见.docx --output results
python run.py manuscript.docx --comments 修改意见.docx --comment-analysis-results comment_action_map.json --output results

# With pre-revision statistics validation (C0 step)
python run.py manuscript.docx --comments 修改意见.docx --stats-data raw_data.csv --output results

# Explicit mode override
python run.py manuscript.docx --comments 修改意见.docx --mode check --output results
```

The script creates (by mode):

**check mode:**
- `*_baseline_accepted.docx`
- `manuscript_baseline_indexed.txt` (plain text, token-stripped)
- `manuscript_segments.json` (segment objects with format/citation tokens)
- `审稿意见清单.docx` skeleton (eight-dimension opinion table)
- `未能解决或需要我核对.docx` concise two-column Chinese skeleton
- `revision_task_manifest.json` (with `mode: check`, `segments_file`, `source_stats`)

**comments mode:**
- `*_baseline_accepted.docx`
- `manuscript_baseline_indexed.txt` (plain text, token-stripped)
- `manuscript_segments.json` (segment objects with format/citation tokens)
- `review_comments_indexed.txt`
- `Response_to_Reviewers.docx` bilingual (English + Chinese) skeleton for English manuscripts; Chinese-only skeleton for Chinese manuscripts/keti
- `补充实验方案.docx` skeleton (per-comment sections with group expected-trend table)
- `未能解决或需要我核对.docx` concise two-column Chinese skeleton
- `额外问题清单.docx` skeleton (eight-dimension extra-issue table)
- `revision_task_manifest.json` (with `mode: comments`, `segments_file`, `source_stats`)

Use the indexed text and manifest to plan edits quickly. Then overwrite the skeleton documents with the completed content.

## Standard Inputs

- Manuscript/keti `.docx` (仅支持 .docx 格式，不支持 .doc)。
- Optional reviewer/editor comments `.docx` (triggers comments mode).
- Optional figure/source-data files.
- Optional journal instructions.
- Optional LLM review/polish JSON for the existing `run.py` pipeline.

## Standard Outputs

Create a dedicated output folder next to the manuscript or in the user-specified location.

| File | Mode | Required when |
|---|---|---|
| `*_clean.docx` | both | Always. Final version with all accepted edits and no tracked revisions. |
| `*_tracked.docx` | both | Always. Word tracked-change/comparison version showing the current revision round only. |
| `未能解决或需要我核对.docx` | both | When any item needs author verification, figure/data update, or cannot be resolved by text editing. Concise two-column list only (序号 \| 事项); omit reasons and handling suggestions. File name and content in Chinese. |
| `审稿意见清单.docx` | check | Always in check mode. Skill-generated opinions organized by eight review dimensions (序号 \| 位置 \| 意见 \| 建议修改). |
| `Response_to_Reviewers.docx` | comments | When reviewer/editor comments are provided. Language is conditional on the manuscript: English manuscripts → bilingual point-by-point replies (English first, then Chinese translation for each comment and response); Chinese manuscripts/keti → Chinese-only replies (原意见/答复/稿件修改说明 均中文). |
| `补充实验方案.docx` | comments | When any comment requires new experiments or data. Per-comment section with original comment, requested experiment, groups, expected results, and a group expected-trend table (分组 \| 预期趋势 \| 说明). File name and content in Chinese. |
| `额外问题清单.docx` | comments | Always in comments mode. Skill-found issues beyond the user-supplied comments, organized by eight review dimensions (序号 \| 位置 \| 问题 \| 建议修改). |
| `*_problems.docx` and `*_revision_summary.docx` | both | When running the built-in `run.py` review pipeline. |
| `*_stats_validation_report.json` | both | When `--stats-data` is provided. Statistics validation report with matched/mismatched/unverifiable categories. |

## Mandatory Preflight for DOCX Revisions

1. Inspect whether the input manuscript already contains tracked changes.
2. If existing revisions are present, never edit that file directly as the baseline.
3. Create `*_baseline_accepted.docx` by accepting all existing revisions in a copy. Use this accepted baseline as the original for the current work.
4. Preserve the original user file unchanged.
5. Extract indexed text from the manuscript (and comments, in comments mode) before editing. Use it to map opinions/comments to manuscript sections.

Recommended Word COM check on Windows:

```powershell
$word = New-Object -ComObject Word.Application
$word.Visible = $false
$doc = $word.Documents.Open("paper.docx")
$doc.Revisions.Count
$doc.Close($false)
$word.Quit()
```

On Linux (no Word COM), `create_accepted_baseline` automatically falls back to a pure-Python OOXML implementation (`word_reviser.accept_all_revisions`) that processes `w:ins`/`w:del`/`rPrChange`/`pPrChange` elements directly. The revision count is unavailable in this mode (returns `None`), but all tracked changes are correctly accepted.

## Safe Tracked-Change Workflow

Use this workflow for both modes.

1. Build an accepted baseline:
   - Copy the manuscript.
   - Open the copy in Word.
   - `AcceptAllRevisions()`.
   - Save as `*_baseline_accepted.docx`.
2. Build the clean version:
   - Apply all safe text edits to a copy of the accepted baseline.
   - Keep data, figure numbers, references, and statistical values unchanged unless verified.
   - Remove internal author notes such as `[Authors: ...]` from the manuscript and move them to the author-check list.
   - Save as `*_clean.docx`.
   - Confirm `Revisions.Count == 0`.
3. Build the tracked version:
   - Use Word `CompareDocuments(baseline_accepted, clean)` to create `*_tracked.docx`.
   - Do not generate the final clean version by accepting revisions from a repeatedly edited tracked document. This can duplicate old/new text when the source already contains `w:ins`/`w:del` elements.
4. Validate both outputs:
   - Clean file has zero revisions.
   - Tracked file has revisions.
   - Clean text has no duplicated old+new abstract/title paragraphs.
   - Clean text has no `Authors:`, `Response to Reviewers`, or internal checklist notes.
   - Strong claims flagged by reviewers (comments mode) or by the skill (check mode) are removed or weakened.

## Check Mode Workflow

When only a manuscript/keti is provided (no comments):

1. Run `revision_fastpack.py` (check mode) to create the accepted baseline, indexed text, opinion-list skeleton, author-check skeleton, and manifest.
2. Run the built-in review pipeline to generate opinions:
   ```bash
   python run.py paper.docx --output ./results --no-llm          # rule-only
   python run.py paper.docx --output ./results                    # rule + LLM prompts
   python run.py paper.docx --llm-results llm_review.json --polish-results llm_polish.json --output ./results
   ```
3. Consolidate the rule/LLM issues into `审稿意见清单.docx`, organized by the eight dimensions (序号 | 位置 | 意见 | 建议修改).
4. Create an opinion-action map (same fields as the comment-action map below), with response status `addressed in text`, `partially addressed`, `author verification needed`, or `new data/experiment needed`.
5. Revise the manuscript according to the map.
6. Produce `*_clean.docx` and `*_tracked.docx`.
7. Write `未能解决或需要我核对.docx` (concise two-column) for items that cannot be resolved by text editing, including any opinion requiring new experiments.

## Comments Mode Workflow

When a comments file is provided, the full pipeline is automated via `run.py --comments`:

```bash
# Full COMMENTS pipeline (generates all deliverables)
python run.py manuscript.docx --comments 修改意见.docx --output results

# With injected LLM comment-analysis results
python run.py manuscript.docx --comments 修改意见.docx --comment-analysis-results comment_action_map.json --output results
```

### Pipeline Steps (C0-C9)

| Step | Action | Module |
|---|---|---|
| C0 | **Statistics validation pre-check** (only when `--stats-data` provided) | `stats_validator.extract_statistics_from_docx` → `validate_statistics` → `generate_stats_validation_report` |
| C1 | Generate baseline + skeletons + segments | `revision_fastpack` + `format_tokenizer.extract_segments` |
| C2 | Parse reviewer comments → `CommentItem` list | `comments_processor.parse_reviewer_comments` |
| C3 | Generate/inject comment-action map | `comments_processor.build_comment_analysis_prompt` → `parse_comment_analysis_results` |
| C4 | Convert to revision items → Track Changes (word-level diff) | `comments_processor.comment_actions_to_revision_items` → `word_reviser.apply_revisions` |
| C5 | Format-aware polish pipeline (4a-4h, includes table format standardization) | `run.step4_polish` (extract → rule polish → LLM → rebuild → quality gates) |
| C6 | Fill `Response_to_Reviewers.docx` | `comments_processor.fill_response_document` |
| C7 | Fill `未能解决或需要我核对.docx` (includes stats validation mismatches) | `comments_processor.fill_author_checklist` |
| C8 | Fill `补充实验方案.docx` | `comments_processor.fill_supplementary_experiments` |
| C9 | Run extra-issue check → Fill `额外问题清单.docx` | `run.step1_review` → `comments_processor.fill_extra_issues` |

### Comment-Action Map

The comment-action map (`comment_action_map.json`) is the core data structure linking each reviewer comment to its revision plan. Each entry (`CommentAction`) contains:

| Field | Description |
|---|---|
| `comment_id` | Unique identifier (e.g., "Reviewer #1 Comment 1") |
| `reviewer_concern` | Summary of reviewer's concern |
| `section_affected` | Manuscript section to modify |
| `response_status` | One of: `addressed_in_text`, `partially_addressed`, `author_verification_needed`, `new_data_experiment_needed` |
| `old_text` / `new_text` | Manuscript text replacement (only for `addressed_in_text` / `partially_addressed`). System automatically computes word-level differences — keep old_text and new_text as close to the original as possible, modifying only the necessary words |
| `para_index` | Paragraph index (-1 = full-text search) |
| `table_location` | Table cell location `{"table": int, "row": int, "col": int}` (all 0-based, -1 = not in table). Fill when revision targets a table cell |
| `response_text_en` / `response_text_cn` | Response text (English + Chinese translation for English manuscripts; Chinese-only for Chinese manuscripts) |
| `changes_description_en` / `changes_description_cn` | Description of changes made |
| `requested_experiment` / `groups` / `expected_results` / `group_trends` | Experiment design (only for `new_data_experiment_needed`) |
| `author_check_item` | Brief item for author verification (for `author_verification_needed` / `new_data_experiment_needed`) |

### Response Status Handling

| Status | Action |
|---|---|
| `addressed_in_text` | Auto-revise manuscript + fill response |
| `partially_addressed` | Partial auto-revise + fill response |
| `author_verification_needed` | Add to `未能解决或需要我核对.docx` + fill response |
| `new_data_experiment_needed` | Add to `补充实验方案.docx` + `未能解决或需要我核对.docx` + fill response |

### Response Language Logic

Language is auto-detected from the manuscript (`is_chinese` in `source_stats`):

- **English manuscripts** → bilingual response (English first, then Chinese translation for each comment)
- **Chinese manuscripts/keti** → Chinese-only response (no English lines)

### Safety Validation

All comment-action map entries pass through safety validation in `parse_comment_analysis_results`:
- `old_text` must not contain citation markers (`[14]`, `[1,2]`) — blocked, downgraded to `author_verification_needed`
- `old_text` must not contain protected data patterns (P values, sample sizes, ethics numbers) — blocked, downgraded
- Missing comments (LLM didn't output for all) get fallback `author_verification_needed` actions
- Token integrity validated for format/citation tokens

## Common Reviewer-Driven Edits

Apply these patterns in both modes when justified by the opinions/comments and manuscript evidence:

- Replace definitive causal language with cautious language:
  - `proves`, `demonstrates`, `therapeutic effect`, `improves COPD`, `mechanism`, `promotes remodeling`
  - Use `is associated with`, `is linked to`, `supports`, `suggests`, `candidate`, `preliminary evidence`, or `requires validation`.
- For extracellular vesicle studies, use `small extracellular vesicles (sEVs)` or `sEV preparations` unless the manuscript provides stringent evidence for pure exosomes.
- Preserve group labels used in figures, such as `Control-exo`, `CSE-exo`, and `miR-186 inhibitor-exo`, if changing them would desynchronize the manuscript and figures.
- Do not claim direct vesicle cargo transfer from PKH dyes alone. Use `fluorescence associated with cells` unless recipient-cell cargo measurement is provided.
- Do not claim a linear causal pathway when evidence is limited to reporter/RIP and pharmacological modulation. State required validation such as knockdown, add-back, mutant rescue, co-IP/IP, primary-cell validation, or biodistribution tracking.
- Move unverified inserted reminders from the manuscript to the author-check list.

## Built-In Review Pipeline

For a first-pass rule-based review (check mode, or the extra-issue check in comments mode), run:

```bash
python run.py paper.docx --output ./results --no-llm
```

For full rule + LLM-assisted review with format preservation and quality gates:

```bash
python run.py paper.docx --output ./results
python run.py paper.docx --llm-results llm_review.json --academic-review-results academic_review.json --output ./results
```

### Document Type Detection (Grant vs Manuscript)

The skill automatically detects whether the input document is a **grant proposal (基金申请书/课题)** or a **research manuscript (论文稿件)**, and adjusts the completeness check accordingly.

**Detection logic** (`manuscript_reviewer._detect_doc_type`):
- Scans paragraph text for grant-specific keywords (研究目标, 研究内容, 拟解决的关键科学问题, 技术路线, 可行性分析, 年度研究计划, 预期研究成果, 研究基础, 工作条件, 经费预算, etc.) and manuscript-specific keywords (Abstract, Introduction, Methods, Results, Discussion, Conclusion, Acknowledgements, etc.).
- If grant keywords ≥ 3 hits AND grant hits > manuscript hits → `"grant"`
- If manuscript keywords ≥ 3 hits AND manuscript hits > grant hits → `"manuscript"`
- Otherwise → `"unknown"` (all checks run)

**Completeness check adjustments** (`check_completeness` with `doc_type`):

| Check | Manuscript | Grant | Unknown |
|---|---|---|---|
| Competing interests | ✓ | ✗ (skipped) | ✓ |
| Data availability | ✓ | ✗ (skipped) | ✓ |
| Acknowledgements | ✓ | ✗ (skipped) | ✓ |
| Author contributions | ✓ | ✗ (skipped) | ✓ |

Grant proposals typically do not include these sections, so flagging their absence would produce false positives. The detected `doc_type` is stored in the document structure analysis output.

### Pipeline Steps (Step 4: Format-Aware Polish)

| Step | Action | Module |
|---|---|---|
| 4a | Accept all revisions → clean.docx | `word_reviser.accept_all_revisions` |
| 4a+ | **Table format standardization** (all tables → SCI three-line table) | `docx_formatter.apply_all_tables_standard_format` |
| 4b | Extract segments with format tokens (includes table cell paragraphs) | `format_tokenizer.extract_segments` |
| 4c | Rule engine auto-fix (unit spacing, en-dash, redundancy) | `language_polisher.apply_format_aware_polish` |
| 4d | LLM academic English/Chinese review | `language_polisher.build_academic_english_prompt` → `parse_academic_english_results` |
| 4e | Rebuild DOCX from segments (preserves table structure) | `format_tokenizer.rebuild_docx` |
| 4f | Quality gates (blocking + review) | `quality_gates.run_quality_gates` |
| 4g | Generate revision summary | `word_reviser.generate_revision_summary` |
| 4h | Final quality check with gate integration | `quality_checker.run_quality_check` |

Use the built-in pipeline for deterministic issue lists, rule-based tracked edits, clean copy, and summary. For comments-mode revisions, the mandatory preflight and Word Compare workflow above takes precedence over directly editing a tracked document.

## Content Safety

Never automatically modify:

- Numerical data: mean/SD, CI, P values, percentages, sample sizes, time points, doses, units, accession numbers.
- **Table cell statistical values:** P values, Spearman r values, Ljung-Box P values, t/F/χ² statistics, 95% CI, OR/HR values in table cells are protected by extended pattern matching in `revision_planner._is_content_safe_to_modify`. Revisions targeting these values are automatically downgraded to author-check items.
- **Citation markers (`[N]`, `[N,M]`, `[N-M]`, superscript refs): never auto-modify.** The revision planner intercepts items whose `old_text` contains citation markers and downgrades them to the author-check list; `word_reviser` refuses to replace any text containing a citation marker as a second defense; LLM polish results are post-validated to ensure citation markers in `old_text` and `new_text` match exactly (renumbered or deleted markers are blocked). This preserves EndNote/field links. If a reviewer asks to renumber or move a citation, the author must copy the original marker run manually.
- **Ethics/registration/grant numbers:** IRB approval numbers, trial registration numbers (NCT, ChiCTR), and grant numbers are protected from auto-modification.
- Research conclusions that require new evidence.
- Reference-list entries, unless the user supplies exact corrections.
- Ethical approval numbers, trial registration numbers, funding numbers, author affiliations, or conflict statements unless verified.
- Figure callouts when the corresponding figure files are not available.

Convert these to author-check items instead.

## Format Preservation System

The skill uses a format markup token system to preserve bold, italic, superscript, subscript, and EndNote citation fields through the extract → polish → rebuild pipeline.

### Token Format

| Token | Meaning | Example |
|---|---|---|
| `<<B>>...<</B>>` | Bold | `<<B>>ANOVA<</B>>` |
| `<<I>>...<</I>>` | Italic | `<<I>>TP53<</I>>` |
| `<<SUP>>...<</SUP>>` | Superscript | `<<SUP>>[[CIT001:[15]]]<</SUP>>` |
| `<<SUB>>...<</SUB>>` | Subscript | `<<SUB>>2<</SUB>>` |
| `[[CITxxx:[N]]]` | Citation (CIT + 3-digit ID + display text) | `[[CIT001:[1]]]`, `[[CIT002:[2,3]]]` |
| `[[IMGxxx]]` | Image placeholder (IMG + 3-digit ID) | `[[IMG001]]`, `[[IMG002]]` |
| `[[OBJxxx]]` | Embedded object placeholder (OBJ + 3-digit ID) | `[[OBJ001]]` |

### Pipeline

1. **Extract** (`format_tokenizer.extract_segments`): DOCX → segment objects with token-marked `source_text` and `translated_text`. Images and embedded objects are preserved as `[[IMG001]]` / `[[OBJ001]]` placeholders in token text (visible to LLM but not removed; quality gates verify counts unchanged).
2. **Rule polish** (`language_polisher.apply_format_aware_polish`): regex-based fixes (unit spacing, en-dash, redundancy) applied to text between tokens only; tokens themselves are never touched.
3. **LLM polish** (`language_polisher.build_academic_english_prompt` → `parse_academic_english_results`): LLM polishes `translated_text` with strict token preservation instructions; post-validation blocks any result that breaks token integrity.
4. **Rebuild** (`format_tokenizer.rebuild_docx` → delegates to `rebuild_docx_inplace`): **In-place modification mode** — only paragraphs where `translated_text != source_text` are modified; all other paragraphs retain their original OOXML untouched. For modified paragraphs, paragraph-level formatting (pPr: line spacing, indentation, alignment, style) and special runs (images, EndNote fields, embedded objects) are preserved; only normal text runs are rebuilt from tokens, inheriting the paragraph's default run properties (rPr: font, size, color).
5. **Quality gates** (`quality_gates.run_quality_gates`): verify no token residue, citation count unchanged, reference section unchanged, image/object counts unchanged.

### Segment Object Structure

Each segment is a dict with these fields — **never delete, rename, or reorder segments**:

```python
{
    "id": int,              # paragraph index, immutable
    "source_text": str,     # token-marked original text
    "translated_text": str, # token-marked polished text (initially = source_text)
    "section": str,         # section label (Abstract, Results, References, etc.)
    "is_ref_section": bool, # True if in reference section
    "citation_ids": list,   # CIT IDs in this segment
    "style": str,           # Word style name (Heading 1, Normal, etc.)
    "is_table_cell": bool,  # True if paragraph is inside a table cell
    "table_index": int,     # table index (0-based, -1 if not in table)
    "row_index": int,       # row index within table (0-based, -1 if not in table)
    "col_index": int,       # column index within table (0-based, -1 if not in table)
    "image_count": int,     # number of [[IMGxxx]] placeholders in this segment
    "object_count": int,    # number of [[OBJxxx]] placeholders in this segment
}
```

### Standard DOCX Format

Rebuilt documents apply: 12pt Times New Roman (English) + SimSun (Chinese), 1.5× line spacing, 0pt before/after, first-line indent 2 characters for body paragraphs (not headings, not reference section).

## Word-Level Minimal Track Changes

The revision engine uses **word-level diff** (not sentence-level replacement) to produce minimal, precise Track Changes that are easy for reviewers to read.

### Chinese Text Diff Strategy

For Chinese-dominant text (Chinese character ratio > 30%), the diff engine applies a specialized strategy to avoid character-level fragmentation:

| Condition | Strategy | Reason |
|---|---|---|
| Short Chinese text (< 50 chars) | Fall back to whole-sentence replacement (`_compute_word_diff` returns `None`) | Character-level diff on short Chinese produces garbled reorderings (e.g., "催化失活"→"催化激活" would diff at character level, creating nonsensical del/ins sequences) |
| Long Chinese text (≥ 50 chars) | Split by Chinese punctuation (，。；：！？) into clause-level tokens, then diff at clause level | Preserves readability while still producing minimal changes |
| English text | Standard word-level diff (whitespace tokenization) | English words are natural diff units |

Detection: `_is_chinese_text(text)` returns `True` when Chinese character ratio > 30%.

### Direct XML Revision Mode (Cross-Field Replacements)

For revisions that span multiple Word fields or complex run structures (e.g., rule-based fixes for temperature units, range dashes, number formatting), the engine supports `use_direct_xml=True` mode:

| Mode | Use Case | Behavior |
|---|---|---|
| `use_direct_xml=False` (default) | LLM polish revisions, simple text replacements | Word-level diff via `_apply_word_diff_track_change` — minimal, precise marks |
| `use_direct_xml=True` | Rule-based fixes (temperature, units, ranges) that cross field boundaries | Skip word-level diff; directly wrap entire old sentence in `w:del` + entire new sentence in `w:ins` — avoids cross-field misalignment that would corrupt EndNote fields |

Rule-based fixes in step 4c use `use_direct_xml=True` to avoid corrupting EndNote citation fields that may be embedded within the text being fixed. LLM polish revisions in step 4d use the default word-level diff for minimal, readable changes.

### How It Works

1. `word_reviser._compute_word_diff(old_text, new_text)` splits both texts into tokens (words + whitespace) using `difflib.SequenceMatcher`.
2. The diff produces a sequence of segments: `equal` (unchanged), `delete` (removed from old), `insert` (added in new).
3. `_apply_word_diff_track_change` renders each segment:
   - **equal** → clean run (no revision mark, black text)
   - **delete** → `w:del` (red strikethrough)
   - **insert** → `w:ins` (red underline)
4. Only the actually changed words get revision marks; unchanged words remain clean.

### Fallback Rules

| Condition | Behavior |
|---|---|
| `old_text` or `new_text` empty | Pure delete or pure insert (no diff) |
| Short text (< 8 characters) | Fall back to sentence-level replacement (avoid fragmentation) |
| Diff has only 1 segment (identical or completely different) | Fall back to sentence-level replacement |
| Text contains superscript runs | Use existing `_apply_track_change_around_superscripts` path |

### LLM Prompt Guidance

LLM prompts (`build_comment_analysis_prompt`, `build_scientific_review_prompt`) instruct the model to output full-sentence `old_text`/`new_text` with complete context. The engine automatically computes word-level differences, so the LLM only needs to ensure the changed words are accurate — no need to minimize the output text manually.

## Table Processing

The skill handles Word tables (`.docx` `w:tbl` elements) for both revision and formatting.

### Table Cell Revision

`word_reviser._get_all_paragraphs(doc)` traverses both `doc.paragraphs` (body) and `doc.tables` (cell paragraphs), returning `(paragraph, global_index, table_info)` tuples where `table_info` is `None` (body) or `(table_idx, row_idx, col_idx)` (cell). `apply_revisions` searches all paragraphs including table cells, so revisions targeting table content are correctly applied.

The `comment_action_map.json` includes a `table_location` field `{"table": int, "row": int, "col": int}` (0-based) for revisions that target specific table cells.

### SCI Three-Line Table Formatting

All tables are automatically reformatted to the SCI three-line table standard during the revision pipeline (step 4a+):

| Element | Format |
|---|---|
| Top border (first row top) | Single line |
| Header bottom border (first row bottom) | Single line |
| Bottom border (last row bottom) | Single line |
| Inner vertical borders | None (nil) |
| Inner horizontal borders | None |
| Font | Times New Roman (English) + SimSun (Chinese), 12pt (小四), black |
| Paragraph spacing | 1.5× line spacing, 0pt before, 0pt after |

Implementation: `docx_formatter.apply_all_tables_standard_format(doc)` iterates all tables and applies `apply_table_standard_format(table)` which uses OOXML `w:tcBorders` for precise border control.

### Table Data Safety

Table cell statistical values (P values, Spearman r, Ljung-Box P, t/F/χ², 95% CI, OR/HR) are protected by `config.CONTENT_SAFETY.protected_data_patterns` (23 patterns). `revision_planner._is_content_safe_to_modify` blocks any revision whose `old_text` matches these patterns, downgrading to author-check items.

### Table-Aware Document Analysis

`manuscript_reviewer.analyze_document_structure` scans table cell paragraphs and includes them in `paragraphs_info` with `is_table_cell: True` + `table_index/row_index/col_index` markers, enabling the rule engine to review table content.

### Table-Aware Format Tokenizer

`format_tokenizer.extract_segments` creates segments for table cell paragraphs (marked `is_table_cell: True`). `rebuild_docx` preserves table structure — it replaces cell paragraph content in-place without deleting `w:tbl` elements, ensuring tables survive the extract → polish → rebuild pipeline.

## Statistics Validation Pre-Check (C0)

Before any revision work begins, the skill can validate all statistical values in the manuscript against raw data — catching errors early and avoiding rework.

### When It Runs

- **Only when `--stats-data` is provided** (CSV/Excel file path). Without this flag, C0 is completely skipped.
- Runs in both CHECK and COMMENTS modes.

### CLI Usage

```bash
# COMMENTS mode with stats validation
python run.py manuscript.docx --comments 修改意见.docx --stats-data raw_data.csv --output results

# CHECK mode with stats validation
python run.py manuscript.docx --stats-data raw_data.xlsx --output results
```

### Pipeline

1. **Extract** (`stats_validator.extract_statistics_from_docx`): Scan manuscript body + tables for statistical values using regex patterns from `config.STATS_PATTERNS` (P values, r values, t/F values, CI, mean±SD, sample size, OR/HR).
2. **Validate** (`stats_validator.validate_statistics`): Load raw data (CSV/Excel), use `scipy.stats` to recompute P values (t-test) and r values (Spearman correlation), compare with manuscript values.
3. **Report** (`stats_validator.generate_stats_validation_report`): Generate `*_stats_validation_report.json` with matched/mismatched/unverifiable categories.
4. **Author check items** (`stats_validator.stats_validation_to_author_check_items`): Mismatched values are converted to author-check entries and injected into `未能解决或需要我核对.docx`.

### Validation Categories

| Category | Meaning |
|---|---|
| matched | Manuscript value matches computed value (within tolerance) |
| mismatched | Manuscript value differs from computed value → author check item |
| unverifiable | Cannot validate (insufficient data, unsupported stat type) |

### Supported Statistics

| Type | Pattern | Validation Method |
|---|---|---|
| P value | `P = 0.03`, `p < 0.01` | t-test on numeric columns |
| r value (Spearman) | `r = 0.72`, `R = -0.45` | Spearman correlation |
| t value | `t = 2.34` | Unverifiable (needs raw data context) |
| F value | `F = 5.67` | Unverifiable |
| 95% CI | `95% CI: 1.2-3.4` | Unverifiable |
| mean ± SD | `25.3 ± 3.2` | Unverifiable |
| sample size | `n = 30` | Unverifiable |
| OR / HR | `OR = 2.5` | Unverifiable |

## Quality Gates

A two-layer quality gate system runs after rebuild, before final delivery.

### Blocking Gates (any failure stops delivery)

| Gate | Check |
|---|---|
| EndNote field loss | `ADDIN EN.CITE` count in rebuilt DOCX < original → block |
| Reference section text changed | `strip_tokens(source_text)` ≠ `strip_tokens(translated_text)` for ref-section segments → block |
| Citation token missing | Citation token count in `translated_text` ≠ `source_text` → block |
| translated_text unfilled | Any segment's `translated_text` is empty or placeholder → block |
| Citation placeholder residue | `[[CIT` appears in rebuilt DOCX text → block |
| Extra closing bracket | Pattern `[6,17]]` (extra `]` after citation) → block |
| Format marker residue | `<<B>>`, `<</I>>`, etc. in rebuilt DOCX text → block |
| Abbreviation undefined | Abbreviation used without definition (canonical `Full Name (ABBR)` or figure-legend `ABBR: Full Name`) → block |
| Excessive Chinese before refs | English manuscript with >15% Chinese characters before reference section → block |

### Review Gates (non-blocking, generate review opinions)

| Gate | Check |
|---|---|
| Italic missing | Gene/protein symbols, statistical symbols (P, t, F, n, r) not wrapped in `<<I>>...<</I>>` → review opinion. **Protein residue/variant notation (e.g., R273H, A123T, G12C, L858R, T315I) is excluded** from the italic-missing check — residue letters and mutation names are not italicized in scientific convention |
| Figure subfigure references | Figure legend defines subfigures (A, B, C) but Results section doesn't reference all → review opinion |
| Format details | Temperature without space (37℃→37 °C), centrifuge without space (12000×g→12000 × g), range with hyphen (15-17→15–17), unit without space (0.2T→0.2 T) → review opinion or auto-fix |
| Template phrases | Same phrase repeated 3+ times in one paragraph; anthropomorphic subjects ("the group showed"); causal overstatement ("directly determines"); "Figure X showed that" as paragraph opener 2+ times → review opinion |
| EndNote plain-text ADDIN | `plain_addin_count > 0` in source stats → EndNote field structure damaged (ADDIN EN.CITE appears as plain text in `w:t` instead of `w:instrText`) → review opinion suggesting user reformat EndNote citations in Word |

### fldChar/instrText Counting

- `source_stats` records both total `fldChar`/`instrText` counts and EndNote-specific `ADDIN EN.CITE` count, plus `plain_addin_count` (ADDIN EN.CITE found as plain text in `w:t` elements, indicating damaged field structure) and `field_structure_intact` (True when `plain_addin_count == 0`).
- Documents with embedded images may have `fldChar`/`instrText` from image SEQ fields, unrelated to EndNote.
- **Blocking condition triggers only when `ADDIN EN.CITE` count decreases**; total `fldChar` decreasing alone does NOT block.
- **Review condition triggers when `plain_addin_count > 0`** — field structure is damaged but citations may still be readable; user is advised to reformat EndNote citations in Word.

## DOCX Integrity Pre-Check

Before any revision work begins, the skill runs a non-blocking integrity pre-check on the uploaded .docx file (`run._validate_docx_integrity`). This catches common document corruption issues that would cause silent data loss during the revision pipeline.

### Checks

| Check | Detection Method | Warning |
|---|---|---|
| Plain-text ADDIN fields | Scan `w:t` elements for "ADDIN EN.CITE" text (should only appear in `w:instrText`) | EndNote field structure damaged |
| Missing images | Compare `w:drawing` element count in document.xml vs. actual image files in the .docx zip | Images referenced but not embedded |
| Missing tables | Check if `w:tbl` elements exist when document text suggests tabular content | Tables may have been lost |
| Garbled paragraphs | Detect paragraphs with excessive non-printable/replacement characters (U+FFFD) | Encoding corruption |
| VML images | Scan for `v:imagedata` or `w:pict` elements (legacy VML image format) | VML images detected — rebuild pipeline will be skipped |

### VML Image Format Handling

Some .docx files (especially older documents or those converted from .doc) contain images in legacy **VML (Vector Markup Language)** format (`v:imagedata` / `w:pict`) instead of the modern DrawingML format (`w:drawing`). The extract → polish → rebuild pipeline (`format_tokenizer.rebuild_docx`) only handles DrawingML images; VML images would be silently lost during rebuild.

**Detection**: `format_tokenizer._detect_vml_images(docx_path)` scans `document.xml` for `v:imagedata` or `w:pict` elements. The result is stored in `source_stats["has_vml_images"]`.

**Behavior when VML is detected**:
- Step 4c (rule polish), 4d (LLM polish), and 4e (rebuild) are **skipped** entirely.
- The accepted baseline is used directly as the clean output (no format-aware polish applied).
- A `_vml_warning.txt` file is generated in the output folder explaining the skip.
- The integrity pre-check also reports the VML warning.
- All other pipeline steps (review, revision, quality gates) still run normally.

This ensures VML images are preserved without risk of loss, at the cost of skipping automated format polishing for such documents.

### Behavior

- **Non-blocking**: warnings are printed and written to `_integrity_warnings.txt` in the output folder, but the pipeline continues.
- **User decision**: the user can review warnings and decide whether to proceed or fix the source document first.
- Runs automatically after `_ensure_docx` (format validation) and before `revision_fastpack` (baseline preparation).

## Academic English Native Review

After rule-based polishing, an LLM-driven academic English native review layer runs 10 checks. For Chinese manuscripts, corresponding Chinese academic polishing checks run instead.

### 10 Checks

1. **Anti-Chinglish** — eliminate literal translations ("研究发现"→"We found that")
2. **Academic logic & sentence structure** — avoid noun stacking; split sentences >30 words; diversify sentence patterns
3. **Subject logic (anti-anthropomorphism)** — "groups formed anastomoses"→"animals in the experimental group showed anastomoses"
4. **Causal claim strength** — correlational: "is associated with"; interventional: "modulates"; avoid "directly determines"
5. **Terminology consistency** — control group definition, experimental group naming, core technique, protein naming, pathway names
6. **Methods description conventions** — fix dangling modifiers, inappropriate passive voice, action-subject matching
7. **Statistical description consistency** — statistical claims match actual analysis; P-value reporting matches tests used
8. **Reduce template sentences** — merge consecutive repeated patterns; Nature/Cell style concise information-dense writing
9. **Format details** — unit spacing, en-dash for ranges, italic symbols, figure references, capitalization
10. **Final readability pass** — title-to-discussion read-through, check flow, paragraph transitions, native-like quality

### Implementation

- Checks 1-4, 8: LLM-driven via `build_academic_english_prompt` with the review guide in `references/academic_english_review_guide.md`
- Check 9: rule engine auto-fix in `apply_format_aware_polish` (regex-based, token-safe)
- Checks 5-7, 10: hybrid — rule engine flags, LLM refines
- All LLM results pass through `parse_academic_english_results` post-validation: token integrity, citation preservation, reference section immutability

### CLI Flags

```bash
# Skip academic English review
python run.py paper.docx --no-academic-review

# Skip quality gates (debug only)
python run.py paper.docx --no-quality-gates

# Inject external LLM academic review results
python run.py paper.docx --academic-review-results academic_review.json
```

## Abbreviation Definition Format Tolerance

The abbreviation gate accepts two definition formats:

| Format | Pattern | Example |
|---|---|---|
| Canonical | `Full Name (ABBR)` | `tumor necrosis factor (TNF)` |
| Figure-legend | `ABBR: Full Name` or `ABBR, Full Name` | `TNF: tumor necrosis factor` |

Both formats satisfy the abbreviation definition requirement. Common scientific abbreviations (DNA, RNA, PCR, PBS, etc.) are whitelisted and do not require definition.

### Abbreviation Classification

Undefined abbreviations are classified into two subtypes to prioritize author attention:

| Subtype | Condition | Severity | Meaning |
|---|---|---|---|
| `needs_definition` | Abbreviation appears ≥ 2 times without definition | medium | Reader encounters the abbreviation repeatedly; definition is strongly recommended |
| `context_inferable` | Abbreviation appears only 1 time, > 2 letters | low | Reader can infer meaning from surrounding context; definition is optional |

**Excluded abbreviation categories** (never flagged):

| Category | Examples | Reason |
|---|---|---|
| Common scientific abbreviations | DNA, RNA, PCR, PBS, EGFR, TP53, etc. | Universally known in biomedical literature |
| Literature database abbreviations | SCI, EI, CSSCI, CSCD, SCIE, SSCI, SCOPUS, etc. | Bibliographic indexing terms, not scientific abbreviations |
| Well-known biochemical abbreviations | PH, ROS, DNA, ATP, NAD, CO2, O2, UV, BMI, WBC, etc. | Common knowledge, no definition needed |
| Supplier abbreviations | SIGMA, ABCAM, CST, etc. | Catalog/supplier names |
| EndNote/Word field keywords | ADDIN, EN, CITE, HYPERLINK, etc. | Field code artifacts, not text content |
| Roman numerals | I, II, III, IV, V, etc. | Not abbreviations |

The `issue_subtype` field is included in `ReviewIssue.to_dict()` output for downstream processing.

## Final Validation Checklist

Before final response:

1. Open `*_clean.docx` with Word COM and confirm `Revisions.Count == 0`.
2. Open `*_tracked.docx` and confirm revisions are present. Verify that Track Changes show **word-level** marks (only changed words are marked), not sentence-level replacement blocks.
3. Scan clean text for:
   - `Authors:`
   - `Response to Reviewers`
   - duplicated title/abstract paragraphs
   - unresolved internal prompts in brackets
   - strong claims flagged by reviewers (comments mode) or by the skill (check mode)
   - format marker residue (`<<B>>`, `<</I>>`, `<<SUP>>`, etc.)
   - citation placeholder residue (`[[CIT`)
4. Confirm all mode-specific deliverables exist and have nonzero file size.
5. Confirm `revision_task_manifest.json` has the correct `mode` field and includes `segments_file` and `source_stats`.
6. Confirm no citation marker (`[N]`) was deleted, renumbered, or retyped in clean/tracked versions vs. baseline — citation markers must be byte-identical to the baseline to preserve EndNote/field links.
7. Confirm `manuscript_segments.json` segment count matches baseline paragraph count (including table cell paragraphs); no segment `id` was deleted, renamed, or reordered.
8. Confirm quality gates passed (blocking count = 0); if blocking issues exist, do not deliver — report to user for manual resolution.
9. Confirm reference section `translated_text` equals `source_text` (after token stripping) — reference entries must not be polished.
10. **Table verification:** Confirm all tables in `*_clean.docx` are formatted as three-line tables (top border, header bottom border, bottom border, no inner vertical lines). Confirm table content is preserved (no data lost during rebuild). Confirm table cell statistical values were not auto-modified.
11. **Statistics validation:** If `--stats-data` was provided, confirm `*_stats_validation_report.json` exists and mismatched items appear in `未能解决或需要我核对.docx`.
12. **DOCX integrity pre-check:** Confirm `_integrity_warnings.txt` was generated (even if empty). If warnings exist (plain-text ADDIN, missing images, missing tables, garbled paragraphs, VML images), report them to the user and advise on source document remediation.
13. **Image and field preservation:** Confirm `w:drawing` element count in `*_clean.docx` matches the baseline (images not lost during in-place rebuild). Confirm EndNote field elements (`w:fldChar`, `w:instrText`) are preserved in unmodified paragraphs (in-place mode retains original OOXML for unchanged paragraphs). If VML images were detected, confirm rebuild was skipped and baseline was used as clean output.
14. **Document type detection:** Confirm `doc_type` was detected (grant/manuscript/unknown) and completeness checks were adjusted accordingly (grant proposals skip competing interests, data availability, acknowledgements, author contributions).
15. **Abbreviation classification:** Confirm undefined abbreviations are classified with `issue_subtype` (`needs_definition` for repeated use, `context_inferable` for single use) and literature database abbreviations (SCI, EI, etc.) are excluded.
16. Report any unverified items clearly to the user.

## Skill Improvement After Each Run

After completing a task with this skill, record concrete improvements that would make the next run safer or faster. If an improvement is directly necessary, update this skill or its scripts immediately instead of only mentioning it. Typical improvements include new validation scans, safer Word handling, reusable reviewer-response templates, mode-detection edge cases, or checks for recurring manuscript/keti-specific failure modes.