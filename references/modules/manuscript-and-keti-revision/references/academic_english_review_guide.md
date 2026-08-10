# Academic English Native Review Guide

This guide details the 10 mandatory quality checks performed after manuscript revision is complete. For English manuscripts, this is a mandatory second pass that transforms a literal translation or rough draft into a publication-ready SCI manuscript. For Chinese manuscripts, the corresponding Chinese academic polishing checks are applied.

The review operates on segment objects produced by `format_tokenizer.py`. Each segment has `source_text` (with format/citation tokens) and `translated_text` (the polished version). All format markup tokens (`<<B>>`, `<<I>>`, `<<SUP>>`, `<<SUB>>` and their closing tags) and citation tokens (`[[CITxxx:[N]]]`) must be preserved exactly — never deleted, renamed, or reordered.

---

## Check 1: Avoid Literal Chinese-to-English Translation

**Goal**: Convert Chinese research expressions into natural medical research English.

**Common patterns**:

| Chinese expression | Natural English |
|---|---|
| 研究发现 | We found that / The results showed |
| 综上所述 | In summary / Taken together |
| 本研究旨在 | This study aimed to |
| 结果表明 | The results indicate / Our findings suggest |
| 越来越多的研究表明 | Increasing evidence suggests |
| 在...方面发挥重要作用 | plays an important role in / is critically involved in |
| 为...提供了新思路 | provides new insights into |
| 具有广阔的应用前景 | holds promising potential for |

**Rule**: Do not translate sentence-by-sentence. Restructure as needed for English flow. If a sentence reads as a direct word-for-word translation from Chinese, rewrite it following English academic conventions.

**Example**:
- Literal: "The research results showed that the drug has a significant inhibitory effect on tumor cells."
- Natural: "The drug significantly inhibited tumor cell growth."

---

## Check 2: Academic Logic and Sentence Structure

**Goal**: Ensure title, abstract, introduction, methods, results, and discussion sections follow English academic writing conventions.

**Sub-checks**:

### 2a: Avoid noun stacking
- Bad: "tumor cell proliferation inhibition effect"
- Good: "the inhibitory effect on tumor cell proliferation"

### 2b: Split overly long sentences
- Sentences longer than 30 words should be split into two or more.
- Identify run-on sentences with multiple clauses joined by commas.

### 2c: Avoid repetitive sentence patterns
- If three consecutive sentences start with the same subject or structure, vary the pattern.
- Common repetitive openers: "We found that...", "The results showed...", "It was observed that..."

### 2d: Avoid mechanical phrasing
- Replace formulaic transitions with natural academic connectors.
- Bad: "Firstly, ... Secondly, ... Thirdly, ..."
- Good: Use varied transitions: "Initially, ... Moreover, ... Furthermore, ..."

---

## Check 3: Subject Logic (Anti-Anthropomorphism)

**Goal**: Avoid attributing actions to experimental groups, metrics, or results. The subject should be the actual biological entity performing the action.

**Incorrect patterns**:
- "groups formed anastomoses" → groups do not form anything; animals do
- "groups improved properties" → groups do not improve; tissues exhibit improvement
- "the data demonstrated improvement" → data do not demonstrate; results indicate
- "the CuB group showed significant inhibition" → the CuB group is a label, not an agent

**Correct patterns**:
- "animals in the experimental group showed anastomoses"
- "tissues exhibited improved properties"
- "the results indicate improvement"
- "CuB treatment significantly inhibited..." or "cells treated with CuB showed..."

**Rule**: When the subject is "group", "data", "results", or "findings", check whether a biological entity (cells, tissues, animals, patients, molecules) would be a more accurate subject.

---

## Check 4: Causal Claim Strength

**Goal**: Calibrate causal language to the experimental design and available evidence.

**Calibration table**:

| Study type | Appropriate language | Avoid |
|---|---|---|
| Correlation/observational | "is associated with", "correlates with", "may affect" | "causes", "determines", "leads to" |
| Intervention with controls | "influences", "modulates", "regulates" | "directly determines", "completely proves" |
| Mechanistic (with validation) | "mediates", "drives", "is required for" | Use only with knockdown/rescue/co-IP evidence |
| Reporter/RIP/pharmacological only | "suggests a role in", "is consistent with" | "demonstrates the pathway", "proves the mechanism" |

**Overstatement patterns to flag**:
- "directly determines" → "is associated with" or "may regulate"
- "completely proves" → "strongly suggests" or "provides evidence that"
- "irrefutably demonstrates" → "indicates" or "supports"
- "therapeutic effect" (without clinical data) → "potential therapeutic effect"
- "improves COPD" (without clinical endpoint) → "may improve COPD outcomes"
- "promotes remodeling" (without in vivo validation) → "is associated with remodeling"

**Required validation statements**: When evidence is limited to reporter/RIP and pharmacological modulation, add: "Further validation through knockdown, add-back, mutant rescue, or co-IP is needed to confirm this pathway."

---

## Check 5: Terminology Consistency

**Goal**: Verify uniform usage throughout the manuscript.

**Check items**:
- Control group definitions: use the same term throughout (e.g., "sham group" vs "control group" — pick one)
- Experimental group naming: consistent labels matching figure labels
- Core techniques: "magnetic compression anastomosis" vs abbreviated forms — pick one and use consistently
- Protein nomenclature: "Collagen I" vs "type I collagen" — pick one
- Pathway names: "TGF-β/Smad signaling" should be consistent, not mixed with "TGF-beta/SMAD pathway"
- Gene symbols: italicized consistently (e.g., *TP53* throughout, not mixing TP53 and p53 unless discussing protein vs gene)
- Drug/compound names: full name at first use, abbreviation thereafter, consistent

---

## Check 6: Methods Description Conventions

**Goal**: Check for dangling modifiers, inappropriate passive voice, and incorrect action subjects.

**Common errors**:

### 6a: Dangling modifiers
- Bad: "After treating, cells were washed" (treating what?)
- Good: "After treatment, cells were washed"

### 6b: Reagent as subject
- Bad: "Reagent was incubated" (reagents do not incubate)
- Good: "cells/samples were incubated with reagent"

### 6c: Incorrect passive voice
- Bad: "The solution was poured into the dish" (vague)
- Good: "The culture medium was replaced with fresh DMEM"

### 6d: Subject-action mismatch
- Bad: "The antibody detected the protein" (antibodies do not detect; they bind)
- Good: "The antibody was used to detect the protein" or "The protein was detected using the antibody"

**Rule**: The grammatical subject should match the biological subject performing the action.

---

## Check 7: Statistical Description Consistency

**Goal**: Ensure statistical claims match the actual analysis performed.

**Check items**:

### 7a: Test-specific claims
- If only Dunnett's test vs control was done, do NOT write "group A significantly differed from group B" (that pairwise comparison was not tested)
- If only a t-test was used, do NOT claim ANOVA-level comparisons
- If only one-way ANOVA was done, do NOT claim two-way ANOVA results

### 7b: P value reporting
- Match P value format to the tests actually performed
- If the text says "P < 0.05", the methods must mention this threshold
- If Bonferroni correction was applied, state it; do not claim uncorrected P values

### 7c: Mean ± SD vs SEM
- If the methods state "mean ± SD", the results must use the same
- Do not mix "mean ± SD" and "mean ± SEM" without explanation

### 7d: Sample size consistency
- If n=3 is stated in methods, results should not claim n=5
- Biological replicates vs technical replicates should be distinguished consistently

---

## Check 8: Reduce Repetitive Template Sentences

**Goal**: Merge and optimize consecutive repeated patterns in figure legends and results sections.

**Target style**: Nature/Cell/medical journal style — concise, varied, information-dense.

**Common repetitive patterns**:

### 8a: Same template phrase 3+ times in one paragraph
- Bad: "Figure 1A showed that all groups were significantly different. Figure 1B showed that all groups were significantly different. Figure 1C showed that all groups were significantly different."
- Good: "Figures 1A–C show significant differences among all groups."

### 8b: "Figure X showed that..." as sentence opener 2+ times in one paragraph
- Bad: "Figure 2A showed that protein X was upregulated. Figure 2B showed that protein Y was downregulated."
- Good: "Protein X was upregulated (Figure 2A), while protein Y was downregulated (Figure 2B)."

### 8c: Anthropomorphic "group" as active subject
- Bad: "The CuB group showed significant inhibition of proliferation."
- Good: "CuB treatment significantly inhibited proliferation."

### 8d: Overstated causal language
- Bad: "These results completely prove that..."
- Good: "These results strongly suggest that..."

**Rewriting strategy**:
1. Identify the repeated template phrase
2. Merge sentences that share the same structure
3. Move figure references to parentheses within the sentence
4. Vary sentence openers (use the finding as the subject, not "Figure X")
5. Combine related findings into compound or complex sentences

---

## Check 9: Format Details

**Goal**: Verify unit spacing, number formats, italic symbols, figure references, and capitalization.

### 9a: Unit spacing
- Temperature: `37℃` → `37 °C` (space before °C)
- Centrifugal force: `12000×g` → `12000 × g` (spaces around ×)
- General units: `0.2T` → `0.2 T`, `5mg/mL` → `5 mg/mL`

### 9b: Number ranges
- Use en-dash (–) not hyphen (-): `15-17` → `15–17`
- Page ranges: `pp. 15-17` → `pp. 15–17`
- Age ranges: `aged 25-35` → `aged 25–35`

### 9c: Italic symbols
- Gene symbols: *TP53*, *BRCA1*, *EGFR* (italic)
- Statistical symbols: *P*, *t*, *F*, *n*, *r*, *χ²*, *Z*, *Q* (italic)
- Latin terms: *in vivo*, *in vitro*, *in situ*, *ex vivo*, *de novo*, *a priori* (italic)
- Species names: *Homo sapiens*, *Mus musculus* (italic, genus capitalized)

### 9d: Figure references
- Each subfigure defined in the legend should be referenced in the Results section
- "Figure 1" (whole figure) vs "Figure 1A" (subfigure) — use the correct granularity
- Consistent abbreviation: "Fig." vs "Figure" — pick one and use consistently

### 9e: Capitalization
- Section headers: consistent capitalization style
- Gene names: uppercase for human genes (TP53), lowercase italic for mouse genes (Trp53)
- Proper nouns: consistent throughout

---

## Check 10: Final Readability Pass

**Goal**: After completing all edits above, read the entire manuscript from title to discussion end-to-end.

**What to check**:
1. Overall flow: does the narrative progress logically from introduction to conclusion?
2. Paragraph transitions: are transitions smooth, or do paragraphs jump between topics?
3. Does the text read as if written by a native English-speaking SCI author?
4. Are there any remaining awkward phrasings, abrupt transitions, or sections that still sound translated?
5. Is the abstract self-contained (can a reader understand the key findings without reading the full text)?
6. Does the discussion adequately address limitations without overclaiming?

**This is the last quality gate before delivery.** Any remaining issues found here must be fixed before the manuscript is considered complete.

---

## Chinese Manuscript Polishing (Corresponding Checks)

For Chinese manuscripts/keti, the following checks are applied instead of the English-specific checks above:

1. **去口语化**: Replace colloquial expressions with academic written Chinese
   - "进行了分析" → "分析了"
   - "表现出显著的" → "显著"
   - "具有显著的" → "显著"

2. **学术逻辑与句式**: Avoid overly long sentences; ensure logical flow

3. **主语逻辑**: Same anti-anthropomorphism principle — subjects should be biological entities, not "组" (group) or "数据" (data)

4. **因果强度校准**: Same calibration as English — avoid "完全证明", "直接决定", "必然导致"

5. **术语一致性**: Consistent use of technical terms throughout

6. **方法描述规范**: Clear, unambiguous method descriptions

7. **统计描述一致性**: Statistical claims match actual analysis

8. **模板句去重**: Merge repetitive sentence patterns

9. **格式细节**: Unit spacing, number ranges (中文用～或—), italic gene/statistical symbols, figure references

10. **最终可读性通读**: Full-text readability check

---

## Token Preservation Rules (Apply to All Checks)

When operating on segment objects:

1. **Never delete** format markup tokens: `<<B>>`, `<</B>>`, `<<I>>`, `<</I>>`, `<<SUP>>`, `<</SUP>>`, `<<SUB>>`, `<</SUB>>`
2. **Never delete, rename, or reorder** citation tokens: `[[CIT001:[1]]]`, `[[CIT002:[2,3]]]`, etc.
3. **Never modify** the text inside citation tokens (the `[N]` part)
4. If a segment should remain unchanged, copy `source_text` into `translated_text` and explain why in the issues list
5. When wrapping text with new format tokens (e.g., adding italics to a gene name), insert the tokens around the target text without disturbing existing tokens
6. Format tokens can be nested: `<<B>><<I>>text<</I>><</B>>` is valid
7. Citation tokens are never nested inside format tokens — they are standalone elements
