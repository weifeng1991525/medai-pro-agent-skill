#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
pipeline.py — 论文写作机械管线模块（Agent 驱动架构 v3）

职责：
  提供论文写作流程中的机械任务编排，不包含任何 LLM/AI 调用。
  AI 任务（图分析、分节写作、翻译、八维度审查）由 Agent 自身能力完成，
  本模块仅负责：
    - 文献检索与缓存（PubMed 真实 API）
    - author-year 引用处理（[PMID:xxx] → (Author, Year)）
    - 参考文献列表生成（按字母序）
    - docx 构建（含原始图片嵌入）
    - 正则 QC 检查
    - XLSX / NBIB 导出
    - 最终打包

与原 paper_writer.py 的区别：
  - 移除了 run_paper_pipeline()（LLM 编排主流程）
  - 移除了 _polish_sections_with_qc() / _polish_single_section()（LLM 润色）
  - 移除了 anthropic / call_claude / make_llm_client 依赖
  - 引用处理改为 author-year 格式（citation_utils）
  - docx 构建传递 figure_paths 嵌入原始图片
  - 新增 run_mechanical_pipeline() 入口（供 Mock 测试与 Agent 调用）

关键函数：
  - run_mechanical_pipeline(): 机械管线入口（文献→引用→docx→QC→打包）
  - _load_or_search_literature(): 文献缓存加载/检索
  - _export_references_xlsx(): 参考文献表导出（字母序）
  - _package_output(): 最终打包
  - _save_section(): 章节保存工具
"""

import os
import sys
import json
import zipfile
import re
from typing import List, Optional, Dict, Tuple

try:
    from openpyxl import Workbook
except Exception:
    Workbook = None

# 添加当前目录到路径
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from citation_utils import (
    process_all_citations,
    generate_reference_list_author_year,
    generate_reference_list_en_author_year,
    validate_author_year_consistency,
    sort_references_alphabetical,
    normalize_pmid_citations,
)
from figure_tools import (
    FigureResult,
    get_combined_results_summary,
    get_all_methods,
    load_figure_results,
    save_figure_results,
)
from text_utils import (
    load_prompts,
    save_section,
    load_section,
    search_literature_for_intro,
    search_literature_for_discussion,
    serialize_literature_cache,
    deserialize_literature_cache,
    detect_research_type,
    parse_abstract_and_keywords,
    parse_title,
    normalize_pmid_citations as text_normalize_pmid,
)
from docx_builder import build_from_sections
from paper_checker import run_full_qc
from pubmed_api import Literature, generate_nbib


# ============================================================================
# 机械管线入口
# ============================================================================

def run_mechanical_pipeline(
    figure_paths: List[str],
    output_dir: str,
    resources_dir: str,
    figures: List[FigureResult],
    sections: Dict[str, str],
    need_english: bool = True,
    force_regen: bool = False,
    max_lit_per_query: int = 15
) -> str:
    """
    运行机械管线（不含 AI 任务）。

    本函数假设 Agent 已完成以下 AI 任务并提供了结果：
      - 图分析（figures: List[FigureResult]）
      - 各节中文写作（sections dict 含 introduction_cn, methods_cn,
        results_cn, discussion_cn, abstract_cn, abstract_en,
        keywords_cn, keywords_en, title_cn, title_en）
      - 英文翻译（如 need_english=True，sections 含 introduction_en 等）

    机械管线负责：
      1. 保存各节文本到 sections/ 目录
      2. 文献检索（引言池 + 讨论池，PubMed 真实 API）
      3. author-year 引用处理（[PMID:xxx] → (Author, Year)）
      4. 参考文献列表生成（按字母序）
      5. docx 构建（含原始图片嵌入）
      6. 正则 QC 检查
      7. XLSX / NBIB 导出
      8. 最终打包

    参数：
        figure_paths: 原始图片路径列表（用于 docx 嵌入）
        output_dir: 输出目录
        resources_dir: 资源目录（含 prompts.txt, knowledge.txt）
        figures: Agent 完成的图分析结果
        sections: Agent 完成的各节文本字典
        need_english: 是否生成英文稿
        force_regen: 是否强制重新检索文献（忽略缓存）
        max_lit_per_query: 每个PubMed查询的最大文献数

    返回：
        最终 ZIP 文件路径
    """
    os.makedirs(output_dir, exist_ok=True)
    sections_dir = os.path.join(output_dir, "sections")
    os.makedirs(sections_dir, exist_ok=True)

    # =========================================================================
    print("\n" + "=" * 60)
    print("Step M1: 保存图分析结果与各节文本")
    print("=" * 60)

    # 保存图分析缓存
    save_figure_results(figures, output_dir, figure_paths)

    results_summary = get_combined_results_summary(figures)

    # 保存结果摘要
    summary_path = os.path.join(sections_dir, "results_summary.txt")
    with open(summary_path, 'w', encoding='utf-8') as f:
        f.write(results_summary)

    # 保存各节中文文本
    for key, filename in [
        ("introduction_cn", "introduction_cn.txt"),
        ("methods_cn", "methods_cn.txt"),
        ("results_cn", "results_cn.txt"),
        ("discussion_cn", "discussion_cn.txt"),
        ("abstract_cn", "abstract_cn.txt"),
        ("abstract_en", "abstract_en.txt"),
        ("keywords_cn", "keywords_cn.txt"),
        ("keywords_en", "keywords_en.txt"),
    ]:
        content = sections.get(key, "")
        if content:
            save_section(sections_dir, filename, content)

    # 保存题目（兼容 title / title_cn / title_en 三种键名）
    title_content = sections.get("title") or sections.get("title_cn") or ""
    if title_content:
        save_section(sections_dir, "title.txt", title_content)
    title_en_content = sections.get("title_en") or ""
    if title_en_content:
        save_section(sections_dir, "title_en.txt", title_en_content)

    # 保存英文翻译（如有）
    if need_english:
        for key, filename in [
            ("introduction_en", "introduction_en.txt"),
            ("methods_en", "methods_en.txt"),
            ("results_en", "results_en.txt"),
            ("discussion_en", "discussion_en.txt"),
        ]:
            content = sections.get(key, "")
            if content:
                save_section(sections_dir, filename, content)

    # =========================================================================
    print("\n" + "=" * 60)
    print("Step M2: 检索文献（引言池 + 讨论池）")
    print("=" * 60)

    intro_lit_cache = os.path.join(output_dir, "literature_intro_cache.json")
    intro_lit_text, intro_all_lits, intro_pmid_to_lit = _load_or_search_literature(
        intro_lit_cache, force_regen,
        lambda: search_literature_for_intro(results_summary, max_per_query=max_lit_per_query)
    )
    print(f"  引言文献池: {len(intro_all_lits)} 篇")

    disc_lit_cache = os.path.join(output_dir, "literature_disc_cache.json")
    intro_pmids_set = set(intro_pmid_to_lit.keys())
    disc_lit_text, disc_all_lits, disc_pmid_to_lit = _load_or_search_literature(
        disc_lit_cache, force_regen,
        lambda: search_literature_for_discussion(results_summary, intro_pmids_set,
                                                  max_per_query=max_lit_per_query)
    )
    print(f"  讨论文献池: {len(disc_all_lits)} 篇")

    # 合并全局文献池
    all_pmid_to_lit = {**intro_pmid_to_lit, **disc_pmid_to_lit}
    print(f"  全局文献池: {len(all_pmid_to_lit)} 篇（去重后）")

    # =========================================================================
    print("\n" + "=" * 60)
    print("Step M3: author-year 引用处理")
    print("=" * 60)

    # 收集含 [PMID:xxx] 的各节文本
    raw_texts = {
        "introduction": sections.get("introduction_cn", ""),
        "methods": sections.get("methods_cn", ""),
        "results": sections.get("results_cn", ""),
        "discussion": sections.get("discussion_cn", ""),
    }

    # 处理全文引用：[PMID:xxx] → (Author, Year)
    processed_texts, pmid_to_citation, sorted_cited_lits = process_all_citations(
        raw_texts, all_pmid_to_lit
    )

    print(f"  全文共引用 {len(sorted_cited_lits)} 篇文献")

    # 统计引言和讨论各自的引用数
    intro_pmids_cited = set(re.findall(r'\[PMID:(\d+)\]',
                                       normalize_pmid_citations(raw_texts["introduction"])))
    intro_pmids_cited &= set(all_pmid_to_lit.keys())
    disc_pmids_cited = set(re.findall(r'\[PMID:(\d+)\]',
                                      normalize_pmid_citations(raw_texts["discussion"])))
    disc_pmids_cited &= set(all_pmid_to_lit.keys())
    print(f"  引言引用: {len(intro_pmids_cited)} 篇，讨论引用: {len(disc_pmids_cited)} 篇")

    # 降级处理：正文无引用时使用全部检索文献
    no_citations_in_text = False
    if not sorted_cited_lits:
        print("  ⚠️ 未找到[PMID:xxx]引用，降级：使用全部检索文献生成参考文献列表")
        no_citations_in_text = True
        all_lits_ordered = list(intro_all_lits) + [
            l for l in disc_all_lits if l.pmid not in {x.pmid for x in intro_all_lits}
        ]
        sorted_cited_lits = sort_references_alphabetical(all_lits_ordered[:30])

    # 保存处理后的各节文本
    for key, filename in [
        ("introduction", "introduction_cn.txt"),
        ("methods", "methods_cn.txt"),
        ("results", "results_cn.txt"),
        ("discussion", "discussion_cn.txt"),
    ]:
        save_section(sections_dir, filename, processed_texts.get(key, ""))

    # 生成参考文献列表（按字母序，无编号）
    ref_list_cn = generate_reference_list_author_year(sorted_cited_lits, pmid_to_citation)
    ref_list_en = generate_reference_list_en_author_year(sorted_cited_lits, pmid_to_citation)
    save_section(sections_dir, "references_cn.txt", ref_list_cn)
    save_section(sections_dir, "references_en.txt", ref_list_en)

    # author-year 一致性校验（非降级模式）
    if not no_citations_in_text:
        consistency_issues = validate_author_year_consistency(
            [processed_texts.get(k, "") for k in ["introduction", "methods", "results", "discussion"]],
            pmid_to_citation
        )
        if consistency_issues:
            print(f"  ⚠️ 引用一致性校验发现 {len(consistency_issues)} 个问题:")
            for issue in consistency_issues:
                print(f"    - {issue}")
        else:
            print("  ✅ 引用一致性校验通过")

    # =========================================================================
    print("\n" + "=" * 60)
    print("Step M4: 正则 QC 检查")
    print("=" * 60)

    abstract_cn = sections.get("abstract_cn", "")
    introduction_cn = processed_texts.get("introduction", "")
    methods_cn = processed_texts.get("methods", "")
    results_cn = processed_texts.get("results", "")
    discussion_cn = processed_texts.get("discussion", "")

    qc_report = run_full_qc(
        abstract_cn=abstract_cn,
        introduction_cn=introduction_cn,
        methods_cn=methods_cn,
        results_cn=results_cn,
        discussion_cn=discussion_cn,
        references_text=ref_list_cn,
        num_figures=len(figures),
        output_dir=output_dir
    )

    # 降级模式警告写入 QC 报告
    qc_warnings = []
    if no_citations_in_text:
        qc_warnings.append(
            "- 🔴 **正文未检测到任何 [PMID:xxx] 引用**：已降级使用全部检索文献生成参考文献列表，"
            "正文与参考文献未建立对应关系，需人工补充引用。"
        )
    failed_figs = [f.fig_num for f in figures if "分析失败" in f.fig_title_cn]
    if failed_figs:
        qc_warnings.append(
            f"- 🔴 **图 {failed_figs} 分析失败**（使用占位结果）："
            f"相关结果描述、方法推导与摘要内容不可靠，请检查图片后重新分析。"
        )
    if qc_warnings:
        qc_path = os.path.join(output_dir, "qc_report.md")
        try:
            with open(qc_path, 'a', encoding='utf-8') as f:
                f.write("\n\n## ⚠️ 流程级警告（需人工处理）\n\n" + "\n".join(qc_warnings) + "\n")
            print(f"  ⚠️ {len(qc_warnings)} 条流程级警告已写入 QC 报告")
        except OSError as e:
            print(f"  ⚠️ QC 报告追加警告失败: {e}")

    # =========================================================================
    print("\n" + "=" * 60)
    print("Step M5: 构建 Word 文档（含原始图片嵌入）")
    print("=" * 60)

    title_cn = sections.get("title_cn", "")
    title_en = sections.get("title_en", "")
    abstract_en = sections.get("abstract_en", "")
    keywords_cn = sections.get("keywords_cn", "")
    keywords_en = sections.get("keywords_en", "")

    cn_path, en_path = build_from_sections(
        sections_dir=sections_dir,
        output_dir=output_dir,
        figures=figures,
        cited_lits=sorted_cited_lits,
        title_cn=title_cn,
        title_en=title_en,
        abstract_cn=abstract_cn,
        abstract_en=abstract_en,
        keywords_cn=keywords_cn,
        keywords_en=keywords_en,
        need_english=need_english,
        figure_paths=figure_paths
    )

    # =========================================================================
    print("\n" + "=" * 60)
    print("Step M6: 导出参考文献 XLSX 和 NBIB")
    print("=" * 60)

    refs_xlsx_path = _export_references_xlsx(sorted_cited_lits, output_dir)
    print(f"  ✅ XLSX文件已保存: {refs_xlsx_path} ({len(sorted_cited_lits)} 篇文献)")

    nbib_content = generate_nbib(sorted_cited_lits)
    nbib_path = os.path.join(output_dir, "references.nbib")
    with open(nbib_path, 'w', encoding='utf-8') as f:
        f.write(nbib_content)
    print(f"  ✅ NBIB文件已保存: {nbib_path} ({len(sorted_cited_lits)} 篇文献)")

    # =========================================================================
    print("\n" + "=" * 60)
    print("Step M7: 打包输出")
    print("=" * 60)

    zip_path = _package_output(
        output_dir, cn_path, en_path, refs_xlsx_path, nbib_path, need_english
    )

    # =========================================================================
    print(f"\n✅ 机械管线完成！")
    print(f"   输出文件: {zip_path}")
    print(f"   中文稿件: {cn_path}")
    if en_path:
        print(f"   英文稿件: {en_path}")
    print(f"   参考文献表: {refs_xlsx_path} ({len(sorted_cited_lits)} 篇)")
    print(f"   参考文献: {nbib_path} ({len(sorted_cited_lits)} 篇)")
    print(f"   QC报告: {os.path.join(output_dir, 'qc_report.md')}")

    # 引用统计
    print(f"\n📊 引用统计:")
    print(f"   全文总引用: {len(sorted_cited_lits)} 篇")
    print(f"   引言引用: {len(intro_pmids_cited)} 篇")
    print(f"   讨论引用: {len(disc_pmids_cited)} 篇")
    if len(sorted_cited_lits) < 25:
        print(f"   ⚠️ 警告：全文引用不足25篇（当前{len(sorted_cited_lits)}篇），"
              f"建议增加 --max-lit 参数或补充文献检索")

    return zip_path


# ============================================================================
# 辅助函数
# ============================================================================

def _load_or_search_literature(
    cache_path: str,
    force_regen: bool,
    search_fn
) -> Tuple[str, List[Literature], Dict[str, Literature]]:
    """加载文献缓存或重新检索。

    使用 text_utils 的序列化/反序列化工具确保缓存格式一致。
    """
    if not force_regen and os.path.exists(cache_path):
        print("  ✅ 加载文献缓存")
        with open(cache_path, 'r', encoding='utf-8') as f:
            cache_data = json.load(f)
        lit_text, all_lits, pmid_to_lit = deserialize_literature_cache(cache_data)
        print(f"  共 {len(all_lits)} 篇文献")
        return lit_text, all_lits, pmid_to_lit

    lit_text, all_lits, pmid_to_lit = search_fn()

    # 缓存文献
    cache_data = serialize_literature_cache(lit_text, pmid_to_lit)
    with open(cache_path, 'w', encoding='utf-8') as f:
        json.dump(cache_data, f, ensure_ascii=False, indent=2)

    return lit_text, all_lits, pmid_to_lit


def _export_references_xlsx(cited_lits: List[Literature], output_dir: str) -> str:
    """导出参考文献表（XLSX）：按字母序排列，包含PMID、作者、题目等关键信息。

    v3 更新：按第一作者姓氏字母序排列（不再按编号顺序）。
    """
    if Workbook is None:
        raise RuntimeError("缺少依赖 openpyxl，无法导出 references.xlsx")

    xlsx_path = os.path.join(output_dir, "references.xlsx")
    wb = Workbook()
    ws = wb.active
    ws.title = "References"
    ws.append([
        "No.",
        "PMID",
        "Authors",
        "Title",
        "Journal",
        "Year",
        "Volume",
        "Issue",
        "Pages",
        "DOI",
        "Language",
        "Publication Type"
    ])

    # 按字母序排列
    sorted_lits = sort_references_alphabetical(cited_lits)

    for i, lit in enumerate(sorted_lits, 1):
        ws.append([
            i,
            lit.pmid,
            lit.authors,
            lit.title,
            lit.journal_abbrev or lit.journal,
            lit.year,
            lit.volume,
            lit.issue,
            lit.pages,
            lit.doi,
            lit.language,
            "; ".join(lit.pub_type) if lit.pub_type else ""
        ])

    # 列宽自适应（按内容长度，限制在 8-60 字符）
    for col_cells in ws.columns:
        max_len = 0
        col_letter = col_cells[0].column_letter
        for cell in col_cells:
            try:
                val = str(cell.value) if cell.value is not None else ""
                # 中文按 2 字符宽估算
                width = sum(2 if ord(ch) > 127 else 1 for ch in val)
                max_len = max(max_len, width)
            except Exception:
                pass
        ws.column_dimensions[col_letter].width = min(max(max_len + 2, 8), 60)

    wb.save(xlsx_path)
    return xlsx_path


def _package_output(
    output_dir: str,
    cn_path: str,
    en_path: Optional[str],
    refs_xlsx_path: str,
    nbib_path: str,
    need_english: bool
) -> str:
    """打包所有输出文件为ZIP"""
    zip_path = os.path.join(output_dir, "paper_output.zip")

    with zipfile.ZipFile(zip_path, 'w', zipfile.ZIP_DEFLATED) as zf:
        # 主要文档
        if os.path.exists(cn_path):
            zf.write(cn_path, "paper_cn.docx")
        if need_english and en_path and os.path.exists(en_path):
            zf.write(en_path, "paper_en.docx")
        if os.path.exists(refs_xlsx_path):
            zf.write(refs_xlsx_path, "references.xlsx")
        if os.path.exists(nbib_path):
            zf.write(nbib_path, "references.nbib")

        # QC报告
        qc_path = os.path.join(output_dir, "qc_report.md")
        if os.path.exists(qc_path):
            zf.write(qc_path, "qc_report.md")

        # 图分析与文献缓存（便于追溯与复现）
        for cache_name in ["figure_analysis.json",
                           "literature_intro_cache.json",
                           "literature_disc_cache.json"]:
            cache_path = os.path.join(output_dir, cache_name)
            if os.path.exists(cache_path):
                zf.write(cache_path, f"cache/{cache_name}")

        # 各部分文本（供参考）
        sections_dir = os.path.join(output_dir, "sections")
        if os.path.exists(sections_dir):
            for fname in sorted(os.listdir(sections_dir)):
                if fname.endswith('.txt'):
                    fpath = os.path.join(sections_dir, fname)
                    zf.write(fpath, f"sections/{fname}")

    print(f"  ✅ 打包完成: {zip_path}")
    return zip_path


# ============================================================================
# 兼容性函数（供旧测试过渡使用）
# ============================================================================

def _extract_citation_numbers(text: str) -> List[int]:
    """提取正文中的引用编号（支持 [1] / [1,2] / [1-3]）。

    保留用于兼容旧测试。v3 中正文引用为 author-year 格式，
    此函数仅用于检测残留的编号引用。
    """
    nums: List[int] = []
    for token in re.findall(r'\[(\d+(?:[,\-]\d+)*)\]', text):
        parts = token.split(',')
        for part in parts:
            part = part.strip()
            if '-' in part:
                seg = part.split('-', 1)
                if len(seg) == 2 and seg[0].isdigit() and seg[1].isdigit():
                    start, end = int(seg[0]), int(seg[1])
                    if start <= end:
                        nums.extend(list(range(start, end + 1)))
            elif part.isdigit():
                nums.append(int(part))
    return nums
