# Med Science Skill API Reference

Gateway endpoint: `https://web.anernor.com/server/api_agent_gateway.php`

Authentication headers:

- `X-MedAI-API-ID: ak_...`
- `X-MedAI-API-Key: mk_...`

Request body:

```json
{"tool":"knowledge_search","params":{"dataset":"pathway_hotspots","category":"程序性细胞死亡通路","limit":20}}
```

The gateway returns JSON:

```json
{"success":true,"tool":"knowledge_search","result":{}}
```

## Tools

### list_tools

Returns supported tools.

```json
{"tool":"list_tools","params":{}}
```

### knowledge_categories

Parameters:

- `dataset`: `pathway_hotspots`, `flow_cytometry`, or `paper_methods`.

Returns categories/types/groups/samples from the source knowledge base. Category lists may contain objects such as `{"name":"程序性细胞死亡通路","count":11}`; pass either the full object or its `name` value to `knowledge_search`.

### knowledge_search

Parameters:

- `dataset`: required.
- `category`: optional exact category.
- `type` or `group`: optional exact type/group.
- `name` or `keyword`: optional search against the spreadsheet name column.
- `limit`: optional, 1-100.

The API returns records with original spreadsheet fields in `records[].fields`.

### nsfc_budget

Parameters:

- `project_type`: `面上项目`, `地区基金`, or `青年基金`.
- `total_wan`: total amount in 10k RMB units.
- `content`: research content.

Returns a structured budget object with `intro`, `equipment`, `animal_items`, `reagent_items`, `antibody_items`, `consumable_items`, `test_items`, `travel_desc`, `labor_desc`, and `publish_desc`.

### sequence_convert

Parameters:

- `sequence`: DNA or RNA sequence.

Returns sequence type, length, forward, reverse, and reverse complement.

### reagent_calc

Parameters:

- `stock_concentration`
- `final_concentration`
- `final_volume`

Use consistent concentration units. The returned volumes use the same unit as `final_volume`.

### agent_prompt

Parameters:

- `feature`: one of `project_design`, `project_prework`, `hypothesis_nsfc`, `hypothesis_province`, `abstract`, `sci_figure_title`, `cover_letter`, `experiment_design`.
- `inputs`: object used to fill the prompt template.

Important: Use the current Agent model to generate text from these prompts. Do not call MedAI website text AI.

### drawing_quota

Parameters:

- `type`: `hypothesis`, `roadmap`, `custom`, or `image-edit`.
- `count`: optional, default `1`.

Returns whether the API Key owner's account can perform the drawing call, current remaining draw credits, whether the one-time free trial for that drawing type is still available, and how many paid credits would be required.

### image_generate

Parameters:

- `type`: `hypothesis`, `roadmap`, or `custom`.
- `prompt`: required drawing content.
- `count`: optional. For `custom`, 1-4 images per API call. For `hypothesis` and `roadmap`, the gateway uses 1.
- `size`: optional, e.g. `2048x1536`, `1536x2048`, `1024x1024`.
- `model`: optional, default website image model.
- `prefix_prompt`: optional extra drawing instruction.

Billing: The gateway reserves the website draw credit/free trial before calling the image provider, records successful usage, and refunds the reservation if generation fails.

### image_edit

Parameters:

- `prompt`: required edit instruction.
- `image`: required `data:image/...;base64,...` URL.
- `mask`: optional `data:image/...;base64,...` URL.
- `size` and `model`: optional.

Billing: Charged as the website `image-edit` drawing type. Do not bypass this with an agent-side image model.

## Example User Phrases

- “使用 MedAI Pro skill，查询通路与热点解析里程序性细胞死亡通路的全部条目。”
- “使用 MedAI Pro skill，按名称搜索流式指南里的 T细胞 panel。”
- “使用 MedAI Pro skill，为面上项目 47 万元生成国自然预算，研究内容是小鼠炎症模型和流式检测。”
- “使用 MedAI Pro skill 获取课题设计提示词，然后你自己生成 3 个课题设计方案。”
- “使用 MedAI Pro skill 先检查 hypothesis 绘图额度，然后按网站规则生成一张假说图。”
