---
name: translate-medical-manuscript
description: Translate Chinese medical research DOCX manuscripts into polished English SCI-style Manuscript.docx files. Use when Codex receives a Chinese biomedical/clinical manuscript, thesis-style draft, grant-derived paper draft, or batch of .docx manuscripts and must produce an English academic manuscript while preserving numbered citations, EndNote field citations, the original reference list, bold/italic/superscript/subscript formatting, and terminology consistency for medical research hot spots, abbreviations, and pathway names.
---

# Translate Medical Manuscript

## Core Rule

Always run the document through a JSON-first workflow:

1. Extract the source DOCX to segment JSON.
2. Translate and polish only the translatable segments in JSON.
3. Rebuild the DOCX from JSON.
4. Run strict checks and create an unresolved-issues DOCX when needed.

Never rewrite a DOCX paragraph directly with `python-docx` when EndNote fields may exist. Use `scripts/manuscript_docx_pipeline.py`, which preserves complex Word fields by replacing them with stable citation tokens during translation and restoring their original XML during rebuild.

## Environment Preparation

Before running the pipeline, verify the skill scripts are available. If the sandbox has resumed from sleep, the skill files under `/mnt/skills/user/` may have been evicted. In that case, re-load the skill first:

```
Skill(action="load", name="translate-medical-manuscript")
```

DOCX files are ZIP archives and cannot be written directly to S3-backed mounts (`/mnt/results/`, `/mnt/shared-workspace/`). The pipeline scripts automatically detect S3 output paths and stage through `/workspace/` before copying. When calling the scripts manually, prefer writing to `/workspace/` first and then `cp` to `/mnt/results/`:

```bash
python scripts/manuscript_docx_pipeline.py build --input source.docx --translation work/translated_segments.json --output /workspace/English_Manuscript.docx
cp /workspace/English_Manuscript.docx /mnt/results/Manuscript.docx
```

## Workflow

Use this command style, replacing paths as needed:

```powershell
python scripts/manuscript_docx_pipeline.py extract --input source.docx --workdir work
```

Translate `work/translation_template.json` into `work/translated_segments.json`.

```powershell
python scripts/manuscript_docx_pipeline.py build --input source.docx --translation work/translated_segments.json --output /workspace/English_Manuscript.docx
python scripts/manuscript_docx_pipeline.py check --source source.docx --output /workspace/English_Manuscript.docx --manifest work/manifest.json --report work/qa_report.json --issues-docx /workspace/unresolved_issues.docx --risk-report-docx /workspace/risk_report.docx
```

Then copy the final deliverables to `/mnt/results/`:

```bash
cp /workspace/English_Manuscript.docx /mnt/results/Manuscript.docx
cp /workspace/unresolved_issues.docx "/mnt/results/尚未解决的问题.docx"
cp /workspace/risk_report.docx "/mnt/results/语言风险扫描报告.docx"
```

For user-facing delivery, keep all JSON, QA reports, and temporary DOCX files outside the final output folder. The final output folder should contain only:

- `Manuscript.docx`
- `尚未解决的问题.docx`
- `语言风险扫描报告.docx`

To do this, run extract/build/check in a temporary work directory, build the manuscript to `/workspace/` first, then copy to `final_output/Manuscript.docx`. Write the QA report to the temporary work directory, and write the issues document and risk report to `/workspace/` first, then copy to `final_output/尚未解决的问题.docx` and `final_output/语言风险扫描报告.docx`. If the check has no issues, still create `尚未解决的问题.docx` stating that no key unresolved issues were found. The risk report is always generated (even with no issues, it contains the 10-point review checklist as a standing reminder).

For many files, create one work folder per manuscript and repeat the same commands. Use the `batch` subcommand only after each file has a matching translated JSON.

```powershell
python scripts/manuscript_docx_pipeline.py batch-extract --input-dir chinese_docx --work-root work_root
python scripts/manuscript_docx_pipeline.py batch --input-dir chinese_docx --translation-dir work_root --output-dir english_docx
```

## Format Markup Preservation

The pipeline preserves original run-level formatting (bold, italic, superscript, subscript) through inline markup tokens embedded in `source_text`:

| Format | Opening marker | Closing marker |
|---|---|---|
| Bold | `<<B>>` | `<</B>>` |
| Italic | `<<I>>` | `<</I>>` |
| Superscript | `<<SUP>>` | `<</SUP>>` |
| Subscript | `<<SUB>>` | `<</SUB>>` |

**Translation rules for format markers:**

- Translate the text inside `<<B>>`/`<<I>>` markers, then put the translated text back inside the same markers.
- **Do NOT translate** the text inside `<<SUP>>`/`<<SUB>>` markers — these contain mathematical expressions (exponents, subscripts, formulas like −ΔΔCt) that must remain unchanged. Only translate text outside these markers.
- Keep markers balanced: every opening `<<B>>` must have a matching closing `<</B>>`, and similarly for other markers.
- Nested formatting is supported, e.g. `<<B>><<I>>text<</I>><</B>>` for bold-italic text.
- When adding italic formatting for gene names or statistical symbols (see Italic Formatting Rules below), insert `<<I>>`/`<</I>>` markers around the relevant terms in `translated_text`.

The rebuild phase parses these markers and restores the corresponding Word run-level `rPr` attributes (`<w:b/>`, `<w:i/>`, `<w:vertAlign w:val="superscript"/>`, `<w:vertAlign w:val="subscript"/>`).

## Translation Requirements

For SCI medical manuscripts, prioritize scientific accuracy, logical rigor, and native English reading fluency over sentence-by-sentence correspondence to the Chinese source structure. The translation should read as if originally written in English by a native-speaking medical researcher, not as a translation from Chinese.

Translate into polished medical SCI manuscript English:

- Use precise biomedical terminology and conservative conclusions.
- Preserve all citation markers exactly, including numeric marks such as `[1]`, `[1-3]`, and citation tokens such as `[[CIT001:[4]]]`.
- Preserve every citation token once and only once unless the source repeats it.
- Preserve all format markup tokens (`<<B>>`, `<</B>>`, `<<I>>`, `<</I>>`, `<<SUP>>`, `<</SUP>>`, `<<SUB>>`, `<</SUB>>`) exactly as described in the Format Markup Preservation section above.
- Define abbreviations at first use in English, then use the abbreviation consistently afterward.
- Treat the abstract, main text, and each figure title/legend block as independent abbreviation scopes. In each scope, define an abbreviation at first use, for example "ovarian cancer (OC)", then use only `OC` afterward within that same scope.
- In the main text, avoid repeatedly writing the full term after it has been defined unless clarity requires it.
- Keep gene/protein/drug/assay names consistent across the whole manuscript.
- Keep reference-list paragraphs unchanged. The script treats the first `参考文献`, `References`, or similar heading as the non-translation boundary. The reference heading itself is automatically translated to "References" during rebuild, preserving the original bold formatting.
- Do not invent data, methods, P values, sample sizes, ethics approvals, author names, or references.
- Polish after translation for grammar, spelling, logic, flow, professional tone, terminology consistency, and restrained claims.

### Anti-AI-Style Writing Guidelines

The most common feedback on AI-assisted translations is that the output "sounds like AI" — repetitive template sentences, mechanical phrasing, and unnatural subject-verb constructions. The following guidelines are mandatory for producing text that reads as if written by a native English-speaking SCI author:

**Sentence diversity (critical for Results):**
- Never use the same verb pattern in 3+ consecutive sentences. Instead of "X showed that… / Y showed that… / Z showed that…", vary the structure: "X reduced Y" / "Y decreased in Z-treated cells" / "Consistent with this, Z elevated W".
- Do not use "showed that" / "demonstrated that" / "revealed that" more than twice in any single paragraph.
- Do not use "were significantly" / "was significantly" more than twice in any single paragraph.
- Place Figure references in parentheses, not as sentence subjects: "CuB reduced viability (Figure 1A)" rather than "Figure 1A showed that CuB reduced viability".
- Merge related findings: "CuB reduced viability (Figure 1A) and increased cell death (Figure 1B), effects reversed by DTT (Figure 1C)."

**Subject logic:**
- Do NOT use "group" as an active subject. Write "Tumor volume was reduced in CuB-treated mice" not "The CuB group showed reduced tumor volume". Use biological entities (cells, tissues, mice, samples) as subjects.

**Verb variety:**
- Replace generic "showed/demonstrated" with specific verbs: reduced, elevated, decreased, increased, diminished, suppressed, enhanced, promoted, inhibited, abolished, attenuated, potentiated, correlated with, coincided with.

**Causal language calibration:**
- Avoid overstated causality: "directly determines" → "induces", "completely proves" → "suggests", "irrefutably demonstrates" → "indicates".

**Eliminate filler phrases:**
- Remove: "It is worth noting that", "It should be mentioned that", "As is well known", "It is widely acknowledged that", "As shown in Figure X, it can be seen that…".

**Chinese-English (Chinglish) expression elimination:**
- "plays an important role in" → "is critical for" / "is essential in" / "contributes significantly to"
- "provides new ideas for" → "offers new insights into" / "opens new avenues for"
- "is expected to become" → "holds promise as" / "may serve as"
- "more and more research shows" → "accumulating evidence suggests" / "increasing studies indicate"
- "has a certain effect on" → "affects" / "modulates" / "influences"
- "is of great significance" → "is significant" / "has important implications"
- "in order to investigate" → "to examine" / "to assess" / "to determine"
- "worth further study" → "warrants further investigation" / "merits additional research"
- "In recent years, with the development of…" → start directly with the scientific context

The QA checker automatically detects the most common AI-style patterns (repetitive phrases, anthropomorphic "group" subjects, overstated causality, Figure-as-subject overuse, Chinese-English expressions, filler phrases) and flags them as review-level issues. Address all flagged patterns before final delivery.

### Italic Formatting Rules

Apply italic formatting using `<<I>>...<</I>>` markers for the following categories:

- **Gene/protein symbols**: e.g. `<<I>>SLC7A11<</I>>`, `<<I>>STAT3<</I>>`, `<<I>>ACTB<</I>>`, `<<I>>GLUT1<</I>>`, `<<I>>GPX4<</I>>`, `<<I>>G6PD<</I>>`, `<<I>>TIGAR<</I>>`
- **Statistical symbols**: P, t, F, n, r, R², χ² — e.g. `<<I>>P<</I>> < 0.05`, `<<I>>n<</I>> = 3`
- **Latin species names**: Genus species format — e.g. `<<I>>Homo sapiens<</I>>`, `<<I>>Mus musculus<</I>>`
- **Latin phrases**: in vitro, in vivo, in situ, in silico
- **Microbial genus names**: e.g. `<<I>>Lactobacillus<</I>>`, `<<I>>Bifidobacterium<</I>>`

Note: protein names (as opposed to gene symbols) are typically not italicized in most journals. Follow the target journal's specific guidelines when in doubt. The QA checker will flag gene-like all-caps symbols and statistical symbols that are not italicized as review-level issues.

## JSON Contract

`translation_template.json` contains segment objects. Fill `translated_text` for every object where `translate` is true.

Required fields to preserve:

- `id`
- `source_text`
- `translated_text`
- citation tokens like `[[CIT001:[1]]]`
- format markup tokens (`<<B>>`, `<</B>>`, `<<I>>`, `<</I>>`, `<<SUP>>`, `<</SUP>>`, `<<SUB>>`, `<</SUB>>`)

Do not delete, rename, or reorder segment objects. If a segment should remain unchanged, copy `source_text` into `translated_text` and explain why in the issues list.

## Formatting

The build script applies 12 pt English Times New Roman and East Asian SimSun, 1.5 line spacing, 0 pt before/after spacing, and first-line indent for body paragraphs. Bold, italic, superscript, and subscript formatting from the source document is preserved via format markup tokens and restored during rebuild.

The unresolved-issues DOCX (`尚未解决的问题.docx`) is generated in Chinese with the following formatting: 小四（12 pt）黑色宋体 + Times New Roman, 1.5 line spacing, 0 pt before/after, no first-line indent.

## Quality Gates

Run `check` before final delivery. Treat these as blocking unless the user explicitly accepts them:

- Any lost EndNote field.
- Reference-list text changed.
- Missing citation token or numeric citation marker.
- Unfilled `translated_text`.
- Citation placeholder left as plain text in the rebuilt DOCX.
- Extra closing bracket after a citation marker, such as `[6,17]]`.
- Leftover format markup markers (`<<B>>`, `<</B>>`, `<<I>>`, `<</I>>`, `<<SUP>>`, `<</SUP>>`, `<<SUB>>`, `<</SUB>>`) in the rebuilt DOCX body, indicating markers were not properly parsed.
- Missing first-use abbreviation definition in the abstract, main text, or figure title/legend scope.
- Excessive Chinese characters remaining before the reference list.

### Review-Level Checks (non-blocking, require manual attention)

The following checks produce review-level issues that should be addressed before final submission:

- **Italic formatting**: Gene/protein symbols and statistical symbols (P, t, F, n, r) that are not italicized in the rebuilt DOCX. Fix by wrapping them with `<<I>>...<</I>>` markers in `translated_text` and rebuilding.
- **Figure subfigure references**: Figure legends that define subfigures (A, B, etc.) but whose body text only references the figure as a whole without citing individual subfigures. Each subfigure should be referenced in the Results section.
- **Format details**: Temperature without space (`37℃` should be `37 °C`), centrifugal force without space (`12000 ×g` should be `12000 × g`), number ranges using hyphen instead of en-dash (`15-17` should be `15–17`), and missing space between values and units (`0.2T` should be `0.2 T`).
- **Template pattern detection**: AI-style repetitive phrasing flagged by the QA checker, including: (a) the same template phrase ("showed that", "were significantly", "the results showed", etc.) appearing 3+ times in a single paragraph; (b) anthropomorphic "group" used as an active subject ("the CuB group showed…", "the treatment group had…"); (c) overstated causal language ("directly determines", "completely proves", "conclusively demonstrates"); (d) "Figure X showed that…" used as a sentence opener 2+ times in one paragraph; (e) Chinese-English (Chinglish) expression patterns ("plays an important role in", "provides new ideas for", "As shown in Figure X, it can be seen that…", "more and more research shows"); (f) filler/padding phrases ("It is worth noting that", "As is well known", "It is widely acknowledged that"). Fix by applying the sentence diversity rules, anti-AI-style rewriting strategies, and Chinese-English expression elimination guidelines described below.

### Abbreviation Definition Format Tolerance

The abbreviation checker accepts both canonical and figure-legend definition formats:

- Canonical: `ovarian cancer (OC)` — full term followed by abbreviation in parentheses.
- Figure-legend: `OC: ovarian cancer` or `OC, ovarian cancer` — abbreviation followed by full term with a colon or comma.

Both formats satisfy the first-use definition requirement. A review-level notice is only raised when no definition of either form is found in the scope.

### fldChar / instrText Counting

`source_stats` reports both total `fldChar`/`instrText` counts and EndNote-specific `endnote_addin_cite` counts. Documents with embedded images may contain `fldChar`/`instrText` elements from image objects (e.g. SEQ fields, image references) that are unrelated to EndNote citations. The QA check only flags a blocking issue when EndNote citation fields (`ADDIN EN.CITE`) decrease; a decrease in total `fldChar` alone is not blocking unless EndNote citations also decreased.

## Academic English Native Review Layer

After completing the initial translation, perform a paragraph-by-paragraph academic English native review pass. This is not optional — it is a mandatory second pass that transforms a literal translation into a publication-ready SCI manuscript. The review covers 10 quality checks:

1. **Avoid literal Chinese-to-English translation**: Convert Chinese research expressions into natural medical research English. Do not translate sentence-by-sentence; restructure as needed for English flow. Common patterns: replace "研究发现" with "We found that" or "The results showed"; replace "综上所述" with "In summary" or "Taken together".

2. **Academic logic and sentence structure**: Check title, abstract, introduction, methods, results, and discussion sections. Avoid noun stacking (e.g. "tumor cell proliferation inhibition effect" → "the inhibitory effect on tumor cell proliferation"), overly long sentences (>30 words should be split), repetitive sentence patterns, and mechanical phrasing.

3. **Subject logic (anti-anthropomorphism)**: Avoid attributing actions to experimental groups, metrics, or results. Incorrect: "groups formed anastomoses", "groups improved properties", "the data demonstrated improvement". Correct: "animals in the experimental group showed anastomoses", "tissues exhibited improved properties", "the results indicate improvement". The subject should be the actual biological entity performing the action.

4. **Causal claim strength**: Calibrate causal language to the experimental design. Correlation studies: use "is associated with", "correlates with", "may affect". Intervention studies with controls: use "influences", "modulates", "regulates". Avoid definitive causal claims like "directly determines", "completely proves", or "irrefutably demonstrates" unless supported by mechanistic evidence.

5. **Terminology consistency**: Verify uniform usage throughout: control group definitions, experimental group naming, core techniques (e.g. "magnetic compression anastomosis" vs abbreviated forms), protein nomenclature (e.g. "Collagen I" vs "type I collagen" — pick one and use consistently), pathway names (e.g. "TGF-β/Smad signaling" should be consistent).

6. **Methods description conventions**: Check for dangling modifiers, inappropriate passive voice, and incorrect action subjects. "Reagent was incubated" → "cells/samples were incubated with reagent". "After treating, cells were washed" → "After treatment, cells were washed". Ensure the grammatical subject matches the biological subject performing the action.

7. **Statistical description consistency**: Ensure statistical claims match the actual analysis performed. If only Dunnett's test vs control was done, do not write "group A significantly differed from group B" (that comparison was not tested). If only a t-test was used, do not claim ANOVA-level comparisons. Match P value reporting to the tests actually performed.

8. **Reduce repetitive template sentences**: In figure legends and results sections, merge and optimize consecutive repeated patterns. Instead of "Figure 1A showed that all groups were significantly different. Figure 1B showed that all groups were significantly different." → "Figures 1A and 1B show significant differences among all groups." Aim for Nature/Cell/medical journal style: concise, varied, information-dense.

9. **Format details**: Verify unit spacing (0.2 T, 37 °C, 12000 × g), number formats (en-dash for ranges: 15–17), italic gene/statistical symbols, Figure references (each subfigure cited), reference formatting, and capitalization consistency (section headers, gene names, proper nouns).

10. **Final readability pass**: After completing all edits above, read the entire manuscript from title to discussion end-to-end. Check overall flow, paragraph transitions, and whether the text reads as if written by a native English-speaking SCI author. Fix any remaining awkward phrasing, abrupt transitions, or sections that still sound translated. This is the last quality gate before delivery.

### Language Risk Scan Report

After the QA check, a structured language risk scan report is generated as an independent DOCX file (`语言风险扫描报告.docx`), separate from the issues DOCX. The report:

- Categorizes identified problem types (italic formatting, Figure references, format details, terminology, untranslated content, AI-style patterns, Chinese-English expressions)
- Lists correction principles for each category
- Includes the full 10-point academic English review checklist as a standing reminder

The report is not a substitute for manual review — it flags automatically detectable issues. The 10-point review (items 1–10 above) requires human judgment and cannot be fully automated.

Read `references/academic_english_review_guide.md` for detailed examples, common error patterns, and correction guidelines for each of the 10 checks.

## Reference

Read `references/medical_term_glossary.json` for the built-in terminology memory when the manuscript contains new modifications, cell-death mechanisms, tumor microenvironment terms, metabolic cross-talk, or high-risk abbreviations.

Read `references/medical_sci_translation_style.md` when the manuscript contains dense biomedical terminology, abbreviations, endpoints, statistics, or mechanistic pathway claims. This file also includes italic formatting rules and SCI format detail conventions.

Read `references/academic_english_review_guide.md` for the detailed 10-point academic English native review checklist, including common Chinese-to-English translation pitfalls, subject logic error examples, causal claim calibration guidelines, methods description conventions, AI-style pattern identification and elimination strategies, section-specific writing style guides, and a sentence-variation reference table.
