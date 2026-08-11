# Med Science Skill API Manual

## 1. 先配置个人账号

先登录 MedAI Pro 会员中心，创建你自己的 API ID 和 API Key。

这组个人凭证必须由你自己的账号生成。网站会用它来识别调用者、读取对应绘图额度，并把绘图次数记到正确的会员账号上。

```powershell
$env:MEDAI_API_ID="your_api_id"
$env:MEDAI_API_KEY="your_api_key"
```

不要把真实密钥发到公开聊天里。

## 2. 通用调用格式

```text
POST https://web.anernor.com/server/api_agent_gateway.php
```

请求头：

```text
Content-Type: application/json
X-MedAI-API-ID: your_api_id
X-MedAI-API-Key: your_api_key
```

请求体：

```json
{
  "tool": "tool_name",
  "params": {}
}
```

## 3. Trae、千问、元宝、Codex、ChatGPT 怎么接

### Trae

1. 打开 Trae 左侧的 Agent 或智能体页面。
2. 找到“工具”“MCP”“自定义工具”或“HTTP 工具”。
3. 新建一个 HTTP 工具，工具名可填 `MedAI Pro`。
4. 请求方法选 `POST`。
5. 请求地址填 `https://web.anernor.com/server/api_agent_gateway.php`。
6. 请求头填三项：
   - `Content-Type: application/json`
   - `X-MedAI-API-ID: 你的 API ID`
   - `X-MedAI-API-Key: 你的 API Key`
7. 请求体先填 `{"tool":"list_tools","params":{}}`。
8. 测试通过后，再调用具体功能。

### 千问

1. 不要只在普通聊天页使用，普通聊天页一般不能直连外部 API。
2. 打开智能体、工作流、插件、百炼或自定义工具页面。
3. 新建一个 HTTP 工具或 MCP 工具。
4. 填入同样的请求地址和请求头。
5. 先测试 `list_tools`，再调用具体功能。

### 元宝

1. 打开元宝里的智能体、工具或插件配置页面。
2. 新建 HTTP 工具或 MCP 工具。
3. 填入同样的请求地址和请求头。
4. 先测试 `list_tools`。
5. 绘图时先查 `drawing_quota`，再调用 `image_generate` 或 `image_edit`。

### Codex

1. 在 Codex 里安装 `Med Science-skill`。
2. 先设置环境变量 `MEDAI_API_ID` 和 `MEDAI_API_KEY`。
3. 如果用脚本或外部工具调用，仍然使用同一个接口地址和请求头。
4. 文本由 Codex 自己生成，绘图必须走网站 API。

### ChatGPT

1. 打开 ChatGPT 的 `Create` 或 `GPTs` 页面。
2. 进入 `Configure`。
3. 在 `Actions` 里粘贴 OpenAPI schema。
4. Authentication 选择 `API Key`。
5. 填入 API Key 相关信息后保存。
6. 先测试 `list_tools`，再调用其他功能。

## 4. 网站全部功能总表

### A. 知识库和检索

#### 1) 列出全部可调用功能

- 中文标题：功能总览
- 工具：`list_tools`
- 对 Agent 说：`请使用 $med-science-skill，先调用 list_tools 查看网站全部可用功能。`

```json
{"tool":"list_tools","params":{}}
```

#### 2) 通路与热点解析 - 分类列表

- 中文标题：通路与热点解析分类
- 工具：`knowledge_categories`
- 数据集：`pathway_hotspots`
- 对 Agent 说：`请使用 $med-science-skill，先调用通路与热点解析的分类列表。`

```json
{"tool":"knowledge_categories","params":{"dataset":"pathway_hotspots"}}
```

#### 3) 通路与热点解析 - 分类检索

- 中文标题：通路与热点解析
- 工具：`knowledge_search`
- 数据集：`pathway_hotspots`
- 说明：按分类或名称搜索，`name` / `keyword` 查名称列。
- 对 Agent 说：`请使用 $med-science-skill，查询通路与热点解析中“程序性细胞死亡通路”的全部结果。`

```json
{"tool":"knowledge_search","params":{"dataset":"pathway_hotspots","category":"程序性细胞死亡通路","limit":50}}
```

#### 4) 流式细胞术全面指南 - 分类列表

- 中文标题：流式细胞术全面指南分类
- 工具：`knowledge_categories`
- 数据集：`flow_cytometry`
- 对 Agent 说：`请使用 $med-science-skill，先调用流式细胞术全面指南的分类列表。`

```json
{"tool":"knowledge_categories","params":{"dataset":"flow_cytometry"}}
```

#### 5) 流式细胞术全面指南 - 分类检索

- 中文标题：流式细胞术全面指南
- 工具：`knowledge_search`
- 数据集：`flow_cytometry`
- 说明：按分类或名称搜索，`name` / `keyword` 查名称列。
- 对 Agent 说：`请使用 $med-science-skill，查询流式细胞术全面指南中“T细胞Panel”的全部结果。`

```json
{"tool":"knowledge_search","params":{"dataset":"flow_cytometry","category":"T细胞Panel","limit":50}}
```

#### 6) 论文常用方法文献 - 分类列表

- 中文标题：论文常用方法文献分类
- 工具：`knowledge_categories`
- 数据集：`paper_methods`
- 对 Agent 说：`请使用 $med-science-skill，先调用论文常用方法文献的分类列表。`

```json
{"tool":"knowledge_categories","params":{"dataset":"paper_methods"}}
```

#### 7) 论文常用方法文献 - 名称检索

- 中文标题：论文常用方法文献
- 工具：`knowledge_search`
- 数据集：`paper_methods`
- 说明：按名称列关键词搜索。
- 对 Agent 说：`请使用 $med-science-skill，在论文常用方法文献里按名称搜索“免疫组化”。`

```json
{"tool":"knowledge_search","params":{"dataset":"paper_methods","name":"免疫组化","limit":20}}
```

### B. 文字模板功能（agent_prompt）

这些功能是“先取模板，再由 Agent 自己生成正文”。

#### 8) 课题设计

- `feature`: `project_design`
- 对 Agent 说：`请使用 $med-science-skill，先获取课题设计提示词模板，再用你自己的模型生成正文。`

#### 9) 课题前期基础

- `feature`: `project_prework`
- 对 Agent 说：`请使用 $med-science-skill，先获取课题前期基础提示词模板。`

#### 10) 国自然假说

- `feature`: `hypothesis_nsfc`
- 对 Agent 说：`请使用 $med-science-skill，先获取国自然假说提示词模板。`

#### 11) 省课题假说

- `feature`: `hypothesis_province`
- 对 Agent 说：`请使用 $med-science-skill，先获取省课题假说提示词模板。`

#### 12) 摘要生成

- `feature`: `abstract`
- 对 Agent 说：`请使用 $med-science-skill，先获取摘要生成提示词模板。`

#### 13) SCI 图题设计

- `feature`: `sci_figure_title`
- 对 Agent 说：`请使用 $med-science-skill，先获取 SCI 图题设计提示词模板。`

#### 14) SCI 投稿信

- `feature`: `cover_letter`
- 对 Agent 说：`请使用 $med-science-skill，先获取 SCI 投稿信提示词模板。`

#### 15) 实验方案设计

- `feature`: `experiment_design`
- 对 Agent 说：`请使用 $med-science-skill，先获取实验方案设计提示词模板。`

### C. 其他工具功能

#### 16) 国自然预算生成

- 工具：`nsfc_budget`
- 对 Agent 说：`请使用 $med-science-skill，调用国自然预算生成，按项目类型、总预算和研究内容生成预算表。`

```json
{"tool":"nsfc_budget","params":{"project_type":"面上项目","total_wan":47,"content":"小鼠模型、流式检测、Western blot、免疫组化"}}
```

#### 17) 序列转换

- 工具：`sequence_convert`
- 对 Agent 说：`请使用 $med-science-skill，调用序列转换，把这段 DNA 序列转换为反向互补序列。`

```json
{"tool":"sequence_convert","params":{"sequence":"ATGCCGTTA"}}
```

#### 18) 试剂稀释计算

- 工具：`reagent_calc`
- 对 Agent 说：`请使用 $med-science-skill，调用试剂稀释计算，按 C1V1=C2V2 计算稀释体积。`

```json
{"tool":"reagent_calc","params":{"stock_concentration":100,"final_concentration":1,"final_volume":10}}
```

### D. 绘图功能

#### 19) 绘图额度检查

- 工具：`drawing_quota`
- 对 Agent 说：`请使用 $med-science-skill，先调用绘图额度检查，查看当前账号是否还能画图。`

```json
{"tool":"drawing_quota","params":{"type":"hypothesis","count":1}}
```

#### 20) 假说图生成

- 工具：`image_generate`
- 类型：`hypothesis`
- 对 Agent 说：`请使用 $med-science-skill，先调用绘图额度检查，再生成假说图，不要使用你自己的 AI 生图。`

```json
{"tool":"drawing_quota","params":{"type":"hypothesis","count":1}}
```

```json
{"tool":"image_generate","params":{"type":"hypothesis","prompt":"画一张TIP60通过H3K27乙酰化调控GPX4并影响铁死亡的科研假说图","count":1}}
```

#### 21) 技术路线图生成

- 工具：`image_generate`
- 类型：`roadmap`
- 对 Agent 说：`请使用 $med-science-skill，先调用绘图额度检查，再生成技术路线图。`

```json
{"tool":"drawing_quota","params":{"type":"roadmap","count":1}}
```

```json
{"tool":"image_generate","params":{"type":"roadmap","prompt":"根据研究内容生成国自然技术路线图","count":1}}
```

#### 22) 自定义出图

- 工具：`image_generate`
- 类型：`custom`
- 对 Agent 说：`请使用 $med-science-skill，先检查自定义出图额度，再生成指定数量的科研图。`

```json
{"tool":"drawing_quota","params":{"type":"custom","count":2}}
```

```json
{"tool":"image_generate","params":{"type":"custom","prompt":"生成两张医学科研机制示意图","count":2}}
```

#### 23) 图片编辑

- 工具：`image_edit`
- 类型：`image-edit`
- 对 Agent 说：`请使用 $med-science-skill，先检查图片编辑额度，再调用图片编辑优化上传图片。`

```json
{"tool":"drawing_quota","params":{"type":"image-edit","count":1}}
```

```json
{"tool":"image_edit","params":{"prompt":"优化为医学科研机制图风格","image":"data:image/png;base64,..."}}
```

## 5. 使用规则

- 文字类内容由 Agent 自己的模型生成。
- 绘图必须先查 `drawing_quota`，再调用 `image_generate` 或 `image_edit`。
- 网页、API、技能包共用同一会员账号额度。
- 如果调用失败，先确认 API ID / API Key 是否是你自己的账号。

## 6. 直接可复制的说法

- `请使用 $med-science-skill，先调用 list_tools。`
- `请使用 $med-science-skill，调用通路与热点解析中“程序性细胞死亡通路”的全部结果。`
- `请使用 $med-science-skill，查询流式细胞术全面指南中“T细胞Panel”的全部结果。`
- `请使用 $med-science-skill，在论文常用方法文献里按名称搜索“免疫组化”。`
- `请使用 $med-science-skill，先调用 drawing_quota，再生成假说图。`

## 7. 联系

交流找韦峰，微信：29152039
