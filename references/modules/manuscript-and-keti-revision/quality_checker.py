#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
quality_checker.py — 最终质检模块

对修改后的文档进行系统性检查，输出质检报告。
检查项：AI描述感、学术规范、逻辑连贯性、文献标记、修改落实
"""

import re
from typing import List, Dict, Tuple, Optional
from docx import Document
from config import QUALITY, DOC_ANALYSIS
from docx_formatter import (add_formatted_heading, add_formatted_paragraph,
                             apply_doc_standard_format)


class CheckIssue:
    """单个检查问题"""
    def __init__(self, category: str, severity: str,
                 para_index: int, text_snippet: str, description: str):
        self.category = category
        self.severity = severity    # error / warning / info
        self.para_index = para_index
        self.text_snippet = text_snippet
        self.description = description


def check_ai_tone(paragraphs: List[str]) -> List[CheckIssue]:
    """检查AI描述感问题"""
    issues = []
    forbidden_syms = QUALITY["forbidden_symbols"]
    ai_words = QUALITY["ai_tone_words"]

    for i, text in enumerate(paragraphs):
        if not text.strip():
            continue
        for sym in forbidden_syms:
            if sym in text:
                issues.append(CheckIssue(
                    "ai_tone", "error", i, sym,
                    f"含有禁止使用的箭头符号'{sym}'，请改用文字描述"
                ))
        for word in ai_words:
            if word in text:
                issues.append(CheckIssue(
                    "ai_tone", "error", i, word,
                    f"含有非学术化表述'{word}'，应替换为规范学术语句"
                ))
    return issues


def check_academic_norms(paragraphs: List[str]) -> List[CheckIssue]:
    """检查学术规范问题"""
    issues = []
    error_phrases = [("的的", "重复'的'"), ("了了", "重复'了'"),
                     ("是是", "重复'是'"), ("在在", "重复'在'")]
    mixed_punct_pat = re.compile(r'[\u4e00-\u9fff][,.][\u4e00-\u9fff]')

    for i, text in enumerate(paragraphs):
        if not text.strip():
            continue
        for phrase, desc in error_phrases:
            if phrase in text:
                issues.append(CheckIssue("academic", "error", i, phrase, desc))
        for m in mixed_punct_pat.finditer(text):
            issues.append(CheckIssue(
                "academic", "warning", i, m.group(0),
                "中文语境中使用了英文标点"
            ))
    return issues


def check_logic_coherence(paragraphs: List[str]) -> List[CheckIssue]:
    """检查逻辑连贯性"""
    issues = []
    absolute_words = ["必然", "一定会", "肯定", "绝对", "毫无疑问地",
                      "completely prove", "definitely", "undoubtedly",
                      "it is certain that"]

    for i, text in enumerate(paragraphs):
        if not text.strip():
            continue
        for word in absolute_words:
            if word in text:
                issues.append(CheckIssue(
                    "logic", "warning", i, word,
                    f"含有绝对化表述'{word}'，应使用审慎表述"
                ))
    return issues


def check_revision_implementation(doc_path: str,
                                    applied_items: List[Dict]) -> List[CheckIssue]:
    """检查修改意见是否已在文档中落实"""
    issues = []
    if not applied_items:
        return issues

    doc = Document(doc_path)
    full_text = "\n".join(p.text for p in doc.paragraphs)

    for entry in applied_items:
        item = entry.get("item", {})
        old = item.get("old", "")
        new = item.get("new", "")
        if new and new not in full_text:
            issues.append(CheckIssue(
                "revision", "warning", entry.get("para_index", -1),
                new[:40], f"修改后内容在清洁版中未找到"
            ))
        if old and new and old != new and old in full_text:
            issues.append(CheckIssue(
                "revision", "warning", entry.get("para_index", -1),
                old[:40], f"原文在清洁版中仍然存在，修改可能未完全生效"
            ))
    return issues


def calculate_score(all_issues: List[CheckIssue]) -> Tuple[int, str]:
    """计算综合评分"""
    score = 100
    for issue in all_issues:
        if issue.severity == "error":
            score -= 5
        elif issue.severity == "warning":
            score -= 2
        elif issue.severity == "info":
            score -= 1
    score = max(0, score)

    has_style_error = any(i.category == "ai_tone" and i.severity == "error"
                         for i in all_issues)
    if has_style_error:
        score = min(score, 69)

    if score >= 90:
        grade = "优秀"
    elif score >= 80:
        grade = "良好"
    elif score >= 70:
        grade = "合格"
    else:
        grade = "需改进"
    return score, grade


def generate_quality_report(all_issues: List[CheckIssue],
                              score: int, grade: str,
                              report_path: str,
                              applied_count: int = 0,
                              failed_count: int = 0,
                              gate_result=None):
    """生成质检报告DOCX

    新增参数:
      gate_result: QualityGateResult 对象（可选），若提供则在报告中添加质量门分区
    """
    doc = Document()

    add_formatted_heading(doc, "最终质检报告", level=1)

    add_formatted_heading(doc, "综合评分", level=2)
    add_formatted_paragraph(doc, f"综合评分：{score}/100  等级：{grade}")
    add_formatted_paragraph(doc, f"修改落实：成功 {applied_count} 条，失败 {failed_count} 条")

    # 质量门状态
    if gate_result is not None:
        add_formatted_heading(doc, "质量门检查", level=2)
        if gate_result.passed:
            add_formatted_paragraph(doc, "质量门状态：通过（阻断级检查全部通过）")
        else:
            add_formatted_paragraph(doc, f"质量门状态：未通过（{len(gate_result.blocking_issues)} 条阻断问题）")
        add_formatted_paragraph(doc, f"审阅级意见：{len(gate_result.review_issues)} 条")

        if gate_result.blocking_issues:
            add_formatted_heading(doc, "阻断级问题", level=3)
            for gi in gate_result.blocking_issues:
                loc = f"段落 {gi.segment_id}" if gi.segment_id is not None else "全局"
                add_formatted_paragraph(doc, f"[阻断] [{gi.check_name}] {loc}")
                add_formatted_paragraph(doc, f"  {gi.description}")
                if gi.suggestion:
                    add_formatted_paragraph(doc, f"  建议：{gi.suggestion}")

        if gate_result.review_issues:
            add_formatted_heading(doc, "审阅级意见", level=3)
            for gi in gate_result.review_issues:
                loc = f"段落 {gi.segment_id}" if gi.segment_id is not None else "全局"
                add_formatted_paragraph(doc, f"[{gi.severity}] [{gi.check_name}] {loc}")
                add_formatted_paragraph(doc, f"  {gi.description}")
                if gi.suggestion:
                    add_formatted_paragraph(doc, f"  建议：{gi.suggestion}")

    add_formatted_heading(doc, "问题汇总", level=2)
    categories = {
        "ai_tone": "AI描述感", "academic": "学术规范",
        "logic": "逻辑连贯性", "revision": "修改落实",
        "quality_gate": "质量门",
    }
    for cat_key, cat_name in categories.items():
        cat_issues = [i for i in all_issues if i.category == cat_key]
        errors = sum(1 for i in cat_issues if i.severity == "error")
        warnings = sum(1 for i in cat_issues if i.severity == "warning")
        status = "无问题" if not cat_issues else f"{errors}个错误，{warnings}个警告"
        add_formatted_paragraph(doc, f"{cat_name}：{status}")

    if all_issues:
        add_formatted_heading(doc, "问题详情", level=2)
        sorted_issues = sorted(all_issues,
                                key=lambda x: {"error": 0, "warning": 1, "info": 2}[x.severity])
        for iss in sorted_issues:
            cat_name = categories.get(iss.category, iss.category)
            sev_label = {"error": "[错误]", "warning": "[警告]", "info": "[提示]"}[iss.severity]
            loc = f"第{iss.para_index + 1}段" if iss.para_index >= 0 else "全局"
            add_formatted_paragraph(doc, f"{sev_label} [{cat_name}] {loc}")
            add_formatted_paragraph(doc, f"问题：{iss.description}")
            if iss.text_snippet:
                add_formatted_paragraph(doc, f"涉及文字：{iss.text_snippet[:60]}")

    add_formatted_heading(doc, "改进建议", level=2)
    if score >= 90:
        add_formatted_paragraph(doc, "文稿质量达到优秀水平，可进入最终审阅流程。")
    elif score >= 80:
        add_formatted_paragraph(doc, "文稿质量良好，建议完成全部警告项修订后提交。")
    elif score >= 70:
        add_formatted_paragraph(doc, "文稿质量基本合格，建议优先修复全部错误项。")
    else:
        add_formatted_paragraph(doc, "文稿存在较多问题，建议逐条修订后重新质检。")

    apply_doc_standard_format(doc)
    if report_path:
        doc.save(report_path)
        print(f"  [质检报告] 已生成: {report_path}（评分: {score}/100 {grade}）")
    else:
        print(f"  [质检] 评分: {score}/100 {grade}（未生成独立报告文件）")


def run_quality_check(clean_doc_path: str, applied_items: List[Dict],
                       failed_items: List[Dict], report_path: str,
                       mode: str = "full",
                       segments: List[Dict] = None,
                       source_stats: Dict = None) -> Tuple[int, str, List[CheckIssue]]:
    """完整质检流程

    新增参数:
      segments: format_tokenizer 提取的段对象列表（可选）
      source_stats: 原文统计信息（可选）
      若提供 segments 和 source_stats，则在评分前先运行双层质量门检查
    """
    print(f"\n[质检] 开始最终质量检查: {clean_doc_path}")

    doc = Document(clean_doc_path)
    paragraphs = [p.text for p in doc.paragraphs]

    all_issues = []

    # 质量门检查（若提供段对象和统计信息）
    gate_result = None
    if segments is not None and source_stats is not None:
        print("  [0/5] 双层质量门检查...")
        from quality_gates import run_quality_gates, format_gate_report
        gate_result = run_quality_gates(segments, clean_doc_path, source_stats)
        print(format_gate_report(gate_result))

        # 将阻断级问题转为 CheckIssue
        for gi in gate_result.blocking_issues:
            all_issues.append(CheckIssue(
                "quality_gate", "error",
                gi.segment_id if gi.segment_id is not None else -1,
                gi.snippet[:60] if gi.snippet else "",
                f"[质量门-阻断] {gi.check_name}: {gi.description}"
            ))

        # 将审阅级问题转为 CheckIssue
        for gi in gate_result.review_issues:
            all_issues.append(CheckIssue(
                "quality_gate", gi.severity,
                gi.segment_id if gi.segment_id is not None else -1,
                gi.snippet[:60] if gi.snippet else "",
                f"[质量门-审阅] {gi.check_name}: {gi.description}"
            ))

        gate_blocking = len(gate_result.blocking_issues)
        gate_review = len(gate_result.review_issues)
        print(f"    质量门: 阻断 {gate_blocking}, 审阅 {gate_review}")
    else:
        print("  [0/5] 质量门检查已跳过（未提供段对象）")

    print("  [1/4] AI描述感检查...")
    issues_1 = check_ai_tone(paragraphs)
    all_issues.extend(issues_1)
    print(f"    发现 {len(issues_1)} 个问题")

    print("  [2/4] 学术规范检查...")
    issues_2 = check_academic_norms(paragraphs)
    all_issues.extend(issues_2)
    print(f"    发现 {len(issues_2)} 个问题")

    if mode == "full":
        print("  [3/4] 逻辑连贯性检查...")
        issues_3 = check_logic_coherence(paragraphs)
        all_issues.extend(issues_3)
        print(f"    发现 {len(issues_3)} 个问题")

        print("  [4/4] 修改点落实检查...")
        issues_4 = check_revision_implementation(clean_doc_path, applied_items)
        all_issues.extend(issues_4)
        print(f"    发现 {len(issues_4)} 个问题")
    else:
        print("  [3/4] 修改点落实检查（快速）...")
        issues_4 = check_revision_implementation(clean_doc_path, applied_items)
        all_issues.extend(issues_4)
        print(f"    发现 {len(issues_4)} 个问题")

    score, grade = calculate_score(all_issues)
    print(f"\n  综合评分: {score}/100  等级: {grade}")

    # 质量门阻断时标注
    gate_passed = gate_result.passed if gate_result else None
    generate_quality_report(all_issues, score, grade, report_path,
                             applied_count=len(applied_items),
                             failed_count=len(failed_items),
                             gate_result=gate_result)

    return score, grade, all_issues
