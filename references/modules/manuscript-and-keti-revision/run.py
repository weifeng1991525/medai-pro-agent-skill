#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
run.py — 稿件完善技能主入口

4步流程：
  Step 1: 八维度审稿 → problems.docx + issues.json
  Step 2: 修订计划生成 → revision_plan.json
  Step 3: Track Changes修订 → tracked.docx
  Step 4: 全文检查与语言润色 → clean.docx + revision_summary.docx + quality_report.docx

使用方法：
  python run.py <word文档路径> [--output 输出目录]

  # 仅审稿（不执行修订）：
  python run.py paper.docx --review-only

  # 跳过LLM辅助维度（仅规则引擎）：
  python run.py paper.docx --no-llm

  # 跳过语言润色：
  python run.py paper.docx --no-polish
"""

import os
import sys
import json
import shutil
import time
import argparse
from datetime import datetime

from docx import Document

from config import OUTPUT, PERFORMANCE
from manuscript_reviewer import (
    analyze_document_structure,
    run_rule_based_review,
    build_scientific_review_prompt,
    build_language_review_prompt,
    parse_llm_review_results,
    calculate_scores,
    generate_problems_docx,
    ReviewIssue,
)
from revision_planner import (
    generate_revision_plan,
    revision_plan_to_instructions,
    _is_content_safe_to_modify,
)
from word_reviser import (
    apply_revisions,
    accept_all_revisions,
    generate_revision_summary,
)
from language_polisher import (
    apply_rule_based_polish,
    build_polish_prompt,
    parse_polish_results,
    apply_format_aware_polish,
    build_academic_english_prompt,
    build_chinese_polish_prompt,
    parse_academic_english_results,
)
from format_tokenizer import (
    extract_segments,
    rebuild_docx,
    save_segments,
    load_segments,
)
from quality_gates import run_quality_gates, format_gate_report
from quality_checker import run_quality_check
from stats_validator import (
    extract_statistics_from_docx,
    validate_statistics,
    generate_stats_validation_report,
    stats_validation_to_author_check_items,
)
from docx_formatter import apply_all_tables_standard_format
from comments_processor import (
    CommentItem,
    CommentAction,
    parse_reviewer_comments,
    build_comment_analysis_prompt,
    parse_comment_analysis_results,
    comment_actions_to_revision_items,
    fill_response_document,
    fill_author_checklist,
    fill_supplementary_experiments,
    fill_extra_issues,
    save_comment_action_map,
    load_comment_action_map,
)


def parse_args():
    parser = argparse.ArgumentParser(
        description="稿件完善技能 v1.0 — 八维度审稿+Track Changes修订+语言润色",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument("doc_path", help="原始Word文档路径（.docx）")
    parser.add_argument("--output", "-o", default="output",
                        help="输出目录（默认：./output）")
    parser.add_argument("--review-only", action="store_true",
                        help="仅执行审稿，不执行修订和润色")
    parser.add_argument("--no-llm", action="store_true",
                        help="跳过LLM辅助维度（仅使用规则引擎）")
    parser.add_argument("--no-polish", action="store_true",
                        help="跳过语言润色步骤")
    parser.add_argument("--no-quality", action="store_true",
                        help="跳过最终质检步骤")
    parser.add_argument("--no-academic-review", action="store_true",
                        help="跳过学术英语母语审阅层")
    parser.add_argument("--no-quality-gates", action="store_true",
                        help="跳过质量门阻断检查（仅开发调试用）")
    parser.add_argument("--academic-review-results", default=None,
                        help="LLM学术审阅结果的JSON文件路径（段对象列表，用于注入外部LLM审阅结果）")
    parser.add_argument("--llm-results", default=None,
                        help="LLM审稿结果的JSON文件路径（维度5+8，用于注入外部LLM审稿结果）")
    parser.add_argument("--polish-results", default=None,
                        help="LLM润色结果的JSON文件路径（para_index/old_text/new_text列表，用于注入外部LLM润色结果）")
    # COMMENTS 模式参数
    parser.add_argument("--comments", default=None,
                        help="审稿/修改意见DOCX路径（触发 comments 模式）")
    parser.add_argument("--mode", choices=["check", "comments", "auto"],
                        default="auto",
                        help="check=自审稿后修订; comments=以意见为参考+额外问题检查+逐条答复; auto=根据--comments推断")
    parser.add_argument("--comment-analysis-results", default=None,
                        help="LLM意见分析结果的JSON文件路径（comment-action map，用于注入外部LLM意见分析结果）")
    parser.add_argument("--stats-data", default=None,
                        help="原始数据文件路径（CSV/Excel），用于修订前统计验证前置（C0步骤）。未提供时跳过C0")
    return parser.parse_args()


def print_banner():
    print("=" * 65)
    print("  稿件完善技能 v1.0")
    print("  八维度审稿 + Track Changes修订 + 语言润色")
    print("=" * 65)


def _ensure_docx(doc_path: str) -> str:
    """确保输入为.docx格式，明确拒绝.doc"""
    lower = doc_path.lower()
    if lower.endswith(".doc") and not lower.endswith(".docx"):
        raise ValueError(
            "仅支持 .docx 格式文档。请在 Microsoft Word 中打开 .doc 文件，"
            "选择'另存为'→'.docx'格式后重新上传。"
            "直接转换 .doc 可能导致嵌入对象、图片和 EndNote 域结构丢失。"
        )
    if not lower.endswith(".docx"):
        raise ValueError("仅支持 .docx 格式文档")
    if not os.path.isfile(doc_path):
        raise FileNotFoundError(f"文档不存在: {doc_path}")
    return os.path.abspath(doc_path)


def _validate_docx_integrity(docx_path: str) -> list:
    """验证 .docx 内容完整性，检测有损转换痕迹。
    
    返回警告字符串列表。空列表表示无警告。
    """
    warnings = []
    try:
        import zipfile
        with zipfile.ZipFile(docx_path) as zf:
            if "word/document.xml" not in zf.namelist():
                return ["文档结构异常：缺少 word/document.xml"]
            doc_xml = zf.read("word/document.xml").decode("utf-8", errors="replace")

            # 检测纯文本 ADDIN（域结构丢失）
            has_plain_addin = "ADDIN EN.CITE" in doc_xml and "fldChar" not in doc_xml
            if has_plain_addin:
                warnings.append(
                    "EndNote 域结构可能已丢失（ADDIN EN.CITE 为纯文本，无 fldChar 域结构）。"
                    "建议在 Word 中重新更新 EndNote 引用。"
                )

            # 检测图片缺失
            drawing_count = doc_xml.count("<w:drawing")
            pict_count = doc_xml.count("<w:pict")
            vml_count = doc_xml.count("v:imagedata")
            if drawing_count == 0 and pict_count == 0 and vml_count == 0:
                warnings.append("文档无图片元素（可能因 .doc 转换丢失）。")

            # 检测 VML 格式图片（旧版格式，rebuild 管道会丢失）
            if vml_count > 0 or (pict_count > 0 and drawing_count == 0):
                warnings.append(
                    "文档使用旧版 VML 格式图片（v:imagedata/w:pict），"
                    "rebuild 管道将跳过以避免丢失图片和 EndNote 字段。"
                    "建议在 Word 中另存为 .docx 以转换为现代 DrawingML 格式。"
                )

            # 检测表格缺失
            tbl_count = doc_xml.count("<w:tbl>")
            if tbl_count == 0:
                warnings.append("文档无表格（可能因 .doc 转换丢失）。")

            # 检测嵌入对象二进制残留（乱码段落）
            # 查找连续非 ASCII 可打印字符比例高的文本
            import re
            t_elems = re.findall(r'<w:t[^>]*>([^<]*)</w:t>', doc_xml)
            for t in t_elems:
                if len(t) > 50:
                    non_printable = sum(1 for c in t if ord(c) > 0xFFFF or (ord(c) < 32 and c not in '\n\r\t'))
                    if non_printable > len(t) * 0.3:
                        warnings.append(
                            f"检测到可能的乱码段落（含大量非打印字符），"
                            f"可能因 .doc 转换时嵌入对象二进制被当作文本提取。"
                        )
                        break

    except zipfile.BadZipFile:
        return ["文件不是有效的 .docx（ZIP 结构损坏），可能是有损转换的产物。"]
    except Exception as e:
        return [f"完整性预检失败: {e}"]

    return warnings


def _get_base_name(doc_path: str) -> str:
    return os.path.splitext(os.path.basename(doc_path))[0]


def _output_path(output_dir: str, base_name: str, suffix: str, ext: str) -> str:
    return os.path.join(output_dir, base_name + suffix + "." + ext)


# ============================================================================
# Step 1: 八维度审稿
# ============================================================================

def step0_stats_validation(doc_path: str, stats_data_path: str,
                            output_dir: str, base_name: str) -> tuple:
    """C0: 统计验证前置步骤。

    在修订流程开始前，用原始数据验证稿件中的统计值。
    仅当 --stats-data 提供时执行，否则完全跳过。

    返回: (validation_result, author_check_items)
      - validation_result: dict，含 matched/mismatched/unverifiable
      - author_check_items: list[str]，不匹配项转成的作者核对条目
    """
    print(f"\n{'─'*65}")
    print(f"  C0: 统计验证前置（--stats-data）")
    print(f"{'─'*65}")

    if not stats_data_path:
        print(f"  未提供 --stats-data，跳过 C0 统计验证")
        return None, []

    if not os.path.isfile(stats_data_path):
        print(f"  [警告] 原始数据文件不存在: {stats_data_path}，跳过 C0")
        return None, []

    # 1. 从稿件提取统计值
    print(f"\n[C0.1] 提取稿件统计值")
    extracted_stats = extract_statistics_from_docx(doc_path)
    print(f"  提取到 {len(extracted_stats)} 个统计值")
    for s in extracted_stats:
        loc = f"表格{s['table_info']}" if s.get("table_info") else f"段落{s['para_index']}"
        print(f"    {s['value_type']}: {s['value']} @ {loc}")

    if not extracted_stats:
        print(f"  稿件中未提取到统计值，跳过验证")
        return {"matched": [], "mismatched": [], "unverifiable": []}, []

    # 2. 用原始数据验证
    print(f"\n[C0.2] 用原始数据验证统计值: {stats_data_path}")
    validation_result = validate_statistics(extracted_stats, stats_data_path)
    print(f"  匹配: {len(validation_result['matched'])} 个")
    print(f"  不匹配: {len(validation_result['mismatched'])} 个")
    print(f"  无法验证: {len(validation_result['unverifiable'])} 个")
    if validation_result.get("error"):
        print(f"  [警告] {validation_result['error']}")

    for m in validation_result["mismatched"]:
        loc = f"表格{m['table_info']}" if m.get("table_info") else f"段落{m['para_index']}"
        print(f"    ⚠ 不匹配: {m['value_type']} 稿件={m['value']} 计算={m.get('computed_value', 'N/A')} @ {loc}")

    # 3. 生成验证报告 JSON
    print(f"\n[C0.3] 生成统计验证报告")
    report_path = os.path.join(output_dir, f"{base_name}_stats_validation_report.json")
    generate_stats_validation_report(validation_result, report_path)
    print(f"  报告已保存: {os.path.basename(report_path)}")

    # 4. 不匹配项转为作者核对条目
    author_check_items = stats_validation_to_author_check_items(validation_result)
    if author_check_items:
        print(f"  生成 {len(author_check_items)} 条作者核对条目")

    return validation_result, author_check_items


def step1_review(doc_path: str, output_dir: str, base_name: str,
                  no_llm: bool = False,
                  llm_results_path: str = None) -> list:
    """Step 1: 八维度审稿 → problems.docx + issues.json"""
    print(f"\n{'─'*65}")
    print(f"  Step 1: 八维度审稿")
    print(f"{'─'*65}")

    # 分析文档结构
    print(f"\n[1.0] 分析文档结构: {doc_path}")
    doc_analysis = analyze_document_structure(doc_path)
    is_chinese = doc_analysis["is_chinese"]
    print(f"  总段落数: {doc_analysis['total_paragraphs']}")
    print(f"  文档语言: {'中文' if is_chinese else '英文'}")
    print(f"  参考文献起始段落: {doc_analysis['ref_section_start']}")

    # 规则引擎审稿（维度1-4,6-7）
    print(f"\n[1.1] 规则引擎审稿（维度1-4,6-7）")
    rule_issues = run_rule_based_review(doc_path, doc_analysis)

    # LLM辅助审稿（维度5,8）
    llm_issues = []
    if not no_llm:
        print(f"\n[1.2] LLM辅助审稿（维度5:科学性与逻辑, 维度8:语言表达）")

        if llm_results_path and os.path.isfile(llm_results_path):
            # 从外部文件加载LLM结果
            print(f"  从外部文件加载LLM结果: {llm_results_path}")
            with open(llm_results_path, "r", encoding="utf-8") as f:
                llm_data = json.load(f)
            for dim_key in ["5_scientific", "8_language"]:
                if dim_key in llm_data:
                    for entry in llm_data[dim_key]:
                        issue = ReviewIssue.from_dict(entry)
                        # LLM问题如果有old_text和new_text，标记为可自动修改
                        # （内容安全过滤会在revision_planner中执行）
                        if issue.old_text and issue.new_text and not issue.auto_fixable:
                            issue.auto_fixable = True
                        llm_issues.append(issue)
            print(f"  加载LLM结果: {len(llm_issues)} 个问题")
            auto_count = sum(1 for i in llm_issues if i.auto_fixable)
            print(f"  其中可自动修改: {auto_count} 个")
        else:
            # 生成LLM提示词，供Agent执行
            paragraphs_info = doc_analysis["paragraphs"]
            section_map = doc_analysis["section_map"]
            paragraphs_text = [p["text"] for p in paragraphs_info]
            section_labels = [section_map.get(p["index"], "Unknown") for p in paragraphs_info]

            # 维度5提示词
            prompt_scientific = build_scientific_review_prompt(
                paragraphs_text, section_labels, is_chinese
            )
            prompt_scientific_path = _output_path(output_dir, base_name,
                                                   "_prompt_scientific", "txt")
            with open(prompt_scientific_path, "w", encoding="utf-8") as f:
                f.write(prompt_scientific)
            print(f"  [维度5] 提示词已生成: {prompt_scientific_path}")

            # 维度8提示词
            prompt_language = build_language_review_prompt(
                paragraphs_text, section_labels, is_chinese
            )
            prompt_language_path = _output_path(output_dir, base_name,
                                                 "_prompt_language", "txt")
            with open(prompt_language_path, "w", encoding="utf-8") as f:
                f.write(prompt_language)
            print(f"  [维度8] 提示词已生成: {prompt_language_path}")

            print(f"\n  ⚠ LLM辅助维度需要Agent执行提示词并注入结果。")
            print(f"  请将LLM执行结果保存为JSON文件，使用 --llm-results 参数重新运行。")
            print(f"  JSON格式: {{\"5_scientific\": [...issues...], \"8_language\": [...issues...]}}")

            # 如果没有LLM结果，继续使用规则引擎结果
    else:
        print(f"\n[1.2] LLM辅助审稿已跳过（--no-llm）")

    # 合并所有问题
    all_issues = rule_issues + llm_issues

    # 计算评分
    scores = calculate_scores(all_issues)
    print(f"\n[1.3] 评分计算")
    print(f"  创新性: {scores['innovation']}/100")
    print(f"  科学性: {scores['scientific']}/100")
    print(f"  写作与规范: {scores['writing_norms']}/100")
    print(f"  逻辑: {scores['logic']}/100")

    # 生成问题清单DOCX
    problems_path = _output_path(output_dir, base_name,
                                  OUTPUT["problems_suffix"], "docx")
    generate_problems_docx(all_issues, scores, problems_path, is_chinese)

    return all_issues, scores, doc_analysis, is_chinese


# ============================================================================
# Step 2: 修订计划生成
# ============================================================================

def step2_plan(issues: list, doc_analysis: dict,
               output_dir: str, base_name: str) -> dict:
    """Step 2: 修订计划生成（内存传递，不写JSON文件）"""
    print(f"\n{'─'*65}")
    print(f"  Step 2: 修订计划生成")
    print(f"{'─'*65}")

    plan = generate_revision_plan(issues, doc_analysis, None)
    return plan


# ============================================================================
# Step 3: Track Changes修订
# ============================================================================

def step3_revise(doc_path: str, plan: dict,
                  output_dir: str, base_name: str) -> tuple:
    """Step 3: Track Changes修订 → tracked.docx"""
    print(f"\n{'─'*65}")
    print(f"  Step 3: Track Changes修订")
    print(f"{'─'*65}")

    tracked_path = _output_path(output_dir, base_name,
                                 OUTPUT["tracked_suffix"], "docx")

    # 将修订计划转换为指令
    instructions_json = revision_plan_to_instructions(plan)
    revision_items = json.loads(instructions_json)

    if not revision_items:
        print("  无可自动修改的条目，跳过修订步骤")
        shutil.copy2(doc_path, tracked_path)
        return [], [], tracked_path

    # 应用Track Changes修订
    applied, failed = apply_revisions(doc_path, revision_items, tracked_path)

    return applied, failed, tracked_path


# ============================================================================
# Step 4: 全文检查与语言润色
# ============================================================================

def step4_polish(doc_path: str, tracked_path: str,
                  applied: list, failed: list, plan: dict,
                  doc_analysis: dict, is_chinese: bool,
                  output_dir: str, base_name: str,
                  no_polish: bool = False,
                  no_quality: bool = False,
                  no_academic_review: bool = False,
                  no_quality_gates: bool = False,
                  polish_results_path: str = None,
                  academic_review_results_path: str = None) -> dict:
    """Step 4: 全文检查与语言润色 → clean.docx + summary + quality_report

    新管线（4a-4h）：
      4a: 接受所有修订 → clean.docx
      4b: format_tokenizer.extract_segments(clean.docx) → segments
      4c: apply_format_aware_polish(segments) → 规则引擎自动修复
      4d: build_academic_english_prompt → LLM 润色 → parse_results → segments
      4e: format_tokenizer.rebuild_docx(segments, baseline, polished_clean.docx)
      4f: quality_gates.run_quality_gates(segments, polished_clean.docx, source_stats)
      4g: 若阻断级检查通过 → 用 Word CompareDocuments 生成 polished_tracked.docx
      4h: quality_checker.run_quality_check(polished_clean.docx) → 评分
    """
    print(f"\n{'─'*65}")
    print(f"  Step 4: 全文检查与语言润色")
    print(f"{'─'*65}")

    # 4a: 接受所有修订生成清洁版
    print(f"\n[4a] 生成清洁版（接受全部修订）")
    clean_path = _output_path(output_dir, base_name,
                               OUTPUT["clean_suffix"], "docx")
    accept_all_revisions(tracked_path, clean_path)

    # 4a+: 表格格式自动规范化（三线表）
    print(f"\n[4a+] 表格格式自动规范化（三线表标准）")
    try:
        from docx import Document as _Doc
        clean_doc = _Doc(clean_path)
        table_count = len(clean_doc.tables)
        if table_count > 0:
            apply_all_tables_standard_format(clean_doc)
            clean_doc.save(clean_path)
            print(f"  已规范化 {table_count} 个表格为三线表格式")
        else:
            print(f"  文档中无表格，跳过表格格式规范化")
    except Exception as e:
        print(f"  [警告] 表格格式规范化失败: {e}")

    # 4b: format_tokenizer 提取段对象
    print(f"\n[4b] 格式标记提取（format_tokenizer）")
    segments, source_stats = extract_segments(clean_path)
    print(f"  段落数: {len(segments)}")
    print(f"  EndNote 引用域: {source_stats.get('endnote_cite_count', 0)}")
    print(f"  参考文献起始段落: {source_stats.get('ref_section_start', -1)}")

    # 保存段对象 JSON（供 LLM 审阅使用）
    segments_path = _output_path(output_dir, base_name,
                                  "_segments", "json")
    save_segments(segments, source_stats, segments_path)
    print(f"  段对象已保存: {os.path.basename(segments_path)}")

    # VML 图片格式检测：如果文档使用旧版 VML 格式图片，跳过 rebuild 管道
    has_vml = source_stats.get("has_vml_images", False)
    if has_vml:
        print(f"\n  ⚠ 检测到 VML 格式图片（v:imagedata/w:pict），rebuild 管道将丢失全部图片和 EndNote 字段")
        print(f"  → 跳过 4c-4e（规则修复/LLM润色/rebuild），直接在 baseline 上保留原始内容")
        vml_warning_path = _output_path(output_dir, base_name,
                                         "_vml_warning", "txt")
        with open(vml_warning_path, "w", encoding="utf-8") as f:
            f.write(
                "VML 格式图片检测警告\n"
                "====================\n\n"
                "本文档使用旧版 VML 格式图片（v:imagedata/w:pict）。\n"
                "extract→rebuild 管道会丢失全部 VML 图片和 EndNote 字段，\n"
                "因此已跳过 rebuild 步骤，直接在 baseline 上保留原始内容。\n\n"
                "建议操作：\n"
                "1. 在 Microsoft Word 中打开原始文档\n"
                "2. 另存为 .docx（Word 会自动将 VML 转换为现代 DrawingML 格式）\n"
                "3. 重新上传转换后的 .docx 文件以获得完整的润色和修订功能\n"
            )
        print(f"  VML 警告已保存: {os.path.basename(vml_warning_path)}")

    # 4c: 规则引擎自动修复（format-aware polish）
    rule_polish_items = []
    if has_vml:
        print(f"\n[4c] 规则引擎修复已跳过（VML 文档）")
    elif not no_polish:
        print(f"\n[4c] 规则引擎自动修复（format-aware polish）")
        segments, rule_polish_items = apply_format_aware_polish(
            segments, is_chinese
        )
        print(f"  规则引擎修复: {len(rule_polish_items)} 条")

        # 将规则修复项作为直接XML修订应用到 tracked 版本
        # 使用 use_direct_xml=True 避免跨字段文本替换的字符错位
        if rule_polish_items:
            rule_revision_items = []
            for item in rule_polish_items:
                old = item.get("old", "")
                new = item.get("new", "")
                if not old or old == new:
                    continue
                # 规则修复项的 old/new 是描述性文本（如"温度格式"→"温度格式(已修复)"），
                # 不是实际文本替换，跳过
                if "格式" in old or "空格" in old or "连字符" in old or "en-dash" in old:
                    continue
                rule_revision_items.append({
                    "old": old,
                    "new": new,
                    "reason": item.get("reason", "[规则引擎]"),
                    "para_index": item.get("para_index", -1),
                })
            if rule_revision_items:
                print(f"  规则修复直接XML修订: {len(rule_revision_items)} 条")
                try:
                    apply_revisions(tracked_path, rule_revision_items, tracked_path,
                                    use_direct_xml=True)
                except Exception as e:
                    print(f"  [警告] 规则修复直接XML修订失败: {e}")
    else:
        print(f"\n[4c] 规则引擎修复已跳过（--no-polish）")

    # 4d: 学术英语母语审阅层（LLM）
    academic_review_applied = 0
    if has_vml:
        print(f"\n[4d] 学术英语审阅已跳过（VML 文档）")
    elif not no_academic_review and not no_polish:
        print(f"\n[4d] 学术英语母语审阅层")

        if academic_review_results_path and os.path.isfile(academic_review_results_path):
            # 从外部文件加载 LLM 审阅结果
            print(f"  从外部文件加载学术审阅结果: {academic_review_results_path}")
            with open(academic_review_results_path, "r", encoding="utf-8") as f:
                llm_output = f.read()
            segments = parse_academic_english_results(llm_output, segments)
            modified_count = sum(
                1 for s in segments
                if s.get("translated_text", "") != s.get("source_text", "")
                and not s.get("is_ref_section")
            )
            academic_review_applied = modified_count
            print(f"  学术审阅应用: {modified_count} 个段落被修改")
        else:
            # 生成 LLM 提示词供 Agent 执行
            if is_chinese:
                prompt = build_chinese_polish_prompt(segments)
            else:
                prompt = build_academic_english_prompt(segments, is_chinese)

            prompt_path = _output_path(output_dir, base_name,
                                        "_prompt_academic_review", "txt")
            with open(prompt_path, "w", encoding="utf-8") as f:
                f.write(prompt)
            print(f"  学术审阅提示词已生成: {os.path.basename(prompt_path)}")
            print(f"  ⚠ LLM学术审阅结果需手动注入或下次运行时提供 --academic-review-results 参数")
    else:
        print(f"\n[4d] 学术英语审阅已跳过")

    # 保存更新后的段对象
    save_segments(segments, source_stats, segments_path)

    # 4e: 重建 DOCX
    if has_vml:
        print(f"\n[4e] 格式标记重建已跳过（VML 文档，直接使用 baseline）")
        # 不执行 rebuild，clean_path 保持 baseline 内容
    else:
        print(f"\n[4e] 格式标记重建（rebuild_docx）")
        polished_clean_path = _output_path(output_dir, base_name,
                                            "_polished_clean", "docx")
        rebuild_docx(segments, clean_path, polished_clean_path)
        print(f"  重建完成: {os.path.basename(polished_clean_path)}")

        # 用 polished_clean 替换 clean
        shutil.copy2(polished_clean_path, clean_path)

    # 4f: 质量门检查
    quality_gate_result = None
    if not no_quality_gates:
        print(f"\n[4f] 双层质量门检查")
        quality_gate_result = run_quality_gates(
            segments, clean_path, source_stats
        )
        gate_report = format_gate_report(quality_gate_result)
        print(gate_report)

        if not quality_gate_result.passed:
            print(f"\n  ⚠ 质量门未通过 — {len(quality_gate_result.blocking_issues)} 条阻断问题")
            print(f"  阻断问题需人工处理后重新运行")
            # 保存质量门报告
            gate_report_path = _output_path(output_dir, base_name,
                                             "_quality_gate_report", "txt")
            with open(gate_report_path, "w", encoding="utf-8") as f:
                f.write(gate_report)
            print(f"  质量门报告已保存: {os.path.basename(gate_report_path)}")
    else:
        print(f"\n[4f] 质量门检查已跳过（--no-quality-gates）")

    # 4g: 生成修改摘要
    print(f"\n[4g] 生成修改摘要")
    summary_path = _output_path(output_dir, base_name,
                                 OUTPUT["summary_suffix"], "docx")
    manual_items = plan.get("manual_items", [])
    generate_revision_summary(applied, failed, manual_items,
                               summary_path, is_chinese)

    # 4h: 最终质检
    score, grade = 100, "优秀"
    if not no_quality:
        print(f"\n[4h] 最终质检")
        all_applied = applied
        all_failed = failed
        score, grade, _ = run_quality_check(
            clean_path, all_applied, all_failed,
            None, mode="full",
            segments=segments, source_stats=source_stats,
        )
    else:
        print(f"\n[4h] 最终质检已跳过（--no-quality）")

    return {
        "clean_path": clean_path,
        "tracked_path": tracked_path,
        "summary_path": summary_path,
        "polish_applied": len(rule_polish_items) if not no_polish else 0,
        "polish_failed": 0,
        "academic_review_applied": academic_review_applied,
        "quality_score": score,
        "quality_grade": grade,
        "quality_gate_passed": quality_gate_result.passed if quality_gate_result else None,
        "quality_gate_blocking": len(quality_gate_result.blocking_issues) if quality_gate_result else 0,
        "quality_gate_review": len(quality_gate_result.review_issues) if quality_gate_result else 0,
    }


# ============================================================================
# COMMENTS 模式管线
# ============================================================================

def run_comments_mode(
    doc_path: str,
    comments_path: str,
    output_dir: str,
    base_name: str,
    no_llm: bool = False,
    no_polish: bool = False,
    no_quality: bool = False,
    no_academic_review: bool = False,
    no_quality_gates: bool = False,
    comment_analysis_results_path: str = None,
    academic_review_results_path: str = None,
    stats_data_path: str = None,
) -> dict:
    """COMMENTS 模式完整管线。

    步骤：
      C0. 统计验证前置（仅当 --stats-data 提供时执行）
      C1. revision_fastpack 生成骨架文件 + 基线 + 段对象
      C2. 解析审稿意见 → CommentItem 列表
      C3. 生成/注入 comment-action map
      C4. 转换为修订指令 → Track Changes 修订
      C5. 格式保留管线（4a-4h）
      C6. 填充 Response_to_Reviewers.docx
      C7. 填充 未能解决或需要我核对.docx
      C8. 填充 补充实验方案.docx
      C9. 运行额外问题检查 → 填充 额外问题清单.docx
    """
    from pathlib import Path
    from revision_fastpack import (
        create_accepted_baseline, visible_paragraphs, write_indexed_text,
        detect_comment_headers, extract_full_comments, detect_is_chinese,
        create_response_skeleton, create_supplementary_experiments_skeleton,
        create_chinese_checklist_skeleton, create_extra_issues_skeleton,
    )
    from format_tokenizer import extract_segments, save_segments, strip_tokens
    from config import COMMENTS_MODE

    print(f"\n{'='*65}")
    print(f"  COMMENTS 模式 — 意见驱动的稿件修改")
    print(f"{'='*65}")

    # C0: 统计验证前置（仅当 --stats-data 提供时执行）
    stats_check_items = []
    if stats_data_path:
        print(f"\n[C0] 统计验证前置")
        _, stats_check_items = step0_stats_validation(
            doc_path, stats_data_path, output_dir, base_name
        )
    else:
        print(f"\n[C0] 统计验证前置已跳过（未提供 --stats-data）")

    # C1: revision_fastpack 生成骨架文件 + 基线 + 段对象
    print(f"\n[C1] 生成基线与骨架文件")
    baseline_path = os.path.join(output_dir, f"{base_name}_baseline_accepted.docx")
    baseline_path, revision_count, baseline_status = create_accepted_baseline(
        doc_path, baseline_path
    )
    print(f"  基线: {os.path.basename(baseline_path)} ({baseline_status})")

    # 提取段对象
    segments, source_stats = extract_segments(baseline_path)
    segments_file = os.path.join(output_dir, "manuscript_segments.json")
    save_segments(segments, source_stats, segments_file)
    is_chinese = source_stats.get("is_chinese", detect_is_chinese(
        [strip_tokens(s.get("source_text", "")) for s in segments]
    ))
    print(f"  段落数: {len(segments)}, 语言: {'中文' if is_chinese else '英文'}")

    # 生成骨架文件
    checklist_path = os.path.join(output_dir, COMMENTS_MODE["author_checklist_file"])
    create_chinese_checklist_skeleton(checklist_path)

    response_skeleton_path = os.path.join(output_dir, COMMENTS_MODE["response_file"])
    comments_paragraphs = visible_paragraphs(comments_path)
    comments_text_file = Path(os.path.join(output_dir, "review_comments_indexed.txt"))
    write_indexed_text(comments_paragraphs, comments_text_file)
    comment_headers = detect_comment_headers(comments_paragraphs)
    create_response_skeleton(comment_headers, response_skeleton_path, is_chinese=is_chinese)

    supp_skeleton_path = os.path.join(output_dir, COMMENTS_MODE["supplementary_file"])
    create_supplementary_experiments_skeleton(comment_headers, supp_skeleton_path)

    extra_issues_skeleton_path = os.path.join(output_dir, COMMENTS_MODE["extra_issues_file"])
    create_extra_issues_skeleton(extra_issues_skeleton_path)

    # C2: 解析审稿意见
    print(f"\n[C2] 解析审稿意见")
    comments = parse_reviewer_comments(comments_path)
    print(f"  解析到 {len(comments)} 条意见")
    for c in comments:
        print(f"    {c.comment_id}: {c.full_text[:60]}...")

    # C3: 生成/注入 comment-action map
    print(f"\n[C3] 生成意见修改方案（comment-action map）")
    action_map_path = os.path.join(output_dir, COMMENTS_MODE["comment_action_map_file"])

    if comment_analysis_results_path and os.path.isfile(comment_analysis_results_path):
        # 从外部文件加载 LLM 意见分析结果
        print(f"  从外部文件加载意见分析结果: {comment_analysis_results_path}")
        actions = load_comment_action_map(comment_analysis_results_path)
        print(f"  加载 {len(actions)} 条意见修改方案")
    else:
        # 生成 LLM 提示词
        prompt = build_comment_analysis_prompt(comments, segments, is_chinese)
        prompt_path = os.path.join(output_dir, f"{base_name}_prompt_comment_analysis.txt")
        with open(prompt_path, "w", encoding="utf-8") as f:
            f.write(prompt)
        print(f"  意见分析提示词已生成: {os.path.basename(prompt_path)}")
        print(f"  ⚠ LLM意见分析结果需手动注入或下次运行时提供 --comment-analysis-results 参数")

        # 生成降级 actions（全部标记为 author_verification_needed）
        actions = []
        for c in comments:
            actions.append(CommentAction(
                comment_id=c.comment_id,
                reviewer_concern=c.full_text[:100],
                section_affected="",
                response_status="author_verification_needed",
                response_text_cn=f"感谢审稿人的意见。该意见需要作者进一步核实后答复。",
                response_text_en="We thank the reviewer for this comment. This item requires further verification by the author.",
                author_check_item=f"意见 {c.comment_id} 需作者核实后答复",
            ))

    # 保存 comment-action map
    save_comment_action_map(actions, action_map_path)

    # 统计 response_status 分布
    status_counts = {}
    for a in actions:
        status_counts[a.response_status] = status_counts.get(a.response_status, 0) + 1
    print(f"  意见状态分布: {status_counts}")

    # C4: 转换为修订指令 → Track Changes 修订
    print(f"\n[C4] 应用 Track Changes 修订")
    revision_items = comment_actions_to_revision_items(actions)
    print(f"  可自动修改: {len(revision_items)} 条")

    tracked_path = os.path.join(output_dir, f"{base_name}_tracked.docx")
    if revision_items:
        applied, failed = apply_revisions(baseline_path, revision_items, tracked_path)
    else:
        # 无可自动修改的条目，直接复制基线
        import shutil
        shutil.copy2(baseline_path, tracked_path)
        applied, failed = [], []
        print(f"  无可自动修改的条目，tracked = 基线副本")

    # C5: 格式保留管线（4a-4h）
    print(f"\n[C5] 格式保留管线（润色与质检）")
    # 构建简易 plan 供 step4_polish 使用
    plan = {
        "revision_items": revision_items,
        "manual_items": [a.to_dict() for a in actions
                         if a.response_status in ("author_verification_needed", "new_data_experiment_needed")],
    }
    doc_analysis = analyze_document_structure(baseline_path)
    result = step4_polish(
        baseline_path, tracked_path, applied, failed, plan,
        doc_analysis, is_chinese, output_dir, base_name,
        no_polish=no_polish, no_quality=no_quality,
        no_academic_review=no_academic_review,
        no_quality_gates=no_quality_gates,
        polish_results_path=None,
        academic_review_results_path=academic_review_results_path,
    )

    # C6: 填充 Response_to_Reviewers.docx
    print(f"\n[C6] 填充答复文档")
    fill_response_document(
        response_skeleton_path, actions, is_chinese, response_skeleton_path
    )

    # C7: 填充 未能解决或需要我核对.docx
    print(f"\n[C7] 填充未能解决清单")
    fill_author_checklist(checklist_path, actions, checklist_path,
                          extra_check_items=stats_check_items)

    # C8: 填充 补充实验方案.docx
    print(f"\n[C8] 填充补充实验方案")
    fill_supplementary_experiments(supp_skeleton_path, actions, supp_skeleton_path)

    # C9: 运行额外问题检查 → 填充 额外问题清单.docx
    print(f"\n[C9] 额外问题检查")
    if not no_llm:
        extra_issues, _, _, _ = step1_review(
            baseline_path, output_dir, base_name,
            no_llm=no_llm,
        )
    else:
        extra_issues, _, _, _ = step1_review(
            baseline_path, output_dir, base_name,
            no_llm=True,
        )
    fill_extra_issues(extra_issues_skeleton_path, extra_issues, is_chinese, extra_issues_skeleton_path)

    return {
        "clean_path": result["clean_path"],
        "tracked_path": result["tracked_path"],
        "response_path": response_skeleton_path,
        "checklist_path": checklist_path,
        "supplementary_path": supp_skeleton_path,
        "extra_issues_path": extra_issues_skeleton_path,
        "action_map_path": action_map_path,
        "quality_score": result["quality_score"],
        "quality_grade": result["quality_grade"],
        "quality_gate_passed": result.get("quality_gate_passed"),
        "quality_gate_blocking": result.get("quality_gate_blocking", 0),
        "quality_gate_review": result.get("quality_gate_review", 0),
        "comment_count": len(comments),
        "revision_applied": len(applied),
        "revision_failed": len(failed),
        "status_counts": status_counts,
    }


# ============================================================================
# 主流程
# ============================================================================

def main():
    print_banner()
    start_ts = time.perf_counter()
    args = parse_args()

    # 验证输入
    try:
        doc_path = _ensure_docx(args.doc_path)
    except (ValueError, FileNotFoundError) as e:
        print(f"[错误] {e}")
        sys.exit(1)

    output_dir = args.output
    os.makedirs(output_dir, exist_ok=True)
    base_name = _get_base_name(doc_path)

    print(f"  输入文档: {doc_path}")
    print(f"  输出目录: {os.path.abspath(output_dir)}")

    # .docx 完整性预检
    integrity_warnings = _validate_docx_integrity(doc_path)
    if integrity_warnings:
        print(f"\n  ⚠ 文档完整性预检警告:")
        for w in integrity_warnings:
            print(f"    - {w}")
        # 保存警告到文件
        warnings_path = os.path.join(output_dir, f"{base_name}_integrity_warnings.txt")
        with open(warnings_path, "w", encoding="utf-8") as f:
            f.write("\n".join(integrity_warnings))
        print(f"    警告已保存: {os.path.basename(warnings_path)}")

    # 模式检测
    comments_path = None
    if args.comments:
        try:
            comments_path = _ensure_docx(args.comments)
        except (ValueError, FileNotFoundError) as e:
            print(f"[错误] 修改意见文件: {e}")
            sys.exit(1)

    mode = args.mode
    if mode == "auto":
        mode = "comments" if comments_path else "check"
    if mode == "comments" and not comments_path:
        print(f"[错误] comments 模式需要 --comments 文件")
        sys.exit(1)
    if mode == "check" and comments_path:
        comments_path = None  # check 模式忽略意见文件

    print(f"  运行模式: {mode}")

    if mode == "comments":
        # COMMENTS 模式
        result = run_comments_mode(
            doc_path, comments_path, output_dir, base_name,
            no_llm=args.no_llm,
            no_polish=args.no_polish,
            no_quality=args.no_quality,
            no_academic_review=args.no_academic_review,
            no_quality_gates=args.no_quality_gates,
            comment_analysis_results_path=args.comment_analysis_results,
            academic_review_results_path=args.academic_review_results,
            stats_data_path=args.stats_data,
        )

        elapsed = time.perf_counter() - start_ts
        print(f"\n{'='*65}")
        print(f"  COMMENTS 模式执行完成 — 输出文件汇总")
        print(f"{'='*65}")

        files = [
            ("1. 答复意见", result["response_path"]),
            ("2. 带修订标记版", result["tracked_path"]),
            ("3. 纯洁版", result["clean_path"]),
            ("4. 未能解决或需要我核对", result["checklist_path"]),
            ("5. 补充实验方案", result["supplementary_path"]),
            ("6. 额外问题清单", result["extra_issues_path"]),
            ("7. 意见修改方案(JSON)", result["action_map_path"]),
        ]

        for label, path in files:
            if path and os.path.exists(path):
                size = os.path.getsize(path) // 1024
                print(f"  ✓ {label}: {os.path.basename(path)} ({size}KB)")
            elif path:
                print(f"  ✗ {label}: {os.path.basename(path)} [未生成]")

        print(f"\n  意见总数: {result['comment_count']}")
        print(f"  状态分布: {result['status_counts']}")
        print(f"  修订应用: {result['revision_applied']} 条, 失败: {result['revision_failed']} 条")
        print(f"  质量评分: {result['quality_score']}/100  等级: {result['quality_grade']}")
        if result.get("quality_gate_passed") is not None:
            gate_status = "通过" if result["quality_gate_passed"] else "未通过"
            print(f"  质量门: {gate_status} (阻断 {result['quality_gate_blocking']}, 审阅 {result['quality_gate_review']})")
        print(f"  总耗时: {elapsed:.2f} 秒")
        print(f"{'='*65}")
        return 0

    # CHECK 模式（原有逻辑）
    # C0: 统计验证前置（仅当 --stats-data 提供时执行）
    stats_check_items = []
    if args.stats_data:
        _, stats_check_items = step0_stats_validation(
            doc_path, args.stats_data, output_dir, base_name
        )

    # Step 1: 八维度审稿
    issues, scores, doc_analysis, is_chinese = step1_review(
        doc_path, output_dir, base_name,
        no_llm=args.no_llm,
        llm_results_path=args.llm_results,
    )

    if args.review_only:
        print(f"\n{'='*65}")
        print(f"  审稿完成（--review-only模式，不执行修订）")
        print(f"{'='*65}")
        elapsed = time.perf_counter() - start_ts
        print(f"  总耗时：{elapsed:.2f} 秒")
        return 0

    # Step 2: 修订计划生成
    plan = step2_plan(issues, doc_analysis, output_dir, base_name)

    # Step 3: Track Changes修订
    applied, failed, tracked_path = step3_revise(
        doc_path, plan, output_dir, base_name
    )

    # Step 4: 全文检查与语言润色
    result = step4_polish(
        doc_path, tracked_path, applied, failed, plan,
        doc_analysis, is_chinese, output_dir, base_name,
        no_polish=args.no_polish, no_quality=args.no_quality,
        no_academic_review=args.no_academic_review,
        no_quality_gates=args.no_quality_gates,
        polish_results_path=args.polish_results,
        academic_review_results_path=args.academic_review_results,
    )

    # 最终汇总
    elapsed = time.perf_counter() - start_ts
    print(f"\n{'='*65}")
    print(f"  执行完成 — 输出文件汇总")
    print(f"{'='*65}")

    files = [
        ("1. 问题清单", _output_path(output_dir, base_name, OUTPUT["problems_suffix"], "docx")),
        ("2. 带修订标记版", result["tracked_path"]),
        ("3. 纯洁版", result["clean_path"]),
        ("4. 修改摘要", result["summary_path"]),
    ]

    for label, path in files:
        if path and os.path.exists(path):
            size = os.path.getsize(path) // 1024
            print(f"  ✓ {label}: {os.path.basename(path)} ({size}KB)")
        elif path:
            print(f"  ✗ {label}: {os.path.basename(path)} [未生成]")

    print(f"\n  质量评分：{result['quality_score']}/100  等级：{result['quality_grade']}")
    if result.get("quality_gate_passed") is not None:
        gate_status = "通过" if result["quality_gate_passed"] else "未通过"
        print(f"  质量门：{gate_status} (阻断 {result['quality_gate_blocking']}, 审阅 {result['quality_gate_review']})")
    if result.get("academic_review_applied", 0) > 0:
        print(f"  学术审阅：{result['academic_review_applied']} 个段落已润色")
    print(f"  总耗时：{elapsed:.2f} 秒")
    print(f"{'='*65}")

    return 0


if __name__ == "__main__":
    sys.exit(main())
