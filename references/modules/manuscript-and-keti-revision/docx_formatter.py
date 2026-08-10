#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
docx_formatter.py — DOCX标准格式工具

标准格式：
  - 中文宋体小四，英文Times New Roman小四
  - 1.5倍行距，段前段后0
  - 正文首行缩进2字符，标题不缩进
"""

from docx.shared import Pt, RGBColor
from docx.oxml.ns import qn
from docx.oxml import OxmlElement
from config import DOCX_FORMAT, TABLE_FORMAT


def set_paragraph_format(para, font_size_pt=None, line_spacing=None,
                         first_line_indent_chars=None,
                         space_before_pt=None, space_after_pt=None,
                         is_heading=False):
    """为单个段落设置标准格式"""
    cfg = DOCX_FORMAT
    font_size_pt = font_size_pt or cfg["font_size_pt"]
    line_spacing = line_spacing or cfg["line_spacing"]
    space_before_pt = space_before_pt if space_before_pt is not None else cfg["space_before_pt"]
    space_after_pt = space_after_pt if space_after_pt is not None else cfg["space_after_pt"]
    indent = first_line_indent_chars if first_line_indent_chars is not None else cfg["first_line_indent_chars"]

    pf = para.paragraph_format
    pf.line_spacing = Pt(font_size_pt * line_spacing)
    pf.space_before = Pt(space_before_pt)
    pf.space_after = Pt(space_after_pt)

    if is_heading or indent <= 0:
        pf.first_line_indent = Pt(0)
        pPr = para._p.get_or_add_pPr()
        ind = pPr.find(qn("w:ind"))
        if ind is not None:
            ind.attrib.pop(qn("w:firstLineChars"), None)
            ind.attrib.pop(qn("w:firstLine"), None)
    else:
        pf.first_line_indent = Pt(font_size_pt * indent)
        pPr = para._p.get_or_add_pPr()
        ind = pPr.find(qn("w:ind"))
        if ind is None:
            ind = OxmlElement("w:ind")
            pPr.append(ind)
        ind.set(qn("w:firstLineChars"), str(int(indent * 100)))


def set_run_font(run, font_size_pt=None):
    """为单个run设置标准字体"""
    cfg = DOCX_FORMAT
    font_size_pt = font_size_pt or cfg["font_size_pt"]
    run.font.size = Pt(font_size_pt)
    run.font.name = cfg["font_en"]
    rpr = run._r.get_or_add_rPr()
    rFonts = rpr.find(qn("w:rFonts"))
    if rFonts is None:
        rFonts = OxmlElement("w:rFonts")
        rpr.insert(0, rFonts)
    rFonts.set(qn("w:eastAsia"), cfg["font_cn"])
    rFonts.set(qn("w:ascii"), cfg["font_en"])
    rFonts.set(qn("w:hAnsi"), cfg["font_en"])


def apply_doc_standard_format(doc, font_size_pt=None):
    """对整个文档所有段落应用标准格式"""
    for para in doc.paragraphs:
        is_heading = (para.style.name.startswith("Heading") or
                      para.style.name.startswith("标题") or
                      para.style.name.startswith("Title"))
        set_paragraph_format(para, font_size_pt=font_size_pt, is_heading=is_heading)
        for run in para.runs:
            set_run_font(run, font_size_pt=font_size_pt)


def add_formatted_paragraph(doc, text, is_heading=False, bold=False,
                            font_size_pt=None):
    """添加一个标准格式的段落"""
    para = doc.add_paragraph()
    set_paragraph_format(para, is_heading=is_heading)
    run = para.add_run(text)
    set_run_font(run, font_size_pt=font_size_pt)
    if bold:
        run.bold = True
    return para


def add_formatted_heading(doc, text, level=1, font_size_pt=None):
    """添加一个标准格式的标题"""
    size_map = {1: 16.0, 2: 14.0, 3: 13.0}
    heading_size = font_size_pt or size_map.get(level, DOCX_FORMAT["font_size_pt"])
    para = doc.add_heading(text, level=level)
    set_paragraph_format(para, is_heading=True)
    for run in para.runs:
        set_run_font(run, font_size_pt=heading_size)
    return para


# ============================================================================
# 表格格式标准（SCI 三线表）
# ============================================================================

def _set_cell_border(cell, position, size=4, color="000000"):
    """设置单元格边框。

    position: "top" | "bottom" | "left" | "right" | "insideH" | "insideV"
    size: 边框粗细（1/8 pt，4 = 0.5pt）
    """
    tc = cell._tc
    tcPr = tc.get_or_add_tcPr()
    tcBorders = tcPr.find(qn("w:tcBorders"))
    if tcBorders is None:
        tcBorders = OxmlElement("w:tcBorders")
        tcPr.append(tcBorders)

    border = tcBorders.find(qn(f"w:{position}"))
    if border is None:
        border = OxmlElement(f"w:{position}")
        tcBorders.append(border)

    border.set(qn("w:val"), "single")
    border.set(qn("w:sz"), str(size))
    border.set(qn("w:space"), "0")
    border.set(qn("w:color"), color)


def _clear_cell_border(cell, position):
    """清除单元格边框（设为 nil）。"""
    tc = cell._tc
    tcPr = tc.get_or_add_tcPr()
    tcBorders = tcPr.find(qn("w:tcBorders"))
    if tcBorders is None:
        tcBorders = OxmlElement("w:tcBorders")
        tcPr.append(tcBorders)

    border = tcBorders.find(qn(f"w:{position}"))
    if border is None:
        border = OxmlElement(f"w:{position}")
        tcBorders.append(border)

    border.set(qn("w:val"), "nil")


def _set_cell_paragraph_format(cell):
    """设置单元格内段落的格式：字体小四黑色 Times New Roman，1.5倍行距，段前0段后0。"""
    cfg = TABLE_FORMAT
    for para in cell.paragraphs:
        pf = para.paragraph_format
        pf.line_spacing = Pt(cfg["font_size_pt"] * cfg["line_spacing"])
        pf.space_before = Pt(cfg["space_before_pt"])
        pf.space_after = Pt(cfg["space_after_pt"])
        # 表格单元格不首行缩进
        pf.first_line_indent = Pt(0)

        for run in para.runs:
            run.font.size = Pt(cfg["font_size_pt"])
            run.font.name = cfg["font_name_en"]
            run.font.color.rgb = RGBColor(0x00, 0x00, 0x00)
            rpr = run._r.get_or_add_rPr()
            rFonts = rpr.find(qn("w:rFonts"))
            if rFonts is None:
                rFonts = OxmlElement("w:rFonts")
                rpr.insert(0, rFonts)
            rFonts.set(qn("w:eastAsia"), cfg["font_name_cn"])
            rFonts.set(qn("w:ascii"), cfg["font_name_en"])
            rFonts.set(qn("w:hAnsi"), cfg["font_name_en"])


def apply_table_standard_format(table):
    """对单个表格应用 SCI 三线表标准格式。

    三线表：顶线 + 表头下线 + 底线，无内部竖线。
    字体：小四黑色 Times New Roman（英文）+ 宋体（中文），1.5倍行距，段前0段后0。
    """
    cfg = TABLE_FORMAT
    border_size = cfg.get("border_size", 4)
    border_color = cfg.get("font_color", "000000")
    header_row_idx = cfg.get("header_row_index", 0)
    num_rows = len(table.rows)
    num_cols = len(table.columns)

    if num_rows == 0:
        return

    for r_idx, row in enumerate(table.rows):
        for c_idx, cell in enumerate(row.cells):
            # 设置单元格段落和字体格式
            _set_cell_paragraph_format(cell)

            # 清除所有边框先
            for pos in ("top", "bottom", "left", "right", "insideH", "insideV"):
                _clear_cell_border(cell, pos)

            # 三线表边框
            if cfg.get("three_line_table", True):
                # 顶线：第一行所有单元格的 top
                if r_idx == 0 and cfg.get("border_top", True):
                    _set_cell_border(cell, "top", size=border_size, color=border_color)

                # 表头下线：第一行所有单元格的 bottom
                if r_idx == header_row_idx and cfg.get("border_header_bottom", True):
                    _set_cell_border(cell, "bottom", size=border_size, color=border_color)

                # 底线：最后一行所有单元格的 bottom
                if r_idx == num_rows - 1 and cfg.get("border_bottom", True):
                    _set_cell_border(cell, "bottom", size=border_size, color=border_color)

                # 无内部竖线：border_inner = False 时不设置 left/right
            else:
                # 非三线表：设置所有边框
                _set_cell_border(cell, "top", size=border_size, color=border_color)
                _set_cell_border(cell, "bottom", size=border_size, color=border_color)
                _set_cell_border(cell, "left", size=border_size, color=border_color)
                _set_cell_border(cell, "right", size=border_size, color=border_color)


def apply_all_tables_standard_format(doc):
    """对文档中所有表格应用 SCI 三线表标准格式。"""
    for table in doc.tables:
        apply_table_standard_format(table)
