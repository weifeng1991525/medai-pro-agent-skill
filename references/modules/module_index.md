# Module Index

This folder stores imported biomedical research modules as self-contained units. Use this index to choose the right module, then read that module's own entry file before executing its workflow.

## Modules

| Module | Entry | Use When |
|---|---|---|
| `bio-db-query` | `SKILL.md`, `main.py` | Query genes/proteins across databases; integrate function, pathways, interactions, drug targets, resistance, variants, ncRNA, PTM, and reports. |
| `nsfc-budget-generator` | `SKILL.md`, `generate_budget.py` | Generate NSFC budget explanation DOCX plus XLSX reconciliation table and amount consistency checks. |
| `project-title-abstract-keywords` | `skill.md`, `generate_abstract.py` | Generate Chinese/English project titles, abstract, and keywords from a project-description DOCX. |
| `medical-paper-writer` | `SKILL.md`, `run_paper.py` | Draft Chinese/English medical papers from numbered result figures, with PubMed references and QC outputs. |
| `sci-plot-organize` | `SKILL.md`, `scripts/sci_plot_presets/` | Analyze scientific data, select publication-grade chart presets, create figures, and organize figure/manuscript/report deliverables. |
| `medical-pathology-analysis` | `SKILL.md`, `pathology_analysis.py` | Analyze TEM and common pathology staining images, compare groups, and generate professional reports. |
| `keti-grant-writer` | `SKILL.md`, `code/main.py` | Perform template-aware NSFC/provincial grant writing, prompt generation, and final document assembly. |
| `pubmed-literature-search` | `SKILL.md`, `scripts/pubmed_query.py` | Search PubMed, export JSON/Excel/nbib, and support literature screening workflows. |
| `literature-fulltext-finder` | `SKILL.md`, `scripts/batch_fulltext.py` | Find and download legal open-access full-text PDFs by topic, DOI, PMID, or batch metadata. |
| `manuscript-and-keti-revision` | `SKILL.md`, `run.py` | Revise manuscripts or grants, answer reviewer comments, preserve DOCX formatting, and apply quality gates. |
| `translate-medical-manuscript` | `SKILL.md`, `scripts/manuscript_docx_pipeline.py` | Translate Chinese biomedical manuscripts into English SCI-style DOCX while preserving citations and formatting. |

## Add A Future Module

1. Create `references/modules/<module-slug>/`.
2. Put the module's original `SKILL.md` or `skill.md`, scripts, references, templates, and examples inside that folder.
3. Keep runnable files near their original paths unless there is a concrete reason to refactor.
4. Add one row to this index.
5. Add one routing bullet to the top-level `SKILL.md`.

