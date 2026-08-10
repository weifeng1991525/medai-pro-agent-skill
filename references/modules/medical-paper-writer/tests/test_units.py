#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
test_units.py — medical-paper-writer-v2 单元测试（v3 Agent 驱动架构）

覆盖：
  - citation_utils: author-year 映射/格式替换/字母排序/一致性校验
  - text_utils: PMID 处理、关键词提取、研究类型判别、缓存序列化
  - figure_tools: FigureResult 数据结构、缓存兼容、方法汇总
  - docx_builder: docx 构建（英文图题、声明、基因斜体、图片嵌入）
  - paper_checker: QC 各检查项（含 author-year 格式检查、引用数量检查）
  - pipeline: XLSX 导出（字母序）、引用编号提取
  - pubmed_api: NBIB 生成、空查询防御
  - run_paper: 自然排序
  - 空缓存防御
"""

import os
import sys
import json
import re
import tempfile
import shutil

import pytest

# 将技能包根目录加入路径
SKILL_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, SKILL_DIR)

from pubmed_api import Literature, generate_nbib, search_pubmed
from citation_utils import (
    build_author_year_map,
    apply_author_year_citations,
    sort_references_alphabetical,
    generate_reference_list_author_year,
    generate_reference_list_en_author_year,
    format_inline_citation,
    get_first_two_authors,
    get_author_count,
    process_all_citations,
    validate_author_year_consistency,
    extract_author_year_citations,
    normalize_pmid_citations,
    PMID_PATTERN as CITATION_PMID_PATTERN,
)
from text_utils import (
    normalize_pmid_citations,
    detect_research_type,
    _extract_keywords_from_results,
    load_or_generate,
    save_section,
    load_section,
    search_literature_for_intro,
    search_literature_for_discussion,
    serialize_literature_cache,
    deserialize_literature_cache,
    parse_abstract_and_keywords,
    parse_title,
    PMID_PATTERN,
)
from paper_checker import (
    check_abstract_length, check_abbreviations, check_figure_citations,
    check_unit_format, check_citation_continuity, check_citation_count,
    check_reference_completeness, check_statistical_notation,
    check_methods_reagents, check_ethics_statement, run_full_qc,
)
from figure_tools import FigureResult, get_all_methods, get_combined_results_summary, create_figure_result
from docx_builder import build_paper_docx, _parse_results_sections, GENE_ITALIC_EXCLUDE
from run_paper import _natural_sort_key


# ============================================================================
# 工具函数
# ============================================================================

def make_lit(pmid="35101585", title="Test title", authors="Zhang Y; Li W; Wang X",
             year="2023", journal="J Clin Oncol", journal_abbrev="J Clin Oncol",
             volume="41", issue="5", pages="100-110", doi="10.1200/JCO.22.00001",
             abstract="This is a test abstract."):
    return Literature(
        pmid=pmid, title=title, authors=authors, year=year,
        journal=journal, journal_abbrev=journal_abbrev,
        volume=volume, issue=issue, pages=pages, doi=doi,
        abstract=abstract,
    )


# ============================================================================
# 1. citation_utils — author-year 引用处理
# ============================================================================

class TestAuthorYearCitations:
    def test_format_inline_single_author(self):
        lit = make_lit(authors="Zhang Y", pmid="111")
        assert format_inline_citation(lit) == "(Zhang, 2023)"

    def test_format_inline_two_authors(self):
        lit = make_lit(authors="Zhang Y; Li W", pmid="111")
        assert format_inline_citation(lit) == "(Zhang, Li, 2023)"

    def test_format_inline_three_plus_authors(self):
        lit = make_lit(authors="Zhang Y; Li W; Wang X; Liu Z", pmid="111")
        assert format_inline_citation(lit) == "(Zhang, Li, et al., 2023)"

    def test_format_inline_with_suffix(self):
        lit = make_lit(authors="Zhang Y; Li W; Wang X", pmid="111")
        assert format_inline_citation(lit, "a") == "(Zhang, Li, et al., 2023a)"

    def test_get_first_two_authors(self):
        lit = make_lit(authors="Zhang Y; Li W; Wang X", pmid="111")
        first, second = get_first_two_authors(lit)
        assert first == "Zhang"
        assert second == "Li"

    def test_get_first_two_authors_single(self):
        lit = make_lit(authors="Zhang Y", pmid="111")
        first, second = get_first_two_authors(lit)
        assert first == "Zhang"
        assert second == ""

    def test_get_author_count(self):
        lit = make_lit(authors="Zhang Y; Li W; Wang X", pmid="111")
        assert get_author_count(lit) == 3

    def test_build_author_year_map_basic(self):
        lits = {
            "111": make_lit("111", authors="Zhang Y; Li W; Wang X"),
            "222": make_lit("222", authors="Smith J; Brown A", year="2022"),
        }
        mapping = build_author_year_map(lits)
        assert mapping["111"] == "(Zhang, Li, et al., 2023)"
        assert mapping["222"] == "(Smith, Brown, 2022)"

    def test_build_author_year_map_same_year_same_author(self):
        """同年同作者多篇应加 a/b 后缀"""
        lits = {
            "111": make_lit("111", authors="Zhang Y; Li W", year="2023"),
            "222": make_lit("222", authors="Zhang Y; Li W", year="2023"),
        }
        mapping = build_author_year_map(lits)
        # 按 PMID 排序分配后缀
        assert mapping["111"] == "(Zhang, Li, 2023a)"
        assert mapping["222"] == "(Zhang, Li, 2023b)"

    def test_apply_author_year_citations(self):
        pmid_to_citation = {"111": "(Zhang, Li, et al., 2023)", "222": "(Smith, 2022)"}
        text = "论点A[PMID:111]论点B[PMID:222]再引[PMID:111]"
        out = apply_author_year_citations(text, pmid_to_citation)
        assert out == "论点A(Zhang, Li, et al., 2023)论点B(Smith, 2022)再引(Zhang, Li, et al., 2023)"

    def test_apply_author_year_citations_removes_invalid(self):
        pmid_to_citation = {"111": "(Zhang, 2023)"}
        text = "论点[PMID:999]结束"
        out = apply_author_year_citations(text, pmid_to_citation)
        assert "[PMID:999]" not in out
        assert "(Zhang, 2023)" not in out  # 无效引用被删除

    def test_apply_author_year_citations_tolerant(self):
        pmid_to_citation = {"111": "(Zhang, 2023)"}
        text = "论点[pmid: 111]结束"
        out = apply_author_year_citations(text, pmid_to_citation)
        assert "(Zhang, 2023)" in out

    def test_sort_references_alphabetical(self):
        lits = [
            make_lit("222", authors="Smith J; Brown A"),
            make_lit("111", authors="Zhang Y; Li W"),
            make_lit("333", authors="Anderson K"),
        ]
        sorted_lits = sort_references_alphabetical(lits)
        assert [l.pmid for l in sorted_lits] == ["333", "222", "111"]

    def test_sort_references_alphabetical_same_author_by_year(self):
        lits = [
            make_lit("222", authors="Zhang Y", year="2024"),
            make_lit("111", authors="Zhang Y", year="2022"),
        ]
        sorted_lits = sort_references_alphabetical(lits)
        assert [l.pmid for l in sorted_lits] == ["111", "222"]

    def test_generate_reference_list_cn(self):
        lits = [make_lit("111"), make_lit("222", title="Second")]
        ref_list = generate_reference_list_author_year(lits)
        assert ref_list.startswith("参考文献")
        assert "PMID: 111" in ref_list or "PMID:111" in ref_list
        # 无编号（v3：不编号）
        assert not re.match(r'^\[1\]', ref_list.split('\n')[1])

    def test_generate_reference_list_en(self):
        lits = [make_lit("111"), make_lit("222", title="Second")]
        ref_list = generate_reference_list_en_author_year(lits)
        assert ref_list.startswith("References")
        assert "PMID: 111" in ref_list or "PMID:111" in ref_list

    def test_process_all_citations(self):
        lits = {
            "111": make_lit("111", authors="Zhang Y; Li W; Wang X"),
            "222": make_lit("222", authors="Smith J", year="2022"),
        }
        texts = {
            "introduction": "引言[PMID:111]内容",
            "methods": "方法",
            "results": "结果",
            "discussion": "讨论[PMID:222]与[PMID:111]",
        }
        processed, pmid_to_citation, sorted_lits = process_all_citations(texts, lits)
        assert "(Zhang, Li, et al., 2023)" in processed["introduction"]
        assert "(Smith, 2022)" in processed["discussion"]
        assert "(Zhang, Li, et al., 2023)" in processed["discussion"]
        assert len(sorted_lits) == 2
        # 按字母序：Smith 在 Zhang 前
        assert sorted_lits[0].pmid == "222"

    def test_extract_author_year_citations(self):
        text = "引用A(Zhang, Li, et al., 2023)和引用B(Smith, 2022)"
        citations = extract_author_year_citations(text)
        assert "(Zhang, Li, et al., 2023)" in citations
        assert "(Smith, 2022)" in citations

    def test_validate_author_year_consistency_ok(self):
        texts = ["引用(Zhang, 2023)和(Smith, 2022)"]
        pmid_to_citation = {"111": "(Zhang, 2023)", "222": "(Smith, 2022)"}
        issues = validate_author_year_consistency(texts, pmid_to_citation)
        assert issues == []

    def test_validate_author_year_consistency_uncited(self):
        texts = ["引用(Zhang, 2023)"]
        pmid_to_citation = {"111": "(Zhang, 2023)", "222": "(Smith, 2022)"}
        issues = validate_author_year_consistency(texts, pmid_to_citation)
        assert any("222" in i for i in issues)

    def test_normalize_pmid_citations_variants(self):
        text = "[pmid:123] [PMID: 456] [PMID：789] [ PMID:101 ] [Pmid:202]"
        out = normalize_pmid_citations(text)
        assert "[PMID:123]" in out
        assert "[PMID:456]" in out
        assert "[PMID:789]" in out
        assert "[PMID:101]" in out
        assert "[PMID:202]" in out

    def test_pmid_pattern_fullwidth_colon(self):
        assert CITATION_PMID_PATTERN.search("[PMID：35101585]").group(1) == "35101585"


# ============================================================================
# 2. text_utils — 关键词提取与研究类型判别
# ============================================================================

class TestKeywords:
    def test_detect_clinical(self):
        s = "本研究纳入357例老年急性髓系白血病患者，采用倾向评分重叠加权，比较1年全因死亡。队列随访。"
        assert detect_research_type(s) == "clinical"

    def test_detect_molecular(self):
        s = "FUT2基因敲低后细胞增殖、迁移和侵袭受抑制，凋亡增加，小鼠异种移植瘤体积减小。"
        assert detect_research_type(s) == "molecular"

    def test_keywords_clinical_aml(self):
        s = "本研究纳入357例老年急性髓系白血病(AML)患者，采用倾向评分重叠加权比较1年全因死亡。"
        kw = _extract_keywords_from_results(s)
        assert kw["research_type"] == "clinical"
        assert kw["disease"] == "acute myeloid leukemia"
        assert "propensity" in kw["mechanism"]
        # AML 不应被当作基因
        assert kw.get("gene", "") != "AML"

    def test_keywords_molecular_gene(self):
        s = "FUT2基因在肝癌细胞中高表达，敲低FUT2抑制细胞增殖并促进凋亡。"
        kw = _extract_keywords_from_results(s)
        assert kw["research_type"] == "molecular"
        assert kw.get("gene") == "FUT2"

    def test_keywords_gene_excludes_stats(self):
        s = "HR为0.65，95%CI为0.50-0.85，SMD<0.1，AML患者OS改善。"
        kw = _extract_keywords_from_results(s)
        assert kw.get("gene", "") not in ("HR", "CI", "SMD", "OS", "AML")


# ============================================================================
# 3. 文献缓存序列化往返
# ============================================================================

class TestLiteratureSerialization:
    def test_asdict_roundtrip(self):
        from dataclasses import asdict
        lit = make_lit("12345")
        lit2 = Literature(**asdict(lit))
        assert lit2.pmid == "12345"
        assert lit2.to_vancouver() == lit.to_vancouver()

    def test_serialize_deserialize_roundtrip(self):
        lit_text = "PMID:111 | Zhang et al., 2023. Test."
        pmid_to_lit = {"111": make_lit("111")}
        cache_data = serialize_literature_cache(lit_text, pmid_to_lit)
        lit_text2, all_lits, pmid_to_lit2 = deserialize_literature_cache(cache_data)
        assert lit_text2 == lit_text
        assert len(all_lits) == 1
        assert pmid_to_lit2["111"].pmid == "111"

    def test_nbib_generation(self):
        nbib = generate_nbib([make_lit("111"), make_lit("222", title="Second title")])
        assert "PMID- 111" in nbib
        assert "PMID- 222" in nbib
        assert "TI  - Second title" in nbib
        assert nbib.count("PMID-") == 2

    def test_search_pubmed_empty_query(self):
        # 空查询防御：不发起请求直接返回 []
        assert search_pubmed("") == []
        assert search_pubmed("   ") == []


# ============================================================================
# 4. FigureResult 与缓存兼容
# ============================================================================

class TestFigureResult:
    def test_new_fields_default(self):
        fig = FigureResult(
            fig_num=1, fig_path="f1.png", fig_title_cn="标题",
            fig_caption_cn="图1. 标题", result_desc_cn="描述",
        )
        assert fig.fig_title_en == ""
        assert fig.fig_caption_en == ""

    def test_old_cache_compatible(self):
        # 旧缓存（无英文图题字段）可正常加载
        old = {
            "fig_num": 2, "fig_path": "f2.png", "fig_title_cn": "标题2",
            "fig_caption_cn": "图2. 标题2", "result_desc_cn": "描述2",
            "sub_figures": ["A", "B"], "methods_hint": ["RT-PCR"],
        }
        known = {k: v for k, v in old.items() if k in FigureResult.__dataclass_fields__}
        fig = FigureResult(**known)
        assert fig.fig_num == 2 and fig.fig_title_en == ""

    def test_get_all_methods_dedup(self):
        figs = [
            FigureResult(1, "a", "t", "c", "d", methods_hint=["RT-PCR", "WB"]),
            FigureResult(2, "b", "t", "c", "d", methods_hint=["WB", "ELISA"]),
        ]
        assert get_all_methods(figs) == ["RT-PCR", "WB", "ELISA"]

    def test_combined_summary(self):
        figs = [FigureResult(1, "a", "标题", "c", "描述")]
        s = get_combined_results_summary(figs)
        assert "图1" in s and "标题" in s and "描述" in s

    def test_create_figure_result(self):
        fig = create_figure_result(
            fig_num=1, fig_path="f1.png", fig_title_cn="标题",
            fig_caption_cn="图1. 标题", result_desc_cn="描述",
            sub_figures=["A", "B"], methods_hint=["RT-PCR"],
            fig_title_en="Title", fig_caption_en="Figure 1. Title"
        )
        assert fig.fig_num == 1
        assert fig.fig_title_en == "Title"
        assert fig.sub_figures == ["A", "B"]


# ============================================================================
# 5. docx 构建
# ============================================================================

class TestDocxBuilder:
    def _build(self, tmp_path, is_english=False, figure_paths=None):
        figs = [FigureResult(
            fig_num=1, fig_path="f1.png", fig_title_cn="中文图题",
            fig_caption_cn="图1. 中文图题\nA：说明。",
            result_desc_cn="描述",
            fig_title_en="English title",
            fig_caption_en="Figure 1. English title\nA: description.",
        )]
        out = tmp_path / ("paper_en.docx" if is_english else "paper_cn.docx")
        build_paper_docx(
            output_path=str(out),
            title="English Title" if is_english else "中文题目",
            abstract="Abstract text." if is_english else "中文摘要。",
            keywords="AML; survival" if is_english else "急性髓系白血病；生存",
            introduction="Introduction (Zhang, 2023)." if is_english else "引言内容(Zhang, 2023)。",
            methods="Methods text." if is_english else "方法内容。",
            results_sections=[("3.1. Results" if is_english else "3.1. 结果",
                               "Result text (Smith, 2022)." if is_english else "结果内容(Smith, 2022)。")],
            figure_captions=figs,
            discussion="Discussion (Wang, 2021)." if is_english else "讨论内容(Wang, 2021)。",
            conclusions="",
            cited_lits=[make_lit("111"), make_lit("222"), make_lit("333")],
            is_english=is_english,
            title_en="English Title" if not is_english else "",
            abstract_en="Abstract text." if not is_english else "",
            keywords_en="AML; survival" if not is_english else "",
            figure_paths=figure_paths,
        )
        return out

    def test_build_cn(self, tmp_path):
        from docx import Document
        out = self._build(tmp_path, is_english=False)
        assert out.exists()
        doc = Document(str(out))
        full = "\n".join(p.text for p in doc.paragraphs)
        assert "中文题目" in full
        assert "English Title" in full  # 中文稿含英文题目区块
        assert "参考文献" in full
        assert "作者贡献" in full and "利益冲突" in full and "数据可用性" in full
        assert "图1. 中文图题" in full

    def test_build_en_uses_english_caption(self, tmp_path):
        from docx import Document
        out = self._build(tmp_path, is_english=True)
        doc = Document(str(out))
        full = "\n".join(p.text for p in doc.paragraphs)
        assert "Figure 1. English title" in full
        assert "图1. 中文图题" not in full
        assert "References" in full
        assert "Author Contributions" in full
        assert "Conflict of Interest" in full
        assert "Data Availability" in full

    def test_author_year_inline_not_superscript(self, tmp_path):
        """v3：author-year 引用为行内格式，不上标"""
        from docx import Document
        out = self._build(tmp_path, is_english=False)
        doc = Document(str(out))
        # 正文引用 (Zhang, 2023) 应为行内格式（非上标）
        for p in doc.paragraphs:
            if "引言内容" in p.text:
                for run in p.runs:
                    if "Zhang" in run.text:
                        assert not run.font.superscript, "author-year 引用不应为上标"

    def test_reference_not_superscript(self, tmp_path):
        from docx import Document
        out = self._build(tmp_path, is_english=False)
        doc = Document(str(out))
        for p in doc.paragraphs:
            # v3：参考文献不以 [数字] 开头
            if "Zhang" in p.text and "Test title" in p.text:
                for run in p.runs:
                    assert not run.font.superscript

    def test_gene_italic_exclude(self, tmp_path):
        from docx import Document
        figs = []
        out = tmp_path / "italic.docx"
        build_paper_docx(
            output_path=str(out), title="T", abstract="A", keywords="K",
            introduction="FUT2基因与AML患者的HR和CI。",
            methods="M", results_sections=[("3.1. R", "NLRP3表达。")],
            figure_captions=figs, discussion="D", conclusions="",
            cited_lits=[make_lit("1")], is_english=False,
        )
        doc = Document(str(out))
        italic_runs = set()
        for p in doc.paragraphs:
            for run in p.runs:
                if run.font.italic:
                    italic_runs.add(run.text)
        # FUT2/NLRP3 斜体；AML/HR/CI 不斜体
        assert "FUT2" in italic_runs
        assert "NLRP3" in italic_runs
        assert "AML" not in italic_runs
        assert "HR" not in italic_runs
        assert "CI" not in italic_runs

    def test_parse_results_sections_no_space(self):
        # 容忍 "3.1.标题" 无空格
        text = "3.1. 第一小节\n内容一\n\n3.2.第二小节\n内容二"
        secs = _parse_results_sections(text)
        assert len(secs) == 2
        assert "第二小节" in secs[1][0]

    def test_figure_embedded_in_docx(self, tmp_path):
        """v3：docx 应嵌入原始图片"""
        from docx import Document
        # 使用技能包内的测试图片
        test_fig = os.path.join(SKILL_DIR, "test_figures", "图1.jpg")
        if not os.path.exists(test_fig):
            pytest.skip("测试图片不存在")
        out = self._build(tmp_path, is_english=False, figure_paths=[test_fig])
        doc = Document(str(out))
        # 检查文档中是否有图片（InlineShape）
        assert len(doc.inline_shapes) > 0, "docx 未嵌入图片"


# ============================================================================
# 6. QC 检查项（含 author-year 格式检查）
# ============================================================================

class TestPaperChecker:
    def test_abstract_length_ok(self):
        assert check_abstract_length("目的：比较治疗。方法：回顾性分析。结果：有差异。结论：个体化。") == []

    def test_abstract_length_over(self):
        long_abs = "目" * 300
        issues = check_abstract_length(long_abs)
        assert len(issues) == 1 and "250" in issues[0].description

    def test_abbrev_halfwidth_parens(self):
        t = "急性髓系白血病(AML)患者357例。AML患者预后差。"
        assert check_abbreviations(t, "测试") == []

    def test_abbrev_fullwidth_parens(self):
        t = "急性髓系白血病（AML）患者357例。"
        assert check_abbreviations(t, "测试") == []

    def test_abbrev_with_digits_detected(self):
        t = "如图1所示，FUT2和NLRP3表达升高。"
        descs = [i.description for i in check_abbreviations(t, "测试")]
        assert any("FUT2" in d for d in descs)
        assert any("NLRP3" in d for d in descs)

    def test_abbrev_chinese_boundary(self):
        t = "结果显示XYZABC表达升高。"
        descs = [i.description for i in check_abbreviations(t, "测试")]
        assert any("XYZABC" in d for d in descs)

    def test_figure_citation_chinese_context(self):
        assert check_figure_citations("如图1所示，结果见图2A。", 2) == []

    def test_figure_citation_no_false_match_fig10(self):
        issues = check_figure_citations("结果见图10。", 1)
        assert len(issues) == 1  # 图1 未被引用

    def test_figure_citation_missing(self):
        issues = check_figure_citations("只有图1。", 3)
        assert len(issues) == 2  # 图2、图3 缺失

    def test_unit_format_decimal_percent(self):
        issues = check_unit_format("The rate was 48.9% in group A.")
        assert any("48.9%" in i.description for i in issues)

    def test_unit_format_chinese_percent_ignored(self):
        issues = check_unit_format("支持治疗组占69.9%，低强度组占54.0%。")
        assert not any("百分号" in i.issue_type for i in issues)

    # v3：author-year 格式检查
    def test_citation_continuity_pmid_residual(self):
        """残留 [PMID:xxx] 应被检测"""
        issues = check_citation_continuity("引用[PMID:123]未转换。")
        assert any("PMID" in i.description for i in issues)

    def test_citation_continuity_numbered_residual(self):
        """残留 [数字] 编号引用应被检测"""
        issues = check_citation_continuity("引用[1]和[2]未转换。")
        assert any("编号" in i.description for i in issues)

    def test_citation_continuity_author_year_ok(self):
        """author-year 格式引用不应误报"""
        assert check_citation_continuity("引用(Zhang, Li, et al., 2023)和(Smith, 2022)。") == []

    def test_citation_continuity_no_author_year_warning(self):
        """长文本中无 author-year 引用应提示"""
        text = "这是一段很长的文本，没有任何引用标记。" * 40  # >500 字符触发阈值
        issues = check_citation_continuity(text)
        assert any("author-year" in i.description or "(Author, Year)" in i.description for i in issues)

    def test_citation_count_sufficient(self):
        """≥25 篇参考文献不应报引用数量不足"""
        refs = "参考文献\n" + "\n".join(
            f"Author{i} Y. Title{i}. J, 2023; 1(1): 1-2. PMID: {i}." for i in range(1, 26)
        )
        assert check_citation_count("正文", refs) == []

    def test_citation_count_insufficient(self):
        """<25 篇参考文献应报引用数量不足"""
        refs = "参考文献\n" + "\n".join(
            f"Author{i} Y. Title{i}. J, 2023; 1(1): 1-2. PMID: {i}." for i in range(1, 21)
        )
        issues = check_citation_count("正文", refs)
        assert len(issues) == 1
        assert "25" in issues[0].description

    def test_reference_electronic_pages(self):
        refs = "Zhang Y, et al. Title. J Clin Oncol, 2023; 41(5): 103607. doi: 10.1200/JCO. PMID: 35101585."
        assert check_reference_completeness(refs) == []

    def test_reference_missing_pages(self):
        refs = "Zhang Y, et al. Title. J Clin Oncol, 2023."
        issues = check_reference_completeness(refs)
        assert len(issues) == 1

    def test_methods_clinical_skips_catalog(self):
        m = "本研究经伦理委员会批准，患者签署知情同意书。回顾性队列研究。使用R 4.3.2软件分析，多重插补(m=20)。" * 3
        issues = check_methods_reagents(m, research_type="clinical")
        assert not any("试剂" in i.issue_type for i in issues)

    def test_methods_clinical_r_software(self):
        m = "回顾性队列研究。所有分析使用R 4.3.2软件完成。多重插补处理缺失数据。" * 3
        issues = check_methods_reagents(m, research_type="clinical")
        assert not any("统计软件" in i.issue_type for i in issues)

    def test_methods_molecular_requires_catalog(self):
        m = "细胞培养用DMEM培养基，RT-PCR检测基因表达。使用SPSS统计分析。" * 8
        issues = check_methods_reagents(m, research_type="molecular")
        assert any("试剂" in i.issue_type for i in issues)

    def test_ethics_informed_consent(self):
        t = "本研究经伦理委员会批准，所有患者签署知情同意书。"
        assert check_ethics_statement(t) == []

    def test_ethics_missing_with_patients(self):
        t = "本研究纳入357例患者，比较三组治疗。患者随访1年。" * 3
        issues = check_ethics_statement(t)
        assert any(i.severity == "🔴严重" for i in issues)

    def test_ethics_rats_plural(self):
        t = "We used 20 rats for the experiment. The rats were housed properly."
        issues = check_ethics_statement(t)
        assert any(i.severity == "🔴严重" for i in issues)

    def test_run_full_qc_outputs_report(self, tmp_path):
        report = run_full_qc(
            abstract_cn="目的：比较。方法：回顾性。结果：有差异。结论：个体化。",
            introduction_cn="急性髓系白血病(AML)常见(Zhang, 2023)。",
            methods_cn="回顾性队列研究，经伦理委员会批准，患者签署知情同意书。使用R 4.3.2软件。多重插补(m=20)。",
            results_cn="如图1所示，三组有差异(Smith, 2022)。",
            discussion_cn="与既往研究一致(Wang, 2021)。",
            references_text="参考文献\n" + "\n".join(
                f"Author{i} Y. Title{i}. J, 2023; 1(1): 1-2. PMID: {i}." for i in range(1, 26)
            ),
            num_figures=1,
            output_dir=str(tmp_path),
        )
        assert (tmp_path / "qc_report.md").exists()
        assert "质量检查报告" in report


# ============================================================================
# 7. 自然排序
# ============================================================================

class TestNaturalSort:
    def test_figure2_before_figure10(self):
        paths = ["Figure10.png", "Figure2.png", "Figure1.png"]
        assert sorted(paths, key=_natural_sort_key) == ["Figure1.png", "Figure2.png", "Figure10.png"]

    def test_chinese_names(self):
        paths = ["图10.jpg", "图2.jpg", "图1.jpg"]
        assert sorted(paths, key=_natural_sort_key) == ["图1.jpg", "图2.jpg", "图10.jpg"]


# ============================================================================
# 8. 空缓存防御
# ============================================================================

class TestEmptyCacheDefense:
    def test_empty_generation_not_cached(self, tmp_path):
        cache = tmp_path / "sec" / "x.txt"
        calls = {"n": 0}

        def gen_empty():
            calls["n"] += 1
            return ""

        result = load_or_generate(str(cache), gen_empty, force_regen=False)
        assert result == ""
        assert not cache.exists()  # 空内容不写缓存

    def test_empty_cache_regenerates(self, tmp_path):
        cache = tmp_path / "sec" / "x.txt"
        cache.parent.mkdir(parents=True)
        cache.write_text("", encoding="utf-8")  # 空缓存文件

        result = load_or_generate(str(cache), lambda: "新内容", force_regen=False)
        assert result == "新内容"
        assert cache.read_text(encoding="utf-8") == "新内容"

    def test_nonempty_cache_loaded(self, tmp_path):
        cache = tmp_path / "sec" / "x.txt"
        cache.parent.mkdir(parents=True)
        cache.write_text("旧内容", encoding="utf-8")
        result = load_or_generate(str(cache), lambda: "新内容", force_regen=False)
        assert result == "旧内容"


# ============================================================================
# 9. XLSX 导出（pipeline 模块，字母序）
# ============================================================================

class TestXlsxExport:
    def test_export_xlsx(self, tmp_path):
        from pipeline import _export_references_xlsx
        from openpyxl import load_workbook
        lits = [make_lit("111", authors="Zhang Y; Li W"),
                make_lit("222", authors="Anderson K", title="第二篇标题")]
        path = _export_references_xlsx(lits, str(tmp_path))
        assert os.path.exists(path)
        wb = load_workbook(path)
        ws = wb.active
        assert ws.max_row == 3  # 表头 + 2 条
        # v3：按字母序排列，Anderson 应在 Zhang 前
        assert ws.cell(row=2, column=2).value == "222"  # Anderson
        assert ws.cell(row=3, column=2).value == "111"  # Zhang
        # 列宽已设置
        assert ws.column_dimensions["D"].width >= 8


# ============================================================================
# 10. pipeline 引用编号提取（兼容函数）
# ============================================================================

class TestPipelineCompat:
    def test_extract_citation_numbers_simple(self):
        from pipeline import _extract_citation_numbers
        assert _extract_citation_numbers("结果[1]显示[2]差异") == [1, 2]

    def test_extract_citation_numbers_combined(self):
        from pipeline import _extract_citation_numbers
        nums = _extract_citation_numbers("结果[1,2]显示[4-6]差异[3]")
        assert sorted(nums) == [1, 2, 3, 4, 5, 6]
