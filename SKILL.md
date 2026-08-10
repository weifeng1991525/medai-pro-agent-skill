---
name: medai-pro-agent
description: Call MedAI Pro website research tools from Codex, Trae, Qwen, or other AI agents using a user-provided MedAI API ID/API Key. Use when the user wants to query MedAI Pro knowledge bases, generate NSFC budgets, convert nucleotide sequences, calculate reagent dilutions, or retrieve prompt templates for MedAI text-writing features while using the agent's own AI model for text generation.
---

# MedAI Pro Agent

Use this skill to call MedAI Pro website functions through the user's API ID/API Key. Do not call MedAI Pro's website text-generation endpoint for writing tasks; for text-writing tools, request an `agent_prompt` template and generate the final text with your own model.

## Setup

Require either environment variables or explicit script arguments:

- `MEDAI_API_ID`: API ID from the MedAI Pro member center, starts with `ak_`.
- `MEDAI_API_KEY`: API Key shown once at creation, starts with `mk_`.
- `MEDAI_BASE_URL` optional, default `https://web.anernor.com`.

## Quick Commands

Use `scripts/medai_client.py` for deterministic API calls.

```bash
python scripts/medai_client.py list_tools
python scripts/medai_client.py knowledge_categories --dataset pathway_hotspots
python scripts/medai_client.py knowledge_search --dataset pathway_hotspots --category "程序性细胞死亡通路" --limit 20
python scripts/medai_client.py knowledge_search --dataset flow_cytometry --name "T细胞" --limit 10
python scripts/medai_client.py nsfc_budget --project-type "面上项目" --total-wan 47 --content "小鼠炎症模型、细胞实验、流式细胞术和Western blot"
python scripts/medai_client.py sequence_convert --sequence ATGCCGTTA
python scripts/medai_client.py reagent_calc --stock 100 --final 1 --volume 10
python scripts/medai_client.py agent_prompt --feature project_design --inputs-json '{"field":"肿瘤免疫","keywords":"巨噬细胞极化 炎症通路","count":"3"}'
python scripts/medai_client.py drawing_quota --type hypothesis --count 1
python scripts/medai_client.py image_generate --type hypothesis --prompt "circRNA通过miRNA调控PTEN通路的结直肠癌机制"
```

## Tool Selection

- Use `knowledge_categories` before category-based browsing.
- Use `knowledge_search` when the user asks for items from 通路与热点解析、流式细胞术全面指南、论文常用方法文献. Preserve returned `fields`; they mirror the original spreadsheets.
- Use `nsfc_budget` for 国自然预算生成. It returns structured budget data and does not rely on website AI text generation.
- Use `sequence_convert` for DNA/RNA forward, reverse, and reverse-complement conversion.
- Use `reagent_calc` for C1V1=C2V2 dilution calculations.
- Use `agent_prompt` for website text tools such as 课题设计、课题前期基础、国自然假说、省课题研究内容、摘要、SCI图题、Cover letter、实验方案设计. After retrieving the prompts, generate the answer yourself.
- Use `drawing_quota` before any drawing request if the user asks about cost or remaining credits.
- Use `image_generate` for 假说图生成、技术路线图、自定义出图. These calls are charged by the MedAI website according to the API Key owner's account rules.
- Use `image_edit` for AI图像编辑. The input image must be a `data:image/...;base64,...` URL. This call is charged as `image-edit`.

## Dataset IDs

- `pathway_hotspots`: 通路与热点解析
- `flow_cytometry`: 流式细胞术全面指南
- `paper_methods`: 论文常用方法文献

## Text-Generation Rule

When a user asks for a MedAI text tool, do this:

1. Call `agent_prompt` for the matching feature.
2. Use the returned `system_prompt` and `user_prompt` as guidance.
3. Produce the final content with the current agent model.
4. State that the MedAI website text AI was not used.

## Drawing Billing Rule

For drawing features, do not use the agent's own image model and do not call any unmetered image endpoint. Always call `image_generate` or `image_edit` through this skill so MedAI Pro can apply the website's free-trial and draw-credit rules to the API Key owner's account. If image generation fails, the website API returns the reserved credit automatically.

Read `references/api.md` if you need request/response details or feature IDs.
