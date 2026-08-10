#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
docx_builder.py — Word文档生成模块（v3 增强）

v3 更新：
  1. docx 嵌入原始图谱：每个结果小节正文后插入对应图片
  2. 引用格式改为行内 (Author, Year)，不再上标编号
  3. 参考文献列表按字母序排列，不编号

关键格式要求：
  - 中文：宋体，小四（12pt）
  - 英文：Times New Roman，小四（12pt）
  - 正文行距：1.5倍
  - 正文首行缩进：2字符（约0.74cm）
  - 参考文献不缩进
  - 正文中的引用 (Author, Year) 为行内格式（非上标）
  - 基因名斜体（排除统计/疾病缩写）
  - 图片嵌入：单栏 8cm，双栏 16cm，居中对齐

输出文件：
  output/paper_cn.docx  — 中文稿件（含嵌入图片）
  output/paper_en.docx  — 英文稿件（如需要）
"""

import os
import re
from typing import List, Optional, Tuple
from docx import Document
from docx.shared import Pt, Cm, Inches, Emu
from docx.enum.text import WD_LINE_SPACING, WD_PARAGRAPH_ALIGNMENT
from docx.oxml.ns import qn
from docx.oxml import OxmlElement

from figure_tools import FigureResult, is_two_column_figure, get_image_dimensions
from pubmed_api import Literature


# ============================================================================
# 格式常量
# ============================================================================

CN_FONT = "宋体"
EN_FONT = "Times New Roman"
FONT_SIZE = Pt(12)          # 小四
LINE_SPACING = 1.5
FIRST_LINE_INDENT = Cm(0.74)  # 2字符 ≈ 0.74cm
SPACE_ZERO = Pt(0)

HEADING_SIZES = {
    1: Pt(14),   # 一级标题
    2: Pt(12),   # 二级标题
    3: Pt(12),   # 三级标题
}

# 图片宽度
SINGLE_COL_WIDTH = Cm(8)    # 单栏图 8cm
DOUBLE_COL_WIDTH = Cm(16)   # 双栏图 16cm


# ============================================================================
# 核心格式化函数
# ============================================================================

def _set_run_font(run, is_heading: bool = False, superscript: bool = False, italic: bool = False):
    """设置 run 的字体格式"""
    run.font.size = FONT_SIZE
    run.font.name = CN_FONT
    run.font.italic = italic

    if run._element.rPr is None:
        run._element.get_or_add_rPr()

    rPr = run._element.rPr
    rFonts = rPr.find(qn('w:rFonts'))
    if rFonts is None:
        rFonts = OxmlElement('w:rFonts')
        rPr.insert(0, rFonts)

    rFonts.set(qn('w:eastAsia'), CN_FONT)
    rFonts.set(qn('w:ascii'), EN_FONT)
    rFonts.set(qn('w:hAnsi'), EN_FONT)
    rFonts.set(qn('w:cs'), EN_FONT)

    if superscript:
        run.font.superscript = True


def _set_para_format(
    para,
    indent: bool = True,
    is_heading: bool = False,
    is_reference: bool = False,
    center: bool = False
):
    """设置段落格式"""
    pf = para.paragraph_format
    pf.line_spacing_rule = WD_LINE_SPACING.MULTIPLE
    pf.line_spacing = LINE_SPACING
    pf.space_before = SPACE_ZERO
    pf.space_after = SPACE_ZERO

    if center:
        pf.alignment = WD_PARAGRAPH_ALIGNMENT.CENTER
    elif is_heading or is_reference or not indent:
        pf.first_line_indent = Cm(0)
    else:
        pf.first_line_indent = FIRST_LINE_INDENT


# ============================================================================
# Author-Year 引用识别正则
# ============================================================================

# 匹配 (Author, Year) / (Author, Author, Year) / (Author, Author, et al., Year)
# 姓氏以大写字母开头，可含连字符；年份4位数字，可选后缀 a/b/c
AUTHOR_YEAR_PATTERN = re.compile(
    r'\([A-Z][a-z]+(?:-[A-Z][a-z]+)?'
    r'(?:,\s*[A-Z][a-z]+(?:-[A-Z][a-z]+)?)?'
    r'(?:,\s*et al\.)?'
    r',\s*[12]\d{3}[a-z]?\)'
)


# ============================================================================
# 段落添加
# ============================================================================

def add_paragraph(
    doc: Document,
    text: str,
    indent: bool = True,
    bold: bool = False,
    is_heading: bool = False,
    is_reference: bool = False,
    center: bool = False,
    italic_genes: bool = True
) -> None:
    """
    添加格式化段落，支持：
      - Author-Year 行内引用 (Author, Year)（v3：不再上标）
      - 加粗 **text**
      - 基因名斜体（启发式识别）
      - 上下标（CO₂, H₂O 等）
    """
    para = doc.add_paragraph()
    _set_para_format(para, indent=indent, is_heading=is_heading,
                     is_reference=is_reference, center=center)

    # 分割文本：识别 author-year 引用、加粗标记
    # 模式：**bold** | (Author, Year) | 普通文本
    pattern = r'(\*\*[^*]+\*\*|\([A-Z][a-z]+(?:-[A-Z][a-z]+)?(?:,\s*[A-Z][a-z]+(?:-[A-Z][a-z]+)?)?(?:,\s*et al\.)?,\s*[12]\d{3}[a-z]?\))'
    parts = re.split(pattern, text)

    for part in parts:
        if not part:
            continue

        if part.startswith('**') and part.endswith('**'):
            # 加粗文本
            inner = part[2:-2]
            run = para.add_run(inner)
            run.bold = True
            _set_run_font(run)

        elif AUTHOR_YEAR_PATTERN.match(part):
            # Author-Year 行内引用（v3：不上标，行内格式）
            run = para.add_run(part)
            _set_run_font(run)

        else:
            # 普通文本，检查是否需要斜体（基因名）
            if italic_genes and not is_reference:
                _add_text_with_italic_genes(para, part, bold=bold)
            else:
                run = para.add_run(part)
                run.bold = bold
                _set_run_font(run)


# 基因斜体排除列表
GENE_ITALIC_EXCLUDE = {
    # 统计缩写
    'CI', 'HR', 'OR', 'RR', 'RD', 'SMD', 'ESS', 'TRM', 'RMST', 'SE', 'SD',
    'SEM', 'IQR', 'AUC', 'OS', 'PFS', 'DFS', 'EFS', 'CR', 'PR', 'PD', 'CRF',
    'NNT', 'ARR', 'RHR', 'KM', 'IPTW', 'PSM', 'PS', 'GW', 'MI',
    # 疾病/综合征缩写
    'AML', 'ALL', 'CML', 'CLL', 'MDS', 'MPN', 'NHL', 'DLBCL', 'NSCLC', 'SCLC',
    'COPD', 'CKD', 'CHD', 'HF', 'AF', 'DVT', 'ARDS', 'SIRS', 'MODS', 'DIC',
    'GVHD', 'HSCT', 'HCC', 'CRC', 'GC', 'BC', 'PC', 'OC', 'EC', 'TB', 'COVID',
    # 机构/数据库/标准
    'SEER', 'WHO', 'FAB', 'ECOG', 'ELN', 'NCCN', 'ICU', 'ED', 'FDA', 'EMA',
    'NCI', 'NIH', 'CDC', 'IRB', 'IACUC', 'ARRIVE', 'CONSORT', 'STROBE',
    # 通用分子生物学
    'DNA', 'RNA', 'PCR', 'WB', 'ELISA', 'PBS', 'DMEM', 'RPMI', 'SDS', 'PAGE',
    'GAPDH', 'DAPI', 'TUNEL', 'TEM', 'SEM', 'FBS', 'BSA', 'DMSO', 'EDTA',
    'PMSF', 'RIPA', 'PVDF', 'TBST', 'ECL', 'DAB', 'HRP', 'AP',
    # 其他
    'USA', 'UK', 'CA', 'NY', 'III', 'IV', 'VI', 'VII', 'VIII', 'IX', 'XI', 'XII',
    'Fig', 'FIG', 'TABLE', 'SCI', 'IF', 'DOI', 'PMID', 'NC', 'KD', 'OE',
    'WT', 'MUT', 'KO', 'OV', 'RT', 'IHC', 'IP', 'FACS', 'FISH', 'MTT', 'CCK',
}


def _add_text_with_italic_genes(para, text: str, bold: bool = False):
    """添加文本，对基因名应用斜体"""
    token_pattern = r'(?<![A-Za-z0-9])([A-Z][A-Za-z0-9]{1,7}(?:-[0-9αβγδ]+)?)(?![A-Za-z0-9])'

    parts = re.split(token_pattern, text)
    for part in parts:
        if not part:
            continue
        is_gene = (bool(re.match(r'^[A-Z][A-Z0-9]{1,7}(?:-[0-9]+)?$', part))
                   and part not in GENE_ITALIC_EXCLUDE)
        is_stat = part in ('P', 'p', 'n', 'r', 'F', 't', 'Z')

        run = para.add_run(part)
        run.bold = bold
        run.italic = is_gene or is_stat
        _set_run_font(run, italic=is_gene or is_stat)


def add_heading(doc: Document, text: str, level: int = 1) -> None:
    """添加标题段落"""
    para = doc.add_paragraph()
    _set_para_format(para, indent=False, is_heading=True)
    run = para.add_run(text)
    run.bold = True
    run.font.size = HEADING_SIZES.get(level, FONT_SIZE)
    _set_run_font(run)


def add_figure_image(doc: Document, fig_path: str) -> None:
    """在文档中插入原始图片（v3 新增）。

    - 单栏图（宽高比 ≤ 1.5）：宽度 8cm
    - 双栏图（宽高比 > 1.5）：宽度 16cm
    - 居中对齐
    - TIFF 图片先转 JPEG
    """
    if not fig_path or not os.path.exists(fig_path):
        print(f"  ⚠️ 图片文件不存在，跳过嵌入: {fig_path}")
        return

    # 判断单栏/双栏
    is_double = is_two_column_figure(fig_path)
    width = DOUBLE_COL_WIDTH if is_double else SINGLE_COL_WIDTH

    # TIFF 需转为 JPEG（python-docx 不支持 TIFF）
    ext = os.path.splitext(fig_path)[1].lower()
    embed_path = fig_path
    temp_path = None
    if ext in ('.tif', '.tiff'):
        try:
            from PIL import Image
            import tempfile
            img = Image.open(fig_path)
            temp_path = os.path.join(tempfile.gettempdir(), f"fig_temp_{os.path.basename(fig_path)}.jpg")
            img.convert('RGB').save(temp_path, format='JPEG', quality=95)
            embed_path = temp_path
        except Exception as e:
            print(f"  ⚠️ TIFF 转换失败，跳过嵌入: {e}")
            return

    # 插入图片（居中）
    para = doc.add_paragraph()
    _set_para_format(para, indent=False, center=True)
    run = para.add_run()
    try:
        run.add_picture(embed_path, width=width)
        print(f"  ✅ 图片已嵌入: {os.path.basename(fig_path)} ({'双栏' if is_double else '单栏'})")
    except Exception as e:
        print(f"  ⚠️ 图片嵌入失败: {e}")

    # 清理临时文件
    if temp_path and os.path.exists(temp_path):
        try:
            os.remove(temp_path)
        except OSError:
            pass


def add_figure_caption(doc: Document, fig: FigureResult, is_english: bool = False) -> None:
    """添加图题和图例说明"""
    caption = fig.fig_caption_cn
    if is_english and fig.fig_caption_en:
        caption = fig.fig_caption_en
    para = doc.add_paragraph()
    _set_para_format(para, indent=False)
    run = para.add_run(caption)
    run.bold = False
    _set_run_font(run)


def add_reference_list(doc: Document, cited_lits: List[Literature], is_english: bool = False) -> None:
    """添加参考文献列表（v3：按字母序，不编号）"""
    from citation_utils import sort_references_alphabetical

    title = "References" if is_english else "参考文献"
    add_heading(doc, title, level=1)

    sorted_lits = sort_references_alphabetical(cited_lits)
    for lit in sorted_lits:
        ref_text = lit.to_vancouver()
        add_paragraph(doc, ref_text, indent=False, is_reference=True, italic_genes=False)


# ============================================================================
# 文档构建主函数
# ============================================================================

def build_paper_docx(
    output_path: str,
    title: str,
    abstract: str,
    keywords: str,
    introduction: str,
    methods: str,
    results_sections: List[Tuple[str, str]],
    figure_captions: List[FigureResult],
    discussion: str,
    conclusions: str,
    cited_lits: List[Literature],
    is_english: bool = False,
    author_info: str = "",
    funding_info: str = "",
    ethics_info: str = "",
    title_en: str = "",
    abstract_en: str = "",
    keywords_en: str = "",
    figure_paths: Optional[List[str]] = None  # v3 新增：原始图片路径
) -> None:
    """
    构建完整的论文 Word 文档

    v3 更新：
      - figure_paths: 原始图片路径列表，每个结果小节后嵌入对应图片
      - 引用格式为行内 (Author, Year)，不再上标编号
      - 参考文献列表按字母序排列，不编号
    """
    doc = Document()

    # 设置页面边距
    section = doc.sections[0]
    section.top_margin = Cm(2.54)
    section.bottom_margin = Cm(2.54)
    section.left_margin = Cm(3.17)
    section.right_margin = Cm(3.17)

    # ---- 题目 ----
    para = doc.add_paragraph()
    _set_para_format(para, indent=False, center=True)
    run = para.add_run(title)
    run.bold = True
    run.font.size = Pt(16)
    _set_run_font(run)

    doc.add_paragraph()

    # ---- 作者信息 ----
    if author_info:
        add_paragraph(doc, author_info, indent=False, center=True)
        doc.add_paragraph()

    # ---- 摘要 ----
    kw_label = "Keywords" if is_english else "关键词"
    abstract_label = "Abstract" if is_english else "摘要"

    add_heading(doc, abstract_label, level=1)
    add_paragraph(doc, abstract, indent=True)

    # 关键词
    para = doc.add_paragraph()
    _set_para_format(para, indent=False)
    run_label = para.add_run(f"{kw_label}: ")
    run_label.bold = True
    _set_run_font(run_label)
    run_kw = para.add_run(keywords)
    _set_run_font(run_kw)

    # ---- 英文题目 + 英文摘要 + 英文关键词（仅中文稿）----
    if not is_english and (title_en or abstract_en or keywords_en):
        doc.add_paragraph()

        if title_en:
            para = doc.add_paragraph()
            _set_para_format(para, indent=False, center=True)
            run = para.add_run(title_en)
            run.bold = True
            run.font.size = Pt(14)
            _set_run_font(run)

        if abstract_en:
            add_heading(doc, "Abstract", level=1)
            add_paragraph(doc, abstract_en, indent=True)

        if keywords_en:
            para = doc.add_paragraph()
            _set_para_format(para, indent=False)
            run_label = para.add_run("Keywords: ")
            run_label.bold = True
            _set_run_font(run_label)
            run_kw = para.add_run(keywords_en)
            _set_run_font(run_kw)

    doc.add_paragraph()

    # ---- 引言 ----
    intro_title = "1. Introduction" if is_english else "1. 引言"
    add_heading(doc, intro_title, level=1)
    _add_multiline_text(doc, introduction)

    doc.add_paragraph()

    # ---- 方法 ----
    methods_title = "2. Materials and Methods" if is_english else "2. 材料与方法"
    add_heading(doc, methods_title, level=1)
    _add_multiline_text(doc, methods)

    doc.add_paragraph()

    # ---- 结果（v3：每个小节后嵌入对应图片）----
    results_title = "3. Results" if is_english else "3. 结果"
    add_heading(doc, results_title, level=1)

    for i, (sec_title, sec_text) in enumerate(results_sections):
        add_heading(doc, sec_title, level=2)
        _add_multiline_text(doc, sec_text)

        # v3 新增：嵌入原始图片（在图题前）
        if figure_paths and i < len(figure_paths):
            doc.add_paragraph()
            add_figure_image(doc, figure_paths[i])

        # 添加对应图题
        if i < len(figure_captions):
            doc.add_paragraph()
            add_figure_caption(doc, figure_captions[i], is_english=is_english)

        doc.add_paragraph()

    # ---- 讨论 ----
    disc_title = "4. Discussion" if is_english else "4. 讨论"
    add_heading(doc, disc_title, level=1)
    _add_multiline_text(doc, discussion)

    doc.add_paragraph()

    # ---- 结论 ----
    if conclusions:
        conc_title = "5. Conclusions" if is_english else "5. 结论"
        add_heading(doc, conc_title, level=1)
        _add_multiline_text(doc, conclusions)
        doc.add_paragraph()

    # ---- 基金信息 ----
    if funding_info:
        fund_title = "Funding" if is_english else "基金资助"
        add_heading(doc, fund_title, level=1)
        add_paragraph(doc, funding_info)
        doc.add_paragraph()

    # ---- 伦理声明 ----
    if ethics_info:
        ethics_title = "Ethics approval" if is_english else "伦理声明"
        add_heading(doc, ethics_title, level=1)
        add_paragraph(doc, ethics_info)
        doc.add_paragraph()

    # ---- 声明部分（占位文本）----
    if is_english:
        declarations = [
            ("Author Contributions",
             "Author contributions: [To be completed — describe each author's specific "
             "contributions, e.g., study conception and design, data collection, analysis "
             "and interpretation, manuscript drafting and critical revision.]"),
            ("Conflict of Interest",
             "Conflict of interest: The authors declare no competing financial or "
             "non-financial interests. [To be confirmed by all authors.]"),
            ("Data Availability",
             "Data availability: The datasets generated and/or analyzed during the "
             "current study are available from the corresponding author on reasonable "
             "request. [To be completed — specify repository/accession if applicable.]"),
        ]
    else:
        declarations = [
            ("作者贡献",
             "作者贡献：【待补全——请说明每位作者的具体贡献，如研究构思与设计、数据收集、"
             "分析与解释、稿件撰写与修订等。】"),
            ("利益冲突",
             "利益冲突：所有作者声明不存在经济利益或非经济利益冲突。【投稿前请全体作者确认。】"),
            ("数据可用性",
             "数据可用性：本研究产生和/或分析的数据集可应合理要求向通讯作者索取。"
             "【待补全——如有公共数据库或编号请在此注明。】"),
        ]
    for decl_title, decl_text in declarations:
        add_heading(doc, decl_title, level=1)
        add_paragraph(doc, decl_text)
        doc.add_paragraph()

    # ---- 参考文献（v3：按字母序，不编号）----
    add_reference_list(doc, cited_lits, is_english=is_english)

    # 保存
    os.makedirs(os.path.dirname(output_path) or '.', exist_ok=True)
    doc.save(output_path)
    print(f"  ✅ 文档已保存: {output_path}")


def _add_multiline_text(doc: Document, text: str) -> None:
    """将多行文本添加到文档，识别标题行和正文行"""
    if not text:
        return

    lines = text.split('\n')
    for line in lines:
        line = line.strip()
        if not line:
            continue

        is_heading = bool(re.match(r'^[1-9]\d*\.\d+\.?\s+\S', line))
        is_main_heading = bool(re.match(r'^[1-9]\d*\.\s+\S', line))

        if is_main_heading:
            add_heading(doc, line, level=1)
        elif is_heading:
            add_heading(doc, line, level=2)
        else:
            add_paragraph(doc, line, indent=True)


# ============================================================================
# 快速构建函数（从 sections 目录读取）
# ============================================================================

def build_from_sections(
    sections_dir: str,
    output_dir: str,
    figures: List[FigureResult],
    cited_lits: List[Literature],
    title_cn: str,
    title_en: str,
    abstract_cn: str,
    abstract_en: str,
    keywords_cn: str,
    keywords_en: str,
    need_english: bool = True,
    figure_paths: Optional[List[str]] = None  # v3 新增
) -> Tuple[str, Optional[str]]:
    """
    从 sections 目录读取各部分内容，构建最终文档

    v3 更新：
      - figure_paths: 原始图片路径列表，传递给 build_paper_docx 嵌入图片
    """
    def _read(filename: str) -> str:
        path = os.path.join(sections_dir, filename)
        if os.path.exists(path):
            with open(path, 'r', encoding='utf-8') as f:
                return f.read()
        return ""

    introduction_cn = _read("introduction_cn.txt")
    methods_cn = _read("methods_cn.txt")
    results_cn = _read("results_cn.txt")
    discussion_cn = _read("discussion_cn.txt")

    results_sections_cn = _parse_results_sections(results_cn)

    # 构建中文文档
    cn_path = os.path.join(output_dir, "paper_cn.docx")
    build_paper_docx(
        output_path=cn_path,
        title=title_cn,
        abstract=abstract_cn,
        keywords=keywords_cn,
        introduction=introduction_cn,
        methods=methods_cn,
        results_sections=results_sections_cn,
        figure_captions=figures,
        discussion=discussion_cn,
        conclusions="",
        cited_lits=cited_lits,
        is_english=False,
        title_en=title_en,
        abstract_en=abstract_en,
        keywords_en=keywords_en,
        figure_paths=figure_paths
    )

    en_path = None
    if need_english:
        introduction_en = _read("introduction_en.txt")
        methods_en = _read("methods_en.txt")
        results_en = _read("results_en.txt")
        discussion_en = _read("discussion_en.txt")

        results_sections_en = _parse_results_sections(results_en)

        en_path = os.path.join(output_dir, "paper_en.docx")
        build_paper_docx(
            output_path=en_path,
            title=title_en,
            abstract=abstract_en,
            keywords=keywords_en,
            introduction=introduction_en,
            methods=methods_en,
            results_sections=results_sections_en,
            figure_captions=figures,
            discussion=discussion_en,
            conclusions="",
            cited_lits=cited_lits,
            is_english=True,
            figure_paths=figure_paths
        )

    return cn_path, en_path


def _parse_results_sections(results_text: str) -> List[Tuple[str, str]]:
    """将结果文本解析为 [(标题, 内容), ...] 列表"""
    if not results_text:
        return []

    sections = []
    parts = re.split(r'(3\.\d+\.\s*[^\n]+)', results_text)

    if len(parts) <= 1:
        return [("3.1. Results", results_text)]

    i = 1
    while i < len(parts):
        title = parts[i].strip()
        content = parts[i+1].strip() if i+1 < len(parts) else ""
        sections.append((title, content))
        i += 2

    return sections
