#!/usr/bin/env python3
"""Small CLI client for the MedAI Pro Agent API."""

from __future__ import annotations

import argparse
import json
import os
import sys
import urllib.error
import urllib.request


DEFAULT_BASE_URL = "https://web.anernor.com"


def parse_json_object(raw: str, label: str) -> dict:
    try:
        value = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise SystemExit(f"{label} must be valid JSON: {exc}") from exc
    if not isinstance(value, dict):
        raise SystemExit(f"{label} must be a JSON object.")
    return value


def call_api(base_url: str, api_id: str, api_key: str, tool: str, params: dict) -> dict:
    if not api_id:
        raise SystemExit("Missing API ID. Set MEDAI_API_ID or pass --api-id.")
    if not api_key:
        raise SystemExit("Missing API Key. Set MEDAI_API_KEY or pass --api-key.")

    endpoint = base_url.rstrip("/") + "/server/api_agent_gateway.php"
    payload = json.dumps({"tool": tool, "params": params}, ensure_ascii=False).encode("utf-8")
    request = urllib.request.Request(
        endpoint,
        data=payload,
        headers={
            "Content-Type": "application/json; charset=utf-8",
            "X-MedAI-API-ID": api_id,
            "X-MedAI-API-Key": api_key,
        },
        method="POST",
    )

    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            body = response.read().decode("utf-8")
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")
        raise SystemExit(f"MedAI API HTTP {exc.code}: {detail}") from exc
    except urllib.error.URLError as exc:
        raise SystemExit(f"MedAI API connection failed: {exc.reason}") from exc

    try:
        return json.loads(body)
    except json.JSONDecodeError as exc:
        raise SystemExit(f"MedAI API returned non-JSON response: {body[:500]}") from exc


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Call MedAI Pro website tools.")
    parser.add_argument("--base-url", default=os.getenv("MEDAI_BASE_URL", DEFAULT_BASE_URL))
    parser.add_argument("--api-id", default=os.getenv("MEDAI_API_ID", ""))
    parser.add_argument("--api-key", default=os.getenv("MEDAI_API_KEY", ""))

    subparsers = parser.add_subparsers(dest="command", required=True)

    subparsers.add_parser("list_tools", help="List available website API tools.")

    categories = subparsers.add_parser("knowledge_categories", help="List dataset categories.")
    categories.add_argument("--dataset", required=True, choices=["pathway_hotspots", "flow_cytometry", "paper_methods"])

    search = subparsers.add_parser("knowledge_search", help="Search a MedAI knowledge dataset.")
    search.add_argument("--dataset", required=True, choices=["pathway_hotspots", "flow_cytometry", "paper_methods"])
    search.add_argument("--category")
    search.add_argument("--type")
    search.add_argument("--group")
    search.add_argument("--name")
    search.add_argument("--keyword")
    search.add_argument("--limit", type=int, default=20)

    budget = subparsers.add_parser("nsfc_budget", help="Generate a structured NSFC budget.")
    budget.add_argument("--project-type", required=True)
    budget.add_argument("--total-wan", required=True, type=float)
    budget.add_argument("--content", required=True)

    seq = subparsers.add_parser("sequence_convert", help="Convert DNA/RNA sequence orientation.")
    seq.add_argument("--sequence", required=True)

    reagent = subparsers.add_parser("reagent_calc", help="Calculate C1V1=C2V2 dilution volumes.")
    reagent.add_argument("--stock", "--stock-concentration", dest="stock_concentration", required=True, type=float)
    reagent.add_argument("--final", "--final-concentration", dest="final_concentration", required=True, type=float)
    reagent.add_argument("--volume", "--final-volume", dest="final_volume", required=True, type=float)

    prompt = subparsers.add_parser("agent_prompt", help="Get a prompt template for agent-side writing.")
    prompt.add_argument(
        "--feature",
        required=True,
        choices=[
            "project_design",
            "project_prework",
            "hypothesis_nsfc",
            "hypothesis_province",
            "abstract",
            "sci_figure_title",
            "cover_letter",
            "experiment_design",
        ],
    )
    prompt.add_argument("--inputs-json", default="{}", help="JSON object used to fill the prompt template.")

    quota = subparsers.add_parser("drawing_quota", help="Check drawing quota and charge requirement.")
    quota.add_argument("--type", required=True, choices=["hypothesis", "roadmap", "custom", "image-edit"])
    quota.add_argument("--count", type=int, default=1)

    image_generate = subparsers.add_parser("image_generate", help="Generate an image through the charged website API.")
    image_generate.add_argument("--type", required=True, choices=["hypothesis", "roadmap", "custom"])
    image_generate.add_argument("--prompt", required=True)
    image_generate.add_argument("--count", type=int, default=1)
    image_generate.add_argument("--size", default="")
    image_generate.add_argument("--model", default="")
    image_generate.add_argument("--prefix-prompt", default="")

    image_edit = subparsers.add_parser("image_edit", help="Edit an image through the charged website API.")
    image_edit.add_argument("--prompt", required=True)
    image_edit.add_argument("--image", required=True, help="Input image as a data:image/...;base64 URL.")
    image_edit.add_argument("--mask", default="", help="Optional mask as a data:image/...;base64 URL.")
    image_edit.add_argument("--size", default="")
    image_edit.add_argument("--model", default="")

    raw = subparsers.add_parser("raw", help="Call an arbitrary gateway tool with JSON params.")
    raw.add_argument("--tool", required=True)
    raw.add_argument("--params-json", default="{}")

    return parser


def command_to_request(args: argparse.Namespace) -> tuple[str, dict]:
    if args.command == "list_tools":
        return "list_tools", {}
    if args.command == "knowledge_categories":
        return "knowledge_categories", {"dataset": args.dataset}
    if args.command == "knowledge_search":
        params = {"dataset": args.dataset, "limit": args.limit}
        for key in ("category", "type", "group", "name", "keyword"):
            value = getattr(args, key)
            if value:
                params[key] = value
        return "knowledge_search", params
    if args.command == "nsfc_budget":
        return "nsfc_budget", {
            "project_type": args.project_type,
            "total_wan": args.total_wan,
            "content": args.content,
        }
    if args.command == "sequence_convert":
        return "sequence_convert", {"sequence": args.sequence}
    if args.command == "reagent_calc":
        return "reagent_calc", {
            "stock_concentration": args.stock_concentration,
            "final_concentration": args.final_concentration,
            "final_volume": args.final_volume,
        }
    if args.command == "agent_prompt":
        return "agent_prompt", {"feature": args.feature, "inputs": parse_json_object(args.inputs_json, "--inputs-json")}
    if args.command == "drawing_quota":
        return "drawing_quota", {"type": args.type, "count": args.count}
    if args.command == "image_generate":
        params = {"type": args.type, "prompt": args.prompt, "count": args.count}
        if args.size:
            params["size"] = args.size
        if args.model:
            params["model"] = args.model
        if args.prefix_prompt:
            params["prefix_prompt"] = args.prefix_prompt
        return "image_generate", params
    if args.command == "image_edit":
        params = {"prompt": args.prompt, "image": args.image}
        if args.mask:
            params["mask"] = args.mask
        if args.size:
            params["size"] = args.size
        if args.model:
            params["model"] = args.model
        return "image_edit", params
    if args.command == "raw":
        return args.tool, parse_json_object(args.params_json, "--params-json")
    raise SystemExit(f"Unsupported command: {args.command}")


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    tool, params = command_to_request(args)
    result = call_api(args.base_url, args.api_id, args.api_key, tool, params)
    json.dump(result, sys.stdout, ensure_ascii=False, indent=2)
    sys.stdout.write("\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
