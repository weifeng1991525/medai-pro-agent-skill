# Med Science Skill API Manual

## 1. First Configure Your Personal Account

Before using the skill, open the MedAI Pro member center and create your own API ID and API Key.

The Agent must use that personal API ID and API Key in every request. This is how MedAI Pro identifies the caller, reads the correct drawing quota, and records drawing usage against the correct account.

PowerShell example:

```powershell
$env:MEDAI_API_ID="your_api_id"
$env:MEDAI_API_KEY="your_api_key"
```

Do not use another user's credentials, and do not paste the real key into public conversations.

## 2. Gateway

```text
POST https://web.anernor.com/server/api_agent_gateway.php
```

Headers:

```text
Content-Type: application/json
X-MedAI-API-ID: your_api_id
X-MedAI-API-Key: your_api_key
```

Request body:

```json
{
  "tool": "tool_name",
  "params": {}
}
```

## 3. Qwen, Trae, Codex, and Other Agents

普通千问网页聊天通常不能直接访问外部 HTTP API。如果 Agent 不能直接调用外部接口，请先在百炼智能体、自定义插件、MCP 服务或 HTTP 工具中配置上面的接口和请求头。

配置完成后，先让 Agent 调用 `list_tools` 并返回原始 JSON，确认 API ID、API Key 和接口都可用。

### Trae 里怎么填写 API

如果你已经在 Trae 安装好 `Med Science-skill`，还需要在 Trae 的 Agent、工具或自定义 HTTP 接口配置里填写个人 API 凭证：

1. 工具名称：`MedAI Pro`
2. 请求方法：`POST`
3. 请求地址：`https://web.anernor.com/server/api_agent_gateway.php`
4. 请求头：
   - `Content-Type: application/json`
   - `X-MedAI-API-ID: 填会员中心生成的 API ID`
   - `X-MedAI-API-Key: 填会员中心生成的 API Key`
5. 测试请求体：

```json
{"tool":"list_tools","params":{}}
```

如果测试成功，再让 Trae 按具体任务调用对应工具。绘图时要先调用 `drawing_quota`，再调用 `image_generate` 或 `image_edit`。

可以直接对 Trae 说：

```text
请使用我配置好的 MedAI Pro API，先用我的个人 API ID 和 API Key 调用 list_tools 测试；需要画图时先调用 drawing_quota 检查额度，再调用 image_generate 或 image_edit，不要使用 Trae 自带生图。
```

可直接对支持技能包的 Agent 说：

```text
请使用 $med-science-skill，并使用我在 MedAI Pro 会员中心生成的个人 API ID 和 API Key 调用网站功能。文字内容由你自己的模型生成；绘图必须调用网站 API。
```

## 4. Available Tools

### list_tools

查看当前支持的所有网站工具。

```json
{"tool":"list_tools","params":{}}
```

### knowledge_categories

查看知识库分类。`dataset` 可填写：

- `pathway_hotspots`: 通路与热点解析
- `flow_cytometry`: 流式细胞术全面指南
- `paper_methods`: 论文常用方法文献

```json
{"tool":"knowledge_categories","params":{"dataset":"pathway_hotspots"}}
```

### knowledge_search

按分类或名称查询知识库，返回结果中的 `records[].fields` 会保留表格字段。

参数：

- `dataset`: 必填，填写知识库名称。
- `category`: 按分类查询时填写精确分类。
- `type` 或 `group`: 可选，填写类型或分组。
- `name` 或 `keyword`: 按名称列搜索。
- `limit`: 可选，范围 1-100。

示例：

```json
{"tool":"knowledge_search","params":{"dataset":"pathway_hotspots","category":"程序性细胞死亡通路","limit":50}}
```

```json
{"tool":"knowledge_search","params":{"dataset":"flow_cytometry","category":"T细胞","limit":50}}
```

```json
{"tool":"knowledge_search","params":{"dataset":"paper_methods","name":"免疫组化","limit":20}}
```

### nsfc_budget

生成结构化的国自然预算数据。

```json
{
  "tool": "nsfc_budget",
  "params": {
    "project_type": "面上项目",
    "total_wan": 47,
    "content": "小鼠模型、流式检测、Western blot、免疫组化"
  }
}
```

### sequence_convert

进行 DNA/RNA 序列方向转换。

```json
{"tool":"sequence_convert","params":{"sequence":"ATGCCGTTA"}}
```

### reagent_calc

按 C1V1=C2V2 计算试剂稀释。

```json
{"tool":"reagent_calc","params":{"stock_concentration":100,"final_concentration":1,"final_volume":10}}
```

### agent_prompt

获取网站提供的文字功能提示词模板。最终文字由当前 Agent 自己生成。

```json
{"tool":"agent_prompt","params":{"feature":"project_design","inputs":{"field":"肿瘤免疫","keywords":"TIP60 H3K27ac GPX4 铁死亡","count":"3"}}}
```

## 5. Drawing Workflow

绘图包括假说图、技术路线图、普通科研图和图片编辑。使用这些功能时，必须先配置个人 API ID/API Key，再按以下顺序调用：

1. `drawing_quota`
2. `image_generate` 或 `image_edit`

成功出图后，网站会按照当前 API ID/API Key 对应账号的免费体验次数或绘图次数记录使用情况。网页、直接 API 调用和技能包调用使用同一套账号额度。

不要让 Agent 使用自己的 AI 生图替代网站绘图。

### drawing_quota

```json
{"tool":"drawing_quota","params":{"type":"hypothesis","count":1}}
```

绘图类型：

- `hypothesis`: 假说图
- `roadmap`: 技术路线图
- `custom`: 自定义科研图
- `image-edit`: 图片编辑

### image_generate

```json
{"tool":"image_generate","params":{"type":"hypothesis","prompt":"画一张TIP60通过H3K27乙酰化调控GPX4并影响铁死亡的科研假说图","count":1}}
```

对 Agent 的准确说法：

```text
请使用 $med-science-skill，先使用我个人账号的 API ID 和 API Key 调用 drawing_quota 检查 hypothesis 绘图额度，再通过 image_generate 生成假说图，不要使用 Agent 自带生图。
```

### image_edit

`image` 需要填写 `data:image/...;base64,...` 格式的图片数据。

```json
{"tool":"image_edit","params":{"prompt":"优化为医学科研机制图风格","image":"data:image/png;base64,..."}}
```

## 6. Troubleshooting

- 返回未授权：检查 API ID、API Key 是否来自当前会员账号，且请求头名称是否正确。
- 查不到绘图额度：先确认已经在会员中心创建 API ID/API Key，并且 Agent 实际使用的是这组凭证。
- 绘图失败：保留接口返回信息，不要自行改用 Agent 生图；确认额度后再重试。
- 文字功能：网站返回提示词或结构化资料，最终文字由 Agent 自己的模型完成。
