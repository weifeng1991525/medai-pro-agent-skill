#!/usr/bin/env node

const readline = require("node:readline");

const SERVER_NAME = "med-science-skill";
const SERVER_VERSION = "1.0.0";
const BASE_URL = process.env.MEDAI_BASE_URL || "https://web.anernor.com";
const API_ID = process.env.MEDAI_API_ID || "";
const API_KEY = process.env.MEDAI_API_KEY || "";

function schemaObject(properties = {}, required = []) {
  return {
    type: "object",
    properties,
    required,
    additionalProperties: true
  };
}

const TOOLS = [
  {
    name: "list_tools",
    description: "功能总览：查看 MedAI Pro 网站 API 当前可调用功能。",
    inputSchema: schemaObject()
  },
  {
    name: "knowledge_categories",
    description: "知识库分类：查看通路热点、流式指南、论文方法文献的分类列表。",
    inputSchema: schemaObject({
      dataset: {
        type: "string",
        enum: ["pathway_hotspots", "flow_cytometry", "paper_methods"],
        description: "知识库名称。"
      }
    }, ["dataset"])
  },
  {
    name: "knowledge_search",
    description: "知识库检索：按分类、类型或名称列关键词检索网站内置知识库。",
    inputSchema: schemaObject({
      dataset: { type: "string", enum: ["pathway_hotspots", "flow_cytometry", "paper_methods"] },
      category: { type: "string", description: "分类名称。" },
      type: { type: "string", description: "类型名称。" },
      group: { type: "string", description: "分组名称。" },
      name: { type: "string", description: "按名称列搜索的关键词。" },
      keyword: { type: "string", description: "按名称列搜索的关键词。" },
      limit: { type: "integer", default: 20 }
    }, ["dataset"])
  },
  {
    name: "agent_prompt",
    description: "文字功能模板：获取网站文字类工具提示词，正文由当前 Agent 自己生成。",
    inputSchema: schemaObject({
      feature: {
        type: "string",
        enum: [
          "project_design",
          "project_prework",
          "hypothesis_nsfc",
          "hypothesis_province",
          "abstract",
          "sci_figure_title",
          "cover_letter",
          "experiment_design"
        ]
      },
      inputs: { type: "object", description: "用于填充模板的输入。" }
    }, ["feature"])
  },
  {
    name: "nsfc_budget",
    description: "国自然预算：按项目类型、总经费和研究内容生成预算明细。",
    inputSchema: schemaObject({
      project_type: { type: "string" },
      total_wan: { type: "number" },
      content: { type: "string" }
    }, ["project_type", "total_wan", "content"])
  },
  {
    name: "sequence_convert",
    description: "序列转换：输出正向、反向、互补和反向互补核酸序列。",
    inputSchema: schemaObject({ sequence: { type: "string" } }, ["sequence"])
  },
  {
    name: "reagent_calc",
    description: "试剂稀释计算：按 C1V1=C2V2 计算母液和稀释液体积。",
    inputSchema: schemaObject({
      stock_concentration: { type: "number" },
      final_concentration: { type: "number" },
      final_volume: { type: "number" }
    }, ["stock_concentration", "final_concentration", "final_volume"])
  },
  {
    name: "drawing_quota",
    description: "绘图额度检查：检查免费体验和剩余绘图次数。",
    inputSchema: schemaObject({
      type: { type: "string", enum: ["hypothesis", "roadmap", "custom", "image-edit"] },
      count: { type: "integer", default: 1 }
    }, ["type"])
  },
  {
    name: "image_generate",
    description: "网站绘图生成：生成假说图、技术路线图或自定义科研图，成功后按网站规则扣次数。",
    inputSchema: schemaObject({
      type: { type: "string", enum: ["hypothesis", "roadmap", "custom"] },
      prompt: { type: "string" },
      count: { type: "integer", default: 1 },
      size: { type: "string" },
      model: { type: "string" },
      prefix_prompt: { type: "string" }
    }, ["type", "prompt"])
  },
  {
    name: "image_edit",
    description: "图片编辑：优化或编辑上传图片，成功后按 image-edit 规则扣次数。",
    inputSchema: schemaObject({
      prompt: { type: "string" },
      image: { type: "string", description: "data:image/...;base64 格式图片。" },
      mask: { type: "string" },
      size: { type: "string" },
      model: { type: "string" }
    }, ["prompt", "image"])
  }
];

const TOOL_NAMES = new Set(TOOLS.map((tool) => tool.name));

function send(payload) {
  process.stdout.write(`${JSON.stringify(payload)}\n`);
}

function response(id, result) {
  return { jsonrpc: "2.0", id, result };
}

function error(id, code, message) {
  return { jsonrpc: "2.0", id, error: { code, message } };
}

async function callMedAI(tool, params) {
  if (!API_ID || !API_KEY) {
    throw new Error("Missing API ID or API Key. Please set MEDAI_API_ID and MEDAI_API_KEY in MCP env.");
  }
  const res = await fetch(`${BASE_URL.replace(/\/$/, "")}/server/api_agent_gateway.php`, {
    method: "POST",
    headers: {
      "Content-Type": "application/json; charset=utf-8",
      "X-MedAI-API-ID": API_ID,
      "X-MedAI-API-Key": API_KEY
    },
    body: JSON.stringify({ tool, params })
  });
  const text = await res.text();
  let data;
  try {
    data = JSON.parse(text);
  } catch {
    throw new Error(`MedAI API returned non-JSON response: ${text.slice(0, 500)}`);
  }
  if (!res.ok) {
    throw new Error(`MedAI API HTTP ${res.status}: ${JSON.stringify(data)}`);
  }
  return data;
}

async function handle(message) {
  const method = message.method;
  const id = message.id;

  if (method === "initialize") {
    return response(id, {
      protocolVersion: "2024-11-05",
      capabilities: { tools: {} },
      serverInfo: { name: SERVER_NAME, version: SERVER_VERSION }
    });
  }

  if (method === "notifications/initialized") {
    return null;
  }

  if (method === "tools/list") {
    return response(id, { tools: TOOLS });
  }

  if (method === "tools/call") {
    const params = message.params || {};
    const toolName = String(params.name || "");
    const args = params.arguments || {};
    if (!TOOL_NAMES.has(toolName)) {
      return error(id, -32601, `Unknown tool: ${toolName}`);
    }
    try {
      const result = await callMedAI(toolName, args);
      return response(id, {
        content: [{ type: "text", text: JSON.stringify(result, null, 2) }]
      });
    } catch (err) {
      return response(id, {
        content: [{ type: "text", text: `MedAI MCP error: ${err.message}` }],
        isError: true
      });
    }
  }

  if (id === undefined || id === null) {
    return null;
  }
  return error(id, -32601, `Method not found: ${method}`);
}

const rl = readline.createInterface({
  input: process.stdin,
  crlfDelay: Infinity
});

rl.on("line", async (line) => {
  const trimmed = line.replace(/^\uFEFF/, "").trim();
  if (!trimmed) return;
  try {
    const message = JSON.parse(trimmed);
    const result = await handle(message);
    if (result) send(result);
  } catch (err) {
    send(error(null, -32700, `Parse error: ${err.message}`));
  }
});
