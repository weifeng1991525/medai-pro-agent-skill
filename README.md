# Med Science Skill

Med Science Skill is an integrated biomedical research skill for MedAI Pro website APIs and bundled medical research workflows.

It can help Agent platforms call MedAI Pro knowledge bases, NSFC budget generation, sequence conversion, reagent dilution calculation, prompt-template retrieval, and website-metered drawing tools. Text-writing tasks are completed by the Agent's own model; drawing tasks must use the MedAI Pro website API so the website account's free trial, paid credits, and usage records stay synchronized.

MedAI Pro 网站：[https://web.anernor.com](https://web.anernor.com)

## Install

Use the GitHub skill package in Codex, Trae, Qwen-compatible Agent environments, or other platforms that support skills/custom tools.

```bash
npx skills add weifeng1991525/medai-pro-agent-skill
```

Set your personal MedAI Pro API credentials from the member center:

```powershell
$env:MEDAI_API_ID="your_api_id"
$env:MEDAI_API_KEY="your_api_key"
```

## API Gateway

```text
POST https://web.anernor.com/server/api_agent_gateway.php
```

Headers:

```text
Content-Type: application/json
X-MedAI-API-ID: your_api_id
X-MedAI-API-Key: your_api_key
```

Read `references/api.md` for the full API reference. A Word operation manual is included at `references/Med Science-skill-manual.docx`, with every website function, request JSON examples, Agent phrases, and drawing billing rules.

Trae setup example:

1. Add an HTTP/custom tool or agent plugin.
2. Set the request URL to `https://web.anernor.com/server/api_agent_gateway.php`.
3. Add headers:
   - `Content-Type: application/json`
   - `X-MedAI-API-ID: your_api_id`
   - `X-MedAI-API-Key: your_api_key`
4. Test with `{"tool":"list_tools","params":{}}` first.
5. Then ask the Agent to call `drawing_quota` before `image_generate` or `image_edit` for drawings.

## Drawing Billing Rule

For hypothesis drawing, roadmap drawing, custom drawing, and image editing:

- Always check `drawing_quota` first.
- Generate through `image_generate` or `image_edit`.
- API calls and skill calls both deduct from the API Key owner's MedAI Pro website account. The personal API ID/API Key is what lets the website identify the account and match the correct draw quota.
- Do not use the Agent platform's own image model when the task requests MedAI Pro drawing.

Example Agent phrase:

```text
请使用 $med-science-skill，先调用 drawing_quota 检查 hypothesis 绘图额度，再通过 image_generate 按网站规则生成假说图，不要使用你自己的 AI 生图。
```

## Author Contact

交流找韦峰，作者联系请扫描下方二维码。

![作者微信二维码](assets/wechat-qr.jpg)
