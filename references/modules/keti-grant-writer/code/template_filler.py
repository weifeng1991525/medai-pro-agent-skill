#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
模板原位填写引擎 v14

核心设计原则：
    不能改变模版的任何文字与格式，只在模版中进行填写。

实现方式：
    1. 将模板文件复制到输出路径
    2. 打开输出副本（不修改原始模板）
    3. 找到各填写区域（两个标记段落之间的空白段落）
    4. 在填写区域的第一个空白段落之前插入新段落（XML级别操作）
    5. 删除原有的空白占位段落
    6. 保存输出文件

关键技术：
    - 使用 lxml 直接操作 Word XML，在指定段落前插入新段落
    - 新段落格式：宋体/Times New Roman 小四(12pt)，1.5倍行距(440 exact)，
      首行缩进2字符，段前段后0
    - 参考文献编号 [1] 等设置为上标
    - 二级标题（x.x 格式）整行加粗
    - 所有模板原有文字、格式、颜色（蓝色标题等）完全保留

v14 相比 v13 的核心改变：
    - 旧方式：创建新文档，逐段复制模板段落，在中间插入内容
    - 新方式：直接在模板副本上原位插入内容，不复制任何模板段落
    - 优势：100% 保留模板原有格式，包括页面设置、节属性、样式等
"""

import os
import re
import shutil
from copy import deepcopy
from typing import List, Dict, Optional, Tuple

from docx import Document
from docx.shared import Pt, Cm, RGBColor
from docx.enum.text import WD_LINE_SPACING
from docx.oxml.ns import qn
from docx.oxml import OxmlElement
from lxml import etree


# ============================================================================
# 常量
# ============================================================================

# Word XML 命名空间
W_NS = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"

# 正文格式（小四 = 12pt = 24 half-points）
BODY_FONT_SIZE_HP = 24       # half-points
BODY_LINE_SPACING = 440      # twips, exact (≈22pt, 1.5x for 14pt template base)
BODY_FIRST_LINE_CHARS = 200  # 200/100 = 2 chars
BODY_FIRST_LINE_TWIPS = 480  # ≈2字符缩进

# 参考文献格式（不缩进）
REF_FIRST_LINE_CHARS = 0
REF_FIRST_LINE_TWIPS = 0

# 各项目类型的填写区域配置
# 每个区域：(start_marker, end_marker, section_key)
# start_marker: 该区域开始标记（此段落之后插入内容）
# end_marker: 该区域结束标记（此段落之前停止，不删除此段落）
FILL_ZONES = {
    "面上": [
        {
            "key": "rationale",
            "start_marker": "（为什么要开展此项研究，研究的科学技术价值如何）",
            "end_marker": "（二）研究内容：",
            "description": "立项依据"
        },
        {
            "key": "research_content",
            "start_marker": "（提纲不做限制，请按照研究工作的自身逻辑撰写。应提炼出特色与创新点、年度研究计划）",
            "end_marker": "（三）研究基础：",
            "description": "研究内容"
        },
    ],
    "青年": [
        {
            "key": "rationale",
            "start_marker": "（为什么要开展此项研究，研究的科学技术价值如何）",
            "end_marker": "（二）研究内容",
            "description": "立项依据"
        },
        {
            "key": "research_content",
            "start_marker": "（提纲不做限制，请按照研究工作的自身逻辑撰写。应提炼出特色与创新点、年度研究计划）",
            "end_marker": "（三）研究基础",
            "description": "研究内容"
        },
    ],
    "地区": [
        {
            "key": "rationale",
            "start_marker": "1. 项目的立项依据",
            "end_marker": "2. 项目的研究内容、研究目标",
            "description": "立项依据"
        },
        {
            "key": "research_content",
            "start_marker": "2. 项目的研究内容、研究目标",
            "end_marker": "3. 拟采取的研究方案及可行性分析",
            "description": "研究内容"
        },
        {
            "key": "research_scheme",
            "start_marker": "3. 拟采取的研究方案及可行性分析",
            "end_marker": "4. 本项目的特色与创新之处",
            "description": "研究方案"
        },
        {
            "key": "innovation",
            "start_marker": "4. 本项目的特色与创新之处",
            "end_marker": "5. 年度研究计划及预期研究结果",
            "description": "特色与创新"
        },
        {
            "key": "annual_plan",
            "start_marker": "5. 年度研究计划及预期研究结果",
            "end_marker": "（二）研究基础与工作条件",
            "description": "年度计划"
        },
    ],
    "省课题": [
        {
            "key": "rationale",
            "start_marker": "1.项目的立项依据",
            "end_marker": "2.项目的研究内容、研究目标,以及拟解决的关键科学问题。",
            "description": "立项依据"
        },
        {
            "key": "research_content",
            "start_marker": "2.1 研究内容",
            "end_marker": "2.2 研究目标",
            "description": "研究内容"
        },
        {
            "key": "research_objectives",
            "start_marker": "2.2 研究目标",
            "end_marker": "2.3 拟解决的关键科学问题",
            "description": "研究目标"
        },
        {
            "key": "key_questions",
            "start_marker": "2.3 拟解决的关键科学问题",
            "end_marker": "3.拟采取的研究方案及可行性分析。",
            "description": "关键科学问题"
        },
        {
            "key": "research_scheme",
            "start_marker": "3.1 实验方法",
            "end_marker": "3.2 技术路线",
            "description": "实验方法"
        },
        {
            "key": "technical_roadmap",
            "start_marker": "3.2 技术路线",
            "end_marker": "3.3 关键技术说明",
            "description": "技术路线"
        },
        {
            "key": "key_technologies",
            "start_marker": "3.3 关键技术说明",
            "end_marker": "3.4 可行性分析",
            "description": "关键技术说明"
        },
        {
            "key": "feasibility",
            "start_marker": "3.4 可行性分析",
            "end_marker": "4.本项目的特色与创新之处。",
            "description": "可行性分析"
        },
        {
            "key": "innovation",
            "start_marker": "4.本项目的特色与创新之处。",
            "end_marker": "5.年度研究计划。",
            "description": "特色与创新"
        },
        {
            "key": "annual_plan_year1",
            "start_marker": "2026年1月-2026-12月：",
            "end_marker": "2027年1月-2027-12月：",
            "description": "2026年度计划"
        },
        {
            "key": "annual_plan_year2",
            "start_marker": "2027年1月-2027-12月：",
            "end_marker": "2028年1月-2028-12月：",
            "description": "2027年度计划"
        },
        {
            "key": "annual_plan_year3",
            "start_marker": "2028年1月-2028-12月：",
            "end_marker": "6. 预期研究结果。",
            "description": "2028年度计划"
        },
        {
            "key": "expected_outcomes",
            "start_marker": "6. 预期研究结果。",
            "end_marker": "（二）研究基础与工作条件",
            "description": "预期研究结果"
        },
        {
            "key": "work_achievements",
            "start_marker": "已取得的研究工作成绩",
            "end_marker": "与本项目相关的研究工作积累",
            "description": "已取得的研究工作成绩"
        },
        {
            "key": "preliminary_work",
            "start_marker": "与本项目相关的研究工作积累",
            "end_marker": "2.工作条件。",
            "description": "与本项目相关的研究工作积累"
        },
        {
            "key": "work_conditions",
            "start_marker": "2.工作条件。",
            "end_marker": "3.项目组人员简介。",
            "description": "工作条件"
        },
        {
            "key": "team_profile",
            "start_marker": "3.项目组人员简介。",
            "end_marker": "4.承担科研项目情况。",
            "description": "项目组人员简介"
        },
        {
            "key": "ongoing_projects",
            "start_marker": "4.承担科研项目情况。",
            "end_marker": "5.完成海南省自然科学基金项目情况。",
            "description": "承担科研项目情况"
        },
        {
            "key": "previous_hainan_fund",
            "start_marker": "5.完成海南省自然科学基金项目情况。",
            "end_marker": "（三）项目的组织实施",
            "description": "完成海南省自然科学基金项目情况"
        },
        {
            "key": "organization_measures",
            "start_marker": "1.项目的组织管理措施。",
            "end_marker": "2.项目依托单位与合作研究单位责任分工和经费分配。",
            "description": "组织管理措施"
        },
        {
            "key": "responsibility_and_budget",
            "start_marker": "2.项目依托单位与合作研究单位责任分工和经费分配。",
            "end_marker": "3.项目实施地点及规模。",
            "description": "责任分工和经费分配"
        },
        {
            "key": "site_and_scale",
            "start_marker": "3.项目实施地点及规模。",
            "end_marker": "（四）经费预算说明",
            "description": "项目实施地点及规模"
        },
        {
            "key": "budget_explanation",
            "start_marker": "项目计划总经费中除了申请海南省自然科学基金资助经费以外的其他经费来源和保障措施。",
            "end_marker": "（五）其他附件清单",
            "description": "经费预算说明"
        },
        {
            "key": "attachment_list",
            "start_marker": "（五）其他附件清单（附件材料扫描后一并上传到申报系统）",
            "end_marker": "八、附件清单",
            "description": "其他附件清单"
        },
    ],
}


# ============================================================================
# XML 辅助函数
# ============================================================================

def _make_w_tag(tag: str) -> str:
    """生成带命名空间的 w: 标签"""
    return f"{{{W_NS}}}{tag}"


def _new_paragraph_element(
    text_lines: List[str],
    is_title: bool = False,
    is_reference: bool = False,
    is_secondary_title: bool = False,
    has_superscript_refs: bool = False,
) -> etree._Element:
    """
    创建一个新的 <w:p> XML 元素

    参数：
        text_lines: 段落文本（通常只有一行，但可以包含上标引用）
        is_title: 是否为一级标题（加粗）
        is_reference: 是否为参考文献（不缩进）
        is_secondary_title: 是否为二级标题（x.x 格式，加粗）
        has_superscript_refs: 是否包含 [1] 等上标引用（由调用方处理）

    返回：
        <w:p> XML 元素
    """
    # 创建段落元素
    p = OxmlElement('w:p')

    # ── 段落属性 pPr ──────────────────────────────────────────────────────────
    pPr = OxmlElement('w:pPr')

    # snapToGrid=0
    snapToGrid = OxmlElement('w:snapToGrid')
    snapToGrid.set(qn('w:val'), '0')
    pPr.append(snapToGrid)

    # 行距：440 exact
    spacing = OxmlElement('w:spacing')
    spacing.set(qn('w:line'), str(BODY_LINE_SPACING))
    spacing.set(qn('w:lineRule'), 'exact')
    spacing.set(qn('w:before'), '0')
    spacing.set(qn('w:after'), '0')
    pPr.append(spacing)

    # 缩进
    ind = OxmlElement('w:ind')
    if is_reference:
        # 参考文献：不缩进
        pass
    else:
        ind.set(qn('w:firstLineChars'), str(BODY_FIRST_LINE_CHARS))
        ind.set(qn('w:firstLine'), str(BODY_FIRST_LINE_TWIPS))
    pPr.append(ind)

    # 段落级别 rPr（字体大小）
    pRpr = OxmlElement('w:rPr')
    sz = OxmlElement('w:sz')
    sz.set(qn('w:val'), str(BODY_FONT_SIZE_HP))
    szCs = OxmlElement('w:szCs')
    szCs.set(qn('w:val'), str(BODY_FONT_SIZE_HP))
    pRpr.append(sz)
    pRpr.append(szCs)
    pPr.append(pRpr)

    p.append(pPr)

    return p


def _make_run_element(
    text: str,
    bold: bool = False,
    superscript: bool = False,
    font_size_hp: int = BODY_FONT_SIZE_HP,
    is_english_only: bool = False,
) -> etree._Element:
    """
    创建一个 <w:r> run 元素

    参数：
        text: run 文本
        bold: 是否加粗
        superscript: 是否上标
        font_size_hp: 字体大小（half-points）
        is_english_only: 是否纯英文（使用 Times New Roman）
    """
    r = OxmlElement('w:r')
    rPr = OxmlElement('w:rPr')

    # 字体
    rFonts = OxmlElement('w:rFonts')
    if is_english_only:
        rFonts.set(qn('w:ascii'), 'Times New Roman')
        rFonts.set(qn('w:hAnsi'), 'Times New Roman')
    else:
        rFonts.set(qn('w:ascii'), '宋体')
        rFonts.set(qn('w:eastAsia'), '宋体')
        rFonts.set(qn('w:hAnsi'), '宋体')
        rFonts.set(qn('w:cs'), '宋体')
    rPr.append(rFonts)

    # 加粗
    if bold:
        b = OxmlElement('w:b')
        bCs = OxmlElement('w:bCs')
        rPr.append(b)
        rPr.append(bCs)

    # 上标
    if superscript:
        vertAlign = OxmlElement('w:vertAlign')
        vertAlign.set(qn('w:val'), 'superscript')
        rPr.append(vertAlign)

    # 字体大小
    sz = OxmlElement('w:sz')
    sz.set(qn('w:val'), str(font_size_hp))
    szCs = OxmlElement('w:szCs')
    szCs.set(qn('w:val'), str(font_size_hp))
    rPr.append(sz)
    rPr.append(szCs)

    r.append(rPr)

    # 文本
    t = OxmlElement('w:t')
    if text.startswith(' ') or text.endswith(' '):
        t.set('{http://www.w3.org/XML/1998/namespace}space', 'preserve')
    t.text = text
    r.append(t)

    return r


def _is_title_line(text: str) -> bool:
    """判断是否为一级标题行（数字.空格 开头，如 "1. 研究背景"）"""
    return bool(re.match(r'^\d+[\.\s]', text.strip())) and len(text.strip()) < 60


def _is_secondary_title_line(text: str) -> bool:
    """判断是否为二级标题行（x.x 格式，如 "1.1 研究背景"）"""
    return bool(re.match(r'^\d+\.\d+[\s\.]', text.strip())) and len(text.strip()) < 80


def _is_reference_line(text: str) -> bool:
    """判断是否为参考文献行"""
    stripped = text.strip()
    # 以数字编号开头，如 [1] 或 1.
    if re.match(r'^\[\d+\]', stripped):
        return True
    # 参考文献标题行
    if stripped in ('参考文献', 'References'):
        return True
    return False


def _split_text_with_superscript_refs(text: str) -> List[Tuple[str, bool]]:
    """
    将文本按 [数字] 引用拆分为 (文本片段, 是否上标) 的列表

    例如：
        "胃癌是恶性肿瘤[1]，预后不良[2,3]。"
        → [("胃癌是恶性肿瘤", False), ("[1]", True), ("，预后不良", False), ("[2,3]", True), ("。", False)]
    """
    parts = []
    pattern = r'(\[\d+(?:[-,]\d+)*\])'
    segments = re.split(pattern, text)
    for seg in segments:
        if not seg:
            continue
        if re.match(r'^\[\d+(?:[-,]\d+)*\]$', seg):
            parts.append((seg, True))   # 上标
        else:
            parts.append((seg, False))  # 普通文本
    return parts


def _has_chinese(text: str) -> bool:
    """判断文本是否包含中文字符"""
    return bool(re.search(r'[\u4e00-\u9fff]', text))


def _build_paragraph_xml(
    text: str,
    is_title: bool = False,
    is_reference: bool = False,
    is_secondary_title: bool = False,
) -> etree._Element:
    """
    构建完整的段落 XML 元素，包含正确的格式和上标引用

    参数：
        text: 段落文本（可能包含 [1] 等引用标记）
        is_title: 是否为一级标题
        is_reference: 是否为参考文献
        is_secondary_title: 是否为二级标题（加粗）

    返回：
        完整的 <w:p> XML 元素
    """
    bold = is_title or is_secondary_title

    # 创建段落基础结构
    p = _new_paragraph_element(
        text_lines=[text],
        is_title=is_title,
        is_reference=is_reference,
        is_secondary_title=is_secondary_title,
    )

    # 拆分文本（处理上标引用）
    parts = _split_text_with_superscript_refs(text)

    for part_text, is_superscript in parts:
        if not part_text:
            continue
        # 判断是否纯英文/数字（用于字体选择）
        is_eng = not _has_chinese(part_text)
        run = _make_run_element(
            text=part_text,
            bold=bold,
            superscript=is_superscript,
            is_english_only=is_eng,
        )
        p.append(run)

    return p


# ============================================================================
# 核心填写函数
# ============================================================================

def _find_fill_zone(
    paragraphs: List,
    start_marker: str,
    end_marker: str,
) -> Tuple[Optional[int], Optional[int]]:
    """
    在段落列表中找到填写区域的边界索引

    参数：
        paragraphs: 文档段落列表
        start_marker: 开始标记（此段落之后插入内容）
        end_marker: 结束标记（此段落之前停止）

    返回：
        (start_idx, end_idx)：
            start_idx: 开始标记段落的索引（内容插入在此之后）
            end_idx: 结束标记段落的索引（内容插入在此之前）
        若未找到则返回 (None, None)
    """
    start_idx = None
    end_idx = None

    def _normalize(text: str) -> str:
        return re.sub(r"\s+", "", text or "")

    start_exact = _normalize(start_marker)
    end_exact = _normalize(end_marker)
    normalized_texts = [_normalize(para.text.strip()) for para in paragraphs]

    for i, text in enumerate(normalized_texts):
        if text == start_exact:
            start_idx = i
            break
    if start_idx is None:
        for i, text in enumerate(normalized_texts):
            if start_exact in text:
                start_idx = i
                break

    if start_idx is not None:
        for i in range(start_idx + 1, len(normalized_texts)):
            text = normalized_texts[i]
            if text == end_exact:
                end_idx = i
                break
        if end_idx is None:
            for i in range(start_idx + 1, len(normalized_texts)):
                text = normalized_texts[i]
                if end_exact in text:
                    end_idx = i
                    break

    return start_idx, end_idx


def _insert_paragraphs_after(
    body: etree._Element,
    after_para_element: etree._Element,
    new_para_elements: List[etree._Element],
) -> None:
    """
    在指定段落元素之后插入多个新段落

    参数：
        body: 文档 body XML 元素
        after_para_element: 在此段落之后插入
        new_para_elements: 要插入的新段落元素列表（按顺序）
    """
    # 找到 after_para_element 在 body 中的位置
    children = list(body)
    try:
        idx = children.index(after_para_element)
    except ValueError:
        # 如果直接找不到，尝试通过 id 匹配
        for i, child in enumerate(children):
            if child is after_para_element:
                idx = i
                break
        else:
            raise ValueError("after_para_element not found in body")

    # 在 idx+1 位置依次插入新段落
    for offset, new_para in enumerate(new_para_elements):
        body.insert(idx + 1 + offset, new_para)


def _remove_empty_placeholders(
    body: etree._Element,
    start_para_element: etree._Element,
    end_para_element: etree._Element,
) -> int:
    """
    删除两个标记段落之间的空白占位段落

    参数：
        body: 文档 body XML 元素
        start_para_element: 开始标记段落（不删除）
        end_para_element: 结束标记段落（不删除）

    返回：
        删除的段落数量
    """
    children = list(body)
    try:
        start_idx = children.index(start_para_element)
        end_idx = children.index(end_para_element)
    except ValueError:
        return 0

    removed = 0
    # 从后往前删除，避免索引偏移
    for i in range(end_idx - 1, start_idx, -1):
        child = children[i]
        # 只删除空白段落（<w:p> 且无文本内容）
        tag = child.tag.split('}')[-1] if '}' in child.tag else child.tag
        if tag == 'p':
            # 获取所有文本
            ns = W_NS
            texts = [t.text or '' for t in child.findall(f'.//{{{ns}}}t')]
            text_content = ''.join(texts).strip()
            if not text_content:
                body.remove(child)
                removed += 1

    return removed


def fill_section_inplace(
    doc: Document,
    project_type: str,
    section_key: str,
    content: str,
) -> bool:
    """
    在文档中原位填写指定区域的内容

    参数：
        doc: 已打开的 Document 对象（将被修改）
        project_type: 项目类型（面上/青年/地区）
        section_key: 区域键（rationale/research_content/research_scheme/innovation/annual_plan）
        content: 要填写的内容文本（多行，用 \\n 分隔）

    返回：
        True 表示成功，False 表示未找到填写区域

    关键逻辑：
        1. 根据 project_type 和 section_key 找到对应的 start_marker 和 end_marker
        2. 在文档段落中定位填写区域
        3. 将 content 按行拆分，构建新段落 XML 元素列表
        4. 在 start_marker 段落之后插入所有新段落
        5. 删除原有的空白占位段落（在 start_marker 和 end_marker 之间）
    """
    if project_type not in FILL_ZONES:
        raise ValueError(f"不支持的项目类型: {project_type}，支持: {list(FILL_ZONES.keys())}")

    # 找到对应的区域配置
    zone_config = None
    for zone in FILL_ZONES[project_type]:
        if zone["key"] == section_key:
            zone_config = zone
            break

    if zone_config is None:
        raise ValueError(f"项目类型 {project_type} 不支持区域 {section_key}")

    start_marker = zone_config["start_marker"]
    end_marker = zone_config["end_marker"]
    description = zone_config["description"]

    # 找到填写区域边界
    start_idx, end_idx = _find_fill_zone(doc.paragraphs, start_marker, end_marker)

    if start_idx is None or end_idx is None:
        print(f"  ⚠️ 未找到 {description} 填写区域")
        print(f"     start_marker: '{start_marker}'")
        print(f"     end_marker: '{end_marker}'")
        return False

    print(f"  ✅ 找到 {description} 填写区域: 段落[{start_idx}] → 段落[{end_idx}]")

    # 获取 body 元素
    body = doc.element.body

    # 获取边界段落的 XML 元素
    start_para_elem = doc.paragraphs[start_idx]._element
    end_para_elem = doc.paragraphs[end_idx]._element

    # 构建新段落 XML 元素列表
    new_para_elements = []
    lines = content.split('\n')
    # 过滤连续空段落（保留最多1个空段落）
    filtered_paragraphs = []
    empty_count = 0
    for p in lines:
        if p.strip() == "":
            empty_count += 1
            if empty_count <= 1:
                filtered_paragraphs.append(p)
        else:
            empty_count = 0
            filtered_paragraphs.append(p)
    lines = filtered_paragraphs


    for line in lines:
        line_stripped = line.strip()
        if not line_stripped:
            # 空行：插入一个空段落（保持段落间距）
            empty_p = _new_paragraph_element([])
            new_para_elements.append(empty_p)
            continue

        is_title = _is_title_line(line_stripped)
        is_ref = _is_reference_line(line_stripped)
        is_sec_title = _is_secondary_title_line(line_stripped)

        para_elem = _build_paragraph_xml(
            text=line_stripped,
            is_title=is_title,
            is_reference=is_ref,
            is_secondary_title=is_sec_title,
        )
        new_para_elements.append(para_elem)

    # 先删除空白占位段落（在插入之前，避免索引混乱）
    removed = _remove_empty_placeholders(body, start_para_elem, end_para_elem)
    print(f"  ✅ 删除 {removed} 个空白占位段落")

    # 在 start_marker 段落之后插入新段落
    _insert_paragraphs_after(body, start_para_elem, new_para_elements)
    print(f"  ✅ 插入 {len(new_para_elements)} 个新段落")

    return True


def fill_template_inplace(
    template_path: str,
    sections: Dict[str, str],
    output_path: str,
    project_type: str,
) -> str:
    """
    原位填写模板：将各区域内容填入模板，生成输出文件

    参数：
        template_path: 模板文件路径（.docx）
        sections: 各区域内容字典，key 为区域键，value 为内容文本
            面上/青年: {"rationale": "...", "research_content": "..."}
            地区: {"rationale": "...", "research_content": "...",
                   "research_scheme": "...", "innovation": "...", "annual_plan": "..."}
        output_path: 输出文件路径（.docx）
        project_type: 项目类型（面上/青年/地区）

    返回：
        输出文件路径

    关键逻辑：
        1. 将模板复制到输出路径（不修改原始模板）
        2. 打开输出副本
        3. 对每个 section 调用 fill_section_inplace()
        4. 保存输出文件
    """
    # 确保输出目录存在
    os.makedirs(os.path.dirname(output_path) if os.path.dirname(output_path) else '.', exist_ok=True)

    # 复制模板到输出路径（保护原始模板）
    # 若 template_path 与 output_path 为同一文件（两步合并流程），跳过复制直接操作
    src_abs = os.path.realpath(template_path)
    dst_abs = os.path.realpath(output_path)
    if src_abs == dst_abs:
        print(f"\n[原位填写] 在已有文件上继续填写: {os.path.basename(output_path)}")
    else:
        shutil.copy2(template_path, output_path)
        print(f"\n[原位填写] 模板已复制到: {os.path.basename(output_path)}")

    # 打开输出副本
    doc = Document(output_path)

    print(f"[原位填写] 项目类型: {project_type}")
    print(f"[原位填写] 待填写区域: {list(sections.keys())}")

    # 按配置顺序填写各区域
    zone_order = [z["key"] for z in FILL_ZONES.get(project_type, [])]
    filled_count = 0

    for section_key in zone_order:
        if section_key not in sections:
            continue
        content = sections[section_key]
        if not content or not content.strip():
            print(f"  ⚠️ 区域 {section_key} 内容为空，跳过")
            continue

        print(f"\n  填写区域: {section_key}")
        success = fill_section_inplace(doc, project_type, section_key, content)
        if success:
            filled_count += 1

    # 保存
    doc.save(output_path)
    print(f"\n[原位填写] 完成！共填写 {filled_count} 个区域")
    print(f"[原位填写] 输出文件: {output_path}")

    return output_path


# ============================================================================
# 辅助：验证填写结果
# ============================================================================

def verify_fill_result(output_path: str, project_type: str) -> Dict:
    """
    验证填写结果：检查模板原有文字是否完整保留，各区域是否有内容

    参数：
        output_path: 输出文件路径
        project_type: 项目类型

    返回：
        {
            "template_headers_preserved": bool,  # 模板标题是否完整保留
            "sections_filled": dict,             # 各区域是否有内容
            "total_paragraphs": int,             # 总段落数
            "issues": list,                      # 发现的问题列表
        }
    """
    doc = Document(output_path)
    issues = []

    # 检查模板标题是否保留
    required_headers = {
        "面上": ["（一）立项依据：", "（二）研究内容：", "（三）研究基础：", "（四）其他需要说明的情况："],
        "青年": ["（一）立项依据", "（二）研究内容", "（三）研究基础", "（四）其他需要说明的情况"],
        "地区": ["（一）立项依据与研究内容", "（二）研究基础与工作条件", "（三）其他需要说明的情况"],
        "省课题": ["一、基本信息", "二、人员信息", "六、可行性报告", "八、附件清单"],
    }

    all_text = '\n'.join(p.text for p in doc.paragraphs)
    headers_ok = True
    for header in required_headers.get(project_type, []):
        if header not in all_text:
            issues.append(f"模板标题丢失: '{header}'")
            headers_ok = False

    # 检查各区域是否有内容
    sections_filled = {}
    for zone in FILL_ZONES.get(project_type, []):
        key = zone["key"]
        start_marker = zone["start_marker"]
        end_marker = zone["end_marker"]
        start_idx, end_idx = _find_fill_zone(doc.paragraphs, start_marker, end_marker)
        if start_idx is not None and end_idx is not None:
            # 检查区域内是否有非空段落
            zone_paras = doc.paragraphs[start_idx + 1:end_idx]
            non_empty = [p for p in zone_paras if p.text.strip()]
            sections_filled[key] = len(non_empty) > 0
            if not sections_filled[key]:
                issues.append(f"区域 {key} ({zone['description']}) 无内容")
        else:
            sections_filled[key] = False
            issues.append(f"区域 {key} ({zone['description']}) 边界未找到")

    return {
        "template_headers_preserved": headers_ok,
        "sections_filled": sections_filled,
        "total_paragraphs": len(doc.paragraphs),
        "issues": issues,
    }


# ============================================================================
# 快速测试
# ============================================================================

if __name__ == "__main__":
    import sys
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

    # 测试：面上项目原位填写
    template_dir = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "templates")
    template_path = os.path.join(template_dir, "面上项目.docx")
    output_path = "/tmp/test_fill_inplace_面上.docx"

    sections = {
        "rationale": """1. 研究背景
胃癌是我国发病率和死亡率均位居前列的恶性肿瘤[1]，其预后不良与免疫抑制性肿瘤微环境密切相关[2]。

2. 国内外研究现状
2.1 胆固醇代谢重编程驱动T细胞耗竭
胆固醇代谢稳态由SREBP2（合成）与LXRβ（外排）构成的反馈环路精密维持[3]。

参考文献
[1] Lin JL, et al. Global incidence and mortality trends. Sci Rep. 2021;11(1):3539.
[2] Yasuda T, Wang YA. Gastric cancer immunosuppressive microenvironment. Cell. 2022;185:1234.
[3] Goldstein JL, et al. Protein sensors for membrane sterols. Cell. 2006;124(1):35-46.""",
        "research_content": """1. 研究内容
（1）验证ATB-225aa的特异性表达及其临床预后价值
（2）阐明ATB-225aa通过SREBP2/LXRβ轴驱动胆固醇代谢失衡的分子机制

2. 研究目标
揭示ATB-225aa通过解偶联SREBP2/LXRβ轴驱动胆固醇代谢重编程的全新机制。

3. 技术路线
采用核糖体印迹测序→空间代谢组学→共培养体系→动物模型的递进验证策略。

4. 研究特色
本课题融合代谢重编程与免疫微环境调控研究前沿，结合中医"正虚毒结"病机理论。

5. 创新之处
（1）阐明多肽ATB-225aa作为代谢开关的具体分子机制。
（2）系统阐明胆固醇蓄积通过IRE1α-XBP1s轴驱动PD-1转录上调的完整信号通路。

6. 年度研究计划
第一年（2027.1-2027.12）：鉴定并验证ATB-225aa，建立技术平台。
第二年（2028.1-2028.12）：解析ATB-225aa调控胆固醇代谢的功能机制。
第三年（2029.1-2029.12）：阐明胆固醇蓄积通过IRE1α-XBP1s轴驱动T细胞功能紊乱。
第四年（2030.1-2030.12）：验证消痰散结方联合抗PD-1治疗的协同增效作用。

7. 预期研究结果
发表SCI论文2篇（IF≥5），国内核心期刊论文2篇，培养研究生4名。"""
    }

    result_path = fill_template_inplace(template_path, sections, output_path, "面上")

    # 验证
    verify = verify_fill_result(output_path, "面上")
    print(f"\n验证结果:")
    print(f"  模板标题保留: {verify['template_headers_preserved']}")
    print(f"  各区域填写: {verify['sections_filled']}")
    print(f"  总段落数: {verify['total_paragraphs']}")
    if verify['issues']:
        print(f"  问题: {verify['issues']}")
    else:
        print(f"  ✅ 无问题")
