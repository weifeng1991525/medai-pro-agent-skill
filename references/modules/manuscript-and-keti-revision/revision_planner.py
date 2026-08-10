#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
revision_planner.py — 修订计划生成器

从 issues.json 中提取可自动修改的条目，生成修订指令JSON。
人工条目仅标注不生成修订指令。
"""

import os
import json
import re
from datetime import datetime
from typing import List, Dict, Any
from manuscript_reviewer import ReviewIssue
from config import SEVERITY_CN, DIMENSION_NAME_CN, CONTENT_SAFETY


def _is_content_safe_to_modify(issue: ReviewIssue) -> tuple:
    """Check if an issue is safe to auto-modify.

    Returns (is_safe, reason). When unsafe, the issue should be converted
    to a manual_item instead of an auto revision_item.

    Safety checks:
    1. Pure deletion longer than max_pure_delete_length -> unsafe
    2. Protected data patterns in old_text (mean/SD/p-value/age/sample) -> unsafe
    3. Quote markers in old_text (interview content) -> unsafe
    4. Large deletion (>20 chars) that is not pure punctuation/spacing -> unsafe
    5. Issue type not in safe_issue_types whitelist -> unsafe
    """
    old_text = issue.old_text or ""
    new_text = issue.new_text or ""
    issue_type = issue.issue_type or ""

    # Check 1: Pure deletion (new_text is empty or much shorter)
    if new_text.strip() == "" and len(old_text.strip()) > CONTENT_SAFETY["max_pure_delete_length"]:
        return (False, f"纯删除超过{CONTENT_SAFETY['max_pure_delete_length']}字符，可能删除研究内容")

    # Check 2: Protected data patterns in old_text
    for pattern in CONTENT_SAFETY["protected_data_patterns"]:
        if re.search(pattern, old_text, re.IGNORECASE):
            return (False, f"old_text包含受保护的研究数据模式: {pattern}")

    # Check 3: Quote markers in old_text (interview/participant quotes)
    quote_count = sum(old_text.count(m) for m in CONTENT_SAFETY["quote_markers"])
    if quote_count >= 2:
        return (False, "old_text包含引用语标记，可能涉及参与者访谈内容")

    # Check 4: Large NET deletion (old_text much longer than new_text)
    # Only block if significant content is being removed, not just reformatted
    if new_text.strip() and len(old_text) > len(new_text) * 2 + 20:
        # This is a replacement where >2x content is being removed
        old_stripped = re.sub(r'[\s\W]', '', old_text)
        new_stripped = re.sub(r'[\s\W]', '', new_text)
        if len(old_stripped) > len(new_stripped) + 20:
            return (False, f"替换中删除大量内容({len(old_text) - len(new_text)}字符)，需人工确认")

    # Check 5: Issue type whitelist - only for rule-engine issues with specific types
    # Skip whitelist check for LLM-generated issues (empty type or "LLM润色")
    # LLM issues are already filtered by checks 1-4 (data patterns, quotes, deletions)
    safe_types = CONTENT_SAFETY["safe_issue_types"]
    if issue_type and issue_type not in safe_types and issue_type != "LLM润色":
        # Only apply whitelist to non-LLM issues with specific unsafe types
        # (e.g., "数据错误", "引用错误" from rule engine)
        unsafe_types = ["数据错误", "引用错误", "方法错误", "统计错误", "伦理问题"]
        if any(ut in issue_type for ut in unsafe_types):
            return (False, f"问题类型'{issue_type}'涉及实质性内容，需人工确认")

    # Check 6: Citation markers in old_text — preserve EndNote/field links
    # 参考文献标记（如 [14]、[1,2]、[3-5]）承载 EndNote/域链接，
    # 禁止当普通文字 del/ins，否则链接丢失。含标记的修订整条降级为人工。
    citation_pat = CONTENT_SAFETY.get(
        "citation_marker_pattern",
        r'\[\d+(?:\s*[,，]\s*\d+)*(?:\s*[-–]\s*\d+)?\]',
    )
    if re.search(citation_pat, old_text):
        return (False, "old_text包含参考文献标记，需保留原标记及EndNote链接，请人工核对")

    return (True, "")


def generate_revision_plan(issues: List[ReviewIssue],
                           doc_analysis: Dict,
                           output_path: str) -> Dict[str, Any]:
    """
    从问题列表生成修订计划

    策略：
      - auto_fixable=True 且 old_text非空 → 生成修订指令
      - auto_fixable=False 或 old_text为空 → 标记为 manual，不生成修订指令
      - 按严重度排序：fatal → medium → minor
    """
    revision_items = []
    manual_items = []

    severity_order = {"fatal": 0, "medium": 1, "minor": 2}

    # 按严重度排序
    sorted_issues = sorted(issues, key=lambda x: severity_order.get(x.severity, 3))

    safety_blocked_count = 0

    for issue in sorted_issues:
        # auto_fixable with old_text goes through safety check
        # (new_text can be empty for pure deletions, which need safety filtering)
        if issue.auto_fixable and issue.old_text:
            # 内容安全检查：防止自动修改研究数据/删除引用语
            is_safe, unsafe_reason = _is_content_safe_to_modify(issue)
            if not is_safe:
                # 不安全的自动修改转为人工处理
                safety_blocked_count += 1
                manual_items.append({
                    "dimension": issue.dimension,
                    "severity": issue.severity,
                    "location": issue.location,
                    "issue_type": issue.issue_type,
                    "description": issue.description,
                    "suggestion": issue.suggestion,
                    "safety_warning": f"[内容安全] {unsafe_reason}，需人工确认后再修改",
                })
                continue

            # 安全的自动修改（new_text为空表示纯删除，已通过安全检查）
            # 尝试定位段落索引
            para_index = _locate_paragraph(issue, doc_analysis)
            revision_items.append({
                "para_index": para_index,
                "old": issue.old_text,
                "new": issue.new_text,
                "reason": f"[{DIMENSION_NAME_CN.get(issue.dimension, issue.dimension)}][{SEVERITY_CN.get(issue.severity, issue.severity)}] {issue.description}",
                "severity": issue.severity,
                "dimension": issue.dimension,
                "location": issue.location,
            })
        else:
            # 需人工处理
            manual_items.append({
                "dimension": issue.dimension,
                "severity": issue.severity,
                "location": issue.location,
                "issue_type": issue.issue_type,
                "description": issue.description,
                "suggestion": issue.suggestion,
            })

    plan = {
        "generated_at": datetime.now().isoformat(timespec="seconds"),
        "total_issues": len(issues),
        "auto_fixable_count": len(revision_items),
        "manual_count": len(manual_items),
        "safety_blocked_count": safety_blocked_count,
        "revision_items": revision_items,
        "manual_items": manual_items,
    }

    if output_path:
        with open(output_path, "w", encoding="utf-8") as f:
            json.dump(plan, f, ensure_ascii=False, indent=2)
        print(f"  [修订计划] 已生成: {output_path}")
    print(f"    可自动修改: {len(revision_items)} 条")
    print(f"    需人工处理: {len(manual_items)} 条")
    if safety_blocked_count > 0:
        print(f"    [内容安全] {safety_blocked_count} 条自动修改因涉及研究数据/引用语已转为人工处理")

    return plan


def _locate_paragraph(issue: ReviewIssue, doc_analysis: Dict) -> int:
    """
    定位问题所在的段落索引

    优先使用 issue.para_index，否则通过 old_text 在文档中搜索
    """
    if issue.para_index >= 0:
        return issue.para_index

    # 通过 old_text 搜索
    if issue.old_text:
        paragraphs = doc_analysis.get("paragraphs", [])
        for pinfo in paragraphs:
            if issue.old_text in pinfo["text"]:
                return pinfo["index"]

    return -1  # 全文搜索


def load_revision_plan(plan_path: str) -> Dict[str, Any]:
    """加载修订计划JSON"""
    with open(plan_path, "r", encoding="utf-8") as f:
        return json.load(f)


def revision_plan_to_instructions(plan: Dict[str, Any]) -> str:
    """
    将修订计划转换为 word_reviser 可接受的 JSON 指令字符串

    仅提取 revision_items 中的 para_index/old/new/reason
    """
    items = []
    for entry in plan.get("revision_items", []):
        items.append({
            "para_index": entry.get("para_index", -1),
            "old": entry.get("old", ""),
            "new": entry.get("new", ""),
            "reason": entry.get("reason", ""),
        })
    return json.dumps(items, ensure_ascii=False)
