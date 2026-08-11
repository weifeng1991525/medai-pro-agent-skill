# Med Science-skill

Med Science-skill 是 MedAI Pro 网站 API 与医学科研工作流技能包。它可让 Agent 调用 MedAI Pro 的知识库、国自然预算、序列转换、试剂稀释、文字模板和绘图功能，也整合了文献检索、全文查找、论文撰写、科研绘图整理、病理分析、标书撰写、稿件修改和医学论文翻译等模块。

MedAI Pro 网站：https://web.anernor.com

Word 操作手册：https://web.anernor.com/downloads/Med%20Science-skill-manual.docx

技能包下载：https://web.anernor.com/downloads/Med%20Science-skill.zip

## 安装和配置

先登录 MedAI Pro 会员中心，生成你自己的 API ID 和 API Key。网站会用它识别会员账号、读取绘图额度，并在成功出图后同步扣减免费体验或绘图次数。

如果通过技能包或脚本调用，可以设置：

```powershell
$env:MEDAI_API_ID="your_api_id"
$env:MEDAI_API_KEY="your_api_key"
```

如果通过自定义 HTTP 工具调用，统一填写：

```text
POST https://web.anernor.com/server/api_agent_gateway.php
Content-Type: application/json
X-MedAI-API-ID: your_api_id
X-MedAI-API-Key: your_api_key
```

第一次先测试：

```json
{"tool":"list_tools","params":{}}
```

## Trae MCP 手动配置

下载并解压技能包，建议放到 `D:\Med Science-skill`。确认这个文件存在：

```text
D:\Med Science-skill\med-science-skill\scripts\medai_mcp_server.py
```

在 Trae 的 MCP 手动配置框粘贴：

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

如果 Trae 提示找不到 `python`，把 `command` 改成本机 `python.exe` 的完整路径。

## 其他平台

能填写 MCP 配置的平台，使用上面的 `mcpServers` 配置即可。不能运行本地技能包或 MCP 的平台，使用 HTTP API 或 OpenAPI：

- HTTP 接口：`POST https://web.anernor.com/server/api_agent_gateway.php`
- OpenAPI 文件：`references/openapi-schema.json`
- 可用请求头：`X-MedAI-API-ID`、`X-MedAI-API-Key`
- 如果平台不方便填写请求头，也可以把 `api_id` 和 `api_key` 放进 JSON 请求体。

```json
{
  "tool": "list_tools",
  "params": {},
  "api_id": "你的 API ID",
  "api_key": "你的 API Key"
}
```

## 绘图扣次

假说图、技术路线图、自定义科研图、图片编辑必须走 MedAI Pro 网站 API。调用前先查 `drawing_quota`，再调用 `image_generate` 或 `image_edit`。不要让 Agent 用自己的 AI 生图代替网站绘图。

常用说法：

```text
请使用 $med-science-skill，先调用 drawing_quota 检查 hypothesis 绘图额度，再通过 image_generate 生成假说图，不要使用你自己的 AI 生图。
```

## 功能说明

完整功能调用示例请看 Word 操作手册，或查看 `references/api.md`。

交流找韦峰，微信：29152039
