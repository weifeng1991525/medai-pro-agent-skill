#!/usr/bin/env python3
"""MCP stdio server for MedAI Pro website API tools.

This server is intentionally dependency-light so Trae and other MCP clients can
start it directly with Python after the skill zip is extracted.
"""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path
from typing import Any


SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from medai_client import call_api  # noqa: E402


SERVER_NAME = "med-science-skill"
SERVER_VERSION = "1.0.0"


def utf8_stdio() -> None:
    try:
        sys.stdin.reconfigure(encoding="utf-8")
        sys.stdout.reconfigure(encoding="utf-8")
        sys.stderr.reconfigure(encoding="utf-8")
    except AttributeError:
        pass


def schema_object(properties: dict[str, Any] | None = None, required: list[str] | None = None) -> dict[str, Any]:
    return {
        "type": "object",
        "properties": properties or {},
        "required": required or [],
        "additionalProperties": True,
    }


TOOLS: list[dict[str, Any]] = [
    {
        "name": "list_tools",
        "description": "功能总览：查看 MedAI Pro 网站 API 当前可调用功能。",
        "inputSchema": schema_object(),
    },
    {
        "name": "knowledge_categories",
        "description": "知识库分类：查看通路热点、流式指南、论文方法文献的分类列表。",
        "inputSchema": schema_object(
            {
                "dataset": {
                    "type": "string",
                    "enum": ["pathway_hotspots", "flow_cytometry", "paper_methods"],
                    "description": "知识库名称。",
                }
            },
            ["dataset"],
        ),
    },
    {
        "name": "knowledge_search",
        "description": "知识库检索：按分类、类型或名称列关键词检索网站内置知识库。",
        "inputSchema": schema_object(
            {
                "dataset": {
                    "type": "string",
                    "enum": ["pathway_hotspots", "flow_cytometry", "paper_methods"],
                },
                "category": {"type": "string", "description": "分类名称。"},
                "type": {"type": "string", "description": "类型名称。"},
                "group": {"type": "string", "description": "分组名称。"},
                "name": {"type": "string", "description": "按名称列搜索的关键词。"},
                "keyword": {"type": "string", "description": "按名称列搜索的关键词。"},
                "limit": {"type": "integer", "default": 20},
            },
            ["dataset"],
        ),
    },
    {
        "name": "agent_prompt",
        "description": "文字功能模板：获取网站文字类工具提示词，正文由当前 Agent 自己生成。",
        "inputSchema": schema_object(
            {
                "feature": {
                    "type": "string",
                    "enum": [
                        "project_design",
                        "project_prework",
                        "hypothesis_nsfc",
                        "hypothesis_province",
                        "abstract",
                        "sci_figure_title",
                        "cover_letter",
                        "experiment_design",
                    ],
                },
                "inputs": {"type": "object", "description": "用于填充模板的输入。"},
            },
            ["feature"],
        ),
    },
    {
        "name": "nsfc_budget",
        "description": "国自然预算：按项目类型、总经费和研究内容生成预算明细。",
        "inputSchema": schema_object(
            {
                "project_type": {"type": "string"},
                "total_wan": {"type": "number"},
                "content": {"type": "string"},
            },
            ["project_type", "total_wan", "content"],
        ),
    },
    {
        "name": "sequence_convert",
        "description": "序列转换：输出正向、反向、互补和反向互补核酸序列。",
        "inputSchema": schema_object({"sequence": {"type": "string"}}, ["sequence"]),
    },
    {
        "name": "reagent_calc",
        "description": "试剂稀释计算：按 C1V1=C2V2 计算母液和稀释液体积。",
        "inputSchema": schema_object(
            {
                "stock_concentration": {"type": "number"},
                "final_concentration": {"type": "number"},
                "final_volume": {"type": "number"},
            },
            ["stock_concentration", "final_concentration", "final_volume"],
        ),
    },
    {
        "name": "drawing_quota",
        "description": "绘图额度检查：检查免费体验和剩余绘图次数。",
        "inputSchema": schema_object(
            {
                "type": {"type": "string", "enum": ["hypothesis", "roadmap", "custom", "image-edit"]},
                "count": {"type": "integer", "default": 1},
            },
            ["type"],
        ),
    },
    {
        "name": "image_generate",
        "description": "网站绘图生成：生成假说图、技术路线图或自定义科研图，成功后按网站规则扣次数。",
        "inputSchema": schema_object(
            {
                "type": {"type": "string", "enum": ["hypothesis", "roadmap", "custom"]},
                "prompt": {"type": "string"},
                "count": {"type": "integer", "default": 1},
                "size": {"type": "string"},
                "model": {"type": "string"},
                "prefix_prompt": {"type": "string"},
            },
            ["type", "prompt"],
        ),
    },
    {
        "name": "image_edit",
        "description": "图片编辑：优化或编辑上传图片，成功后按 image-edit 规则扣次数。",
        "inputSchema": schema_object(
            {
                "prompt": {"type": "string"},
                "image": {"type": "string", "description": "data:image/...;base64 格式图片。"},
                "mask": {"type": "string"},
                "size": {"type": "string"},
                "model": {"type": "string"},
            },
            ["prompt", "image"],
        ),
    },
]


def make_response(message_id: Any, result: Any) -> dict[str, Any]:
    return {"jsonrpc": "2.0", "id": message_id, "result": result}


def make_error(message_id: Any, code: int, message: str) -> dict[str, Any]:
    return {"jsonrpc": "2.0", "id": message_id, "error": {"code": code, "message": message}}


def send(payload: dict[str, Any]) -> None:
    sys.stdout.write(json.dumps(payload, ensure_ascii=False, separators=(",", ":")) + "\n")
    sys.stdout.flush()


def call_medai_tool(tool_name: str, params: dict[str, Any]) -> dict[str, Any]:
    base_url = os.getenv("MEDAI_BASE_URL", "https://web.anernor.com")
    api_id = os.getenv("MEDAI_API_ID", "")
    api_key = os.getenv("MEDAI_API_KEY", "")
    return call_api(base_url, api_id, api_key, tool_name, params)


def handle_request(message: dict[str, Any]) -> dict[str, Any] | None:
    method = message.get("method")
    message_id = message.get("id")

    if method == "initialize":
        return make_response(
            message_id,
            {
                "protocolVersion": "2024-11-05",
                "capabilities": {"tools": {}},
                "serverInfo": {"name": SERVER_NAME, "version": SERVER_VERSION},
            },
        )

    if method == "notifications/initialized":
        return None

    if method == "tools/list":
        return make_response(message_id, {"tools": TOOLS})

    if method == "tools/call":
        params = message.get("params") or {}
        tool_name = str(params.get("name") or "")
        arguments = params.get("arguments") or {}
        if not isinstance(arguments, dict):
            return make_error(message_id, -32602, "arguments must be an object")
        if tool_name not in {tool["name"] for tool in TOOLS}:
            return make_error(message_id, -32601, f"Unknown tool: {tool_name}")
        try:
            result = call_medai_tool(tool_name, arguments)
        except SystemExit as exc:
            return make_response(
                message_id,
                {
                    "content": [{"type": "text", "text": str(exc)}],
                    "isError": True,
                },
            )
        except Exception as exc:
            return make_response(
                message_id,
                {
                    "content": [{"type": "text", "text": f"MedAI MCP error: {exc}"}],
                    "isError": True,
                },
            )
        return make_response(
            message_id,
            {
                "content": [
                    {
                        "type": "text",
                        "text": json.dumps(result, ensure_ascii=False, indent=2),
                    }
                ]
            },
        )

    if message_id is None:
        return None
    return make_error(message_id, -32601, f"Method not found: {method}")


def main() -> int:
    utf8_stdio()
    for line in sys.stdin:
        line = line.lstrip("\ufeff").strip()
        if not line:
            continue
        try:
            message = json.loads(line)
        except json.JSONDecodeError as exc:
            send(make_error(None, -32700, f"Parse error: {exc}"))
            continue
        response = handle_request(message)
        if response is not None:
            send(response)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
