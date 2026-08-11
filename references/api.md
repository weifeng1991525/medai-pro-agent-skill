# Med Science-skill API 说明

## 统一怎么用

先登录 MedAI Pro 网站会员中心，生成个人 API ID 和 API Key。网站会用这组凭证识别会员账号、读取绘图额度，并在成功出图后同步扣减次数。

网站地址：https://web.anernor.com

技能包下载：https://web.anernor.com/downloads/Med%20Science-skill.zip

统一接口：

```text
POST https://web.anernor.com/server/api_agent_gateway.php
```

请求头：

```text
Content-Type: application/json
X-MedAI-API-ID: your_api_id
X-MedAI-API-Key: your_api_key
```

技能包或脚本方式也可以配置环境变量：

```powershell
$env:MEDAI_API_ID="your_api_id"
$env:MEDAI_API_KEY="your_api_key"
```

第一次先测试：

```json
{"tool":"list_tools","params":{}}
```

## TraeWork 网页版 MCP 配置

TraeWork 网页版不能读取你电脑 `D:\...` 里的本地 Python 文件，所以不要填本地脚本路径。在 Trae 的 MCP 手动配置框粘贴：

```json
{
  "mcpServers": {
    "med-science-skill": {
      "command": "npx",
      "args": [
        "-y",
        "github:weifeng1991525/medai-pro-agent-skill"
      ],
      "env": {
        "MEDAI_API_ID": "替换成你在会员中心生成的 API ID",
        "MEDAI_API_KEY": "替换成你在会员中心生成的 API Key",
        "MEDAI_BASE_URL": "https://web.anernor.com"
      }
    }
  }
}
```

配置成功后，在 Trae 里不要说“使用 med-science-skill 技能”，而是说“调用 MCP 工具 list_tools / drawing_quota / image_generate”。否则 Trae 会去自己的技能列表里找 `med-science-skill`，从而提示找不到。

Trae 桌面版如果支持读取本机文件，也可以使用本地 Python 配置：

```json
{
  "mcpServers": {
    "med-science-skill": {
      "command": "python",
      "args": [
        "D:\\Med Science-skill\\med-science-skill\\scripts\\medai_mcp_server.py"
      ],
      "env": {
        "MEDAI_API_ID": "替换成你在会员中心生成的 API ID",
        "MEDAI_API_KEY": "替换成你在会员中心生成的 API Key",
        "MEDAI_BASE_URL": "https://web.anernor.com"
      }
    }
  }
}
```

配置成功后，在 Trae 对话里说：

```text
请调用 MCP 工具 list_tools 查看可用功能。
```

## 其他平台

能填写 MCP 配置的平台，优先使用上面的 `mcpServers` 配置。不能运行本地技能包或 MCP 的平台，使用 HTTP API 或 OpenAPI。OpenAPI 文件在 `references/openapi-schema.json`。

如果平台支持自定义请求头，填写 `X-MedAI-API-ID` 和 `X-MedAI-API-Key`。如果平台不方便填写请求头，也可以把 `api_id` 和 `api_key` 放进 JSON 请求体：

```json
{
  "tool": "list_tools",
  "params": {},
  "api_id": "你的 API ID",
  "api_key": "你的 API Key"
}
```

## 通用请求格式

```json
{
  "tool": "tool_name",
  "params": {}
}
```

知识库数据集名称：

- 通路与热点解析：`pathway_hotspots`
- 流式细胞术全面指南：`flow_cytometry`
- 论文常用方法文献：`paper_methods`

知识库按分类查用 `category`，按名称列关键词查用 `name` 或 `keyword`。

## 绘图计次

假说图、技术路线图、自定义科研图、图片编辑，都必须先调用 `drawing_quota`，再调用 `image_generate` 或 `image_edit`。网页、API、技能包共用同一会员账号额度，成功出图后按网站规则扣减免费体验或绘图次数。不要让 Agent 用自带 AI 生图代替网站绘图。

常用说法：

```text
请调用 MCP/API 工具 先调用 drawing_quota 检查 hypothesis 绘图额度，再通过 image_generate 生成假说图，不要使用平台自带 AI 生图。
```

## 功能速查

### 知识库检索

- 功能总览 `list_tools`：查看网站 API 当前支持的功能。调用：请调用 MCP/API 工具，调用“功能总览”，查看可用功能。
- 通路与热点分类 `knowledge_categories`：列出通路与热点解析分类。调用：请调用 MCP/API 工具，查询通路与热点解析的分类列表。
- 通路与热点解析 `knowledge_search`：按分类或名称列关键词检索通路热点。调用：请调用 MCP/API 工具，查询通路与热点解析中“程序性细胞死亡通路”的全部结果。
- 流式细胞术分类 `knowledge_categories`：列出流式细胞术全面指南分类。调用：请调用 MCP/API 工具，查询流式细胞术全面指南的分类列表。
- 流式细胞术全面指南 `knowledge_search`：按分类或名称列关键词检索流式 Panel。调用：请调用 MCP/API 工具，查询流式细胞术全面指南中“T细胞Panel”的全部结果。
- 论文常用方法文献分类 `knowledge_categories`：列出论文常用方法文献分类。调用：请调用 MCP/API 工具，查询论文常用方法文献的分类列表。
- 论文常用方法文献 `knowledge_search`：按名称列关键词检索方法和文献。调用：请调用 MCP/API 工具，在论文常用方法文献里按名称搜索“免疫组化”。

### 课题与论文文字功能

这些功能先取 `agent_prompt` 模板，再由当前 Agent 自己生成正文。

- 课题设计 `agent_prompt/project_design`：生成课题设计思路。调用：请调用 MCP/API 工具，获取“课题设计”模板，并根据我的研究方向生成课题设计。
- 课题前期基础 `agent_prompt/project_prework`：整理申报前期基础。调用：请调用 MCP/API 工具，获取“课题前期基础”模板，并帮我写前期基础。
- 国自然假说 `agent_prompt/hypothesis_nsfc`：生成国自然研究假说。调用：请调用 MCP/API 工具，获取“国自然假说”模板，并生成研究假说。
- 省课题假说 `agent_prompt/hypothesis_province`：生成省课题假说和研究内容。调用：请调用 MCP/API 工具，获取“省课题假说”模板，并生成省课题研究内容。
- 题目摘要生成 `agent_prompt/abstract`：生成题目、摘要、关键词。调用：请调用 MCP/API 工具，获取“题目摘要生成”模板，并生成中文题目、摘要和关键词。
- SCI 图题设计 `agent_prompt/sci_figure_title`：设计 SCI 图题。调用：请调用 MCP/API 工具，获取“SCI图题设计”模板，并生成图题。
- SCI 投稿信 `agent_prompt/cover_letter`：生成投稿 Cover Letter。调用：请调用 MCP/API 工具，获取“SCI投稿信”模板，并写一封英文投稿信。
- 实验方案设计 `agent_prompt/experiment_design`：生成实验分组、流程和指标。调用：请调用 MCP/API 工具，获取“实验方案设计”模板，并生成实验方案。

### 科研计算与工具

- 国自然预算 `nsfc_budget`：生成预算明细。调用：请调用 MCP/API 工具，调用“国自然预算”，按面上项目和总经费生成预算。
- 序列转换 `sequence_convert`：输出正向、反向、互补和反向互补序列。调用：请调用 MCP/API 工具，调用“序列转换”，把这段 DNA 转成反向互补序列。
- 试剂稀释计算 `reagent_calc`：按 C1V1=C2V2 计算体积。调用：请调用 MCP/API 工具，调用“试剂稀释计算”，计算从母液稀释到目标浓度需要多少体积。
- 文献检索：检索 PubMed 文献并整理结果。调用：请调用 MCP/API 工具，检索近5年关于“肝癌铁死亡”的 PubMed 文献并整理结果。
- 样本量计算：估算研究样本量。调用：请调用 MCP/API 工具，按两组均值比较帮我计算样本量。
- ELISA 计算：拟合标准曲线并计算样本浓度。调用：请调用 MCP/API 工具，根据我提供的 ELISA 标准品和样本 OD 值计算浓度。
- 引物设计：设计 PCR 或 qPCR 引物。调用：请调用 MCP/API 工具，根据这段序列设计 qPCR 引物并说明参数。
- siRNA 序列设计：设计 siRNA 候选。调用：请调用 MCP/API 工具，根据目标序列设计 siRNA 候选。
- sgRNA 序列设计：设计 CRISPR sgRNA 候选。调用：请调用 MCP/API 工具，根据目标序列设计 sgRNA 候选并标注 PAM。
- FISH 探针设计：设计 FISH 探针候选。调用：请调用 MCP/API 工具，根据目标序列设计 FISH 探针候选。

### 绘图功能

- 绘图额度检查 `drawing_quota`：检查免费体验或剩余次数。调用：请调用 MCP/API 工具，先调用“绘图额度检查”，检查 hypothesis 是否还能出图。
- 假说图 `image_generate/hypothesis`：生成科研假说图。调用：请调用 MCP/API 工具，先查 hypothesis 额度，再生成一张假说图。
- 技术路线图 `image_generate/roadmap`：生成技术路线图。调用：请调用 MCP/API 工具，先查 roadmap 额度，再生成技术路线图。
- 自定义科研图 `image_generate/custom`：生成自定义科研示意图。调用：请调用 MCP/API 工具，先查 custom 额度，再生成自定义科研图。
- 图片编辑 `image_edit`：优化或编辑上传图片。调用：请调用 MCP/API 工具，先查 image-edit 额度，再调用图片编辑优化这张图。

## 常用 JSON 示例

```json
{"tool":"knowledge_categories","params":{"dataset":"pathway_hotspots"}}
```

```json
{"tool":"knowledge_search","params":{"dataset":"pathway_hotspots","category":"程序性细胞死亡通路","limit":50}}
```

```json
{"tool":"knowledge_search","params":{"dataset":"paper_methods","name":"免疫组化","limit":20}}
```

```json
{"tool":"drawing_quota","params":{"type":"hypothesis","count":1}}
```

```json
{"tool":"image_generate","params":{"type":"hypothesis","prompt":"请生成一张GPX4调控铁死亡的科研假说图","count":1}}
```

交流找韦峰，微信：29152039
