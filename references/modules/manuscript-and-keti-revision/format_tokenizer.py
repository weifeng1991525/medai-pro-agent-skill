#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
format_tokenizer.py — 格式标记提取与重建引擎

双向转换 DOCX ↔ 格式标记段对象（segments）。

提取流程:
  - 遍历文档段落，每个段落为一个 segment，分配递增 id
  - 遍历段落内 runs，检测 rPr 中的 w:b / w:i / w:vertAlign，生成对应标记:
      加粗   → <<B>>text<</B>>
      斜体   → <<I>>text<</I>>
      上标   → <<SUP>>text<</SUP>>
      下标   → <<SUB>>text<</SUB>>
      嵌套格式按嵌套顺序包裹
  - 检测 EndNote 引用域 (fldChar + instrText 含 ADDIN EN.CITE)，提取引用显示文本，
    生成引用 token: [[CIT001:[1]]]
  - 检测上标引用号 run (vertAlign=superscript 且内容为纯数字/逗号/范围)，同样生成引用 token
  - source_text = 带 token 标记的段落文本
  - translated_text = 初始复制 source_text
  - source_stats: 总 fldChar/instrText 计数、EndNote 专用 ADDIN EN.CITE 计数

重建流程:
  - 以 baseline_accepted.docx 为模板（保留页面设置、样式定义）
  - 逐段解析 translated_text 中的 token 标记，创建带格式的 runs
  - 应用标准格式: 12pt Times New Roman + SimSun, 1.5 倍行距, 段前段后 0pt, 正文首行缩进 2 字符
"""

from __future__ import annotations

import copy
import json
import re
import zipfile
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from lxml import etree
from docx import Document
from docx.oxml.ns import qn
from docx.oxml import OxmlElement
from docx.shared import Pt

from config import DOCX_FORMAT, FORMAT_TOKENS

# ============================================================================
# OOXML 命名空间
# ============================================================================
W_NS = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
XML_NS = "http://www.w3.org/XML/1998/namespace"


def _w(tag: str) -> str:
    return f"{{{W_NS}}}{tag}"


# ============================================================================
# Token 常量
# ============================================================================
BOLD_OPEN = FORMAT_TOKENS["bold_open"]
BOLD_CLOSE = FORMAT_TOKENS["bold_close"]
ITALIC_OPEN = FORMAT_TOKENS["italic_open"]
ITALIC_CLOSE = FORMAT_TOKENS["italic_close"]
SUP_OPEN = FORMAT_TOKENS["sup_open"]
SUP_CLOSE = FORMAT_TOKENS["sup_close"]
SUB_OPEN = FORMAT_TOKENS["sub_open"]
SUB_CLOSE = FORMAT_TOKENS["sub_close"]

CITATION_TOKEN_RE = re.compile(
    r'\[\[CIT(\d+):(\[\d+(?:\s*[,，]\s*\d+)*(?:\s*[-–]\s*\d+)?\])\]\]'
)
FORMAT_TOKEN_RE = re.compile(
    r'<<(B|I|SUP|SUB)>>|<</(B|I|SUP|SUB)>>'
)

# 上标引用号识别：纯数字、逗号、范围
_SUPERSCRIPT_REF_RE = re.compile(
    r'^\d+(?:\s*[,，]\s*\d+)*(?:\s*[-–]\s*\d+)?$'
)
_SUPERSCRIPT_REF_MAX = 200

# 参考文献区关键词
_REF_KEYWORDS = ["参考文献", "References", "REFERENCES", "文献", "引用文献", "参考资料"]


# ============================================================================
# 提取：DOCX → Segments
# ============================================================================

def _run_has_format(run_elem) -> Dict[str, bool]:
    """检测 run 的 rPr 格式属性。返回 {bold, italic, superscript, subscript}。"""
    fmt = {"bold": False, "italic": False,
           "superscript": False, "subscript": False}
    rpr = run_elem.find(_w("rPr"))
    if rpr is None:
        return fmt

    b = rpr.find(_w("b"))
    if b is not None:
        val = b.get(_w("val"), "true")
        fmt["bold"] = val.lower() not in ("0", "false")

    i = rpr.find(_w("i"))
    if i is not None:
        val = i.get(_w("val"), "true")
        fmt["italic"] = val.lower() not in ("0", "false")

    va = rpr.find(_w("vertAlign"))
    if va is not None:
        vaval = va.get(_w("val"), "")
        if vaval == "superscript":
            fmt["superscript"] = True
        elif vaval == "subscript":
            fmt["subscript"] = True

    return fmt


def _run_text(run_elem) -> str:
    """提取 run 的可见文本（w:t 元素文本拼接）。"""
    parts = []
    for t_elem in run_elem.findall(_w("t")):
        parts.append(t_elem.text or "")
    return "".join(parts)


def _is_endnote_field(run_elem) -> bool:
    """检测 run 是否包含 EndNote 引用域元素 (fldChar / instrText)。"""
    for tag in [_w("fldChar"), _w("instrText")]:
        if run_elem.find(tag) is not None:
            return True
    return False


def _is_special_run(run_elem) -> bool:
    """检测 run 是否为特殊 run（不应提取为普通文本）。"""
    special_tags = [
        _w("endnoteReference"), _w("footnoteReference"),
        _w("fldChar"), _w("instrText"),
        _w("endnoteRef"), _w("footnoteRef"),
        _w("separator"), _w("continuationSeparator"),
        _w("drawing"), _w("object"), _w("pict"),
    ]
    for tag in special_tags:
        if run_elem.find(tag) is not None:
            return True
    return False


def _parse_superscript_refs(sup_text: str) -> List[int]:
    """将上标文本解析为引用号列表。仅接受纯数字（可含逗号/范围）。"""
    if not _SUPERSCRIPT_REF_RE.match(sup_text):
        return []
    refs = []
    for part in re.split(r'[,，]', sup_text):
        part = part.strip()
        if not part:
            continue
        if '-' in part or '–' in part:
            bounds = re.split(r'[-–]', part)
            try:
                lo, hi = int(bounds[0]), int(bounds[1])
                if lo > _SUPERSCRIPT_REF_MAX:
                    continue
                hi = min(hi, _SUPERSCRIPT_REF_MAX)
                refs.extend(range(lo, hi + 1))
            except ValueError:
                pass
        else:
            try:
                n = int(part)
                if n <= _SUPERSCRIPT_REF_MAX:
                    refs.append(n)
            except ValueError:
                pass
    return refs


def _detect_ref_section_start(paragraphs_text: List[str]) -> int:
    """检测参考文献区起始段落索引。"""
    for i, text in enumerate(paragraphs_text):
        stripped = text.strip()
        for kw in _REF_KEYWORDS:
            if stripped == kw or stripped.startswith(kw):
                return i
    return -1


def _detect_ref_section_range(paragraphs_text: List[str]) -> Tuple[int, int]:
    """检测参考文献区的起止段落索引 (start, end)。
    
    返回 (start, end)，参考文献区为 [start, end)。
    未找到返回 (-1, -1)。
    结束条件：遇到下一个章节标题（研究内容、研究方案、Methods 等）。
    """
    start = _detect_ref_section_start(paragraphs_text)
    if start == -1:
        return -1, -1

    # 参考文献区结束条件：遇到下一个章节标题
    section_patterns = [
        r'^\d+[\.\s]', r'^[一二三四五六七八九十]+、',
        r'^研究内容', r'^研究方案', r'^创新点', r'^研究基础',
        r'^可行性', r'^预期成果', r'^经费预算',
        r'^Methods', r'^Results', r'^Discussion',
        r'^Conclusion', r'^Figure Legends',
        r'^附录', r'^Appendix',
    ]

    for i in range(start + 1, len(paragraphs_text)):
        stripped = paragraphs_text[i].strip()
        if not stripped:
            continue
        for pat in section_patterns:
            if re.match(pat, stripped, re.IGNORECASE):
                return start, i  # 参考文献区为 [start, i)

    return start, len(paragraphs_text)  # 未找到结束标志，到文档末尾


def _build_section_map(paragraphs_text: List[str]) -> Dict[int, str]:
    """构建段落→章节映射。"""
    section_map = {}
    current_section = "Front Matter"
    section_patterns = [
        ("Abstract", [r'^abstract$', r'^摘要$']),
        ("Keywords", [r'^keywords?', r'^关键词']),
        ("Introduction", [r'^1\.?\s*introduction', r'^引言$', r'^前言$']),
        ("Materials and Methods", [r'^2\.?\s*(?:materials?\s+and\s+)?methods?',
                                    r'^材料与方法', r'^方法$']),
        ("Results", [r'^3\.?\s*results?', r'^结果$']),
        ("Discussion", [r'^4\.?\s*discussion', r'^讨论$']),
        ("Conclusion", [r'^5\.?\s*conclusions?', r'^结论$']),
        ("References", [r'^references?$', r'^参考文献$']),
        ("Figure Legends", [r'^figure\s+legend', r'^图注$']),
    ]
    for pi, text in enumerate(paragraphs_text):
        stripped = text.strip()
        detected = False
        for sec_name, patterns in section_patterns:
            for pat in patterns:
                if re.search(pat, stripped, re.IGNORECASE):
                    current_section = sec_name
                    detected = True
                    break
            if detected:
                break
        section_map[pi] = current_section
    return section_map


def _detect_is_chinese(paragraphs_text: List[str]) -> bool:
    """检测文档是否主要为中文。"""
    full_text = "\n".join(paragraphs_text)
    cn_chars = len(re.findall(r"[\u4e00-\u9fff]", full_text))
    en_chars = len(re.findall(r"[a-zA-Z]", full_text))
    if cn_chars + en_chars == 0:
        return False
    return cn_chars > en_chars


def _extract_endnote_field_text(para_elem) -> List[Tuple[str, str]]:
    """提取段落中 EndNote 引用域的显示文本。

    返回 [(display_text, field_type)] 列表。
    field_type 为 'endnote' 或 'superscript_ref'。
    """
    results = []

    # 方式1: 检测 fldChar/instrText 序列中的 ADDIN EN.CITE
    in_field = False
    field_instr = []
    field_display_parts = []

    for child in para_elem:
        tag = child.tag
        if tag == _w("r"):
            fld = child.find(_w("fldChar"))
            instr = child.find(_w("instrText"))
            if fld is not None:
                fld_type = fld.get(_w("fldCharType"), "")
                if fld_type == "begin":
                    in_field = True
                    field_instr = []
                    field_display_parts = []
                elif fld_type == "end":
                    instr_text = "".join(field_instr)
                    if "ADDIN EN.CITE" in instr_text or "ADDIN EN.CITE" in instr_text.upper():
                        display = "".join(field_display_parts).strip()
                        if display:
                            results.append((display, "endnote"))
                    in_field = False
                    field_instr = []
                    field_display_parts = []
            elif instr is not None and in_field:
                field_instr.append(instr.text or "")
            elif in_field:
                # 域内的普通 run 提供显示文本
                t_elems = child.findall(_w("t"))
                for t in t_elems:
                    field_display_parts.append(t.text or "")

    # 方式2: 检测上标引用号 run
    for run_elem in para_elem.findall(_w("r")):
        fmt = _run_has_format(run_elem)
        if fmt["superscript"]:
            txt = _run_text(run_elem).strip()
            if txt and _parse_superscript_refs(txt):
                results.append((txt, "superscript_ref"))

    return results


def _count_field_elements(docx_path: Path) -> Dict[str, int]:
    """统计文档中的 fldChar/instrText 总数和 EndNote 专用计数。

    同时检测纯文本 ADDIN（域结构已损坏，ADDIN EN.CITE 以普通文本
    形式出现在 w:t 中而非 w:instrText 中），用于质量门预警。
    """
    total_fldchar = 0
    total_instrtext = 0
    endnote_cite_count = 0
    plain_addin_count = 0

    with zipfile.ZipFile(docx_path) as zf:
        if "word/document.xml" not in zf.namelist():
            return {
                "total_fldchar": 0,
                "total_instrtext": 0,
                "endnote_cite_count": 0,
                "plain_addin_count": 0,
                "field_structure_intact": True,
            }
        root = ET_fromstring(zf.read("word/document.xml"))

    for elem in root.iter():
        tag = elem.tag
        if tag == _w("fldChar"):
            total_fldchar += 1
        elif tag == _w("instrText"):
            total_instrtext += 1
            text = elem.text or ""
            if "ADDIN EN.CITE" in text or "ADDIN EN.CITE" in text.upper():
                endnote_cite_count += 1
        elif tag == _w("t"):
            # 检测纯文本 ADDIN（域结构已损坏的情况）
            text = elem.text or ""
            if "ADDIN EN.CITE" in text or "ADDIN EN.CITE" in text.upper():
                plain_addin_count += 1

    # 域结构完整性：有 EndNote 域但纯文本 ADDIN 也存在，或仅有纯文本 ADDIN
    field_structure_intact = (plain_addin_count == 0)

    return {
        "total_fldchar": total_fldchar,
        "total_instrtext": total_instrtext,
        "endnote_cite_count": endnote_cite_count,
        "plain_addin_count": plain_addin_count,
        "field_structure_intact": field_structure_intact,
    }


def _detect_vml_images(docx_path: Path) -> bool:
    """检测文档是否使用旧版 VML 格式图片（v:imagedata / w:pict）。

    VML 格式图片在 extract→rebuild 管道中会丢失。如果文档含 VML 图片
    且不含现代 w:drawing 格式图片，返回 True，提示跳过 rebuild 管道。
    """
    try:
        with zipfile.ZipFile(docx_path) as zf:
            if "word/document.xml" not in zf.namelist():
                return False
            doc_xml = zf.read("word/document.xml").decode("utf-8", errors="replace")
    except Exception:
        return False

    has_vml = ("v:imagedata" in doc_xml or "<w:pict" in doc_xml)
    has_drawing = "<w:drawing" in doc_xml
    # 纯 VML 文档（有 VML 但无 drawing）→ 需要跳过 rebuild
    # 混合格式文档（两者都有）→ rebuild 仍可能丢失 VML 部分，也返回 True
    return has_vml


def ET_fromstring(data):
    """安全解析 XML，处理命名空间。"""
    return etree.fromstring(data)


def _wrap_with_tokens(text: str, fmt: Dict[str, bool]) -> str:
    """根据格式属性用 token 包裹文本。

    嵌套顺序: bold > italic > sup/sub
    """
    result = text
    if fmt["superscript"]:
        result = f"{SUP_OPEN}{result}{SUP_CLOSE}"
    elif fmt["subscript"]:
        result = f"{SUB_OPEN}{result}{SUB_CLOSE}"
    if fmt["italic"]:
        result = f"{ITALIC_OPEN}{result}{ITALIC_CLOSE}"
    if fmt["bold"]:
        result = f"{BOLD_OPEN}{result}{BOLD_CLOSE}"
    return result


def _paragraph_to_token_text(para_elem, cit_counter: List[int],
                              img_counter: List[int] = None,
                              obj_counter: List[int] = None) -> Tuple[str, List[str]]:
    """将单个段落元素转换为带 token 标记的文本。

    返回 (token_text, citation_ids)。
    cit_counter 是一个单元素列表用于可变引用计数器。
    img_counter/obj_counter 用于图片/对象占位符编号。
    """
    if img_counter is None:
        img_counter = [0]
    if obj_counter is None:
        obj_counter = [0]

    parts = []
    citation_ids = []

    # 先提取 EndNote 引用域和上标引用
    endnote_fields = _extract_endnote_field_text(para_elem)
    endnote_display_texts = {disp for disp, _ in endnote_fields}

    for child in para_elem:
        tag = child.tag
        if tag == _w("r"):
            # 检测特殊 run（域元素、图片、对象等）
            if _is_special_run(child):
                # 上标引用号 run 需要处理为引用 token
                fmt = _run_has_format(child)
                if fmt["superscript"]:
                    txt = _run_text(child).strip()
                    if txt and _parse_superscript_refs(txt):
                        cit_counter[0] += 1
                        cit_id = f"CIT{cit_counter[0]:03d}"
                        display = txt.strip()
                        if not display.startswith('['):
                            display = f'[{display}]'
                        token = f"[[{cit_id}:{display}]]"
                        parts.append(token)
                        citation_ids.append(cit_id)
                        continue
                # 图片 run → 生成占位 token
                if child.find(_w("drawing")) is not None or child.find(_w("pict")) is not None:
                    img_counter[0] += 1
                    token = f"[[IMG{img_counter[0]:03d}]]"
                    parts.append(token)
                    continue
                # 嵌入对象 run → 生成占位 token
                if child.find(_w("object")) is not None:
                    obj_counter[0] += 1
                    token = f"[[OBJ{obj_counter[0]:03d}]]"
                    parts.append(token)
                    continue
                # EndNote 域 run（fldChar/instrText）→ 已由 _extract_endnote_field_text 处理
                # 跳过域结构 run 本身（显示文本由后续普通 run 提供）
                continue

            txt = _run_text(child)
            if not txt:
                continue

            fmt = _run_has_format(child)

            # 检查这段文本是否是 EndNote 域的显示文本
            # 如果是，用引用 token 替换
            if txt.strip() in endnote_display_texts:
                cit_counter[0] += 1
                cit_id = f"CIT{cit_counter[0]:03d}"
                display = txt.strip()
                if not display.startswith('['):
                    display = f'[{display}]'
                token = f"[[{cit_id}:{display}]]"
                if fmt["superscript"]:
                    token = f"{SUP_OPEN}{token}{SUP_CLOSE}"
                parts.append(token)
                citation_ids.append(cit_id)
                endnote_display_texts.discard(txt.strip())
                continue

            # 普通文本：用格式 token 包裹
            parts.append(_wrap_with_tokens(txt, fmt))

        elif tag == _w("hyperlink"):
            # 超链接内的 runs
            for sub_run in child.findall(_w("r")):
                if _is_special_run(sub_run):
                    # 超链接内的图片/对象也生成占位符
                    if sub_run.find(_w("drawing")) is not None or sub_run.find(_w("pict")) is not None:
                        img_counter[0] += 1
                        parts.append(f"[[IMG{img_counter[0]:03d}]]")
                    elif sub_run.find(_w("object")) is not None:
                        obj_counter[0] += 1
                        parts.append(f"[[OBJ{obj_counter[0]:03d}]]")
                    continue
                txt = _run_text(sub_run)
                if not txt:
                    continue
                fmt = _run_has_format(sub_run)
                parts.append(_wrap_with_tokens(txt, fmt))

    return "".join(parts), citation_ids


def extract_segments(docx_path: str | Path) -> Tuple[List[Dict[str, Any]], Dict[str, Any]]:
    """提取 DOCX 为段对象列表和统计信息。

    遍历正文段落和表格单元格段落，确保表格内容也被提取。

    返回:
        segments: List[Dict] — 每个段对象包含 id, source_text, translated_text,
                  section, is_ref_section, citation_ids, style,
                  is_table_cell, table_index, row_index, col_index
        source_stats: Dict — total_fldchar, total_instrtext, endnote_cite_count,
                       total_paragraphs, is_chinese
    """
    docx_path = Path(docx_path)
    doc = Document(str(docx_path))

    # 先获取纯文本用于章节检测（仅正文段落）
    paragraphs_text = []
    for para in doc.paragraphs:
        text = para.text.strip()
        paragraphs_text.append(text)

    ref_section_start, ref_section_end = _detect_ref_section_range(paragraphs_text)
    section_map = _build_section_map(paragraphs_text)
    is_chinese = _detect_is_chinese(paragraphs_text)

    # 统计域元素
    field_stats = _count_field_elements(docx_path)

    segments = []
    cit_counter = [0]
    img_counter = [0]
    obj_counter = [0]

    # 正文段落
    for i, para in enumerate(doc.paragraphs):
        para_elem = para._p
        token_text, citation_ids = _paragraph_to_token_text(
            para_elem, cit_counter, img_counter, obj_counter
        )

        section = section_map.get(i, "Unknown")
        is_ref = (ref_section_start != -1 and ref_section_start <= i < ref_section_end)

        # 统计段落中的图片/对象占位符数量
        img_count = len(re.findall(r'\[\[IMG\d+\]\]', token_text))
        obj_count = len(re.findall(r'\[\[OBJ\d+\]\]', token_text))

        segments.append({
            "id": i,
            "source_text": token_text,
            "translated_text": token_text,  # 初始复制
            "section": section,
            "is_ref_section": is_ref,
            "citation_ids": citation_ids,
            "style": para.style.name if para.style else "",
            "is_table_cell": False,
            "table_index": -1,
            "row_index": -1,
            "col_index": -1,
            "image_count": img_count,
            "object_count": obj_count,
        })

    # 表格单元格段落
    body_para_count = len(doc.paragraphs)
    seg_id = body_para_count
    for t_idx, table in enumerate(doc.tables):
        for r_idx, row in enumerate(table.rows):
            for c_idx, cell in enumerate(row.cells):
                for para in cell.paragraphs:
                    para_elem = para._p
                    token_text, citation_ids = _paragraph_to_token_text(
                        para_elem, cit_counter, img_counter, obj_counter
                    )

                    img_count = len(re.findall(r'\[\[IMG\d+\]\]', token_text))
                    obj_count = len(re.findall(r'\[\[OBJ\d+\]\]', token_text))

                    segments.append({
                        "id": seg_id,
                        "source_text": token_text,
                        "translated_text": token_text,
                        "section": "Table",
                        "is_ref_section": False,
                        "citation_ids": citation_ids,
                        "style": para.style.name if para.style else "",
                        "is_table_cell": True,
                        "table_index": t_idx,
                        "row_index": r_idx,
                        "col_index": c_idx,
                        "image_count": img_count,
                        "object_count": obj_count,
                    })
                    seg_id += 1

    source_stats = {
        **field_stats,
        "total_paragraphs": seg_id,
        "body_paragraphs": body_para_count,
        "table_count": len(doc.tables),
        "is_chinese": is_chinese,
        "ref_section_start": ref_section_start,
        "ref_section_end": ref_section_end,
        "total_image_count": img_counter[0],
        "total_object_count": obj_counter[0],
        "has_vml_images": _detect_vml_images(docx_path),
    }

    return segments, source_stats


def save_segments(segments: List[Dict], stats: Dict, output_path: str | Path) -> None:
    """保存段对象和统计信息为 JSON。"""
    payload = {
        "source_stats": stats,
        "segments": segments,
    }
    output_path = Path(output_path)
    output_path.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2),
        encoding="utf-8"
    )


def load_segments(json_path: str | Path) -> Tuple[List[Dict], Dict]:
    """加载段对象 JSON。"""
    data = json.loads(Path(json_path).read_text(encoding="utf-8"))
    return data.get("segments", []), data.get("source_stats", {})


# ============================================================================
# 重建：Segments → DOCX
# ============================================================================

class TokenParser:
    """解析带 token 标记的文本，生成 (text, format_attrs) 片段列表。

    format_attrs: {bold: bool, italic: bool, superscript: bool, subscript: bool,
                    is_citation: bool, citation_display: str}
    """

    # Token 正则
    TOKEN_RE = re.compile(
        r'\[\[CIT(\d+):(\[\d+(?:\s*[,，]\s*\d+)*(?:\s*[-–]\s*\d+)?\])\]\]'  # 引用 token
        r'|<<(B|I|SUP|SUB)>>'       # 开标签
        r'|<</(B|I|SUP|SUB)>>'      # 闭标签
    )

    def parse(self, text: str) -> List[Dict[str, Any]]:
        """解析 token 文本，返回片段列表。

        每个片段: {text, bold, italic, superscript, subscript, is_citation, citation_display}
        """
        segments = []
        pos = 0
        # 格式栈: [(tag, ...), ...]
        fmt_stack = []

        # 当前格式状态
        cur_fmt = {"bold": False, "italic": False,
                   "superscript": False, "subscript": False}

        for m in self.TOKEN_RE.finditer(text):
            # 添加前面的普通文本
            if m.start() > pos:
                plain = text[pos:m.start()]
                if plain:
                    segments.append(self._make_segment(plain, cur_fmt))

            pos = m.end()

            # 判断 token 类型
            citation_id = m.group(1)
            citation_display = m.group(2)
            open_tag = m.group(3)
            close_tag = m.group(4)

            if citation_display is not None:
                # 引用 token
                segments.append({
                    "text": "",
                    "bold": cur_fmt["bold"],
                    "italic": cur_fmt["italic"],
                    "superscript": cur_fmt["superscript"],
                    "subscript": cur_fmt["subscript"],
                    "is_citation": True,
                    "citation_display": citation_display,
                    "citation_id": citation_id,
                })
            elif open_tag is not None:
                # 开标签
                fmt_stack.append(open_tag)
                cur_fmt = self._update_fmt(fmt_stack)
            elif close_tag is not None:
                # 闭标签 — 验证配对
                if fmt_stack and fmt_stack[-1] == close_tag:
                    fmt_stack.pop()
                    cur_fmt = self._update_fmt(fmt_stack)
                else:
                    # 不配对 — 作为普通文本处理
                    segments.append(self._make_segment(m.group(0), cur_fmt))

        # 添加尾部普通文本
        if pos < len(text):
            plain = text[pos:]
            if plain:
                segments.append(self._make_segment(plain, cur_fmt))

        # 如果有未闭合的格式标签，记录但不阻断
        # (质量门会检测到)

        return segments

    def _update_fmt(self, stack: List[str]) -> Dict[str, bool]:
        """根据格式栈更新当前格式状态。"""
        fmt = {"bold": False, "italic": False,
               "superscript": False, "subscript": False}
        for tag in stack:
            if tag == "B":
                fmt["bold"] = True
            elif tag == "I":
                fmt["italic"] = True
            elif tag == "SUP":
                fmt["superscript"] = True
            elif tag == "SUB":
                fmt["subscript"] = True
        return fmt

    def _make_segment(self, text: str, fmt: Dict[str, bool]) -> Dict[str, Any]:
        return {
            "text": text,
            "bold": fmt["bold"],
            "italic": fmt["italic"],
            "superscript": fmt["superscript"],
            "subscript": fmt["subscript"],
            "is_citation": False,
            "citation_display": "",
        }


def _create_run_with_format(para, text: str, fmt: Dict[str, bool],
                             font_size_pt: float = None) -> Any:
    """在段落中创建带格式的 run。"""
    run = para.add_run(text)

    cfg = DOCX_FORMAT
    size = font_size_pt or cfg["font_size_pt"]

    # 设置字体
    run.font.size = Pt(size)
    run.font.name = cfg["font_en"]
    rpr = run._r.get_or_add_rPr()
    rFonts = rpr.find(qn("w:rFonts"))
    if rFonts is None:
        rFonts = OxmlElement("w:rFonts")
        rpr.insert(0, rFonts)
    rFonts.set(qn("w:eastAsia"), cfg["font_cn"])
    rFonts.set(qn("w:ascii"), cfg["font_en"])
    rFonts.set(qn("w:hAnsi"), cfg["font_en"])

    # 应用格式
    if fmt.get("bold"):
        run.bold = True
    if fmt.get("italic"):
        run.italic = True
    if fmt.get("superscript"):
        run.font.superscript = True
    if fmt.get("subscript"):
        run.font.subscript = True

    return run


def _create_citation_run(para, citation_display: str, fmt: Dict[str, bool],
                           font_size_pt: float = None) -> Any:
    """在段落中创建引用 run。

    citation_display 是引用显示文本，如 "[1]" 或 "[1,2]"。
    保留原始格式（上标等）。
    """
    # 引用显示文本作为普通文本 run 创建，保留格式属性
    run = _create_run_with_format(para, citation_display, fmt, font_size_pt)
    return run


def _is_heading_style(style_name: str) -> bool:
    """判断样式是否为标题。"""
    return (style_name.startswith("Heading") or
            style_name.startswith("标题") or
            style_name.startswith("Title"))


def _set_paragraph_format(para, is_heading: bool = False,
                           is_ref_section: bool = False,
                           font_size_pt: float = None):
    """设置段落标准格式。"""
    cfg = DOCX_FORMAT
    size = font_size_pt or cfg["font_size_pt"]

    pf = para.paragraph_format
    pf.line_spacing = Pt(size * cfg["line_spacing"])
    pf.space_before = Pt(cfg["space_before_pt"])
    pf.space_after = Pt(cfg["space_after_pt"])

    if is_heading or is_ref_section:
        pf.first_line_indent = Pt(0)
        pPr = para._p.get_or_add_pPr()
        ind = pPr.find(qn("w:ind"))
        if ind is not None:
            ind.attrib.pop(qn("w:firstLineChars"), None)
            ind.attrib.pop(qn("w:firstLine"), None)
    else:
        pf.first_line_indent = Pt(size * cfg["first_line_indent_chars"])
        pPr = para._p.get_or_add_pPr()
        ind = pPr.find(qn("w:ind"))
        if ind is None:
            ind = OxmlElement("w:ind")
            pPr.append(ind)
        ind.set(qn("w:firstLineChars"), str(int(cfg["first_line_indent_chars"] * 100)))


# ============================================================================
# 原地修改模式重建（P0-1: 保留原始格式/图片/域/表格）
# ============================================================================

def _is_special_run_elem(run_elem) -> bool:
    """检测 run 是否包含特殊元素（图片/域/对象），不应被文本替换删除。"""
    special_tags = [
        _w("drawing"), _w("pict"), _w("object"),
        _w("fldChar"), _w("instrText"),
    ]
    for tag in special_tags:
        if run_elem.find(tag) is not None:
            return True
    return False


def _get_para_default_rpr(para) -> Optional[Any]:
    """提取段落默认 rPr（从 pPr/rPr 或段落样式的 rPr）。
    
    用于新建 run 时继承原段落的字体/字号/颜色。
    """
    p_elem = para._p
    ppr = p_elem.find(_w("pPr"))
    if ppr is not None:
        rpr = ppr.find(_w("rPr"))
        if rpr is not None:
            return copy.deepcopy(rpr)
    
    # 尝试从段落样式获取
    try:
        style_name = para.style.name if para.style else ""
        if style_name and style_name != "Normal":
            style_elem = para.part.styles.element
            for style in style_elem.findall(_w("style")):
                if style.get(_w("styleId"), "") == style_name:
                    rpr = style.find(_w("rPr"))
                    if rpr is not None:
                        return copy.deepcopy(rpr)
    except Exception:
        pass
    
    return None


def _create_inplace_run(para, text: str, fmt: Dict[str, bool],
                         base_rpr: Optional[Any] = None) -> Any:
    """在段落中创建一个 run，继承 base_rpr 的字体/字号/颜色，叠加 fmt 的格式属性。
    
    与 _create_run_with_format 不同，此函数不强制设置标准字体/字号，
    而是继承原段落的默认 rPr，保留原始字体/字号/颜色。
    """
    run = para.add_run(text)
    r_elem = run._r

    # 继承 base_rpr（字体/字号/颜色）
    if base_rpr is not None:
        existing_rpr = r_elem.find(_w("rPr"))
        if existing_rpr is not None:
            r_elem.remove(existing_rpr)
        new_rpr = copy.deepcopy(base_rpr)
        r_elem.insert(0, new_rpr)

    # 叠加格式属性（bold/italic/sup/sub）
    if fmt.get("bold"):
        run.bold = True
    if fmt.get("italic"):
        run.italic = True
    if fmt.get("superscript"):
        run.font.superscript = True
    if fmt.get("subscript"):
        run.font.subscript = True

    return run


def _replace_paragraph_text_inplace(para, new_token_text: str) -> None:
    """原地替换段落文本内容，保留段落级格式和特殊 run（图片/域/对象）。
    
    策略：
    1. 提取段落默认 rPr（字体/字号/颜色）
    2. 遍历段落子元素，分离普通文本 run 和特殊 run（图片/域/对象）
    3. 删除普通文本 run，保留特殊 run 及其位置
    4. 用 TokenParser 解析 new_token_text，在特殊 run 之间插入新 run
    5. 新 run 继承段落默认 rPr，格式属性按 token 设置
    """
    para_elem = para._p
    base_rpr = _get_para_default_rpr(para)

    # 分离普通 run 和特殊 run，记录特殊 run 的位置
    special_runs = []  # [(index_in_children, run_elem)]
    children = list(para_elem)

    for i, child in enumerate(children):
        if child.tag == _w("r"):
            if _is_special_run_elem(child):
                special_runs.append((i, child))

    # 如果段落全部是特殊 run（如纯图片段落），不修改
    if special_runs and len(special_runs) == len([c for c in children if c.tag == _w("r")]):
        # 检查是否有普通文本 run
        has_text_run = False
        for child in children:
            if child.tag == _w("r") and not _is_special_run_elem(child):
                has_text_run = True
                break
        if not has_text_run and not new_token_text.strip():
            return  # 纯特殊 run 段落，不修改

    # 删除普通文本 run（保留特殊 run、pPr、bookmark 等非 run 元素）
    for child in list(para_elem):
        if child.tag == _w("r") and not _is_special_run_elem(child):
            para_elem.remove(child)

    # 解析 token 文本
    parser = TokenParser()
    pieces = parser.parse(new_token_text)

    # 如果没有特殊 run，直接在段落末尾追加新 run
    if not special_runs:
        for piece in pieces:
            if piece["is_citation"]:
                # 引用 run — 作为普通文本处理（显示文本）
                _create_inplace_run(para, piece["citation_display"], piece, base_rpr)
            elif piece["text"]:
                _create_inplace_run(para, piece["text"], piece, base_rpr)
        return

    # 有特殊 run：需要在特殊 run 之间插入文本 run
    # 策略：将 pieces 按 [[IMG:序号]] / [[OBJ:序号]] 占位符分割，
    # 在特殊 run 之前插入对应的文本 pieces
    # 简化处理：将所有文本 pieces 插入到第一个特殊 run 之前
    # （精确的 run 间插入需要记录占位符与特殊 run 的映射，后续优化）

    # 找到第一个特殊 run 的位置
    first_special_idx = None
    for i, child in enumerate(list(para_elem)):
        if child.tag == _w("r") and _is_special_run_elem(child):
            first_special_idx = i
            break

    if first_special_idx is not None:
        # 在第一个特殊 run 之前插入文本 pieces
        insert_idx = first_special_idx
        for piece in pieces:
            if piece["is_citation"]:
                run = _create_inplace_run(para, piece["citation_display"], piece, base_rpr)
                para_elem.insert(insert_idx, run._r)
                insert_idx += 1
            elif piece["text"]:
                run = _create_inplace_run(para, piece["text"], piece, base_rpr)
                para_elem.insert(insert_idx, run._r)
                insert_idx += 1
    else:
        # 无特殊 run（已被前面的逻辑处理），直接追加
        for piece in pieces:
            if piece["is_citation"]:
                _create_inplace_run(para, piece["citation_display"], piece, base_rpr)
            elif piece["text"]:
                _create_inplace_run(para, piece["text"], piece, base_rpr)


def rebuild_docx_inplace(segments: List[Dict], template_docx_path: str | Path,
                          output_path: str | Path) -> None:
    """原地修改模式重建 DOCX。
    
    仅修改 translated_text != source_text 的段落，
    保留未修改段落的原始 OOXML 结构（格式、图片、域、表格）。
    
    已修改段落：
    - 保留段落级格式（pPr：行距、缩进、对齐、样式）
    - 保留特殊 run（图片/域/对象）在原位置
    - 普通 run 按 token 重建，继承原段落默认 rPr（字体/字号/颜色）
    """
    template_docx_path = Path(template_docx_path)
    output_path = Path(output_path)

    doc = Document(str(template_docx_path))

    # 正文段落：按 segment id 匹配
    body_paras = list(doc.paragraphs)
    body_segments = [s for s in segments if not s.get("is_table_cell", False)]

    for seg in body_segments:
        if seg.get("translated_text", "") == seg.get("source_text", ""):
            continue  # 未修改，保留原始 OOXML

        para_idx = seg.get("id", -1)
        if para_idx < 0 or para_idx >= len(body_paras):
            continue

        para = body_paras[para_idx]
        _replace_paragraph_text_inplace(para, seg.get("translated_text", ""))

    # 表格单元格段落：按 (table_index, row_index, col_index) 定位
    table_segments = [s for s in segments if s.get("is_table_cell", False)]
    for seg in table_segments:
        if seg.get("translated_text", "") == seg.get("source_text", ""):
            continue

        t_idx = seg.get("table_index", -1)
        r_idx = seg.get("row_index", -1)
        c_idx = seg.get("col_index", -1)
        if t_idx < 0 or t_idx >= len(doc.tables):
            continue
        table = doc.tables[t_idx]
        if r_idx < 0 or r_idx >= len(table.rows):
            continue
        row = table.rows[r_idx]
        if c_idx < 0 or c_idx >= len(row.cells):
            continue
        cell = row.cells[c_idx]

        # 表格单元格可能有多个段落，按 segment 在单元格内的顺序匹配
        cell_paras = cell.paragraphs
        # 简化：取单元格第一个段落进行替换
        if cell_paras:
            _replace_paragraph_text_inplace(cell_paras[0], seg.get("translated_text", ""))

    doc.save(str(output_path))


def rebuild_docx(segments: List[Dict], template_docx_path: str | Path,
                  output_path: str | Path) -> None:
    """从段对象重建 DOCX（原地修改模式）。

    委托给 rebuild_docx_inplace：仅修改 translated_text != source_text 的段落，
    保留未修改段落的原始 OOXML 结构（格式、图片、域、表格）。
    """
    rebuild_docx_inplace(segments, template_docx_path, output_path)


# ============================================================================
# Token 校验工具
# ============================================================================

def validate_token_integrity(source_text: str, translated_text: str) -> Dict[str, Any]:
    """校验 source_text 和 translated_text 中的 token 完整性。

    返回:
        {valid: bool, issues: [str], source_citations: int, translated_citations: int,
         source_format_tokens: int, translated_format_tokens: int}
    """
    source_cits = CITATION_TOKEN_RE.findall(source_text)
    translated_cits = CITATION_TOKEN_RE.findall(translated_text)

    source_fmt = FORMAT_TOKEN_RE.findall(source_text)
    translated_fmt = FORMAT_TOKEN_RE.findall(translated_text)

    issues = []

    # 引用 token 数量校验
    source_cit_ids = set(m[0] for m in source_cits)
    translated_cit_ids = set(m[0] for m in translated_cits)

    if source_cit_ids != translated_cit_ids:
        missing = source_cit_ids - translated_cit_ids
        extra = translated_cit_ids - source_cit_ids
        if missing:
            issues.append(f"Missing citation tokens: {missing}")
        if extra:
            issues.append(f"Extra citation tokens: {extra}")

    # 引用显示文本校验（内容不应被修改）
    source_cit_displays = {m[1] for m in source_cits}
    translated_cit_displays = {m[1] for m in translated_cits}
    if source_cit_displays != translated_cit_displays:
        issues.append("Citation display texts were modified")

    # 格式 token 配对校验
    def _check_pairing(text: str) -> List[str]:
        stack = []
        problems = []
        for m in FORMAT_TOKEN_RE.finditer(text):
            open_tag = m.group(1)
            close_tag = m.group(2)
            if open_tag:
                stack.append(open_tag)
            elif close_tag:
                if stack and stack[-1] == close_tag:
                    stack.pop()
                else:
                    problems.append(f"Mismatched closing tag: <</{close_tag}>>")
        if stack:
            problems.append(f"Unclosed format tags: {stack}")
        return problems

    source_pairing = _check_pairing(source_text)
    translated_pairing = _check_pairing(translated_text)

    if translated_pairing:
        issues.extend(f"[translated] {p}" for p in translated_pairing)

    return {
        "valid": len(issues) == 0,
        "issues": issues,
        "source_citations": len(source_cits),
        "translated_citations": len(translated_cits),
        "source_format_tokens": len(source_fmt),
        "translated_format_tokens": len(translated_fmt),
    }


def strip_tokens(text: str) -> str:
    """去除文本中的所有 token 标记，返回纯文本。"""
    # 去除引用 token，保留显示文本（group 2 是 display text）
    text = CITATION_TOKEN_RE.sub(r'\2', text)
    # 去除格式 token
    text = FORMAT_TOKEN_RE.sub('', text)
    return text


def count_format_tokens(text: str) -> Dict[str, int]:
    """统计文本中各类 token 的数量。"""
    counts = {"bold": 0, "italic": 0, "sup": 0, "sub": 0, "citation": 0}

    for m in FORMAT_TOKEN_RE.finditer(text):
        tag = m.group(1) or m.group(2)
        if tag == "B":
            counts["bold"] += 1
        elif tag == "I":
            counts["italic"] += 1
        elif tag == "SUP":
            counts["sup"] += 1
        elif tag == "SUB":
            counts["sub"] += 1

    counts["citation"] = len(CITATION_TOKEN_RE.findall(text))
    return counts


# ============================================================================
# 残留检测
# ============================================================================

def detect_token_residue(docx_path: str | Path) -> Dict[str, List[str]]:
    """检测重建后 DOCX 中是否有 token 标记残留。

    返回 {format_markers: [str], citation_placeholders: [str]}
    """
    doc = Document(str(docx_path))
    format_markers = []
    citation_placeholders = []

    for para in doc.paragraphs:
        text = para.text
        # 格式标记残留
        for m in FORMAT_TOKEN_RE.finditer(text):
            format_markers.append(m.group(0))
        # 引用占位符残留
        if "[[CIT" in text:
            for m in CITATION_TOKEN_RE.finditer(text):
                citation_placeholders.append(m.group(0))
            # 也检测不完整的占位符
            if "[[CIT" in text and "]]" not in text[text.find("[[CIT"):]:
                citation_placeholders.append(text[text.find("[[CIT"):text.find("[[CIT")+20])

    return {
        "format_markers": format_markers,
        "citation_placeholders": citation_placeholders,
    }
