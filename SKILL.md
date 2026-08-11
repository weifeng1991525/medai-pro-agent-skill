---
name: med-science-skill
description: Umbrella biomedical research skill that combines MedAI Pro website API tools with bundled research workflows. Use when Codex needs MedAI Pro knowledge-base search, NSFC budget generation, charged drawing through website credits, gene/protein database querying, PubMed and full-text literature retrieval, medical paper drafting, scientific plotting, pathology image analysis, grant writing, manuscript or grant revision, medical manuscript translation, or title/abstract/keyword generation for biomedical projects.
---

# Med Science Skill

Use this skill as the top-level router for MedAI Pro API calls and the bundled biomedical research modules. Load only the relevant reference module for the user's task.

## Core Rules

- Before any website API call, the user must configure their own MedAI Pro API ID and API Key from the member center so the website can identify the account and deduct the correct drawing quota.
- Use `scripts/medai_client.py` for MedAI Pro website API calls. Read `references/api.md` when exact request or response fields are needed.
- For MCP-capable clients such as Trae, use `scripts/medai_mcp_server.py` and the template in `references/trae-mcp-config-template.json`.
- For clients that cannot run local skills or MCP, use the HTTP/OpenAPI fallback in `references/openapi-schema.json`.
- For MedAI text-writing features, call `agent_prompt` only to retrieve the website prompt template, then generate the final text with the current agent model.
- For drawing features, always use `drawing_quota`, then `image_generate` or `image_edit` through the website API so the API Key owner's free-trial and paid draw-credit rules are enforced.
- For bundled modules, read the module's own `SKILL.md` or `skill.md` before running its scripts. Preserve each module's original workflow unless the user asks for a change.

## MedAI Pro API Tools

Use the API client for these website-backed functions:

- Knowledge bases: `pathway_hotspots`, `flow_cytometry`, `paper_methods`
- Research utilities: `nsfc_budget`, `sequence_convert`, `reagent_calc`
- Agent-side prompt templates: `agent_prompt`
- Metered drawing: `drawing_quota`, `image_generate`, `image_edit`

## Module Routing

- Gene/protein, pathway, interaction, drug target, or resistance database query: `references/modules/bio-db-query/SKILL.md`
- NSFC budget DOCX/XLSX generation and consistency checking: `references/modules/nsfc-budget-generator/SKILL.md`
- Project title, abstract, and keyword generation from proposal text: `references/modules/project-title-abstract-keywords/skill.md`
- Medical paper drafting from numbered result figures: `references/modules/medical-paper-writer/SKILL.md`
- Scientific data analysis, plotting, and figure organization: `references/modules/sci-plot-organize/SKILL.md`
- Pathology or TEM image analysis and reporting: `references/modules/medical-pathology-analysis/SKILL.md`
- Grant or keti template-aware writing and document assembly: `references/modules/keti-grant-writer/SKILL.md`
- PubMed search, screening, Excel export, and nbib export: `references/modules/pubmed-literature-search/SKILL.md`
- Open-access full-text PDF retrieval by topic, DOI, or PMID: `references/modules/literature-fulltext-finder/SKILL.md`
- Manuscript or keti revision, reviewer-response drafting, and DOCX tracked-change workflows: `references/modules/manuscript-and-keti-revision/SKILL.md`
- Chinese-to-English medical manuscript translation with citation and formatting preservation: `references/modules/translate-medical-manuscript/SKILL.md`

Read `references/modules/module_index.md` for the complete module inventory and extension pattern.

## Extension Pattern

When adding a new bundled capability later:

1. Add a self-contained folder under `references/modules/<module-slug>/`.
2. Keep the module's original entry instructions and scripts inside that folder.
3. Update `references/modules/module_index.md`.
4. Add one routing bullet to this `SKILL.md`.
