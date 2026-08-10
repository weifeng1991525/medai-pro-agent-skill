# Academic English Native Review Guide

This guide provides detailed examples and correction principles for the 10-point academic English native review pass. Use this as a reference when performing the post-translation review layer.

## 1. Avoid Literal Chinese-to-English Translation

Convert Chinese research expressions into natural medical research English. Do not translate sentence-by-sentence; restructure as needed for English flow.

| Chinese expression | Literal translation (avoid) | Natural English (use) |
|---|---|---|
| 研究发现 | Research found | We found that / The results showed |
| 综上所述 | To summarize the above | In summary / Taken together |
| 结果表明 | Results indicate that | Our findings demonstrate / These results show |
| 越来越多的研究表明 | More and more research shows | Accumulating evidence suggests |
| 在...中起着重要作用 | plays an important role in | is critical for / is essential in / contributes significantly to |
| 为...提供了新的思路 | provides new ideas for | offers new insights into / opens new avenues for |
| 有望成为 | is expected to become | holds promise as / may serve as |
| 值得进一步研究 | is worth further study | warrants further investigation |

**Principle**: Read each paragraph after translation and ask: "Would a native English-speaking researcher write it this way?" If not, restructure.

## 2. Academic Logic and Sentence Structure

Check each section for noun stacking, overly long sentences, repetitive patterns, and mechanical phrasing.

**Noun stacking** (avoid):
- Bad: "tumor cell proliferation inhibition effect"
- Good: "the inhibitory effect on tumor cell proliferation"

- Bad: "copper metabolism disorder related protein"
- Good: "protein related to copper metabolism disorder"

**Overly long sentences** (>30 words should be split):
- Bad: "The results showed that CuB treatment significantly reduced the viability of HCT-116 cells in a dose-dependent manner and that this effect was partially reversed by DTT co-treatment which suggests that disulfide stress plays a role in the observed cell death."
- Good: "CuB treatment significantly reduced HCT-116 cell viability in a dose-dependent manner. DTT co-treatment partially reversed this effect, suggesting that disulfide stress contributes to the observed cell death."

**Repetitive sentence patterns** (vary structure):
- Bad: "Figure 1A shows that CuB reduced viability. Figure 1B shows that CuB increased cell death. Figure 1C shows that DTT reversed the effect."
- Good: "CuB reduced cell viability (Figure 1A) and increased cell death (Figure 1B), effects that were reversed by DTT co-treatment (Figure 1C)."

## 3. Subject Logic (Anti-Anthropomorphism)

Avoid attributing actions to experimental groups, metrics, or results. The grammatical subject should be the actual biological entity performing the action.

| Incorrect (anthropomorphized) | Correct (biological subject) |
|---|---|
| Groups formed anastomoses | Animals in the experimental group developed anastomoses |
| Groups improved properties | Tissues showed improved properties |
| The data demonstrated improvement | The results indicate improvement |
| The experiment proved that | Our findings suggest that / This study provides evidence that |
| Treatment showed efficacy | Treated animals showed improved outcomes |
| Groups exhibited significant differences | Significant differences were observed between groups |
| The cell line displayed resistance | Cells displayed resistance / The cell line was resistant |

**Principle**: Ask "Who or what actually performed this action?" — the subject should be the biological entity (animals, cells, tissues, patients), not the experimental abstraction (groups, data, treatment, experiment).

## 4. Causal Claim Strength

Calibrate causal language to the experimental design and evidence level.

| Evidence type | Appropriate language | Inappropriate language |
|---|---|---|
| Correlation only | is associated with, correlates with, may affect, is related to | directly determines, completely proves, irrefutably demonstrates |
| Intervention with controls | influences, modulates, regulates, alters | proves, establishes, definitively shows |
| Mechanistic evidence | drives, mediates, underlies, contributes to | is the sole cause of, exclusively determines |
| Hypothesis / speculation | may, might, could, is proposed to, is thought to | confirms, validates, establishes (without qualification) |

**Common overclaim patterns to fix**:
- "directly determines" → "influences" or "is associated with"
- "completely proves" → "provides evidence for" or "supports the hypothesis that"
- "irrefutably demonstrates" → "suggests" or "indicates"
- "is the key factor" → "is an important factor" or "contributes significantly"

## 5. Terminology Consistency

Verify uniform usage throughout the manuscript:

- **Control group**: Use one term consistently (e.g. "vehicle control" or "control group" — do not alternate).
- **Experimental group naming**: If groups are named "SMF group" or "CuB group", use the same naming throughout.
- **Protein nomenclature**: Choose one form and use it consistently:
  - "Collagen I" vs "type I collagen" — pick one
  - "TGF-β" vs "TGF-beta" vs "transforming growth factor-beta" — pick one for repeated use
  - "Smad" vs "SMAD" — follow journal convention (usually "Smad" for proteins, "SMAD" for genes)
- **Technique names**: "western blotting" vs "Western blot" — be consistent
- **Statistical terms**: "significant" vs "significantly" — use consistently; define significance threshold once

## 6. Methods Description Conventions

Check for dangling modifiers, inappropriate passive voice, and incorrect action subjects.

**Dangling modifiers**:
- Bad: "After treating with CuB, cells were washed with PBS." (Implies cells were treated, but "treating" has no clear subject)
- Good: "After treatment with CuB, cells were washed with PBS."

- Bad: "Using a microplate reader, absorbance was measured." (Implies the reader was used, but the agent is unclear)
- Good: "Absorbance was measured using a microplate reader."

**Action subject errors**:
- Bad: "Reagent was incubated at 37 °C for 30 min." (The reagent was not incubated; the cells/samples were)
- Good: "Cells were incubated with the reagent at 37 °C for 30 min."

- Bad: "Antibody was washed three times." (The antibody was not washed; the membrane/cells were)
- Good: "The membrane was washed three times with TBST."

**Passive voice**: Passive voice is standard in Methods sections, but ensure the grammatical subject is the thing being acted upon, not the reagent or instrument.

## 7. Statistical Description Consistency

Ensure statistical claims match the actual analysis performed.

**Key rules**:
- If only Dunnett's test vs control was performed, do NOT write "group A significantly differed from group B" — that pairwise comparison was not tested.
- If only a t-test was used, do not claim ANOVA-level multiple comparisons.
- Match P value reporting to the tests actually performed.
- Do not add significance asterisks or P values for comparisons not in the statistical plan.

**Example**:
- Bad (only Dunnett vs control done): "CuB group significantly differed from both vehicle and DTT groups (P < 0.05)."
- Good: "CuB group significantly differed from the vehicle control group (P < 0.05, Dunnett's test). Differences between CuB and DTT groups were not statistically evaluated."

## 8. Reduce Repetitive Template Sentences

Merge and optimize consecutive repeated patterns in figure legends and results.

**Before** (repetitive):
"Figure 2A showed that SLC7A11 protein levels were higher in HCT-116 cells than in HT-29 cells. Figure 2B showed that CuB treatment reduced cell viability in both cell lines. Figure 2C showed that the reduction was more pronounced in HCT-116 cells. Figure 2D showed that NADPH levels decreased after CuB treatment. Figure 2E showed that ACTB disulfide bonding increased."

**After** (concise, varied):
"SLC7A11 protein levels were higher in HCT-116 than in HT-29 cells (Figure 2A). CuB treatment reduced viability in both lines, with a more pronounced effect in HCT-116 cells (Figures 2B, 2C), accompanied by decreased NADPH levels (Figure 2D) and increased ACTB disulfide bonding (Figure 2E)."

**Principle**: Use varied sentence structures, combine related findings, and place Figure references parenthetically when the finding is the main point.

## 9. Format Details

- **Unit spacing**: `0.2 T`, `37 °C`, `10 mg`, `5 mL`, `50 mM`, `12000 × g`
- **Number ranges**: en-dash `15–17`, `6–8` (not hyphen `15-17`)
- **Italic formatting**: Gene symbols (`<<I>>SLC7A11<</I>>`), statistical symbols (`<<I>>P<</I>> < 0.05`)
- **Figure references**: Each subfigure cited individually in body text
- **Reference formatting**: Consistent style throughout (handled by EndNote)
- **Capitalization**: Section headers (Introduction, Methods, Results, Discussion), gene names (all caps for human genes), proper nouns consistent

## 10. Final Readability Pass

After completing all edits in checks 1–9, read the entire manuscript from title to discussion end-to-end in one sitting. This is the last quality gate before delivery.

**What to check in the final pass:**
- **Overall flow**: Do paragraphs transition smoothly? Is there a logical progression from background → methods → results → interpretation?
- **Paragraph-level coherence**: Does each paragraph have a clear topic sentence? Do subsequent sentences build on it?
- **Residual translation artefacts**: Are there any sentences that still "sound translated" — overly formal, mechanically structured, or following Chinese rhetorical patterns?
- **Consistency across sections**: Are terms, abbreviations, and naming conventions uniform from abstract through figure legends?
- **Reading rhythm**: Does the text have natural variation in sentence length and structure? A mix of short punchy sentences and longer compound ones is ideal. If every sentence is the same length and structure, the text will sound mechanical.
- **Title and abstract**: Re-read these last — they are the first thing reviewers see. Ensure the title is concise and informative, and the abstract flows naturally without "This study aimed to…" openers.

**Principle**: If you read a paragraph and it "sounds like AI", it probably does. Trust that instinct and rewrite. The goal is text that a native English-speaking SCI author would claim as their own writing.

---

## AI-Style Pattern Identification and Elimination

AI-assisted translations share recognisable patterns that distinguish them from native-author writing. This section catalogues the most common AI-style artefacts and provides concrete rewriting strategies.

### Pattern 1: Repetitive Template Sentences

**Symptom**: The same sentence structure is repeated across consecutive sentences, especially in Results.

| AI pattern (avoid) | Natural rewrite (use) |
|---|---|
| The results showed that CuB treatment significantly reduced cell viability. | CuB treatment reduced HCT-116 cell viability in a dose-dependent manner. |
| Western blot analysis showed that SLC7A11 was significantly decreased. | SLC7A11 protein levels decreased markedly after CuB treatment. |
| The data demonstrated that the CuB group had lower tumor volume. | Tumor volume was lower in CuB-treated mice than in vehicle controls. |
| It was found that there was a significant difference between the two groups. | The difference between the two groups was significant (P < 0.01). |
| RT-PCR analysis revealed that mRNA expression was significantly upregulated. | mRNA expression was upregulated, as confirmed by RT-PCR. |

**Strategy**: Replace generic reporting verbs ("showed", "demonstrated", "revealed") with specific action verbs that directly describe the biological finding.

### Pattern 2: Anthropomorphic "Group" as Subject

**Symptom**: Experimental groups are treated as active agents performing biological actions.

| AI pattern (avoid) | Natural rewrite (use) |
|---|---|
| The CuB group showed decreased tumor volume. | Tumor volume was reduced in CuB-treated mice. |
| The treatment group exhibited improved survival. | Survival improved in treated animals. |
| The model group displayed elevated liver enzymes. | Liver enzymes were elevated in the disease model. |
| The high-dose group formed more anastomoses. | More anastomoses formed in the high-dose cohort. |
| The experimental group demonstrated better outcomes. | Outcomes were better in the experimental cohort. |

**Strategy**: Use the biological entity (cells, tissues, mice, patients, samples) as the subject. "Group" is a classification, not an actor.

### Pattern 3: Overstated Causal Language

**Symptom**: Correlation or association is expressed as definitive causation.

| AI pattern (avoid) | Natural rewrite (use) |
|---|---|
| CuB directly determines disulfidptosis. | CuB induces disulfidptosis through NADPH depletion. |
| These results completely prove that… | These results provide evidence that… |
| This irrefutably demonstrates the mechanism. | This supports the proposed mechanism. |
| X is the sole cause of Y. | X is a major contributor to Y. |
| Our findings definitively show… | Our findings indicate… |

**Strategy**: Match causal language to evidence strength. Use "induces/promotes/drives" for mechanistic evidence, "is associated with/correlates with" for correlation, "suggests/indicates" for indirect evidence.

### Pattern 4: Figure-as-Sentence-Subject

**Symptom**: Figures are used as the grammatical subject of sentences, especially "Figure X showed that…".

| AI pattern (avoid) | Natural rewrite (use) |
|---|---|
| Figure 1A showed that CuB reduced viability. | CuB reduced viability (Figure 1A). |
| Figure 2B demonstrated that SLC7A11 was elevated. | SLC7A11 was elevated (Figure 2B). |
| Figure 3 revealed that NADPH levels decreased. | NADPH levels decreased after CuB treatment (Figure 3). |
| As shown in Figure 4, it can be seen that… | CuB depleted NADPH (Figure 4), leading to… |

**Strategy**: Make the biological finding the main clause; place the Figure reference in parentheses. Reserve "Figure X shows…" only for cases where the figure itself is the topic (e.g. "Figure 1 summarizes the experimental design.").

### Pattern 5: Filler and Padding Phrases

**Symptom**: Unnecessary phrases that add words but no information.

| AI pattern (avoid) | Natural rewrite (use) |
|---|---|
| It is worth noting that CuB reduced viability. | Notably, CuB reduced viability. (or simply: CuB reduced viability.) |
| It should be mentioned that NADPH decreased. | NADPH decreased. |
| As is well known, disulfidptosis is a new cell death mode. | Disulfidptosis is a recently identified cell death mode. |
| It is widely acknowledged that SLC7A11 imports cystine. | SLC7A11 imports cystine. |
| In order to investigate the effect of CuB, we… | To assess CuB's effect, we… |

**Strategy**: Delete the filler. If emphasis is needed, use a single word ("Notably,", "Importantly,"). Otherwise, just state the fact directly.

### Pattern 6: Mechanical "Significantly" Overuse

**Symptom**: "Significantly" is attached to every result, making the text monotonous.

| AI pattern (avoid) | Natural rewrite (use) |
|---|---|
| CuB significantly reduced viability (P < 0.01). | CuB reduced viability (P < 0.01). |
| SLC7A11 was significantly higher in HCT-116 cells. | SLC7A11 was markedly higher in HCT-116 cells. |
| The difference was significantly significant. | The difference was significant (P < 0.001). |

**Strategy**: Let the P value convey significance. Use adverbs like "markedly", "substantially", "notably" for emphasis instead of repeating "significantly".

### Pattern 7: Chinese-English (Chinglish) Expression Patterns

**Symptom**: Expressions that are grammatically correct but follow Chinese rhetorical conventions rather than English SCI style. These are the most subtle AI-translation artefacts — they don't trigger grammar checkers but immediately signal "translated from Chinese" to native readers.

| Chinglish pattern (avoid) | Natural SCI English (use) |
|---|---|
| plays an important role in | is critical for / is essential in / contributes significantly to |
| plays a key role in | is central to / is indispensable for |
| provides new ideas for | offers new insights into / opens new avenues for |
| is expected to become | holds promise as / may serve as / represents a potential |
| more and more research shows | accumulating evidence suggests / increasing studies indicate |
| has a certain effect on | affects / modulates / influences |
| is of great significance | is significant / has important implications |
| in order to investigate | to examine / to assess / to determine |
| worth further study | warrants further investigation / merits additional research |
| As shown in Figure X, it can be seen that… | [finding] (Figure X) |
| In recent years, with the development of… | start directly with the scientific context |
| The mechanism of X in Y | How X affects Y / The role of X in Y |
| has a broad application prospect | has broad therapeutic potential / is a promising candidate |
| lays a foundation for | provides a basis for / establishes a framework for |
| according to the results of this study | our results show / these findings indicate |

**Strategy**: When you encounter a phrase that "sounds translated", check whether a native English-speaking author would use it. If not, find the most direct English expression that conveys the same meaning. The goal is not to be fancy — it is to be natural and direct.

---

## Section-Specific Writing Style Guide

### Title

- **Length**: 10–20 words, concise and informative.
- **Avoid**: "Study on…", "Research on…", "Preliminary investigation of…"
- **Prefer**: Declarative titles that state the key finding, or descriptive titles that capture the scope.
  - Bad: "Study on the mechanism of cucurbitacin B in inducing disulfidptosis in colorectal cancer"
  - Good: "Cucurbitacin B induces disulfidptosis in colorectal cancer cells by depleting NADPH"

### Abstract

- **Structure**: Background (1–2 sentences) → Methods (1–2 sentences) → Results (3–4 sentences) → Conclusion (1 sentence).
- **Tense**: Past tense for methods and results; present tense for conclusions.
- **Avoid openers**: "This study aimed to investigate…" → State the finding directly.
  - Bad: "This study aimed to investigate the effect of cucurbitacin B (CuB) on disulfidptosis in colorectal cancer cells."
  - Good: "Cucurbitacin B (CuB) induces disulfidptosis in colorectal cancer cells by depleting NADPH, revealing a potential therapeutic strategy."
- **Do NOT repeat the title** verbatim in the first sentence.
- **Be specific**: Include key quantitative results (IC50 values, fold changes, P values) rather than vague statements.

### Introduction

- **Logic flow**: Known facts → Knowledge gap → How this study addresses the gap → Hypothesis/purpose.
- **Avoid**: Listing "First,… Second,… Third,…" — use flowing transitions.
- **Avoid Chinese-style openers**: "In recent years, with the development of…" → start directly with the specific scientific context. "More and more research shows…" → "Accumulating evidence suggests…".
- **End with purpose**: The last paragraph should clearly state the study's objective and hypothesis.
  - Bad: "In this study, we studied the effect of CuB on disulfidptosis."
  - Good: "Here, we investigated whether CuB triggers disulfidptosis in colorectal cancer cells and delineated the underlying metabolic mechanism."

### Methods

- **Voice**: Passive voice is standard, but ensure the action subject is always clear.
- **Vary sentence structure**: Do NOT start every sentence with "…was performed" or "…were used".
  - Bad: "Western blot was performed. RT-PCR was performed. Cell viability was assessed by CCK-8 assay."
  - Good: "Protein expression was assessed by Western blotting. mRNA levels were quantified by RT-PCR. Cell viability was measured using the CCK-8 assay."
- **Be specific**: Include concentrations, durations, temperatures, and equipment models.
- **Avoid dangling modifiers** (common in translated Methods):
  - Bad: "After treating with CuB, cells were washed with PBS." (Implies cells were treating)
  - Good: "After treatment with CuB, cells were washed with PBS."
  - Bad: "Using a microplate reader, absorbance was measured." (Implies the reader was used, but agent unclear)
  - Good: "Absorbance was measured using a microplate reader."
  - Bad: "After centrifuging, the supernatant was collected." (Implies the supernatant was centrifuging)
  - Good: "After centrifugation, the supernatant was collected."
- **Action subject errors** (reagent vs biological entity):
  - Bad: "Reagent was incubated at 37 °C for 30 min." (The reagent was not incubated; the cells were)
  - Good: "Cells were incubated with the reagent at 37 °C for 30 min."
  - Bad: "Antibody was washed three times." (The antibody was not washed; the membrane was)
  - Good: "The membrane was washed three times with TBST."

### Results (Most Critical Section)

- **Sentence diversity**: Never use the same verb pattern in 3+ consecutive sentences.
- **Figure references in parentheses**: "CuB reduced viability (Figure 1A)" not "Figure 1A showed that CuB reduced viability".
- **Merge related findings**: Combine related results into compound sentences with parenthetical Figure references.
- **Use specific verbs**: reduced, elevated, decreased, increased, diminished, suppressed, enhanced, promoted, inhibited, abolished, attenuated, potentiated.
- **Embed significance**: "CuB markedly reduced viability (P < 0.01, Figure 1A)" rather than "CuB significantly reduced viability (P < 0.01)".
- **No "group" as subject**: Use biological entities (cells, tissues, mice) as subjects.
- **Example paragraph (natural style)**:
  "SLC7A11 was highly expressed in HCT-116 cells (Figure 2A), making them more susceptible to disulfidptosis than HT-29 cells. CuB treatment reduced viability in both lines, with a more pronounced effect in HCT-116 cells (Figures 2B, 2C), accompanied by decreased NADPH levels (Figure 2D) and increased actin disulfide bonding (Figure 2E). These effects were partially reversed by the reducing agent DTT, confirming the role of disulfide stress in CuB-induced cell death."

### Discussion

- **Build an argument**: Key finding → Interpretation → Comparison with literature → Mechanism → Limitations → Conclusion.
- **Avoid re-listing results**: The Discussion interprets, it does not repeat the Results section.
- **Avoid template transitions**: "Consistently with the results…" → "In line with our findings," or "These results are consistent with…"
- **Acknowledge limitations**: Be honest about study limitations — this strengthens credibility.
- **End with significance**: Conclude with the broader implication, not just a summary.

### Figure Legends

- **Self-contained**: Each legend should be understandable without reading the main text.
- **Structure**: Brief title sentence → experimental details → symbol/abbreviation definitions.
- **Describe each subpanel**: (A) …, (B) …, (C) …
- **Statistical notation**: Consistent with main text (e.g. same P value format, same significance indicators).

---

## Sentence-Variation Reference Table

Use this table when rewriting repetitive Results paragraphs. For each common AI pattern, multiple natural alternatives are provided.

| AI template pattern | Natural alternative 1 | Natural alternative 2 | Natural alternative 3 |
|---|---|---|---|
| X showed that Y was significantly reduced | Y was reduced by X (P < 0.01) | X treatment diminished Y | Y decreased markedly after X treatment |
| X demonstrated that Y increased | Y was elevated by X | X treatment enhanced Y | Y levels rose in response to X |
| The results revealed that Z inhibited W | Z suppressed W | W was inhibited by Z | Z treatment attenuated W |
| It was found that A correlated with B | A correlated with B | A and B were correlated (r = 0.8) | A showed a positive correlation with B |
| Figure X showed that… | …(Figure X) | As shown in Figure X, … | [finding] (Figure X) |
| The A group showed decreased B | B was reduced in A-treated [cells/mice] | A treatment lowered B | B decreased in the A cohort |
| Western blot analysis showed that… | Western blotting confirmed… | Protein levels of… (Western blot) | …as assessed by Western blot |
| RT-PCR revealed that mRNA was upregulated | mRNA was upregulated, as confirmed by RT-PCR | RT-PCR confirmed the upregulation of… | mRNA levels increased (RT-PCR) |
| Significantly different (P < 0.05) | Different (P < 0.05) | Markedly different (P < 0.05) | Significantly altered (P < 0.05) |
| These findings suggest that… | These results indicate… | Our data support the notion that… | This evidence points to… |
| In order to investigate… | To examine… | To assess… | To determine… |
| It is worth noting that… | Notably, … | Importantly, … | [delete — just state the fact] |
| As is well known, … | [delete — state the fact directly] | [delete — cite a reference instead] | Established studies show that… |
| Taken together, these results showed that… | Together, these findings indicate… | Collectively, our data suggest… | In summary, … |
| plays an important role in | is critical for | is essential in | contributes significantly to |
| provides new ideas for | offers new insights into | opens new avenues for | reveals potential strategies for |
| is expected to become | holds promise as | may serve as | represents a potential |
| worth further study | warrants further investigation | merits additional research | requires further validation |
| more and more research shows | accumulating evidence suggests | increasing studies indicate | growing evidence supports |
| has a certain effect on | affects | modulates | influences |
| is of great significance | is significant | has important implications | carries substantial weight |
| has a broad application prospect | has broad therapeutic potential | is a promising candidate | shows translational potential |
| lays a foundation for | provides a basis for | establishes a framework for | sets the stage for |
| according to the results of this study | our results show | these findings indicate | the data demonstrate |
| As shown in Figure X, it can be seen that… | [finding] (Figure X) | Figure X shows that… | [delete — embed reference parenthetically] |
| In recent years, with the development of… | [start directly with the scientific context] | Recent studies have established that… | The field of X has advanced to… |
| The mechanism of X in Y | How X affects Y | The role of X in Y | X-mediated regulation of Y |
