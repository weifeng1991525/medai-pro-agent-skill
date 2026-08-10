# Medical SCI Translation Style

## Terminology

- Translate disease, intervention, assay, pathway, endpoint, and statistical terms with conventional biomedical usage.
- Prefer "ovarian cancer", "cisplatin resistance", "lipid metabolic reprogramming", "fatty acid oxidation", "overall survival", "progression-free survival", "immunohistochemistry", "western blotting", "quantitative real-time PCR", "flow cytometry", and "half-maximal inhibitory concentration (IC50)" when applicable.
- Keep gene and protein symbols unchanged unless the source clearly uses a Chinese common name.
- Keep Greek letters, units, catalog numbers, concentrations, temperatures, durations, and cell-line names unchanged except for spacing and English grammar.

## Abbreviations

- At first English use, write the full term followed by the abbreviation in parentheses, for example, "ovarian cancer (OC)".
- After first definition, use only the abbreviation when standard and unambiguous.
- Do not redefine an abbreviation in later sections unless it begins a table/figure legend that must stand alone.
- If the Chinese source already contains an English full term and abbreviation, normalize the English wording and keep the abbreviation.

## Tone

- Use restrained claims: "suggests", "indicates", "may", "supports", "is associated with", and "provides evidence for" when causality is not proven.
- Avoid promotional wording such as "breakthrough", "revolutionary", "perfect", or "completely proves".
- In conclusions, distinguish demonstrated findings from hypotheses and clinical implications.

## Common Section Names

- 摘要: Abstract
- 目的: Objective
- 方法: Methods
- 结果: Results
- 结论: Conclusion
- 关键词: Keywords
- 引言: Introduction
- 研究方法: Materials and Methods
- 结果: Results
- 讨论: Discussion
- 参考文献: References

## Final Language Pass

Check the final English for:

- subject-verb agreement and article use;
- consistent tense within Methods and Results;
- consistent terminology for the same molecule, pathway, group, and endpoint;
- citation placement after the supported claim;
- no untranslated Chinese outside the reference list except proper names that intentionally remain Chinese.

## Italic Formatting

Apply italic formatting (using `<<I>>...<</I>>` markup tokens in translated_text) for:

- **Gene/protein symbols**: SLC7A11, STAT3, ACTB, GLUT1, GPX4, G6PD, TIGAR, etc. Gene symbols (genomic DNA/mRNA) are italicized; protein names are typically roman (non-italic) in most journals. When the source does not distinguish gene vs protein, default to italic for all-caps symbols.
- **Statistical symbols**: P, t, F, n, r, R², χ², Z. Only the symbol is italic, not the following value (e.g. `<<I>>P<</I>> < 0.05`, `<<I>>n<</I>> = 3`).
- **Latin species names**: Genus species (e.g. `<<I>>Homo sapiens<</I>>`, `<<I>>Mus musculus<</I>>`, `<<I>>Rattus norvegicus<</I>>`). Both genus and species are italic; higher taxa (Family, Order) are not.
- **Latin phrases**: in vitro, in vivo, in situ, in silico, a priori, a posteriori, de novo, et al. (et al. may be roman per journal style).
- **Microbial genus names**: When referring to a genus alone (e.g. `<<I>>Lactobacillus<</I>>`, `<<I>>Bifidobacterium<</I>>`), italicize. Species names follow the Genus species rule above.

Do NOT italicize: buffer names (PBS, HEPES, Tris), assay abbreviations (PCR, ELISA, FACS), unit abbreviations (mg, mL, mM), software names (GraphPad, SPSS), or cell line names (HCT-116, HEK293).

## Format Details

SCI formatting conventions for medical manuscripts:

- **Temperature**: Use degree Celsius with a space: `37 °C`, `4 °C`, `-80 °C`. Do not use `℃` (single character); use `°C` (degree sign + C) with a space before the degree sign.
- **Centrifugal force**: `12000 × g` (space between × and g). Do not write `12000 ×g` or `12000xg`.
- **Number ranges**: Use en-dash (–), not hyphen (-): `15–17`, `6–8`, `20–25`. Exception: hyphen is acceptable in construct IDs like `si-STAT3-1` or `shRNA-3-2`.
- **Unit spacing**: Space between number and unit: `0.2 T`, `10 mg`, `5 mL`, `100 μL`, `50 mM`. Do not write `0.2T` or `10mg`.
- **P values**: Italic P, space around comparison operator: `<<I>>P<</I>> < 0.05`, `<<I>>P<</I>> = 0.031`. Do not write `p<0.05` or `P<0.05`.
- **Figure references**: Each subfigure should be individually cited in the body text (e.g. "Figure 1A", "Figure 1B"), not just the whole figure (e.g. "see Figure 1"). If a figure legend defines subfigures (A), (B), etc., the Results section should reference each one.

## Consistency Watchlist

- If `GW6471` appears, verify whether the manuscript should specify a PPAR subtype, usually PPARalpha.
- If `DFS` and `PFS` both appear, verify whether the study used one endpoint or two distinct endpoints.
- If a figure legend and main text use different survival endpoints, align them before final delivery.

## Anti-AI-Style Writing Guidelines

The most common feedback on AI-assisted translations is that the output "sounds like AI" — repetitive template sentences, mechanical phrasing, and unnatural subject-verb constructions. The following guidelines are mandatory for producing text that reads as if written by a native English-speaking SCI author.

### Sentence Diversity Principles

1. **Never repeat the same verb pattern in 3+ consecutive sentences.** Vary structure: "X reduced Y" / "Y decreased in Z-treated cells" / "Consistent with this, Z elevated W".
2. **Limit template phrases**: Do not use "showed that" / "demonstrated that" / "revealed that" more than twice in any single paragraph.
3. **Limit "significantly"**: Do not use "were significantly" / "was significantly" more than twice in any single paragraph. Let P values convey significance; use "markedly", "substantially", "notably" for emphasis instead.
4. **Vary sentence length**: Mix short punchy sentences with longer compound ones. Uniform sentence length signals mechanical writing.

### Template Sentence Replacement List

| AI template (avoid) | Natural alternative (use) |
|---|---|
| The results showed that X reduced Y | X reduced Y / Y was reduced by X |
| Western blot analysis showed that… | Western blotting confirmed… / …as assessed by Western blot |
| It was found that there was a significant difference | The difference was significant (P < 0.01) |
| Figure X showed that… | [finding] (Figure X) |
| The X group showed decreased Y | Y was reduced in X-treated [cells/mice] |
| X significantly reduced Y (P < 0.01) | X markedly reduced Y (P < 0.01) |
| It is worth noting that… | Notably, … / [delete — just state the fact] |
| In order to investigate… | To examine… / To assess… |

### Results Section Writing Points

- **Figure references in parentheses**: "CuB reduced viability (Figure 1A)" not "Figure 1A showed that CuB reduced viability".
- **Merge related findings**: "CuB reduced viability (Figure 1A) and increased cell death (Figure 1B), effects reversed by DTT (Figure 1C)."
- **Use specific verbs**: reduced, elevated, decreased, increased, diminished, suppressed, enhanced, promoted, inhibited, abolished, attenuated, potentiated.
- **No "group" as subject**: Use biological entities (cells, tissues, mice, samples) as subjects. "Tumor volume was reduced in CuB-treated mice" not "The CuB group showed reduced tumor volume".
- **Embed significance**: "CuB markedly reduced viability (P < 0.01, Figure 1A)" rather than separate "significantly" + P value.

### Causal Language Calibration

- **Correlation only**: "is associated with", "correlates with", "may affect"
- **Intervention with controls**: "influences", "modulates", "regulates", "alters"
- **Mechanistic evidence**: "drives", "mediates", "underlies", "contributes to"
- **Avoid**: "directly determines", "completely proves", "irrefutably demonstrates", "is the sole cause of"

### Filler Phrases to Eliminate

Remove these phrases — they add words but no information:
- "It is worth noting that" → "Notably," or delete
- "It should be mentioned that" → delete
- "As is well known" → delete or cite a reference
- "It is widely acknowledged that" → delete
- "As shown in Figure X, it can be seen that" → "[finding] (Figure X)"

### Chinese-English (Chinglish) Expression Elimination

These expressions are grammatically correct but follow Chinese rhetorical conventions rather than English SCI style. They immediately signal "translated from Chinese" to native readers:

| Chinglish (avoid) | Natural SCI English (use) |
|---|---|
| plays an important role in | is critical for / is essential in / contributes significantly to |
| provides new ideas for | offers new insights into / opens new avenues for |
| is expected to become | holds promise as / may serve as |
| more and more research shows | accumulating evidence suggests / increasing studies indicate |
| has a certain effect on | affects / modulates / influences |
| is of great significance | is significant / has important implications |
| in order to investigate | to examine / to assess / to determine |
| worth further study | warrants further investigation / merits additional research |
| has a broad application prospect | has broad therapeutic potential / is a promising candidate |
| lays a foundation for | provides a basis for / establishes a framework for |
| according to the results of this study | our results show / these findings indicate |
| In recent years, with the development of… | start directly with the scientific context |
| The mechanism of X in Y | How X affects Y / The role of X in Y |

**Principle**: When a phrase "sounds translated", find the most direct English expression that conveys the same meaning. The goal is natural and direct, not fancy.
