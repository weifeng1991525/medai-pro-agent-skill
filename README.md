# Med Science Skill

Med Science Skill 是 MedAI Pro 网站 API 与医学科研工作流技能包。

它可以帮助 Agent 平台调用 MedAI Pro 的知识库、国自然预算、序列转换、试剂稀释、文字模板和绘图功能。文字类内容由调用方自己的模型生成；绘图必须走 MedAI Pro 网站 API，这样才能按当前会员账号同步扣减免费体验次数和绘图次数。

MedAI Pro 网站：[https://web.anernor.com](https://web.anernor.com)

## 安装

```bash
npx skills add weifeng1991525/medai-pro-agent-skill
```

## 先准备个人 API ID 和 API Key

1. 先登录 MedAI Pro 会员中心。
2. 创建你自己的 API ID 和 API Key。
3. 每个 Agent 或工具都要填这组个人凭证，网站才能识别调用者并准确扣减绘图次数。

```powershell
$env:MEDAI_API_ID="your_api_id"
$env:MEDAI_API_KEY="your_api_key"
```

## API 接口

```text
POST https://web.anernor.com/server/api_agent_gateway.php
```

请求头：

```text
Content-Type: application/json
X-MedAI-API-ID: your_api_id
X-MedAI-API-Key: your_api_key
```

先测试：

```json
{"tool":"list_tools","params":{}}
```

## Trae 接入示例

1. 打开 Trae 左侧的 Agent 或智能体页面。
2. 找到“工具”“MCP”“自定义工具”或“HTTP 工具”入口。
3. 新建一个 HTTP 工具，名称可填 `MedAI Pro`。
4. 请求方法选 `POST`。
5. 请求地址填 `https://web.anernor.com/server/api_agent_gateway.php`。
6. 请求头填 `Content-Type`、`X-MedAI-API-ID`、`X-MedAI-API-Key`。
7. 请求体先填 `{"tool":"list_tools","params":{}}`。
8. 测试通过后，再调用具体功能。

## 千问接入示例

1. 不要只在普通聊天页使用，普通聊天页一般不能直连外部 API。
2. 打开智能体、工作流、插件、百炼或自定义工具页面。
3. 新建一个 HTTP 工具或 MCP 工具。
4. 填入同样的请求地址和请求头。
5. 先用 `list_tools` 测试，再按任务调用其他工具。

## 元宝接入示例

1. 打开元宝里的智能体、工具或插件配置页面。
2. 新建 HTTP 工具或 MCP 工具。
3. 填入同样的请求地址和请求头。
4. 先测试 `list_tools`。
5. 绘图时先调 `drawing_quota`，再调 `image_generate` 或 `image_edit`。

## Codex 接入示例

1. 在 Codex 里安装 `Med Science-skill`。
2. 先设置环境变量 `MEDAI_API_ID` 和 `MEDAI_API_KEY`。
3. 如果用脚本或外部工具调用，仍然使用同一个接口地址和请求头。
4. 文本由 Codex 自己生成，绘图必须走网站 API。

## ChatGPT 接入示例

1. 打开 ChatGPT 的 `Create` 或 `GPTs` 页面。
2. 进入 `Configure`。
3. 在 `Actions` 里粘贴 OpenAPI schema。
4. Authentication 选择 `API Key`。
5. 填入 API Key 相关信息后保存。
6. 先测试 `list_tools`，再调用其他功能。

## 绘图规则

- 假说图、技术路线图、自定义出图、图片编辑都必须先查 `drawing_quota`。
- 再调用 `image_generate` 或 `image_edit`。
- 网页、API 和技能包调用共用同一会员账号额度。
- 不要让 Agent 用自己的 AI 生图替代网站绘图。

## 联系

交流找韦峰，微信：29152039
